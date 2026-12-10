"""Chat GM console: in-game ``!commands`` drive the lab session.

The client sends normal chat as C2S 0x33. Two body layouts are seen: the
sesi-referensi capture's ``[u16 0][u8 type][text NUL]`` and the layout the
launched HevaID client actually sends today, ``[u8 0][text NUL]`` (live in
var/artifacts/interactive-20261209-183511 frames-2: ``00`` + "status",
"!help", "warp pirke"). ``parse_chat`` accepts both; the old 3-byte-only
check silently dropped every real chat frame. The
console runs only normal-chat commands, logs them, and answers through S2C 0x33
subtype 0. The subtype-0 string sits at frame+9 (body+3), the layout the live
capture shows for player chat; ``objectId`` is the speaker unit.

Commands are deliberately thin wrappers over the lab's own domain objects
(shop vitals, [Potal] warps, persistence), so the console cannot invent state
the rest of the session does not already own.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from .constants import LAB_PLAYER_WORLD_ID
from .proto import unpack_position

if TYPE_CHECKING:
    from .combat import ZoneCombat
    from .persistence import Persistence
    from .shop import QashShop
    from .warps import PortalWarps

CHAT_OPCODE = 0x33

HELP = ("!help !pos !heal !hp <n> !mp <n> !item <nama> [n] !gold <n> "
        "!cash <n> !exp <n> !map <mapId> !warp <nama portal> !announce <teks> "
        "!kick (terminal saja) !save")

# Terminal-console names (labserver/console.py) work in chat too where the
# underlying helper exists; kick has no session handle here by design.
ALIASES = {"additem": "item", "status": "pos"}


def parse_chat(frame: dict) -> str | None:
    """Return the text of a normal C2S 0x33 chat frame, else None."""
    if frame.get("opcode") != CHAT_OPCODE:
        return None
    try:
        body = bytes.fromhex(frame.get("bodyHex") or frame.get("body_hex") or "")
    except (TypeError, ValueError):
        return None
    if len(body) < 2:
        return None
    if body[:3] == b"\x00\x00\x00":
        payload = body[3:]  # sesi-referensi layout: [u16 0][u8 type=0][text]
    elif body[0] == 0:
        payload = body[1:]  # launched-client layout: [u8 0][text NUL]
    else:
        return None
    text = payload.split(b"\x00", 1)[0].decode("utf-8", "replace").strip()
    return text or None


class GmConsole:
    """Run ``!commands`` typed in the game chat and answer in the same channel."""

    def __init__(self, shop: QashShop | None = None, warps: PortalWarps | None = None,
                 persistence: Persistence | None = None, map_state: dict | None = None,
                 combat: ZoneCombat | None = None, build=None, log_event=None):
        self.shop = shop
        self.warps = warps
        self.persistence = persistence
        self.map_state = map_state
        self.combat = combat
        self.build = build
        self.log_event = log_event or (lambda event: None)

    def answer(self, frame: dict) -> list[tuple[str, bytes]]:
        text = parse_chat(frame)
        if text is None or not text.startswith("!"):
            return []
        command, *args = text.split()
        self.log_event({"kind": "gm_command", "command": command, "args": args})
        name = ALIASES.get(command[1:].lower(), command[1:].lower())
        handler = getattr(self, f"_cmd_{name}", self._cmd_unknown)
        try:
            return handler(args)
        except (AttributeError, OSError, RuntimeError, TypeError, ValueError) as error:
            # AttributeError included (5a): a missing domain method must
            # answer gagal, never escape answer() and kill the session
            # thread (the pre-fix !heal/!hp crash path).
            return self._replies(f"{command}: gagal ({error})")

    def owns(self, frame: dict) -> bool:
        """True for a chat frame the console will run (used as a claim predicate)."""
        text = parse_chat(frame)
        return text is not None and text.startswith("!")

    def _replies(self, text: str, *frames: bytes | None) -> list[tuple[str, bytes]]:
        replies = [("gm", frame) for frame in frames if frame]
        message = self._message(text)
        if message is not None:
            replies.append(("gm:say", message))
        return replies

    def _message(self, text: str) -> bytes | None:
        if self.build is None:
            return None
        reply = self.build({"kind": "message", "subtype": 0,
                            "objectId": LAB_PLAYER_WORLD_ID, "name": text})
        wire = reply.get("response_hex")
        return bytes.fromhex(wire) if wire else None

    def _cmd_help(self, args: list[str]) -> list[tuple[str, bytes]]:
        return self._replies(HELP)

    def _cmd_pos(self, args: list[str]) -> list[tuple[str, bytes]]:
        position = None
        if self.warps is not None and getattr(self.warps, "position", None):
            position = self.warps.position
        elif self.persistence is not None and self.persistence.world:
            position = self.persistence.world.get("position")
        map_id = self.map_state.get("map_id") if self.map_state is not None else None
        if map_id is None and self.warps is not None:
            map_id = self.warps.map_id
        decoded = unpack_position(position) if position else None
        where = ("posisi belum diketahui" if decoded is None else
                 f"x={decoded[0]} y={decoded[2]} z={decoded[1]} heading={decoded[3]}")
        vitals = getattr(self.shop, "vitals", None) or {}
        if vitals:
            hp = vitals.get("hp")
            max_hp = vitals.get("max_hp")
            mp = vitals.get("mp")
            max_mp = vitals.get("max_mp")
            where += f" HP {hp}/{max_hp} MP {mp}/{max_mp}"
        gold = getattr(self.shop, "gold", None)
        cash = getattr(self.shop, "cash", None)
        if gold is not None or cash is not None:
            where += f" gold {gold} cash {cash}"
        return self._replies(f"map {map_id} {where}")

    def _cmd_heal(self, args: list[str]) -> list[tuple[str, bytes]]:
        if self.shop is None:
            return self._replies("!heal: shop tidak aktif")
        vitals = self.shop.vitals
        vitals["hp"] = vitals["max_hp"]
        vitals["mp"] = vitals["max_mp"]
        if self.combat is not None:
            self.combat.set_vitals(hp=vitals["hp"], mp=vitals["mp"])
        return self._replies("HP/MP penuh",
                             self.shop.ready_reply(hp=vitals["hp"], mp=vitals["mp"]))

    def _vital(self, args: list[str], kind: str) -> list[tuple[str, bytes]]:
        if self.shop is None:
            return self._replies(f"!{kind}: shop tidak aktif")
        if not args or not args[0].isdigit():
            return self._replies(f"pakai: !{kind} <angka>")
        value = int(args[0])
        vitals = self.shop.vitals
        vitals[kind] = value
        maximum = f"max_{kind}"
        vitals[maximum] = max(vitals[maximum], value)
        if self.combat is not None:
            self.combat.set_vitals(**{kind: value})
        options = {"hp": value} if kind == "hp" else {"mp": value}
        return self._replies(f"{kind.upper()} = {value}",
                             self.shop.ready_reply(**options))

    def _cmd_hp(self, args: list[str]) -> list[tuple[str, bytes]]:
        return self._vital(args, "hp")

    def _cmd_mp(self, args: list[str]) -> list[tuple[str, bytes]]:
        return self._vital(args, "mp")

    def _cmd_item(self, args: list[str]) -> list[tuple[str, bytes]]:
        if self.shop is None or not hasattr(self.shop, "grant_by_name"):
            return self._replies("!item: shop tidak aktif")
        words = list(args)
        count = 1
        if words and words[-1].isdigit():
            count = int(words.pop())
        name = " ".join(words)
        if not name:
            return self._replies("pakai: !item <nama item> [jumlah]")
        reply = self.shop.grant_by_name(name, count)
        if reply is None:
            return self._replies(f"item {name} tidak ditemukan atau tas penuh")
        return self._replies(f"item {name} x{count}", reply[1])

    def _wallet(self, args: list[str], kind: str) -> list[tuple[str, bytes]]:
        if self.shop is None or not hasattr(self.shop, f"set_{kind}"):
            return self._replies(f"!{kind}: shop tidak aktif")
        if not args or not args[0].isdigit():
            return self._replies(f"pakai: !{kind} <angka>")
        value = int(args[0])
        wire = getattr(self.shop, f"set_{kind}")(value)
        if wire is None:
            return self._replies(f"{kind} = {value} (frame pembawa tidak tersedia)")
        return self._replies(f"{kind} = {value}", wire)

    def _cmd_gold(self, args: list[str]) -> list[tuple[str, bytes]]:
        return self._wallet(args, "gold")

    def _cmd_cash(self, args: list[str]) -> list[tuple[str, bytes]]:
        return self._wallet(args, "cash")

    def _cmd_exp(self, args: list[str]) -> list[tuple[str, bytes]]:
        if self.combat is None or not hasattr(self.combat, "gain_exp"):
            return self._replies("!exp: combat tidak aktif")
        if not args or not args[0].isdigit():
            return self._replies("pakai: !exp <angka>")
        amount = int(args[0])
        self.combat.gain_exp(amount)
        frames = [wire for _, wire in self.combat.take_outbox()]
        return self._replies(f"exp +{amount}", *frames)

    def _cmd_save(self, args: list[str]) -> list[tuple[str, bytes]]:
        if self.persistence is None:
            return self._replies("!save: profile tidak aktif")
        self.persistence.snapshot(self.shop)
        return self._replies("profil disimpan")

    def _cmd_map(self, args: list[str]) -> list[tuple[str, bytes]]:
        if self.build is None:
            return self._replies("!map: encoder tidak aktif")
        if not args or not args[0].isdigit():
            return self._replies("pakai: !map <mapId>")
        map_id = int(args[0])
        current = self.map_state.get("map_id") if self.map_state is not None else None
        if current is None and self.warps is not None:
            current = self.warps.map_id
        if map_id == current:
            return self._replies(f"sudah di map {map_id}")
        # The entry core re-creates the destination zone: 0x15 spawn with the
        # scene's own arrival position, containers, 0x23 ready, 0x01 cash and
        # the catalog's devices/NPCs/mobs. Only scenes in qeon/catalog/scenes.json
        # can be named by map id; the worker rejects the rest.
        from .shop import portal_state  # local: !map is the only user of the wallet copy
        state = portal_state(self.shop) if self.shop is not None else {}
        try:
            reply = self.build({"kind": "entry", "mapId": map_id, **state})
        except (OSError, RuntimeError, ValueError) as error:
            return self._replies(f"map {map_id} gagal: {error}")
        loaded = int(reply.get("mapId", map_id))
        if self.map_state is not None:
            self.map_state["map_id"] = loaded
        if self.warps is not None:
            # The portal table follows the loaded zone, not the old one.
            self.warps.map_id = loaded
            self.warps.position = None
            self.warps.inside.clear()
        return self._replies(f"map {map_id} dimuat", reply["wire"])

    def _cmd_warp(self, args: list[str]) -> list[tuple[str, bytes]]:
        if self.warps is None:
            return self._replies("!warp: portal watcher tidak aktif")
        if not args:
            return self._replies("pakai: !warp <nama portal>")
        reply = self.warps.warp_to(args[0])
        if reply is None:
            return self._replies(f"portal {args[0]} tidak ada di map ini")
        return self._replies(f"warp {args[0]}", reply[1])

    def _cmd_announce(self, args: list[str]) -> list[tuple[str, bytes]]:
        text = " ".join(args).strip()
        if not text:
            return self._replies("pakai: !announce <teks>")
        return self._replies(text)

    def _cmd_kick(self, args: list[str]) -> list[tuple[str, bytes]]:
        return self._replies("!kick hanya dari console terminal (prompt HEVA> )")

    def _cmd_unknown(self, args: list[str]) -> list[tuple[str, bytes]]:
        return self._replies(f"perintah tidak dikenal. {HELP}")
