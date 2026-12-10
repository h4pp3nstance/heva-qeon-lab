"""Read-only world observation bounds, failures, and file identity."""

import hashlib
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server" / "hevalab"))
from labserver.common.lab_startup import ORIGINAL_SHA256  # noqa: E402
from world_state import (CASH_MANAGER, CASH_MANAGER_BYTES, CASH_MANAGER_CASH_OFFSET,  # noqa: E402
                         CATALOG_READ_BYTES, CREATURE_COUNT_FIELD, CREATURE_POINTER,
                         CREATURE_SAMPLE_ROWS, CREATURE_STRIDE, CREATURE_TABLE_FIELD,
                         ENTITY_ID_FIELD, ITEM_CASH_FLAG_OFFSET, ITEM_NAME_OFFSET,
                         ENTITY_MODEL_FIELD, ENTITY_MODEL_POSITION,
                         ENTITY_ID_SLOT_TABLE, ENTITY_IDS, ENTITY_OBJECT_TABLE,
                         INVENTORY_BLOB, INVENTORY_ENTRY_BYTES, INVENTORY_SLOT_COUNT,
                         ITEM_STRING_BYTES, ITEM_TABLE_COUNT_FIELD, ITEM_TABLE_RECORDS_FIELD,
                         ITEM_TABLE_ROOT, ITEM_TABLE_STRIDES, ITEM_TABLE_TYPES, MAX_READ_BYTES,
                         NPC_ENTRY_BYTES, NPC_SAMPLE_ROWS, NPC_TEMPLATE_POINTER, ROOTS,
                         WALLET_MONEY_OFFSET, WORLD_POINTER, ZONE_ROW_BYTES, observe_world,
                         probe_item_catalog)


class SparseMemory:
    def __init__(self, chunks):
        self.chunks = chunks
        self.position = 0

    def seek(self, position):
        self.position = position

    def read(self, size):
        for address, data in self.chunks.items():
            if address <= self.position < address + len(data):
                return data[self.position - address:self.position - address + size]
        raise OSError("Unmapped synthetic range")


