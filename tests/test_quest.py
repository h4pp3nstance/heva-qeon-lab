"""Quest accept/complete layer (NATIVE-QUEST.md).

Frames mirror live capture sesi-referensi (Chico): subtype 0
accepts LV001_11_2 (row 2192) at Kai, subtype 1 completes it at the
ReturnStone NPC, and the server auto-accepts LV001_11_3 (row 2193) into
slot 1. The stub worker renders encode/exp/levelup/sp requests as
readable wires so the exact S2C bodies can be asserted offline.
"""

from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server" / "hevalab"))
import interactive_server as lab  # noqa: E402
from labserver.constants import TABLES as _TABLES_DIR  # noqa: E402
from labserver.persistence import _validate_world  # noqa: E402

LEVEL_TABLE = _TABLES_DIR / "list_level.xtb"


class StubWorker:
    def build(self, request):
        kind = request.get("kind")
        if kind == "encode":
            frames = "|".join(f"{frame['proto']}:{frame['body_hex']}"
                              for frame in request["frames"])
            return {"wire": f"ENC|{frames}".encode()}
        if kind == "exp":
            return {"wire": f"EXP{request['total']}".encode()}
        if kind == "levelup":
            return {"wire": f"LVUP{request['level']}".encode()}
        if kind == "sp":
            return {"wire": f"SP{request['sp']}".encode()}
        raise AssertionError(f"unexpected worker kind {kind!r}")


class StubPersistence:
    def __init__(self, level=1, exp=0, active=None, completed=None):
        self._level = level
        self._exp = exp
        self._active = list(active or [])
        self._completed = list(completed or [])
        self.level_ups = []
        self.exps = []
        self.saved = []

    def character_level(self):
        return self._level

    def world_exp(self):
        return self._exp

    def world_quests(self):
        return [dict(item) for item in self._active], list(self._completed)

    def record_quests(self, active, completed):
        self._active = [dict(item) for item in active]
        self._completed = list(completed)
        self.saved.append((self._active, self._completed))

    def record_exp(self, exp):
        self._exp = exp
        self.exps.append(exp)

    def record_level_up(self, level, exp):
        self._level = level
        self._exp = exp
        self.level_ups.append((level, exp))
        return 7


def make_tables(exp_2192=60):
    row2 = {"row": 2192, "id": "LV001_11_2", "level": 1, "prereq": "",
            "next": "LV001_11_3", "repeat": False, "time_limit_min": 0,
            "exp": exp_2192, "money": 0, "rewards": [], "choices": []}
    row3 = {"row": 2193, "id": "LV001_11_3", "level": 1,
            "prereq": "LV001_11_2", "next": "LV001_11_4", "repeat": False,
            "time_limit_min": 0, "exp": 60, "money": 0,
            "rewards": [], "choices": []}
    row4 = {"row": 2194, "id": "LV001_11_4", "level": 1,
            "prereq": "LV001_11_3", "next": "", "repeat": False,
            "time_limit_min": 0, "exp": 90, "money": 0,
            "rewards": [], "choices": []}
    row_rp = {"row": 1341, "id": "RP048_01_1", "level": 1,
              "prereq": "", "next": "", "repeat": True,
              "time_limit_min": 0, "exp": 10, "money": 0,
              "rewards": [], "choices": []}
    return {"rows": [row2, row3, row4, row_rp],
            "by_row": {2192: row2, 2193: row3, 2194: row4, 1341: row_rp},
            "by_id": {"LV001_11_2": 2192, "LV001_11_3": 2193,
                      "LV001_11_4": 2194, "RP048_01_1": 1341},
            "groups": {"G_KAI": [("LV001_11_2", 1)],
                       "G_STONE": [("LV001_11_2", 2), ("LV001_11_3", 1)],
                       "G_TAR": [("LV001_11_3", 2), ("LV001_11_4", 3)],
                       "G_BOARD": [("RP048_01_1", 3)]},
            "npc_group": {2047: "G_KAI", 2048: "G_STONE", 2052: "G_TAR",
                          2491: "G_BOARD"}}


def make_handler(persistence=None, exp_2192=60):
    events = []
    handler = lab.QuestHandler(
        StubWorker(), 2, None, events.append,
        persistence=persistence or StubPersistence(),
        map_state={"map_id": 4}, tables=make_tables(exp_2192),
        entity_rows={2000: 2047, 2001: 2048, 2002: 2052, 2003: 2491})
    return handler, events


def quest_frame(subtype, entity, entry):
    body = bytes([subtype]) + struct.pack("<HHBB", entity, entry, 0xFF, 0xFF)
    return {"opcode": 0x52, "bodyHex": body.hex()}


def talk_frame(entity):
    body = bytes([0xFE]) + struct.pack("<H", entity)
    return {"opcode": 0x53, "bodyHex": body.hex()}


