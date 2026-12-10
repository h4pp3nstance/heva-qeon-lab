"""Per-zone spawn catalogs built from the zone MIFs (NPC/MOB + DEVICE Info).

The lab re-creates a zone after a [Potal] warp from these catalogs, so they
must stay in sync with the MIFs: the tests regenerate them from the extracted
files and compare against the committed JSON, including the parity between the
original Pirke NPC-only catalog and the spawn catalog that supersedes it.
Skipped when extracted/core has not been unpacked on this clone.
"""

from pathlib import Path
from collections import Counter
import json
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server" / "hevalab"))
import mif_spawns  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "data" / "catalog"
EXTRACTED = ROOT / "extracted" / "core" / "ground"

ZONES = {
    "tutorial-spawns": (EXTRACTED / "pirke" / "tutorial_map" / "tutorial_map.mif",
                        "tutorial_map", 36),
    "pirke-spawns": (EXTRACTED / "pirke" / "pi_pirk_town" / "pi_pirk_town.mif",
                     "Pi_Pirk_Town", 97),
    "sarron-east-spawns": (EXTRACTED / "pirke" / "sarron_east" / "sarron_east.mif",
                           "Pi_Sarron_east", 75),
    "gaul-north-spawns": (EXTRACTED / "ahkin" / "ah_gaul_north" / "ah_gaul_north.mif",
                          "Ah_gaul_north", 65),
}
HAVE_ZONES = all(mif.is_file() for mif, _zone, _row in ZONES.values())


