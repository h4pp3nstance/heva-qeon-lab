"""Chat GM console: !commands typed in the client chat drive the lab session.

C2S 0x33 normal chat is ``[u16 0][u8 type][text NUL]`` (live capture
sesi-referensi.c2s.txt). These tests pin the parser, the command
dispatch against stub domain objects, and the 0x23 HP/MP refresh body patch,
without a socket or the game client.
"""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server" / "hevalab"))
import interactive_server as lab  # noqa: E402


def logical_frame(proto: int, body: bytes) -> str:
    header = (6 + len(body)).to_bytes(2, "little") + proto.to_bytes(2, "little") + b"\x00\x00"
    return (header + body).hex()


def chat_frame(text: str, kind: int = 0, proto: int = 0x33) -> dict:
    body = b"\x00\x00" + bytes([kind]) + text.encode() + b"\x00"
    return {"opcode": proto, "bodyHex": body.hex(), "logicalHex": logical_frame(proto, body)}


# PirkeTown_S marker, digest frame "00a27f903a02c90a" = (16337, 9129, 5522), heading 0.
TOWN = "00a27f903a02c90a"


class StubShop:
    def __init__(self):
        self.vitals = {"hp": 10, "mp": 5, "max_hp": 10, "max_mp": 5}
        self.ready = []
        self.gold = 100
        self.cash = 200
        self.granted = []
        self.slots = {}
        self.headers = []

    def ready_reply(self, hp=None, mp=None):
        self.ready.append((hp, mp))
        return b"ready-wire"

    def grant_by_name(self, name, count=1):
        self.granted.append((name, count))
        if name == "tidak-ada":
            return None
        return ("gm:item", b"item-wire")

    def set_gold(self, value):
        self.gold = value
        return b"gold-wire"

    def set_cash(self, value):
        self.cash = value
        return b"cash-wire"


class StubPersistence:
    def __init__(self):
        self.saved = []

    def snapshot(self, shop):
        self.saved.append(shop)


class StubWarps:
    def __init__(self):
        self.map_id = 97
        self.position = TOWN
        self.names = []
        self.inside = set()

    def warp_to(self, name):
        self.names.append(name)
        if name != "PirkeTown_S":
            return None
        return (f"warp:{name}", b"warp-wire")


class StubCombat:
    def __init__(self):
        self.calls = []
        self.exp = []
        self.outbox = []

    def set_vitals(self, hp=None, mp=None):
        self.calls.append((hp, mp))

    def gain_exp(self, amount):
        self.exp.append(amount)
        self.outbox.append(("zone:exp", b"exp-wire"))

    def take_outbox(self):
        replies, self.outbox = self.outbox, []
        return replies


class StubBuild:
    def __init__(self):
        self.requests = []

    def __call__(self, request):
        self.requests.append(request)
        wire = b"entry-wire" if request.get("kind") == "entry" else b"say-wire"
        return {"ok": True, "response_hex": wire.hex(), "wire": wire,
                "mapId": request.get("mapId", 0), "scene": "stub"}


class ParseChatTest(unittest.TestCase):
    def test_normal_chat_is_read(self):
        self.assertEqual(lab.parse_chat(chat_frame("!pos")), "!pos")

    def test_live_capture_chat_body(self):
        # captures/sesi-referensi.c2s.txt, body after the 6-byte
        # header: [u16 0][u8 type 0][text NUL].
        frame = {"opcode": 0x33,
                 "bodyHex": "0000007967206469666f746f2063756d616e203300"}
        self.assertEqual(lab.parse_chat(frame), "yg difoto cuman 3")

    def test_non_chat_and_other_chat_types_are_ignored(self):
        self.assertIsNone(lab.parse_chat(chat_frame("hi", proto=0x32)))
        self.assertIsNone(lab.parse_chat(chat_frame("hi", kind=1)))
        self.assertIsNone(lab.parse_chat({"opcode": 0x33, "bodyHex": "zz"}))
        self.assertIsNone(lab.parse_chat(chat_frame("   ")))