class QuestTest(unittest.TestCase):
    def test_live_chain_accept_talk_complete_autoaccept(self):
        handler, events = make_handler()
        replies = handler.answer(quest_frame(0, 2000, 0))
        self.assertEqual([step for step, _wire in replies], ["quest:accept:2192@0"])
        self.assertIn(b"82:010090080000", replies[0][1])

        # Talk to the Townstone (entity 2001 = row 2048): ready plus the
        # subtype 15 grant the live server sent at t403.344.
        replies = handler.answer(talk_frame(2001))
        self.assertEqual([step for step, _wire in replies],
                         ["quest:grant:2192@2048"])
        self.assertIn(b"82:0f0100081e2f33b1", replies[0][1])
        self.assertTrue(handler.active[0]["ready"])
        # The grant is sent once per quest per connection.
        self.assertEqual(handler.answer(talk_frame(2001)), [])

        replies = handler.answer(quest_frame(1, 2001, 0))
        self.assertEqual([step for step, _wire in replies],
                         ["quest:complete:2192", "quest:exp:60",
                          "quest:autoaccept:2193@1"])
        self.assertIn(b"82:07ff900800000100", replies[0][1])
        self.assertIn(b"82:010191080000", replies[2][1])
        self.assertEqual(set(handler.completed), {2192})
        self.assertEqual(handler.active[1]["row"], 2193)
        self.assertIn("quest_complete", [event["kind"] for event in events])

    def test_talk_to_tar_refreshes_window_then_manual_complete(self):
        # Window first, complete by hand (user correction 9 Dec:
        # completing straight on talk is wrong). No grant key was
        # captured for Tar (row 2052), so the talk sends NO subtype 15
        # grant frame (10 Des: fabricating the Townstone key risks an
        # unknown-item lookup client-side); the quest still marks ready
        # and stays active until Complete is clicked in the quest window.
        handler, events = make_handler()
        handler.answer(quest_frame(0, 2000, 0))
        handler.answer(talk_frame(2001))
        handler.answer(quest_frame(1, 2001, 0))
        self.assertEqual(handler.active[1]["row"], 2193)
        replies = handler.answer(talk_frame(2002))
        self.assertEqual(replies, [])
        self.assertTrue(handler.active[1]["ready"])
        self.assertNotIn(2193, handler.completed)
        self.assertFalse([event for event in events
                          if event["kind"] == "quest_grant"
                          and event["row"] == 2193])
        # Manual Complete from Tar's quest window (entity 2002, entry 0
        # in G_TAR = LV001_11_3 flag 2).
        replies = handler.answer(quest_frame(1, 2002, 0))
        self.assertEqual([step for step, _wire in replies],
                         ["quest:complete:2193", "quest:exp:120",
                          "quest:autoaccept:2194@0"])
        self.assertIn(b"82:07ff910800000100", replies[0][1])
        self.assertIn(b"82:010092080000", replies[2][1])
        self.assertIn(2193, handler.completed)
        self.assertEqual(handler.active[0]["row"], 2194)

    def test_talk_to_tar_without_11_3_active_does_nothing(self):
        handler, _events = make_handler()
        handler.answer(quest_frame(0, 2000, 0))
        self.assertEqual(handler.answer(talk_frame(2002)), [])
        self.assertFalse(handler.active[0]["ready"])

    def test_talk_to_tar_restored_ready_still_refreshes(self):
        # Tar has no captured grant key, so even a restored-ready quest
        # gets no fabricated frame (10 Des, see GRANT_KEYS): the entry
        # stays active and ready, complete stays manual.
        persistence = StubPersistence(
            active=[{"slot": 1, "row": 2193, "ready": True}],
            completed=[2192])
        handler, _events = make_handler(persistence)
        replies = handler.answer(talk_frame(2002))
        self.assertEqual(replies, [])
        self.assertEqual(handler.active[1]["row"], 2193)
        self.assertNotIn(2193, handler.completed)

    def test_ready_restored_talk_still_grants(self):
        # Relog with the quest already ready (session ended at the save
        # point): talking to the Townstone again must still send the
        # grant that refreshes the client quest window.
        persistence = StubPersistence(
            active=[{"slot": 0, "row": 2192, "ready": True}])
        handler, _events = make_handler(persistence)
        replies = handler.answer(talk_frame(2001))
        self.assertEqual([step for step, _wire in replies],
                         ["quest:grant:2192@2048"])

    def test_completed_quest_reject_refreshes_once(self):
        # Run 042219: completed LV001_11_2 still listed at Kai, Accept
        # clicked 13x, every click silently rejected. Kai (row 2047)
        # has no captured grant key, so since 10 Des the reject sends
        # no fabricated subtype 15 refresh; the quest is NOT
        # re-accepted and the click stays a quiet no-op (as live would
        # be for an unknown key, which this lab must not invent).
        persistence = StubPersistence(completed=[2192])
        handler, events = make_handler(persistence)
        replies = handler.answer(quest_frame(0, 2000, 0))
        self.assertEqual(replies, [])
        self.assertNotIn(2192, [entry["row"]
                                for entry in handler.active.values()])
        rejected = [event for event in events
                    if event["kind"] == "quest_accept_rejected"]
        self.assertEqual(rejected[0]["reason"], "already_completed")
        self.assertEqual(handler.answer(quest_frame(0, 2000, 0)), [])

    def test_repeat_request_quest_can_be_reaccepted(self):
        # Request/repeat quests (table column 반복가능 == 1, e.g. the
        # Request Board RP048_01_1) stay acceptable after completion.
        handler, _events = make_handler()
        replies = handler.answer(quest_frame(0, 2003, 0))
        self.assertEqual([step for step, _wire in replies],
                         ["quest:accept:1341@0"])
        replies = handler.answer(quest_frame(1, 2003, 0))
        self.assertEqual([step for step, _wire in replies],
                         ["quest:complete:1341", "quest:exp:10"])
        self.assertIn(1341, handler.completed)
        replies = handler.answer(quest_frame(0, 2003, 0))
        self.assertEqual([step for step, _wire in replies],
                         ["quest:accept:1341@0"])
        self.assertEqual(handler.active[0]["row"], 1341)

    def test_accept_unknown_entity_rejected(self):
        handler, events = make_handler()
        self.assertEqual(handler.answer(quest_frame(0, 9999, 0)), [])
        rejected = [e for e in events if e["kind"] == "quest_accept_rejected"]
        self.assertEqual(rejected[0]["reason"], "unknown_entity")
        self.assertEqual(handler.active, {})

    def test_accept_prereq_missing_rejected(self):
        handler, events = make_handler()
        # LV001_11_3 sits at G_STONE entry 1 but needs LV001_11_2 done.
        self.assertEqual(handler.answer(quest_frame(0, 2001, 1)), [])
        rejected = [e for e in events if e["kind"] == "quest_accept_rejected"]
        self.assertEqual(rejected[0]["reason"], "prereq_missing")

    def test_give_up_subtype2(self):
        handler, events = make_handler()
        handler.answer(quest_frame(0, 2000, 0))
        self.assertEqual(handler.answer(quest_frame(2, 2192, 0)), [])
        self.assertEqual(handler.active, {})
        self.assertIn("quest_giveup", [event["kind"] for event in events])

    def test_entry_restore_resends_active_slots(self):
        persistence = StubPersistence(active=[{"slot": 2, "row": 2192, "ready": True}])
        handler, events = make_handler(persistence)
        replies = handler.answer({"opcode": 0x0B, "bodyHex": ""})
        self.assertEqual([step for step, _wire in replies], ["quest:restore"])
        self.assertIn(b"82:010290080000", replies[0][1])
        self.assertIn("quest_entry_restore", [event["kind"] for event in events])

    def test_entry_reload_drops_previous_character_quests(self):
        # Regression (live-caught 10 Des): the process-long handler kept
        # jagur's active quest and restored it into yanto's tutorial
        # entry after delete/create/select inside one server process.
        persistence = StubPersistence(active=[{"slot": 1, "row": 2193, "ready": True}])
        handler, _events = make_handler(persistence)
        first = handler.answer({"opcode": 0x0B, "bodyHex": ""})
        self.assertEqual([step for step, _wire in first], ["quest:restore"])
        persistence._active = []
        persistence._completed = []
        second = handler.answer({"opcode": 0x0B, "bodyHex": ""})
        self.assertEqual(second, [])
        self.assertEqual(handler.active, {})
        persistence._active = [{"slot": 1, "row": 2193, "ready": True}]
        third = handler.answer({"opcode": 0x0B, "bodyHex": ""})
        self.assertEqual([step for step, _wire in third], ["quest:restore"])

    @unittest.skipUnless(
        LEVEL_TABLE.is_file(),
        "level table not present in this checkout (provision qeon/catalog/tables)")
    def test_complete_exp_crosses_level_threshold(self):
        persistence = StubPersistence(level=1, exp=0)
        handler, _events = make_handler(persistence, exp_2192=10_000_000)
        handler.answer(quest_frame(0, 2000, 0))
        handler.answer(talk_frame(2001))
        replies = handler.answer(quest_frame(1, 2001, 0))
        steps = [step for step, _wire in replies]
        self.assertIn("quest:levelup:2", steps)
        self.assertIn("quest:autoaccept:2193@1", steps)
        self.assertTrue(persistence.level_ups)
        self.assertEqual(persistence.level_ups[0][0], 2)

    def test_profile_world_quests_validation(self):
        good = {"position": None, "quests": {
            "active": [{"slot": 0, "row": 2192, "ready": True}],
            "completed": [2192]}}
        self.assertIs(_validate_world(good), good)
        bad = {"quests": {"active": [{"slot": 0}], "completed": []}}
        with self.assertRaises(ValueError):
            _validate_world(bad)


if __name__ == "__main__":
    unittest.main()
