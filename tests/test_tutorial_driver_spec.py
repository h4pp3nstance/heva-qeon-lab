"""Tutorial driver spec: the recorded server zone script as a JSON contract.

script/zone/tutorial_map.gm is the Qeon *server's* own logic for map 36:
InitZone turns the tutorial furniture off, SetEventFunction binds each MIF
collision box to an EF_* handler, and the handlers drive the client through
RunClientScript (delivered as S2C 0x6c), DoUserEventTrigger, SetObjectActivate,
LinkToDevice and AddTimeEventFuncion timers. The lab responder executes that
logic from qeon/catalog/tutorial-driver.json, so the catalog must stay a
faithful view of the script: this test rebuilds it from the extracted file and
pins the pieces the driver depends on. Skipped when extracted/core has not been
unpacked on this clone.
"""

from pathlib import Path
import json
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server" / "hevalab"))
import tutorial_driver_spec as spec_tool  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "data" / "catalog" / "tutorial-driver.json"
SCRIPT = ROOT / "extracted" / "core" / "script" / "zone" / "tutorial_map.gm"


@unittest.skipUnless(SCRIPT.is_file(), "extracted/core has not been unpacked")
class TutorialDriverSpecTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec = json.loads(CATALOG.read_text())
        cls.regenerated = spec_tool.build(SCRIPT)

    def test_catalog_matches_the_recorded_script(self):
        self.assertEqual(self.spec, self.regenerated)

    def test_source_points_at_the_zone_script_of_map_36(self):
        self.assertEqual(self.spec["source"]["mapId"], 36)
        self.assertEqual(self.spec["source"]["script"], "script/zone/tutorial_map.gm")
        self.assertRegex(self.spec["source"]["sha256"], r"^[0-9a-f]{64}$")

    def test_every_bound_box_gets_a_handler(self):
        self.assertEqual(len(self.spec["bindings"]), 26)
        for key, handler in self.spec["bindings"].items():
            with self.subTest(key=key):
                self.assertTrue(handler.startswith("EF_"), handler)
                self.assertIn(handler, self.spec["handlers"])

    def test_handlers_disable_their_own_box_and_name_the_recorded_scripts(self):
        # Each EF_* box handler turns its own box off first, which is what makes
        # a tutorial box fire once (the portal is a warp trigger, not a box),
        # and the client scripts are the recorded scenario functions the driver
        # delivers through S2C 0x6c.
        scripts = {}
        for key, handler in self.spec["bindings"].items():
            actions = self.spec["handlers"][handler]
            if handler != "EF_WARP":
                with self.subTest(key=key):
                    self.assertTrue(any(action["type"] == "object" and action["key"] == key
                                        and not action["on"] for action in actions),
                                    f"{handler} never turns its own box {key} off")
            for action in actions:
                if action["type"] == "script":
                    scripts[action["name"]] = action["object"]
        self.assertEqual(scripts, {
            "Z36_Event002": "Key_Eff_M1_DemonGate",
            "Z36_Event006": "Key_Eff_M1_DemonGate",
            "Z36_Event007": "Key_Eff_M1_DemonGate",
            "Z36_Inform005": "Key_Eff_M1_DemonGate",
            "Z36_Inform006": "Key_Eff_M1_DemonGate",
        })

    def test_init_zone_turns_the_tutorial_furniture_off(self):
        # InitZone disables the gates, the arrow chain, the marble fields and
        # both mob waves, while the corridor boxes the player meets first stay
        # live: the driver starts with 20 armed boxes.
        self.assertEqual(len(self.spec["initOff"]), 52)
        for key in ("Key_Dev_M1_Gate", "Key_Eff_M1_Arrow1", "Key_Mon_M1_Kasias1",
                    "Key_Mon_M1_PotDesperate1", "Key_Eff_M3_Warp", "Boss",
                    "DVC_ENDGATE_ELE_01"):
            with self.subTest(key=key):
                self.assertIn(key, self.spec["initOff"])
        for key in ("Key_Dev_M1_TipBox1", "Key_Dev_M1_SCEBox1", "Key_Dev_M1_ColBox11"):
            with self.subTest(key=key):
                self.assertNotIn(key, self.spec["initOff"])
        armed = set(self.spec["bindings"]) - set(self.spec["initOff"])
        self.assertEqual(len(armed), 20)
        self.assertIn("Key_Dev_M1_TipBox1", armed)
        self.assertIn("Key_Dev_M1_SCEBox1", armed)
        self.assertEqual(sorted(set(self.spec["bindings"]) & set(self.spec["initOff"])),
                         ["Key_Dev_M1_HUGEBox1", "Key_Dev_M1_TipBox3",
                          "Key_Dev_M1_TipBox5", "Key_Dev_M2_HUGEBox1",
                          "Key_Dev_M3_HUGEBox1", "Key_Dev_M4_HUGEBox1"])

    def test_milestones_and_timers_are_preserved(self):
        # The quest milestones are fired by the server's own gameplay logic (the
        # three Kasias, the marbles, the final warp), not by a collision box.
        scene = self.spec["handlers"]["ON_SCENE03"]
        self.assertEqual(scene[0], {"type": "script", "object": "Key_Eff_M1_DemonGate",
                                    "name": "Z36_Event003"})
        self.assertEqual([action["key"] for action in scene if action["type"] == "object"],
                         ["Key_Mon_M1_Kasias1", "Key_Mon_M1_Kasias2", "Key_Mon_M1_Kasias3",
                          "Key_Dev_M1_TipBox5"])
        final = self.spec["handlers"]["ON_SCENE08"]
        self.assertEqual((final[0]["name"], final[2]),
                         ("Z36_Event008", {"type": "timer", "timer": "TF_WARP",
                                           "seconds": 103}))
        self.assertEqual(self.spec["timers"], ["TF_DELAY_TIP_CONTROL", "TF_WARP"])
        self.assertEqual(self.spec["handlers"]["TF_WARP"],
                         [{"type": "event", "trigger": "WarpTown"}])
        self.assertEqual(self.spec["handlers"]["TF_DELAY_TIP_CONTROL"],
                         [{"type": "event", "trigger": "TIP_CONRTOL2"}])

    def test_doors_are_linked_to_their_lever(self):
        self.assertEqual(self.spec["links"],
                         [{"device": "Key_Dev_M3_Bridge", "target": "Key_Dev_M3_Lever"},
                          {"device": "Key_Dev_M3_ColBox4", "target": "Key_Dev_M3_Lever"}])


class TutorialDriverSpecParserTest(unittest.TestCase):
    def test_parser_rejects_a_script_without_the_tutorial_entry_points(self):
        spec = spec_tool.strip_comments('global Other = function ( hZone ) { ; };')
        self.assertEqual(spec_tool.iter_functions(spec), {"Other": " ; "})
        with self.assertRaises(spec_tool.SpecError):
            spec_tool.build(Path("/dev/null"))


if __name__ == "__main__":
    unittest.main()