class GmCommandTest(unittest.TestCase):
    def setUp(self):
        self.events = []
        self.shop = StubShop()
        self.warps = StubWarps()
        self.combat = StubCombat()
        self.build = StubBuild()
        self.map_state = {"map_id": 97}
        self.console = lab.GmConsole(shop=self.shop, warps=self.warps,
                                     map_state=self.map_state, combat=self.combat,
                                     build=self.build,
                                     log_event=self.events.append)

    def run_command(self, text):
        return self.console.answer(chat_frame(text))

    def test_plain_chat_is_ignored(self):
        self.assertEqual(self.console.answer(chat_frame("halo")), [])

    def test_owns_only_gm_commands(self):
        self.assertTrue(self.console.owns(chat_frame("!pos")))
        self.assertFalse(self.console.owns(chat_frame("halo")))
        self.assertFalse(self.console.owns({"opcode": 0x32, "bodyHex": "00000000"}))

    def test_pos_reports_map_position_and_vitals(self):
        replies = self.run_command("!pos")
        self.assertEqual(len(replies), 1)
        message = self.build.requests[-1]["name"]
        self.assertIn("map 97", message)
        self.assertIn("x=16337", message)
        self.assertIn("y=5522", message)
        self.assertIn("z=9129", message)
        self.assertIn("HP 10/10 MP 5/5", message)

    def test_heal_fills_the_pool_and_reencodes_ready(self):
        replies = self.run_command("!heal")
        self.assertEqual(self.shop.vitals["hp"], 10)
        self.assertEqual(self.shop.vitals["mp"], 5)
        self.assertEqual(self.shop.ready, [(10, 5)])
        self.assertEqual(self.combat.calls, [(10, 5)])
        self.assertIn(b"ready-wire", [wire for _, wire in replies])

    def test_hp_and_mp_set_values_and_raise_the_maximum(self):
        self.run_command("!hp 25")
        self.assertEqual((self.shop.vitals["hp"], self.shop.vitals["max_hp"]), (25, 25))
        self.assertEqual(self.shop.ready[-1], (25, None))
        self.assertEqual(self.combat.calls[-1], (25, None))
        self.run_command("!mp 9")
        self.assertEqual((self.shop.vitals["mp"], self.shop.vitals["max_mp"]), (9, 9))
        self.assertEqual(self.shop.ready[-1], (None, 9))
        self.assertEqual(self.combat.calls[-1], (None, 9))

    def test_bad_vital_argument_is_reported(self):
        self.run_command("!hp")
        self.assertEqual(self.shop.ready, [])
        self.assertIn("pakai: !hp <angka>", self.build.requests[-1]["name"])

    def test_exp_grants_through_combat(self):
        replies = self.run_command("!exp 1200")
        self.assertEqual(self.combat.exp, [1200])
        self.assertIn(b"exp-wire", [wire for _, wire in replies])

    def test_exp_without_combat_is_reported(self):
        console = lab.GmConsole(build=self.build)
        console.answer(chat_frame("!exp 10"))
        self.assertIn("combat tidak aktif", self.build.requests[-1]["name"])

    def test_map_loads_a_catalogued_zone(self):
        replies = self.run_command("!map 75")
        request = self.build.requests[0]
        self.assertEqual((request["kind"], request["mapId"]), ("entry", 75))
        self.assertEqual(request["gold"], self.shop.gold)
        self.assertEqual(request["cash"], self.shop.cash)
        self.assertEqual(self.map_state["map_id"], 75)
        self.assertEqual(self.warps.map_id, 75)
        self.assertIn(b"entry-wire", [wire for _, wire in replies])

    def test_map_refuses_the_zone_already_loaded(self):
        self.run_command("!map 97")
        self.assertFalse([request for request in self.build.requests
                          if request.get("kind") == "entry"])

    def test_map_requires_a_numeric_id(self):
        self.run_command("!map pirke")
        self.assertFalse([request for request in self.build.requests
                          if request.get("kind") == "entry"])
        self.assertIn("pakai: !map <mapId>", self.build.requests[-1]["name"])

    def test_warp_fires_the_named_portal(self):
        replies = self.run_command("!warp PirkeTown_S")
        self.assertEqual(self.warps.names, ["PirkeTown_S"])
        self.assertIn(b"warp-wire", [wire for _, wire in replies])

    def test_item_grants_by_name_and_count(self):
        replies = self.run_command("!item cu_HPPotion_Small 3")
        self.assertEqual(self.shop.granted, [("cu_HPPotion_Small", 3)])
        self.assertIn(b"item-wire", [wire for _, wire in replies])

    def test_unknown_item_is_reported(self):
        replies = self.run_command("!item tidak-ada")
        self.assertNotIn(b"item-wire", [wire for _, wire in replies])
        self.assertIn("tidak ditemukan", self.build.requests[-1]["name"])

    def test_gold_and_cash_push_the_wallet(self):
        gold = self.run_command("!gold 123")
        self.assertEqual(self.shop.gold, 123)
        self.assertIn(b"gold-wire", [wire for _, wire in gold])
        cash = self.run_command("!cash 456")
        self.assertEqual(self.shop.cash, 456)
        self.assertIn(b"cash-wire", [wire for _, wire in cash])

    def test_bad_wallet_argument_is_reported(self):
        self.run_command("!gold abc")
        self.assertIn("pakai: !gold <angka>", self.build.requests[-1]["name"])

    def test_save_snapshots_the_profile(self):
        persistence = StubPersistence()
        console = lab.GmConsole(shop=self.shop, persistence=persistence,
                                build=self.build, log_event=self.events.append)
        console.answer(chat_frame("!save"))
        self.assertEqual(persistence.saved, [self.shop])

    def test_save_without_profile_is_reported(self):
        self.run_command("!save")
        self.assertIn("profile tidak aktif", self.build.requests[-1]["name"])

    def test_unknown_portal_reports_instead_of_firing(self):
        replies = self.run_command("!warp nope")
        self.assertNotIn(b"warp-wire", [wire for _, wire in replies])
        self.assertIn("tidak ada", self.build.requests[-1]["name"])

    def test_unknown_command_hints_help(self):
        self.run_command("!nope")
        self.assertIn("!help", self.build.requests[-1]["name"])

    def test_command_is_logged(self):
        self.run_command("!hp 3")
        self.assertEqual(self.events[0]["kind"], "gm_command")
        self.assertEqual(self.events[0]["command"], "!hp")
        self.assertEqual(self.events[0]["args"], ["3"])


