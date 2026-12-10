"""Dispatcher contracts (Fase 2 Gate B): tap fan-out, grouping, claims.

Pins the behaviours the old hand-copied fan-outs relied on:
drivers observe in peer order (0x52 feeds both the tutorial select
tap and the quest accept), tuple/list/None returns normalise the
same for peer and golden consumers, and transcript ownership plus
unexpected-frame claiming stay separate predicates.
"""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server" / "hevalab"))
from labserver.dispatch import Dispatcher, FrameContext  # noqa: E402


class FakeDriver:
    def __init__(self, result=None):
        self.result = result
        self.seen = []

    def answer(self, frame):
        self.seen.append(frame)
        return self.result


class DispatcherTest(unittest.TestCase):
    def test_0x52_tap_dual_consumption_preserves_order(self):
        tutorial = FakeDriver([("tutorial", b"tut-sel")])
        combat = FakeDriver([("combat", b"combat-sel")])
        quest = FakeDriver([("quest", b"quest-accept")])
        dispatcher = Dispatcher.from_drivers(
            tutorial=tutorial, combat=combat, quest=quest)
        frame = {"opcode": 0x52, "bodyHex": "00" + "d204" + "0000ffff"}
        replies = dispatcher.feed_frame(frame, FrameContext(role="world"))
        self.assertEqual(replies, [("tutorial", b"tut-sel"),
                                   ("combat", b"combat-sel"),
                                   ("quest", b"quest-accept")])
        # Every tap observed the frame: exclusive claim would lose two.
        for driver in (tutorial, combat, quest):
            self.assertEqual(driver.seen, [frame])

    def test_persistence_handle_method_is_dispatched(self):
        # Regression (live-caught 10 Des): Persistence answers through
        # handle(), not answer(). A uniform .answer dispatch raised
        # AttributeError on the first login frame and the session died
        # before sending the version reply.
        class PersistenceLike:
            def handle(self, frame):
                return [("persist", b"x")]

            def owns(self, step):
                return False

            def claim(self, frame):
                return False

        dispatcher = Dispatcher.from_drivers(persistence=PersistenceLike())
        self.assertEqual(dispatcher.feed_frame({"opcode": 0x12}),
                         [("persist", b"x")])

    def test_tuple_and_none_normalisation(self):
        shop = FakeDriver(("shop", b"wire"))
        warps = FakeDriver(None)
        dispatcher = Dispatcher.from_drivers(shop=shop, warps=warps)
        self.assertEqual(dispatcher.feed_frame({"opcode": 1}),
                         [("shop", b"wire")])
        self.assertEqual(dispatcher.feed_grouped({"opcode": 1}),
                         [("shop", b"wire")])

    def test_grouped_discards_inner_step_names(self):
        tutorial = FakeDriver([("anything", b"a"), ("else", b"b")])
        dispatcher = Dispatcher.from_drivers(tutorial=tutorial)
        self.assertEqual(dispatcher.feed_grouped({"opcode": 0x4E}),
                         [("tutorial", b"a"), ("tutorial", b"b")])

    def test_when_predicate_gates_by_context(self):
        tutorial = FakeDriver([("tutorial", b"x")])
        dispatcher = Dispatcher.from_drivers(
            tutorial=tutorial,
            whens={"tutorial": lambda ctx: ctx.connection_id == 2})
        self.assertEqual(dispatcher.feed_frame({}, FrameContext(connection_id=1)), [])
        self.assertEqual(dispatcher.feed_frame({}, FrameContext(connection_id=2)),
                         [("tutorial", b"x")])

    def test_claims_unexpected_composes_gm_and_persistence(self):
        class Gm:
            def answer(self, frame):
                return []

            def owns(self, frame):
                return frame.get("opcode") == 0x33

        class Persistence:
            def answer(self, frame):
                return []

            def claim(self, frame):
                return frame.get("opcode") == 0x12

            def owns(self, step):
                return step.get("opcode") == 0x12

        dispatcher = Dispatcher.from_drivers(persistence=Persistence(), gm=Gm())
        self.assertTrue(dispatcher.claims_unexpected({"opcode": 0x33}))
        self.assertTrue(dispatcher.claims_unexpected({"opcode": 0x12}))
        self.assertFalse(dispatcher.claims_unexpected({"opcode": 0x50}))
        self.assertTrue(dispatcher.owns_transcript({"opcode": 0x12}))
        self.assertFalse(dispatcher.owns_transcript({"opcode": 0x0B}))


if __name__ == "__main__":
    unittest.main()
