"""Validation of UI action lists, including packet-gated waits."""

from pathlib import Path
import os
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server" / "hevalab"))
from boot_probe import process_prefix, reap_wine_clients, validate_actions  # noqa: E402


class ValidateActionsTest(unittest.TestCase):
    def test_plain_ordered_actions(self):
        validate_actions([
            {"at_seconds": 20, "type": "click", "x": 1, "y": 2},
            {"at_seconds": 21, "type": "key", "key": "Up"},
        ], 60)

    def test_wait_resets_segment_clock(self):
        validate_actions([
            {"at_seconds": 20, "type": "click", "x": 1, "y": 2},
            {"type": "wait_packet", "connection": 2, "opcode": 11},
            {"at_seconds": 3, "type": "click", "x": 4, "y": 5},
        ], 120)

    def test_snapshot_is_an_ordered_observation_action(self):
        validate_actions([
            {"at_seconds": 10, "type": "key", "key": "x"},
            {"at_seconds": 10.6, "type": "snapshot"},
            {"at_seconds": 11.2, "type": "snapshot"},
            {"at_seconds": 12, "type": "key", "key": "x"},
        ], 60)

    def test_drag_needs_two_points_inside_the_display(self):
        validate_actions([
            {"at_seconds": 3, "type": "drag", "from": [644, 232], "to": [228, 687]},
        ], 60)
        for bad in (
            {"at_seconds": 3, "type": "drag", "from": [644, 232]},
            {"at_seconds": 3, "type": "drag", "from": [644, 232], "to": [1280, 687]},
            {"at_seconds": 3, "type": "drag", "from": [644, 232], "to": [228, 800]},
            {"at_seconds": 3, "type": "drag", "from": [644, 232], "to": [228, 687],
             "steps": 1},
        ):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    validate_actions([bad], 60)

    def test_sent_wait_matches_reply_step(self):
        validate_actions([
            {"type": "wait_packet", "event": "sent", "connection": 1, "step": 2},
            {"at_seconds": 2, "type": "key", "key": "Up"},
        ], 120)

    def test_rejects_unordered_and_out_of_range(self):
        with self.assertRaises(ValueError):
            validate_actions([
                {"at_seconds": 20, "type": "click", "x": 1, "y": 2},
                {"at_seconds": 19, "type": "key", "key": "Up"},
            ], 60)
        with self.assertRaises(ValueError):
            validate_actions([{"at_seconds": 61, "type": "key", "key": "Up"}], 60)
        with self.assertRaises(ValueError):
            validate_actions([{"at_seconds": 1, "type": "click", "x": 2000, "y": 5}], 60)
        with self.assertRaises(ValueError):
            validate_actions([{"type": "wait_packet", "connection": 2}], 60)
        with self.assertRaises(ValueError):
            validate_actions([{"type": "wait_packet", "event": "sent",
                               "connection": 1, "step": 1, "timeout": 500}], 60)

    def test_click_repeat_builds_a_real_double_click(self):
        validate_actions([
            {"at_seconds": 1, "type": "click", "x": 783, "y": 313, "repeat": 2, "delay_ms": 60},
        ], 60)

    def test_rejects_invalid_click_repeat_and_delay(self):
        for extra in ({"repeat": 0}, {"repeat": 5}, {"repeat": True}, {"repeat": 2.5},
                      {"delay_ms": 0}, {"delay_ms": 501}, {"delay_ms": "60"}):
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                validate_actions([{"at_seconds": 1, "type": "click", "x": 1, "y": 2, **extra}], 60)

    def test_all_shipped_scenarios_validate(self):
        for path in (Path(__file__).resolve().parents[1] / "data" / "scenarios").glob("*.json"):
            import json
            with self.subTest(scenario=path.name):
                validate_actions(json.loads(path.read_text()), 180)

    def test_balanced_held_keys_can_cross_packet_waits(self):
        validate_actions([
            {"at_seconds": 1, "type": "key_down", "key": "Right"},
            {"type": "wait_packet", "connection": 2, "opcode": 70, "timeout": 10},
            {"at_seconds": 2, "type": "key_up", "key": "Right"},
        ], 60)

    def test_rejects_unbalanced_or_duplicate_held_keys(self):
        down = {"at_seconds": 1, "type": "key_down", "key": "Right"}
        up = {"at_seconds": 2, "type": "key_up", "key": "Right"}
        for actions in [[down], [up], [down, down, up]]:
            with self.subTest(actions=actions), self.assertRaises(ValueError):
                validate_actions(actions, 60)

    def test_rejects_invalid_held_key_names(self):
        for key in [None, "", "--window", "Up\0"]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                validate_actions([{"at_seconds": 1, "type": "key_down", "key": key}], 60)


if __name__ == "__main__":
    unittest.main()


class ReapWineClientsTest(unittest.TestCase):
    """A hung client must not survive a lab run.

    Repeated boots used to leave one multi-gigabyte HevaID.exe per run behind
    because ``wineserver -k`` cannot shut down a stuck client and the launcher
    process is not the client. The reaper matches the run's WINEPREFIX plus the
    executable name, so it never touches another Wine application.
    """

    def spawn(self, prefix, argv0):
        return subprocess.Popen(["bash", "-c", f"exec -a {argv0} sleep 30"],
                                env={**os.environ, "WINEPREFIX": prefix})

    def test_it_kills_only_this_prefix_and_client_name(self):
        directory = tempfile.mkdtemp()
        other = tempfile.mkdtemp()
        victim = self.spawn(directory, "HevaID.exe")
        sibling = self.spawn(directory, "notepad.exe")
        foreign = self.spawn(other, "HevaID.exe")
        self.addCleanup(lambda: [proc.kill() for proc in (victim, sibling, foreign)])
        self.assertEqual(process_prefix(victim.pid), os.path.realpath(directory))
        self.assertEqual(reap_wine_clients(directory), [victim.pid])
        victim.wait(timeout=5)
        self.assertIsNone(sibling.poll())
        self.assertIsNone(foreign.poll())