class ReadyBodyTest(unittest.TestCase):
    def test_initial_state_keeps_the_ready_body(self):
        body = bytearray(20)
        body[2:6] = (80).to_bytes(4, "little")
        body[6:10] = (60).to_bytes(4, "little")
        state = lab.initial_shopping_state([
            {"response_logical_frames": [logical_frame(0x23, bytes(body))]}])
        self.assertEqual((state["hp"], state["mp"]), (80, 60))
        self.assertEqual(state["ready_body"], body.hex())

    def test_ready_reply_patches_hp_mp_and_encodes(self):
        shop = object.__new__(lab.QashShop)
        shop.ready_body = bytes(10).hex()
        requests = []

        def build(request):
            requests.append(request)
            return {"response_hex": b"ready".hex()}

        shop.build_reply = build
        self.assertEqual(shop.ready_reply(hp=7, mp=9), b"ready")
        self.assertEqual(requests[0]["kind"], "encode")
        body = bytes.fromhex(requests[0]["frames"][0]["body_hex"])
        self.assertEqual(body[2:6], (7).to_bytes(4, "little"))
        self.assertEqual(body[6:10], (9).to_bytes(4, "little"))


class WalletBodyTest(unittest.TestCase):
    def test_set_gold_pushes_the_money_sync(self):
        shop = object.__new__(lab.QashShop)
        requests = []

        def build(request):
            requests.append(request)
            return {"wire": b"gold-wire"}

        shop.build_reply = build
        shop.gold = 0
        shop.money_ledger = 0
        self.assertEqual(shop.set_gold(1234), b"gold-wire")
        frame = requests[0]["frames"][0]
        self.assertEqual(frame["proto"], 0x51)
        body = bytes.fromhex(frame["body_hex"])
        self.assertEqual(len(body), 28)
        self.assertEqual(body[:4], bytes.fromhex("00010a00"))
        self.assertEqual(body[4:8], (1234).to_bytes(4, "little"))
        self.assertEqual(shop.money_ledger, 1234)

    def test_set_cash_patches_the_recorded_carrier(self):
        shop = object.__new__(lab.QashShop)
        shop.cash_body = (b"\xf0\x01\x00" + (7).to_bytes(4, "little")).hex()
        requests = []

        def build(request):
            requests.append(request)
            return {"wire": b"cash-wire"}

        shop.build_reply = build
        self.assertEqual(shop.set_cash(9), b"cash-wire")
        self.assertEqual(shop.cash, 9)
        body = bytes.fromhex(requests[0]["frames"][0]["body_hex"])
        self.assertEqual(body[3:7], (9).to_bytes(4, "little"))

    def test_set_cash_without_a_recorded_carrier_changes_only_the_state(self):
        shop = object.__new__(lab.QashShop)
        shop.cash_body = None
        shop.cash = 0
        self.assertIsNone(shop.set_cash(5))
        self.assertEqual(shop.cash, 5)