@unittest.skipUnless(HAVE_ZONES, "extracted/core zone MIFs not available")
class SpawnCatalogTest(unittest.TestCase):
    def test_committed_catalogs_match_the_mifs(self):
        for name, (mif, zone, row) in ZONES.items():
            with self.subTest(catalog=name):
                committed = json.loads((CATALOG / f"{name}.json").read_text())
                object_rows = mif_spawns.load_object_rows(mif_spawns.OBJECT_ROWS_DEFAULT)
                regenerated = mif_spawns.build(mif, zone, row, 101, object_rows)
                self.assertEqual(committed, regenerated)

    def test_pirke_npc_catalog_still_parity_with_the_spawn_catalog(self):
        # qeon/catalog/pirke-npcs.json predates the device list; its 64 npcs are
        # the same records and earlier fixtures still name it.
        legacy = json.loads((CATALOG / "pirke-npcs.json").read_text())
        spawns = json.loads((CATALOG / "pirke-spawns.json").read_text())
        self.assertEqual(legacy["npcs"], spawns["npcs"])
        self.assertEqual(len(spawns["npcs"]), 64)

    def test_tutorial_mif_keys_are_preserved_for_the_driver(self):
        # The recorded server zone script addresses objects by MIF key
        # (SetObjectActivate / SetEventFunction / RunClientScript), so the
        # catalog has to keep the first MIF field verbatim; the tutorial driver
        # matches those keys against the box devices it spawns.
        tutorial = json.loads((CATALOG / "tutorial-spawns.json").read_text())
        keys = {entry["key"]: entry for entry in tutorial["npcs"] + tutorial["devices"]}
        self.assertEqual(keys["Key_Dev_M1_SCEBox1"]["name"], "BBox_2500*150*900")
        self.assertEqual(keys["Key_Dev_M1_TipBoxSKIP"]["name"], "BBox_2500*150*900")
        self.assertEqual(keys["Key_Eff_M1_DemonGate"]["name"], "TU_DOOR_EFF")
        self.assertEqual(keys["Key_Mon_M1_Kasias1"]["name"], "MON_TU_KASIAS_N_N")
        self.assertEqual(keys["Key_Npc_M1_IRISE"]["name"], "NPC_TU_IRISE_N_N")
        real = [entry for entry in tutorial["npcs"] + tutorial["devices"]
                if entry["key"] != "None_Key"]
        self.assertEqual(len(real), 140)

    def test_zone_signature_objects_are_present(self):
        tutorial = json.loads((CATALOG / "tutorial-spawns.json").read_text())
        iris = [npc for npc in tutorial["npcs"] if npc["name"] == "NPC_TU_IRISE_N_N"]
        self.assertEqual(len(iris), 1)
        self.assertEqual((iris[0]["templateIndex"], round(iris[0]["x"]), round(iris[0]["z"])),
                         (2004, 8538, 4171))
        jewel = [npc for npc in tutorial["npcs"] if npc["name"] == "NPC_TU_CRYSTAL_N_1"]
        self.assertEqual(len(jewel), 1)  # the "Seal Jewel" the tutorial asks to break
        self.assertEqual((jewel[0]["templateIndex"], round(jewel[0]["height"])), (2007, 5523))
        doors = [dev for dev in tutorial["devices"] if dev["name"] == "TU_STONEMAN_GATE"]
        self.assertEqual([round(dev["x"]) for dev in doors], [10017, 14151, 1906])
        for door in doors:  # stone gates on the M1/M2/M4 routes, rows undrifted
            self.assertEqual((door["row"], door["mifRow"]), (585, 585))
        pirke = json.loads((CATALOG / "pirke-spawns.json").read_text())
        gates = [device for device in pirke["devices"] if device["row"] == 818]
        self.assertEqual(len(gates), 2)
        self.assertEqual((round(gates[0]["x"]), round(gates[0]["y"]), round(gates[0]["z"])),
                         (22488, 6094, 9558))
        marimo = json.loads((CATALOG / "sarron-east-spawns.json").read_text())
        tornadoes = [device for device in marimo["devices"] if device["row"] == 844]
        self.assertEqual(len(tornadoes), 2)  # BG_tornado_gate_BLUE_S launchers
        avalon = json.loads((CATALOG / "gaul-north-spawns.json").read_text())
        cannons = [device for device in avalon["devices"] if device["row"] == 799]
        self.assertEqual(len(cannons), 6)  # BG_cannon_F_silver launchers
        mobs = [npc for npc in marimo["npcs"] if npc["name"].startswith("MON_")]
        self.assertTrue(mobs, "Marimo must list its mobs")

    def test_regen_pools_spawn_the_zones_enemies(self):
        # Enemies are the [REGEN Point] pools, not [NPC/MOB]: Marimo has Dodo and
        # Marimi camps, Avalon has Draco/Priest/DarkGuardian patrols.
        marimo = json.loads((CATALOG / "sarron-east-spawns.json").read_text())
        self.assertEqual(len(marimo["mobs"]), 111)
        self.assertEqual({mob["row"] for mob in marimo["mobs"]}, {160, 161, 162, 164})
        self.assertTrue(all(mob["name"].startswith("MON_") for mob in marimo["mobs"]))
        avalon = json.loads((CATALOG / "gaul-north-spawns.json").read_text())
        self.assertEqual(len(avalon["mobs"]), 95)
        self.assertEqual({mob["row"] for mob in avalon["mobs"]}, {155, 156, 157, 158})
        pirke = json.loads((CATALOG / "pirke-spawns.json").read_text())
        self.assertEqual(pirke["mobs"], [])  # Pirke's scarecrows stay in [NPC/MOB]
        # Every enemy is placed on its pool position with a positive radius.
        pool0 = [mob for mob in marimo["mobs"] if mob["pool"] == 0]
        self.assertEqual(len(pool0), 3)
        self.assertEqual((round(pool0[0]["x"]), round(pool0[0]["z"])), (3598, 5594))
        self.assertEqual(pool0[0]["radius"], 800)

    def test_tutorial_map_lists_static_entities_only(self):
        # The new-character map has no [REGEN Point] section: its Kasias, Wivern
        # and Golem rows sit in [NPC/MOB] and the original server drove them
        # through Tutoral.evt, so the lab spawns them as static entities.
        tutorial = json.loads((CATALOG / "tutorial-spawns.json").read_text())
        self.assertEqual(len(tutorial["npcs"]), 48)
        self.assertEqual(tutorial["mobs"], [])
        self.assertEqual(len(tutorial["devices"]), 118)
        kinds = Counter(device["kind"] for device in tutorial["devices"])
        self.assertEqual((kinds[1], kinds[4]), (40, 43))  # gates/boxes + BBox_* volumes

    def test_device_rows_resolve_by_name_against_the_client_object_list(self):
        # ah_gaul_north.mif was authored against an older object list: its gate
        # entries say row 813, which is BG_BRIDGE2 in this client build. The
        # catalog must carry the resolved row (818 = BG_gate_ff_01) and keep the
        # MIF number in mifRow.
        avalon = json.loads((CATALOG / "gaul-north-spawns.json").read_text())
        gates = [dev for dev in avalon["devices"] if dev["name"] == "BG_gate_ff_01"]
        self.assertEqual(len(gates), 2)
        for gate in gates:
            self.assertEqual((gate["mifRow"], gate["row"]), (813, 818))
            self.assertEqual(gate["actionType"], 4)
        cannons = [dev for dev in avalon["devices"] if dev["row"] == 799]
        self.assertEqual(len(cannons), 6)
        for cannon in cannons:
            self.assertEqual(cannon["jumpPower"], 1500)
            self.assertEqual(cannon["actionType"], 1)
        # Marimo's rows matched the client list already (no mifRow drift).
        marimo = json.loads((CATALOG / "sarron-east-spawns.json").read_text())
        self.assertTrue(all(dev["row"] == dev["mifRow"] for dev in marimo["devices"]))

    def test_device_ids_are_unique_inside_every_zone(self):
        for name in ZONES:
            with self.subTest(catalog=name):
                catalog = json.loads((CATALOG / f"{name}.json").read_text())
                ids = [device["worldId"] for device in catalog["devices"]]
                self.assertEqual(len(ids), len(set(ids)))
                self.assertEqual(ids, sorted(ids))


if __name__ == "__main__":
    unittest.main()
