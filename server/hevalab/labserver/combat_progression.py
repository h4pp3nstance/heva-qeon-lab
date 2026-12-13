"""Zone progression: kill rewards, vitals shadow sync, exp gain and level-up. Mixin for ZoneCombat; state lives on the ZoneCombat instance."""

from __future__ import annotations

from .constants import LAB_PLAYER_WORLD_ID
from .progression import LEVELUP_TAIL, load_level_thresholds, step_level


class ProgressionMixin:
    def _damage(self, attacker_id: int, target_id: int, damage: int,
                flags: int = 0, sink: list | None = None) -> bool:
        if not target_id or damage <= 0:
            return False
        try:
            reply = self.worker.build({"kind": "damage", "attackerId": attacker_id,
                                       "targetId": target_id, "flags": flags,
                                       "damage": damage})
        except (OSError, RuntimeError, ValueError) as error:
            self.record({"kind": "zone_damage_failed", "target": target_id,
                         "error": str(error)})
            return False
        wire = reply.get("wire")
        if wire is None and reply.get("response_hex"):
            wire = bytes.fromhex(reply["response_hex"])
        entry = (f"zone:damage:{attacker_id}->{target_id}", wire)
        (sink if sink is not None else self.outbox).append(entry)
        return True

    def attach_kill_listener(self, listener) -> None:
        """Receive every killing blow as (mob template row) so quest
        kill objectives can credit it (composition wires the quest
        handler here; unit drivers leave it unset)."""
        self.kill_listener = listener

    def _reward(self, monster: dict) -> None:
        if self.kill_listener is not None:
            try:
                self.outbox.extend(
                    self.kill_listener(int(monster.get("row") or 0)))
            except Exception as error:
                # Kill credit must never break the swing answer.
                self.record({"kind": "zone_kill_credit_failed",
                             "target": monster.get("key"),
                             "error": str(error)})
        gain = monster.get("exp") or 0
        if gain <= 0:
            return
        self.exp += gain
        try:
            reply = self.worker.build({"kind": "exp", "total": self.exp})
        except (OSError, RuntimeError, ValueError) as error:
            self.record({"kind": "zone_reward_failed", "target": monster["key"],
                         "error": str(error)})
            return
        self.outbox.append((f"zone:exp:{self.exp}", reply["wire"]))
        self.record({"kind": "zone_reward", "target": monster["key"],
                     "exp": gain, "total": self.exp})
        if self.progression is not None:
            self.progression["exp"] += gain
            self._maybe_level_up()

    def attach_progression(self, level: int, exp: int, on_level_up=None,
                           thresholds: list[int] | None = None,
                           on_xp_loss=None) -> None:
        """Enable EXP-threshold level-ups for a persisted character.

        Off by default, so only the profile flow (not transcript replays)
        gains 0x5b frames. ``on_level_up(level, exp)`` lets persistence store
        the new level and per-level EXP; ``on_xp_loss(amount)`` stores a death
        penalty. Attaching progression also enables the C5 death state.
        """
        self.progression = {
            "level": max(int(level), 1),
            "exp": max(int(exp), 0),
            "thresholds": (thresholds if thresholds is not None
                           else load_level_thresholds()),
            "on_level_up": on_level_up,
            "on_xp_loss": on_xp_loss,
        }

    def _sync_vitals_shadow(self) -> None:
        """Adopt external vitals writes (heal/potion/restore) into player_hp.

        External writers update the shared vitals dict without touching
        this driver's scalar shadow; own bite/respawn writes update
        _synced_hp alongside, so a divergence here is always external.
        """
        current = int(self.vitals.get("hp", self.player_hp))
        if current != getattr(self, "_synced_hp", self.player_hp):
            self.player_hp = current
            self._synced_hp = current

    def set_vitals(self, hp=None, mp=None) -> None:
        """Sync the shared vitals dict and the player_hp shadow (GM fix, 5a).

        The GM console writes shop.vitals (the same dict object this
        driver holds in the app wiring) and then calls this so the
        combat driver's scalar ``player_hp`` shadow cannot keep a
        stale pre-heal value and overwrite the heal on the next bite.
        Max-stat raising stays with the GM caller, as it always was.
        """
        if hp is not None:
            self.vitals["hp"] = int(hp)
            self.player_hp = int(hp)
            self._synced_hp = self.player_hp
        if mp is not None:
            self.vitals["mp"] = int(mp)

    def gain_exp(self, amount: int) -> None:
        """Grant session EXP like a kill reward, without a monster (GM !exp).

        Mirrors _reward's failure semantics: the session total grows,
        the exp frame build failure records and returns without
        advancing progression, and success feeds _maybe_level_up.
        Frames land in the outbox for take_outbox() to drain.
        """
        amount = int(amount)
        if amount <= 0:
            return
        self.exp += amount
        try:
            reply = self.worker.build({"kind": "exp", "total": self.exp})
        except (OSError, RuntimeError, ValueError) as error:
            self.record({"kind": "zone_gain_exp_failed", "error": str(error)})
            return
        self.outbox.append((f"zone:exp:{self.exp}", reply["wire"]))
        self.record({"kind": "zone_gain_exp", "exp": amount, "total": self.exp})
        if self.progression is not None:
            self.progression["exp"] += amount
            self._maybe_level_up()

    def take_outbox(self) -> list[tuple[str, bytes]]:
        """Drain pending outbox frames (GM !exp answers from these)."""
        drained, self.outbox = self.outbox, []
        return drained

    def _maybe_level_up(self) -> None:
        progression = self.progression
        thresholds = progression["thresholds"]
        while (stepped := step_level(progression["level"], progression["exp"],
                                     thresholds)) is not None:
            progression["level"], progression["exp"] = stepped
            try:
                reply = self.worker.build({
                    "kind": "levelup", "characterId": LAB_PLAYER_WORLD_ID,
                    "level": progression["level"], "exp": progression["exp"],
                    "tail": list(LEVELUP_TAIL)})
            except (OSError, RuntimeError, ValueError) as error:
                self.record({"kind": "zone_levelup_failed",
                             "level": progression["level"], "error": str(error)})
                return
            self.outbox.append((f"zone:levelup:{progression['level']}", reply["wire"]))
            self.record({"kind": "zone_levelup", "level": progression["level"],
                         "exp": progression["exp"]})
            if progression["on_level_up"] is not None:
                new_sp = progression["on_level_up"](progression["level"],
                                                    progression["exp"])
                if isinstance(new_sp, int):
                    try:
                        sp_reply = self.worker.build({"kind": "sp", "sp": new_sp})
                    except (OSError, RuntimeError, ValueError) as error:
                        self.record({"kind": "zone_sp_failed", "sp": new_sp,
                                     "error": str(error)})
                    else:
                        self.outbox.append((f"zone:sp:{new_sp}", sp_reply["wire"]))