class WorldStateTest(unittest.TestCase):
    def test_rejects_wrong_identity_before_reading_or_writing(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(ValueError):
                observe_world(SparseMemory({}), Path(directory), "0" * 64)
            self.assertEqual(list(Path(directory).iterdir()), [])

    def test_unavailable_ranges_remain_errors_not_zero_state(self):
        with tempfile.TemporaryDirectory() as directory:
            result = observe_world(SparseMemory({}), Path(directory), ORIGINAL_SHA256)
            self.assertEqual(len(result["objects"]), len(ROOTS))
            self.assertTrue(all("error" in value for value in result["objects"].values()))
            self.assertNotIn("current_zone", result)
            self.assertNotIn("application_state", result)
            self.assertEqual(json.loads((Path(directory) / "world-state.json").read_text()), result)

    def test_short_reads_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            result = observe_world(SparseMemory({0x78C130: b"\x01"}), Path(directory),
                                   ORIGINAL_SHA256)
            self.assertEqual(result["objects"]["application"]["error"], "Short world-state read")

    def test_selected_fields_row_strings_and_binary_hashes(self):
        chunks = {}
        for number, (label, (root, size)) in enumerate(ROOTS.items()):
            pointer = 0x1000000 + number * 0x10000
            chunks[root] = struct.pack("<I", pointer)
            data = bytearray(size)
            if label == "application":
                struct.pack_into("<I", data, 0x12C, 2)
            if label == "scene":
                struct.pack_into("<H", data, 0xC84, 36)
            if label == "zones":
                struct.pack_into("<II", data, 4, 0x2000000, 40)
            chunks[pointer] = data
        table = bytearray(40 * ZONE_ROW_BYTES)
        for index in (4, 31, 36, 39):
            for offset in (0x20, 0x34):
                struct.pack_into("<I", table, index * ZONE_ROW_BYTES + offset, 0x3000000)
        chunks[0x2000000] = table
        chunks[0x3000000] = b"ground/Pirke/tutorial_map\0".ljust(192, b"\0")
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory)
            result = observe_world(SparseMemory(chunks), out, ORIGINAL_SHA256)
            self.assertEqual(result["application_state"], 2)
            self.assertEqual(result["current_zone"], 36)
            self.assertEqual(result["zone_count"], 40)
            self.assertEqual(len(result["zone_rows"]), 4)
            self.assertEqual(result["zone_rows"][2]["required_strings"]["0x34"]["text"],
                             "ground/Pirke/tutorial_map")
            self.assertLessEqual(result["read_bytes_budgeted"], MAX_READ_BYTES)
            for row in [*result["objects"].values(), *result["zone_rows"]]:
                self.assertEqual(hashlib.sha256((out / row["file"]).read_bytes()).hexdigest(),
                                 row["sha256"])
            with self.assertRaises(FileExistsError):
                observe_world(SparseMemory(chunks), out, ORIGINAL_SHA256)

    def test_wallet_gold_reads_the_character_manager_u64(self):
        chunks = {}
        for number, (label, (root, size)) in enumerate(ROOTS.items()):
            pointer = 0x1000000 + number * 0x10000
            chunks[root] = struct.pack("<I", pointer)
            data = bytearray(size)
            if label == "character":
                struct.pack_into("<II", data, WALLET_MONEY_OFFSET, 300000000, 0)
                struct.pack_into("<I", data, 0x282C, 7)
            chunks[pointer] = data
        cash_block = bytearray(CASH_MANAGER_BYTES)
        struct.pack_into("<III", cash_block, CASH_MANAGER_CASH_OFFSET, 300000000, 0, 300000000)
        cash_block[0x34] = 1
        chunks[CASH_MANAGER] = cash_block
        with tempfile.TemporaryDirectory() as directory:
            result = observe_world(SparseMemory(chunks), Path(directory), ORIGINAL_SHA256)
            wallet = result["wallet"]
            self.assertEqual(wallet["gold"], 300000000)
            self.assertEqual((wallet["gold_lo"], wallet["gold_hi"]), (300000000, 0))
            self.assertEqual(wallet["cash_candidates"]["0x282c"], 7)
            self.assertEqual(wallet["cash_candidates"]["0x577c"], 0)
            self.assertIn("limitations", wallet)
            self.assertNotIn("cash_candidates", result)
            cash = result["cash"]
            self.assertEqual(cash["manager"], hex(CASH_MANAGER))
            self.assertEqual((cash["cash"], cash["point"], cash["total"]), (300000000, 0, 300000000))
            self.assertEqual(cash["connected"], 1)
            self.assertEqual(cash["file"], "world-cash-manager.bin")
            self.assertEqual(hashlib.sha256((Path(directory) / cash["file"]).read_bytes()).hexdigest(),
                             cash["sha256"])
            self.assertIn("limitations", cash)

    def test_inventory_decodes_bag_entries_from_the_character_blob(self):
        chunks = {}
        for number, (label, (root, size)) in enumerate(ROOTS.items()):
            pointer = 0x1000000 + number * 0x10000
            chunks[root] = struct.pack("<I", pointer)
            data = bytearray(size)
            if label == "character":
                struct.pack_into("<II", data, WALLET_MONEY_OFFSET, 300000000, 0)
                key = 4 | (1 << 6) | (40 << 20)
                struct.pack_into("<QI", data, INVENTORY_BLOB + 5 * INVENTORY_ENTRY_BYTES, key, 0)
                key2 = 4 | (21 << 6) | (1 << 20)
                struct.pack_into("<QI", data, INVENTORY_BLOB + 6 * INVENTORY_ENTRY_BYTES, key2, 7)
            chunks[pointer] = data
        with tempfile.TemporaryDirectory() as directory:
            result = observe_world(SparseMemory(chunks), Path(directory), ORIGINAL_SHA256)
            inventory = result["inventory"]
            self.assertEqual(inventory["base"], hex(INVENTORY_BLOB))
            self.assertEqual(inventory["slots"], INVENTORY_SLOT_COUNT)
            self.assertEqual(inventory["page_headers"], [])
            self.assertEqual(len(inventory["items"]), 2)
            first, second = inventory["items"]
            self.assertEqual((first["blob_index"], first["slot"], first["type"], first["content"],
                              first["count"]), (5, 0, 4, 1, 40))
            self.assertEqual((second["blob_index"], second["slot"], second["content"],
                              second["count"]), (6, 1, 21, 1))
            self.assertIn("limitations", inventory)

    def test_cash_store_reports_an_error_when_the_manager_is_unreadable(self):
        with tempfile.TemporaryDirectory() as directory:
            result = observe_world(SparseMemory({}), Path(directory), ORIGINAL_SHA256)
            self.assertEqual(result["cash"]["manager"], hex(CASH_MANAGER))
            self.assertIn("error", result["cash"])
            self.assertNotIn("cash", result["cash"])

    def test_wallet_absent_when_character_block_unavailable(self):
        with tempfile.TemporaryDirectory() as directory:
            result = observe_world(SparseMemory({}), Path(directory), ORIGINAL_SHA256)
            self.assertNotIn("wallet", result)

    def test_untrusted_row_count_does_not_expand_scan(self):
        chunks = {0x78C330: struct.pack("<I", 0x1000000),
                  0x1000000: b"\0" * 4 + struct.pack("<II", 0, 0xFFFFFFFF) + b"\0" * 20}
        with tempfile.TemporaryDirectory() as directory:
            result = observe_world(SparseMemory(chunks), Path(directory), ORIGINAL_SHA256)
            self.assertLessEqual(len(result["zone_rows"]), 5)
            self.assertTrue(all("error" in row for row in result["zone_rows"]))
            self.assertLessEqual(result["read_bytes_budgeted"], MAX_READ_BYTES)

    def test_entity_registry_reports_slots_objects_and_id_echoes(self):
        world = 0x4000000
        world_data = bytearray(0x9100)
        struct.pack_into("<H", world_data, ENTITY_ID_SLOT_TABLE + 2000 * 2, 3)
        struct.pack_into("<I", world_data, ENTITY_OBJECT_TABLE + 3 * 4, 0x5000000)
        obj = bytearray(0xD0)
        struct.pack_into("<I", obj, 0, 0x612345)
        struct.pack_into("<H", obj, ENTITY_ID_FIELD, 2000)
        chunks = {WORLD_POINTER: struct.pack("<I", world), world: bytes(world_data),
                  0x5000000: bytes(obj)}
        with tempfile.TemporaryDirectory() as directory:
            result = observe_world(SparseMemory(chunks), Path(directory), ORIGINAL_SHA256)
            registry = result["entity_registry"]
            self.assertEqual(registry["world_address"], hex(world))
            by_id = {row["id"]: row for row in registry["entries"]}
            self.assertEqual(sorted(by_id), sorted(ENTITY_IDS))
            self.assertEqual(by_id[2000]["slot"], 3)
            self.assertEqual(by_id[2000]["object"], hex(0x5000000))
            self.assertEqual(by_id[2000]["vtable"], "0x612345")
            self.assertEqual(by_id[2000]["id_echo"], 2000)
            self.assertNotIn("object", by_id[2001])
            self.assertNotIn("error", registry)
            self.assertLessEqual(result["read_bytes_budgeted"], MAX_READ_BYTES)

    def test_entity_scan_reports_non_preset_ids_without_preset_duplicates(self):
        world = 0x4000000
        world_data = bytearray(0xA02C)  # id->slot 0x802c..0xA02C; object table 0x24..0x4024
        struct.pack_into("<H", world_data, ENTITY_ID_SLOT_TABLE + 101 * 2, 7)
        struct.pack_into("<I", world_data, ENTITY_OBJECT_TABLE + 7 * 4, 0x6000000)
        struct.pack_into("<H", world_data, ENTITY_ID_SLOT_TABLE + 2000 * 2, 3)
        struct.pack_into("<I", world_data, ENTITY_OBJECT_TABLE + 3 * 4, 0x5000000)
        obj = bytearray(0xD4)
        struct.pack_into("<I", obj, 0, 0x77ABCD)
        struct.pack_into("<H", obj, ENTITY_ID_FIELD, 101)
        struct.pack_into("<H", obj, 0x18, 7)
        # device position chain: obj+0xd0 -> model object, floats at +0x178
        model = bytearray(0x184)
        struct.pack_into("<I", obj, ENTITY_MODEL_FIELD, 0x7000000)
        struct.pack_into("<fff", model, ENTITY_MODEL_POSITION, 22512.0, 6094.0, 9576.0)
        chunks = {WORLD_POINTER: struct.pack("<I", world), world: bytes(world_data),
                  0x5000000: bytes(bytearray(0xD0)),
                  0x6000000: bytes(obj), 0x7000000: bytes(model)}
        with tempfile.TemporaryDirectory() as directory:
            result = observe_world(SparseMemory(chunks), Path(directory), ORIGINAL_SHA256)
            scan = result["entity_scan"]
            self.assertEqual(scan["alive_total"], 2)
            found = {row["id"]: row for row in scan["found"]}
            self.assertEqual(sorted(found), [101])
            self.assertEqual(found[101]["slot"], 7)
            self.assertEqual(found[101]["object"], hex(0x6000000))
            self.assertEqual(found[101]["vtable"], "0x77abcd")
            self.assertEqual(found[101]["id_echo"], 101)
            self.assertEqual(found[101]["slot_echo"], 7)
            self.assertEqual(found[101]["model"], hex(0x7000000))
            self.assertEqual(found[101]["position"], [22512.0, 6094.0, 9576.0])
            self.assertEqual(scan["vtable_counts"], {"0x77abcd": 1})
            self.assertLessEqual(result["read_bytes_budgeted"], MAX_READ_BYTES)

    def test_entity_scan_reports_error_when_map_range_short(self):
        world = 0x4000000
        chunks = {WORLD_POINTER: struct.pack("<I", world),
                  world: bytes(bytearray(0x802D))}  # id->slot map read runs short
        with tempfile.TemporaryDirectory() as directory:
            result = observe_world(SparseMemory(chunks), Path(directory), ORIGINAL_SHA256)
            self.assertIn("error", result["entity_scan"])
            self.assertEqual(result["entity_scan"]["found"], [])

    def test_entity_registry_survives_missing_world_pointer(self):
        with tempfile.TemporaryDirectory() as directory:
            result = observe_world(SparseMemory({}), Path(directory), ORIGINAL_SHA256)
            self.assertIn("error", result["entity_registry"])
            self.assertEqual(result["entity_registry"]["entries"], [])

    def test_npc_template_rows_are_bounded_stored_and_kind_read(self):
        manager, table, count = 0x6000000, 0x7000000, 2400
        chunks = {NPC_TEMPLATE_POINTER: struct.pack("<I", manager),
                  manager: struct.pack("<I", 0x6FA310) + struct.pack("<II", table, count)}
        rows = bytearray(count * NPC_ENTRY_BYTES)
        for index in NPC_SAMPLE_ROWS:
            rows[index * NPC_ENTRY_BYTES + 1] = 1
        struct.pack_into("<I", rows, 527 * NPC_ENTRY_BYTES + 0x68, 0x8000000)
        struct.pack_into("<I", rows, 527 * NPC_ENTRY_BYTES + 0x7C, 0x8000040)
        chunks[table] = bytes(rows)
        chunks[0x8000000] = b"NPC_Test_Eikar\0".ljust(0x40, b"\0")
        chunks[0x8000040] = b"N_Test_Eikar\0".ljust(0x40, b"\0")
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory)
            result = observe_world(SparseMemory(chunks), out, ORIGINAL_SHA256)
            templates = result["npc_templates"]
            self.assertEqual(templates["count"], count)
            self.assertEqual(templates["table_dump"]["bytes"], count * NPC_ENTRY_BYTES)
            self.assertEqual(hashlib.sha256((out / "world-npc-template-table.bin").read_bytes()).hexdigest(),
                             templates["table_dump"]["sha256"])
            self.assertEqual(len(templates["rows"]), len(NPC_SAMPLE_ROWS))
            for row in templates["rows"]:
                self.assertEqual(row["kind_byte"], 1)
                self.assertEqual(hashlib.sha256((out / row["file"]).read_bytes()).hexdigest(),
                                 row["sha256"])
            names = json.loads((out / "world-npc-names.json").read_text())
            self.assertEqual(len(names["rows"]), count)
            self.assertEqual(names["rows"][527]["0x68"], "NPC_Test_Eikar")
            self.assertEqual(names["rows"][527]["0x7c"], "N_Test_Eikar")
            self.assertEqual(names["rows"][0]["kind"], 0)
            self.assertLessEqual(result["read_bytes_budgeted"], MAX_READ_BYTES)

    def test_creature_template_samples_are_bounded_and_indexed(self):
        manager, table, count = 0x6100000, 0x6200000, 3501
        manager_data = bytearray(0x18)
        struct.pack_into("<I", manager_data, CREATURE_COUNT_FIELD, count)
        struct.pack_into("<I", manager_data, CREATURE_TABLE_FIELD, table)
        rows = bytearray(count * CREATURE_STRIDE)
        for index in CREATURE_SAMPLE_ROWS:
            struct.pack_into("<H", rows, index * CREATURE_STRIDE + 0x70, index % 100)
        chunks = {CREATURE_POINTER: struct.pack("<I", manager), manager: bytes(manager_data),
                  table: bytes(rows)}
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory)
            result = observe_world(SparseMemory(chunks), out, ORIGINAL_SHA256)
            creatures = result["creature_templates"]
            self.assertEqual(creatures["count"], count)
            self.assertEqual(creatures["table"], hex(table))
            self.assertEqual(len(creatures["rows"]), len(CREATURE_SAMPLE_ROWS))
            for row in creatures["rows"]:
                self.assertEqual(row["factory_word_0x70"], row["index"] % 100)
                self.assertEqual(hashlib.sha256((out / row["file"]).read_bytes()).hexdigest(),
                                 row["sha256"])
            self.assertLessEqual(result["read_bytes_budgeted"], MAX_READ_BYTES)


    def test_item_tables_report_counts_rows_and_pointer_strings(self):
        table, records, text = 0x4800000, 0x4900000, 0x4A000000
        table_data = bytearray(0x18)
        struct.pack_into("<I", table_data, ITEM_TABLE_COUNT_FIELD, 3)
        struct.pack_into("<I", table_data, ITEM_TABLE_RECORDS_FIELD, records)
        rows = bytearray(3 * ITEM_TABLE_STRIDES[1])
        struct.pack_into("<I", rows, ITEM_TABLE_STRIDES[1] + ITEM_NAME_OFFSET, text)
        chunks = {ITEM_TABLE_ROOT + 1 * 4: struct.pack("<I", table), table: bytes(table_data),
                  records: bytes(rows),
                  text: b"cu_HPPotion_Small\0".ljust(ITEM_STRING_BYTES, b"\0")}
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory)
            result = observe_world(SparseMemory(chunks), out, ORIGINAL_SHA256, item_catalog=True)
            tables = result["item_catalog"]["types"]
            self.assertEqual(sorted(tables), [str(number) for number in ITEM_TABLE_TYPES])
            armor = tables["1"]
            self.assertEqual((armor["table"], armor["count"], armor["records"]),
                             (hex(table), 3, hex(records)))
            self.assertEqual(armor["stride"], ITEM_TABLE_STRIDES[1])
            self.assertEqual(armor["named"], 1)
            self.assertEqual(armor["cash_rows"], 0)
            raw = json.loads((out / "item-catalog-raw.json").read_text())
            rows = raw["types"]["1"]["rows"]
            self.assertEqual([entry["i"] for entry in rows], [0, 1, 2])
            named = rows[1]
            self.assertEqual(named["name"], "cu_HPPotion_Small")
            self.assertEqual(named["name_at"], hex(ITEM_NAME_OFFSET))
            self.assertEqual(named["head"][3], hex(text))
            self.assertEqual(armor["file"], "1.rows.bin")
            self.assertEqual(hashlib.sha256((out / "1.rows.bin").read_bytes()).hexdigest(),
                             armor["sha256"])
            self.assertIn("error", tables["0"])
            self.assertNotIn("rows", tables["0"])
            self.assertLessEqual(result["item_catalog"]["budget_spent"], CATALOG_READ_BYTES)
            self.assertLessEqual(result["read_bytes_budgeted"], MAX_READ_BYTES)

    def test_item_catalog_cash_flag_reads_row_byte_0x16(self):
        table, records = 0x4800000, 0x4900000
        table_data = bytearray(0x18)
        struct.pack_into("<I", table_data, ITEM_TABLE_COUNT_FIELD, 3)
        struct.pack_into("<I", table_data, ITEM_TABLE_RECORDS_FIELD, records)
        stride = ITEM_TABLE_STRIDES[4]
        rows = bytearray(3 * stride)
        rows[1 * stride + ITEM_CASH_FLAG_OFFSET] = 1
        rows[2 * stride + ITEM_CASH_FLAG_OFFSET] = 0x80
        chunks = {ITEM_TABLE_ROOT + 4 * 4: struct.pack("<I", table), table: bytes(table_data),
                  records: bytes(rows)}
        with tempfile.TemporaryDirectory() as directory:
            result = observe_world(SparseMemory(chunks), Path(directory), ORIGINAL_SHA256,
                                   item_catalog=True)
            etc = result["item_catalog"]["types"]["4"]
            self.assertEqual(etc["stride"], ITEM_TABLE_STRIDES[4])
            self.assertEqual(etc["count"], 3)
            self.assertEqual(etc["cash_rows"], 2)
            self.assertEqual(result["item_catalog"]["types"]["5"]["count"], None)
            raw = json.loads((Path(directory) / "item-catalog-raw.json").read_text())
            self.assertEqual([entry["cash"] for entry in raw["types"]["4"]["rows"]], [0, 1, 1])

    def test_item_catalog_is_absent_without_the_flag(self):
        table, records = 0x4800000, 0x4900000
        table_data = bytearray(0x18)
        struct.pack_into("<I", table_data, ITEM_TABLE_COUNT_FIELD, 1)
        struct.pack_into("<I", table_data, ITEM_TABLE_RECORDS_FIELD, records)
        chunks = {ITEM_TABLE_ROOT: struct.pack("<I", table), table: bytes(table_data),
                  records: bytes(ITEM_TABLE_STRIDES[0])}
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory)
            result = observe_world(SparseMemory(chunks), out, ORIGINAL_SHA256)
            self.assertNotIn("item_catalog", result)
            self.assertFalse((out / "item-catalog-raw.json").exists())
            self.assertLessEqual(result["read_bytes_budgeted"], MAX_READ_BYTES)

    def test_item_catalog_budget_errors_are_per_type(self):
        table, records = 0x4800000, 0x4900000
        table_data = bytearray(0x18)
        struct.pack_into("<I", table_data, ITEM_TABLE_COUNT_FIELD, 70000)
        struct.pack_into("<I", table_data, ITEM_TABLE_RECORDS_FIELD, records)
        chunks = {ITEM_TABLE_ROOT + 5 * 4: struct.pack("<I", table), table: bytes(table_data),
                  records: bytes(4)}
        with tempfile.TemporaryDirectory() as directory:
            result = observe_world(SparseMemory(chunks), Path(directory), ORIGINAL_SHA256,
                                   item_catalog=True)
            clones = result["item_catalog"]["types"]["5"]
            self.assertIn("error", clones)
            self.assertNotIn("rows", clones)
            raw = json.loads((Path(directory) / "item-catalog-raw.json").read_text())
            self.assertEqual(raw["types"]["5"]["rows"], [])
            self.assertLessEqual(result["item_catalog"]["budget_spent"], CATALOG_READ_BYTES)

    def test_probe_item_catalog_observes_only_the_catalog(self):
        table, records, text = 0x4800000, 0x4900000, 0x4A000000
        table_data = bytearray(0x18)
        struct.pack_into("<I", table_data, ITEM_TABLE_COUNT_FIELD, 2)
        struct.pack_into("<I", table_data, ITEM_TABLE_RECORDS_FIELD, records)
        rows = bytearray(2 * ITEM_TABLE_STRIDES[4])
        struct.pack_into("<I", rows, ITEM_TABLE_STRIDES[4] + ITEM_NAME_OFFSET, text)
        chunks = {ITEM_TABLE_ROOT + 4 * 4: struct.pack("<I", table), table: bytes(table_data),
                  records: bytes(rows),
                  text: b"CASH_Bag2_etc\0".ljust(ITEM_STRING_BYTES, b"\0")}
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory)
            world = {"sentinel": True}
            catalog = probe_item_catalog(SparseMemory(chunks), out, ORIGINAL_SHA256, world)
            self.assertIs(catalog, world["item_catalog"])
            self.assertEqual(world["sentinel"], True)
            self.assertEqual(catalog["types"]["4"]["named"], 1)
            self.assertEqual(json.loads((out / "world-state.json").read_text()), world)
            for type_key, row in catalog["types"].items():
                if type_key != "4":
                    self.assertIn("error", row)
            self.assertLessEqual(catalog["budget_spent"], CATALOG_READ_BYTES)

    def test_probe_item_catalog_rejects_wrong_identity(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(ValueError):
                probe_item_catalog(SparseMemory({}), Path(directory), "0" * 64, {})
            self.assertEqual(list(Path(directory).iterdir()), [])

    def test_item_table_failures_are_recorded_per_type(self):
        with tempfile.TemporaryDirectory() as directory:
            result = observe_world(SparseMemory({}), Path(directory), ORIGINAL_SHA256,
                                   item_catalog=True)
            tables = result["item_catalog"]["types"]
            self.assertEqual(sorted(tables), [str(number) for number in ITEM_TABLE_TYPES])
            raw = json.loads((Path(directory) / "item-catalog-raw.json").read_text())
            for key, row in tables.items():
                self.assertIn("error", row)
                self.assertEqual(raw["types"][key]["rows"], [])
                self.assertEqual(row["stride"], ITEM_TABLE_STRIDES[int(key)])


if __name__ == "__main__":
    unittest.main()
