"""Regression fixtures for indexed revisions, corrupt input, and extraction."""

from pathlib import Path
import struct
import sys
import tempfile
import unittest
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server" / "hevalab"))
from labserver.common.assets import AssetError, AssetStore, MAGIC, RECORD, read_index  # noqa: E402


class AssetsTest(unittest.TestCase):
    def setUp(self):
        base = Path(__file__).resolve().parents[1] / "var" / "work"
        base.mkdir(parents=True, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(prefix="test-assets-", dir=base)
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "client"
        self.root.mkdir()

    def fixture(self, names=None, chosen=0, corrupt_crc=False, raw=False):
        names = names or [b"data/test.xtb", b"data/test.xtb"]
        archive = bytearray(MAGIC + struct.pack("<I", 1001))
        records = []
        for number, name in enumerate(names):
            payload = b"first revision" if number == 0 else b"newer but not selected"
            compressor = zlib.compressobj(wbits=-15 if raw else 15)
            compressed = compressor.compress(payload) + compressor.flush()
            offset = len(archive)
            header = bytearray(24)
            header[3] = len(name)
            struct.pack_into("<I", header, 19, len(compressed))
            archive += header + name + compressed
            record = RECORD.pack(
                0, zlib.crc32(payload) ^ int(corrupt_crc), 1001 + number,
                len(compressed), len(compressed), offset, offset + 24 + len(name),
                len(payload), 65535, 0,
            ) + name + b"\0"
            records.append(record)
        (self.root / "core.pbz").write_bytes(archive)
        primary = records[chosen]
        history = bytearray(records[1 - chosen]) if len(records) == 2 else bytearray()
        if history:
            history[0] = 1
        index = struct.pack("<I", 1) + b"core.pbz\0" + struct.pack("<II", 1, bool(history))
        (self.root / "FileBuster.db1").write_bytes(index + primary + history)

    def test_index_selects_older_physical_duplicate(self):
        self.fixture()
        store = AssetStore(self.root)
        self.assertEqual(store.payload(store.index.primary[0]), b"first revision")
        self.assertEqual(len(store.index.history), 1)
        out = self.root.parent / "extracted"
        store.extract(out, ["*.xtb"], 1024, 1024)
        self.assertEqual((out / "data/test.xtb").read_bytes(), b"first revision")
        self.assertTrue((out / "qeon-extraction.json").is_file())

    def test_index_can_select_later_revision(self):
        self.fixture(chosen=1)
        store = AssetStore(self.root)
        self.assertEqual(store.payload(store.index.primary[0]), b"newer but not selected")

    def test_raw_deflate(self):
        self.fixture(raw=True)
        store = AssetStore(self.root)
        self.assertEqual(store.payload(store.index.primary[0]), b"first revision")

    def test_crc_failure(self):
        self.fixture(corrupt_crc=True)
        store = AssetStore(self.root)
        with self.assertRaisesRegex(AssetError, "CRC"):
            store.payload(store.index.primary[0])

    def test_wrong_index_offset(self):
        self.fixture()
        path = self.root / "FileBuster.db1"
        data = bytearray(path.read_bytes())
        record_start = 4 + len(b"core.pbz\0") + 8
        struct.pack_into("<I", data, record_start + 21, 999)
        path.write_bytes(data)
        with self.assertRaisesRegex(AssetError, "mismatch"):
            AssetStore(self.root)

    def test_every_truncated_index_prefix_is_rejected(self):
        self.fixture()
        path = self.root / "FileBuster.db1"
        original = path.read_bytes()
        for length in range(len(original)):
            path.write_bytes(original[:length])
            with self.subTest(length=length), self.assertRaises(AssetError):
                read_index(path)

    def test_truncated_archive_even_after_selected_entry(self):
        self.fixture()
        path = self.root / "core.pbz"
        path.write_bytes(path.read_bytes()[:-1])
        with self.assertRaisesRegex(AssetError, "Truncated"):
            AssetStore(self.root)

    def test_unsafe_paths_even_in_unselected_record(self):
        for name in (b"../escape", b"C:\\escape", b"/absolute", b"a//b", b"a\x00b"):
            with self.subTest(name=name):
                self.fixture(names=[b"data/test.xtb", name])
                with self.assertRaises(AssetError):
                    AssetStore(self.root)

    def test_input_symlink(self):
        self.fixture()
        path = self.root / "core.pbz"
        actual = path.with_suffix(".original")
        path.rename(actual)
        path.symlink_to(actual)
        with self.assertRaisesRegex(AssetError, "Symlink"):
            AssetStore(self.root)

    def test_output_ancestor_symlink(self):
        self.fixture()
        store = AssetStore(self.root)
        link = self.root.parent / "linked"
        link.symlink_to(self.root, target_is_directory=True)
        with self.assertRaises(AssetError):
            store.extract(link / "out", ["*"], 1024, 1024)

    def test_existing_output_and_source_are_rejected(self):
        self.fixture()
        store = AssetStore(self.root)
        out = self.root.parent / "existing"
        out.mkdir()
        (out / "keep").write_text("user content")
        for target in (out, self.root / "inside"):
            with self.subTest(target=target), self.assertRaises(AssetError):
                store.extract(target, ["*"], 1024, 1024)
        self.assertEqual((out / "keep").read_text(), "user content")

    def test_output_budget(self):
        self.fixture()
        store = AssetStore(self.root)
        out = self.root.parent / "too-large"
        with self.assertRaisesRegex(AssetError, "budget"):
            store.extract(out, ["*"], 1024, 1)
        self.assertFalse(out.exists())
        with self.assertRaisesRegex(AssetError, "budget"):
            store.payload(store.index.primary[0], 1)

    def test_undeclared_expansion_is_bounded(self):
        self.fixture()
        path = self.root / "FileBuster.db1"
        data = bytearray(path.read_bytes())
        record_start = 4 + len(b"core.pbz\0") + 8
        struct.pack_into("<I", data, record_start + 25, 1)
        path.write_bytes(data)
        store = AssetStore(self.root)
        with self.assertRaisesRegex(AssetError, "oversized"):
            store.payload(store.index.primary[0], 2)


if __name__ == "__main__":
    unittest.main()