class LiveChatLayoutTest(unittest.TestCase):
    """The launched HevaID client sends chat as [u8 0][text NUL], not the
    sesi-referensi [u16 0][u8 type][text] layout. Bodies below are verbatim
    from var/artifacts/interactive-20261209-183511/frames-2.jsonl, where
    the player typed status / help / !help / kick / warp in game chat and
    nothing answered because parse_chat dropped every frame."""

    def live_frame(self, body_hex: str) -> dict:
        return {"opcode": 0x33, "bodyHex": body_hex}

    def test_live_one_byte_prefix_layout_is_read(self):
        self.assertEqual(lab.parse_chat(self.live_frame("002168656c7000")), "!help")
        self.assertEqual(lab.parse_chat(self.live_frame("0073746174757300")), "status")
        self.assertEqual(lab.parse_chat(self.live_frame("0021676d00")), "!gm")

    def test_live_non_chat_frame_is_ignored(self):
        # A 0x33 frame whose first byte is not the normal-chat type.
        self.assertIsNone(lab.parse_chat(
            self.live_frame("47040000000074006500730074000000")))

    def test_legacy_layout_still_reads_and_other_types_still_ignored(self):
        self.assertEqual(lab.parse_chat(chat_frame("!pos")), "!pos")
        self.assertIsNone(lab.parse_chat(chat_frame("hi", kind=1)))

    def test_help_command_now_answers_over_live_layout(self):
        events = []
        console = lab.GmConsole(build=StubBuild(), log_event=events.append)
        replies = console.answer(self.live_frame("002168656c7000"))
        self.assertEqual(events[0]["command"], "!help")
        self.assertTrue(replies)

    def test_terminal_aliases_work_in_chat(self):
        shop = StubShop()
        build = StubBuild()
        console = lab.GmConsole(shop=shop, build=build)
        console.answer(self.live_frame("00216164646974656d2063755f4850506f74696f6e5f4c6f776572203300"))
        self.assertEqual(shop.granted, [("cu_HPPotion_Lower", 3)])


class _FakeWorker:
    def build(self, options):
        return {"wire": b"exp-wire"}


class RealCombatGmTest(unittest.TestCase):
    """Regression (Fase 5a): !heal/!hp/!exp against a real ZoneCombat.

    Before the fix these called methods that did not exist on
    ZoneCombat; the AttributeError escaped GmConsole.answer and the
    session thread. The stub-based tests above cannot see that.
    """

    def _combat(self):
        from labserver.combat import ZoneCombat

        combat = ZoneCombat.__new__(ZoneCombat)
        combat.vitals = {"hp": 10, "mp": 5, "max_hp": 100, "max_mp": 50}
        combat.player_hp = 10
        combat.exp = 0
        combat.outbox = []
        combat.progression = None
        combat.worker = _FakeWorker()
        combat.record = lambda event: None
        return combat

    def test_heal_syncs_combat_shadow(self):
        shop = StubShop()
        combat = self._combat()
        shop.vitals = combat.vitals  # the app wiring shares one dict
        console = lab.GmConsole(shop=shop, combat=combat, build=None,
                                log_event=lambda event: None)
        replies = console.answer(chat_frame("!heal"))
        self.assertTrue(replies)
        self.assertEqual(combat.vitals["hp"], 100)
        self.assertEqual(combat.player_hp, 100)

    def test_exp_drains_real_outbox(self):
        shop = StubShop()
        combat = self._combat()
        console = lab.GmConsole(shop=shop, combat=combat, build=None,
                                log_event=lambda event: None)
        replies = console.answer(chat_frame("!exp 40"))
        self.assertEqual(combat.exp, 40)
        self.assertIn(b"exp-wire", [wire for _step, wire in replies])
        self.assertEqual(combat.take_outbox(), [])


if __name__ == "__main__":
    unittest.main()
