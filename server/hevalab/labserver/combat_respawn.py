"""Zone respawn: ready wire for the respawn scene and the townstone respawn path. Mixin for ZoneCombat; state lives on the ZoneCombat instance."""

from __future__ import annotations

import os
import struct
from pathlib import Path

from .constants import LAB_PLAYER_WORLD_ID, TUTORIAL_LAB_PLAYER_HP
from .common.catalog_files import get_file_catalog
from .zone_mobs import map_id_for_scene


class RespawnMixin:
    def _scene_position(self, map_id: int) -> dict | None:
        """Arrival position of a scene from scenes.json (the same
        packed position the entry builder puts in the 0x15 body)."""
        try:
            scenes = get_file_catalog().load_json(Path(self._scenes_path))
        except (OSError, ValueError):
            return None
        for record in scenes.values():
            if record.get("mapId") != map_id:
                continue
            position = record.get("position")
            if not isinstance(position, dict):
                return None
            try:
                return {"x": int(position["x"]), "y": int(position["y"]),
                        "z": int(position["z"]),
                        "heading": int(position.get("heading", 0))}
            except (KeyError, TypeError, ValueError):
                return None
        return None

    @staticmethod
    def _respawn_variant() -> str:
        """Same-map respawn wire variant for unattended acceptance runs.

        Default "lab" is the current 0x33 -> 0x19 -> 0x56 -> 0x5a order,
        proven insufficient by manual run 161115 (character stays prone
        latched-dead in the Qeon client although HP shows full).
        "ready" inserts the 0x23 ready frame (handler 0x4e8349 clears
        char+0x6110 bit31 in its alive path) after the 0x56 stats.
        "statsfirst" swaps 0x56 before the 0x19 move. "live23" replays
        the live 130722 order 0x23 -> 0x33 -> 0x23 with no move/stats.
        One variant per run via QC_RESPAWN_VARIANT; none is default
        until one is proven to stand the character up in the client.
        """
        variant = os.environ.get("QC_RESPAWN_VARIANT", "").strip().lower()
        return variant if variant in ("ready", "ready0", "ready0x2",
                                      "statsfirst", "live23",
                                      "entry") else "lab"

    def _ready_wire(self) -> bytes | None:
        """0x23 ready frame body (259B): handle, absolute HP/MP, zero blocks.

        Handle is body+0 (JOIN_ZONE m_wObjectIndex): the receiver
        asserts GetServerObject(index) == NULL (AClientNetRecv.cpp:2643,
        unattended-c-ready), which holds at zone entry (actor not yet
        registered) but not mid-zone, where the player actor exists.
        Variant ready0 sends handle 0 so the lookup returns NULL and
        the handler's alive path (0x4e8349) can clear char+0x6114.
        """
        handle = 0 if self._respawn_variant() in ("ready0", "ready0x2") \
            else LAB_PLAYER_WORLD_ID
        body = struct.pack("<HII", handle,
                           int(self.vitals.get("max_hp", 0) or 0),
                           int(self.vitals.get("mp", 0) or 0)) + bytes(259 - 10)
        try:
            reply = self.worker.build({"kind": "encode", "frames": [
                {"proto": 0x23, "body_hex": body.hex()}]})
        except (OSError, RuntimeError, ValueError) as error:
            self.record({"kind": "zone_respawn_ready_failed",
                         "error": str(error)})
            return None
        return reply["wire"]

    def _append_ready(self, step: str) -> None:
        wire = self._ready_wire()
        if wire is not None:
            self.outbox.append((step, wire))

    def _respawn(self) -> None:
        """Answer the townstone request the way the recorded server did (C5).

        Sends the 0x33 subtype-0x8a XP-loss notice and, when the caller gave a
        respawn scene and live entry state, a fresh zone entry. The live
        session arrived in map 2 (a town with no lab scene); the lab re-enters
        the last entered scene (respawn_scene follows every re-arm), by
        default the session's start zone.

        Same-map respawn (run 131628) must NOT send that entry: a
        second 0x15 inside the still-loaded zone trips the client
        assert AObjManager.cpp:415 (m_kListObject.IsEmpty(),
        NATIVE-WORLD.md section 9, user-verified). Deliver the
        destination as an S2C 0x19 entity move plus the 0x56 stat
        sync instead, the proven intra-zone pattern (warps mode
        "move", tutorial gate warp), and keep the loaded objects.
        The 0x56 words are ratios x65000 (handler 0x4e2fc3), and the
        new EXP total rides a 0x5a because no entry reseeds it here
        (run 141812: absolute HP in 0x56 scaled to 0 and the corpse
        never stood back up; the EXP bar kept the pre-death total).
        """
        loss = self._death_loss()
        if self.progression is not None:
            self.progression["exp"] = max(0, self.progression["exp"] - loss)
            callback = self.progression.get("on_xp_loss")
            if callback is not None:
                callback(loss)
        if self._respawn_variant() == "live23":
            # Live 130722 order after C2S 0x3b: 0x23 -> 0x33 -> 0x23,
            # no entity move and no 0x56 (position is unchanged there).
            self._append_ready("zone:respawn-ready")
            try:
                message = self.worker.build(
                    {"kind": "xp-loss", "amount": loss})
            except (OSError, RuntimeError, ValueError) as error:
                self.record({"kind": "zone_xp_loss_failed",
                             "error": str(error)})
            else:
                self.outbox.append((f"zone:xp-loss:{loss}", message["wire"]))
            self._append_ready("zone:respawn-ready2")
            self.player_hp = int(
                self.vitals.get("max_hp", TUTORIAL_LAB_PLAYER_HP))
            self.vitals["hp"] = self.player_hp
            self._synced_hp = self.player_hp
            self.dead = False
            self.record({"kind": "zone_respawn", "xp_loss": loss,
                         "scene": self.respawn_scene, "mode": "live23"})
            return
        try:
            message = self.worker.build({"kind": "xp-loss", "amount": loss})
        except (OSError, RuntimeError, ValueError) as error:
            self.record({"kind": "zone_xp_loss_failed", "error": str(error)})
        else:
            self.outbox.append((f"zone:xp-loss:{loss}", message["wire"]))
        mode = "none"
        respawn_map = (map_id_for_scene(self.respawn_scene)
                       if self.respawn_scene is not None else None)
        current_map = None
        if self.map_state is not None:
            current_map = self.map_state.get("map_id")
        if current_map is None and self.scene is not None:
            current_map = map_id_for_scene(self.scene)
        if self.respawn_scene is not None and self.entry_state is not None:
            position = (self._scene_position(respawn_map)
                        if respawn_map is not None
                        and current_map == respawn_map else None)
            if position is not None and self._respawn_variant() != "entry":
                try:
                    move = self.worker.build(
                        {"kind": "entity-move",
                         "entityId": LAB_PLAYER_WORLD_ID,
                         "position": position})
                except (OSError, RuntimeError, ValueError) as error:
                    self.record({"kind": "zone_respawn_move_failed",
                                 "error": str(error)})
                else:
                    mode = "move"
                    # S2C 0x56 carries HP/MP as a ratio x65000, not
                    # absolute values (handler 0x4e2fc3 multiplies by
                    # max/65000.0; see buildPlayerStats). Run 141812 sent
                    # the absolute pool (160) here, which scaled to 0 and
                    # re-applied the death state after the move, so the
                    # client never stood back up. Full HP is 65000 by
                    # definition; MP keeps its current fraction.
                    max_mp = int(self.vitals.get("max_mp", 0) or 0)
                    mp_ratio = (65000 * int(self.vitals.get("mp", 0))
                                // max_mp if max_mp > 0 else 65000)
                    try:
                        stats = self.worker.build(
                            {"kind": "player-stats",
                             "actorId": LAB_PLAYER_WORLD_ID,
                             "hp": 65000,
                             "mp": mp_ratio})
                    except (OSError, RuntimeError, ValueError) as error:
                        self.record({"kind": "zone_respawn_stats_failed",
                                     "error": str(error)})
                    else:
                        if self._respawn_variant() == "statsfirst":
                            self.outbox.append(
                                ("zone:respawn-stats", stats["wire"]))
                            self.outbox.append(
                                ("zone:respawn-move", move["wire"]))
                        else:
                            self.outbox.append(
                                ("zone:respawn-move", move["wire"]))
                            self.outbox.append(
                                ("zone:respawn-stats", stats["wire"]))
                        if self._respawn_variant() in ("ready", "ready0",
                                                       "ready0x2"):
                            self._append_ready("zone:respawn-ready")
                        if self._respawn_variant() == "ready0x2":
                            # Second JOIN_ZONE now takes the alive
                            # branch (bit31 cleared by the first).
                            self._append_ready("zone:respawn-ready2")
                    # The 0x33 xp-loss notice does not correct the EXP
                    # total stored client-side (char+0x5760); without an
                    # entry bundle to reseed it, the same-map path must
                    # resend the new total as 0x5a or the bar stays at
                    # the pre-death value until relog. Handler 0x4906da
                    # accepts a decreased total silently (delta <= 0
                    # skips the gain message). Live cross-map respawns
                    # get the total from the entry body instead.
                    if self.progression is not None:
                        try:
                            exp_frame = self.worker.build(
                                {"kind": "exp",
                                 "total": int(self.progression["exp"])})
                        except (OSError, RuntimeError, ValueError) as error:
                            self.record({"kind": "zone_respawn_exp_failed",
                                         "error": str(error)})
                        else:
                            self.outbox.append(
                                ("zone:respawn-exp", exp_frame["wire"]))
                    self._player_xz = (float(position["x"]),
                                       float(position["z"]))
                    self._first_player_at = self.clock()
            elif (respawn_map is not None and current_map == respawn_map
                  and self._respawn_variant() != "entry"):
                # Same map but no catalogued arrival point: sending the
                # entry would assert on the client, so stay in place
                # (heal below still applies) and record the gap.
                self.record({"kind": "zone_respawn_position_missing",
                             "map_id": respawn_map})
                mode = "stay"
            else:
                try:
                    entry = self.worker.build({"kind": "entry",
                                               "scene": self.respawn_scene,
                                               **self.entry_state()})
                except (OSError, RuntimeError, ValueError) as error:
                    self.record({"kind": "zone_respawn_entry_failed",
                                 "error": str(error)})
                else:
                    self.outbox.append(("zone:respawn-entry", entry["wire"]))
                    mode = "entry"
        self.player_hp = int(self.vitals.get("max_hp", TUTORIAL_LAB_PLAYER_HP))
        self.vitals["hp"] = self.player_hp
        self._synced_hp = self.player_hp
        self.dead = False
        if self.map_state is not None and respawn_map is not None:
            self.map_state["map_id"] = respawn_map
        self.record({"kind": "zone_respawn", "xp_loss": loss,
                     "scene": self.respawn_scene, "mode": mode})

    def _death_loss(self) -> int:
        """XP a death costs. Lab placeholder: the live formula is unknown.

        One live sample: Lv23 with a 59.087 bar lost 31.385 XP (C5). A tenth
        of the level's next requirement stays level-scaled and never exceeds
        the bar.
        """
        if self.progression is None:
            return 0
        exp = int(self.progression["exp"])
        if exp <= 0:
            return 0
        thresholds = self.progression["thresholds"]
        level = self.progression["level"]
        need = thresholds[level] if 0 <= level < len(thresholds) else 0
        return min(exp, max(1, need // 10))
