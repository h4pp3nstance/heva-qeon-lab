"""Static image toolkit: synthetic-image units plus primary-dump integration.

The synthetic image is hand-assembled below (base ``0x400000``, 0x3000 bytes)
so every subcommand has a deterministic target: a prologue, a direct call,
immediate and memory operands pointing inside the image, both table widths,
printable ASCII **and** UTF-16LE strings, and a garbage dword table.
"""

from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import re
import shutil
import struct
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server" / "hevalab"))
import image_query  # noqa: E402
from image_query import Image, cache_path, load_sweep, main, open_sweep  # noqa: E402

PRIMARY_IMAGE = Path(__file__).resolve().parents[1] / "qeon" / "artifacts" / "boot-original-04" / "image.bin"


def synthetic_image() -> bytes:
    """0x3000-byte image: 0x400000 prologue, call 0x402000, tables, strings."""
    data = bytearray(0x3000)
    data[0x00:0x0B] = bytes.fromhex("558bec6a2ae8f61f0000c3")  # prologue/push/call 0x402000/ret
    data[0x0B:0x10] = b"\x90" * 5
    data[0x10:0x15] = bytes.fromhex("b800204000")              # mov eax, 0x402000
    data[0x15:0x1B] = bytes.fromhex("8b0d00204000")            # mov ecx, [0x402000]
    data[0x1B:0x20] = b"\xc3" + b"\x90" * 4
    data[0x20:0x2A] = b"HelloQeon\0"
    data[0x30:0x40] = bytes(range(16))                         # width-1 index table
    struct.pack_into("<4I", data, 0x40, 0x400000, 0x402000, 0xDEADBEEF, 0x401000)
    data[0x50:0x60] = b"\x90" * 16
    data[0x60:0x65] = bytes.fromhex("e89b1f0000")              # call 0x402000
    data[0x65:0x67] = b"\x84\xc0"                              # test al, al
    data[0x67:0x68] = b"\xc3"
    struct.pack_into("<4I", data, 0x80, 0x11111111, 0x22222222, 0x33333333, 0x44444444)
    data[0x90:0xA8] = "WideName.cpp".encode("utf-16-le")
    data[0x2000] = 0xC3
    return bytes(data)


class Cli:
    """In-process CLI runner for image_query.main() with captured streams."""

    @staticmethod
    def run(argv, cache_dir=None):
        stdout, stderr = io.StringIO(), io.StringIO()
        patcher = mock.patch.object(image_query, "CACHE_DIR", cache_dir) if cache_dir else None
        if patcher:
            patcher.start()
        try:
            with redirect_stdout(stdout), redirect_stderr(stderr):
                code = main(argv)
        finally:
            if patcher:
                patcher.stop()
        return code, stdout.getvalue(), stderr.getvalue()

    @classmethod
    def json(cls, argv, cache_dir=None):
        code, out, err = cls.run(["--json", *argv], cache_dir)
        if code != 0:
            raise AssertionError(f"exit {code} for {argv}: {err.strip()}")
        return json.loads(out)


@unittest.skipUnless(image_query.capstone, "capstone not installed")
class SyntheticImageTest(unittest.TestCase):
    """Every subcommand against the hand-assembled image."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="image-query-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.cache = self.root / "cache"
        self.image_file = self.root / "image.bin"
        self.image_file.write_bytes(synthetic_image())
        self.image = Image.load(self.image_file)

    def arguments(self, *rest):
        return [*rest, "--image", str(self.image_file)]

    def test_disasm_annotates_immediate_and_memory_operands(self):
        code, out, _ = Cli.run(self.arguments("disasm", "0x400005", "0x20", "--annotate"),
                               self.cache)
        self.assertEqual(code, 0)
        self.assertIn("call 0x402000", out)
        self.assertIn("-> 0x402000", out)
        code, out, _ = Cli.run(self.arguments("disasm", "0x400015", "0x6", "--annotate"), self.cache)
        self.assertEqual(code, 0)
        self.assertIn("; mem 0x402000", out)

    def test_refs_finds_calls_and_immediates(self):
        result = Cli.json(self.arguments("refs", "0x402000"), self.cache)
        calls = [row["address"] for row in result["entries"] if row["kind"] == "call/jmp"]
        imm = [row["address"] for row in result["entries"] if row["kind"] == "imm32"]
        self.assertEqual(calls, [0x400005, 0x400060])
        self.assertIn(0x400011, imm)  # mov eax, 0x402000 immediate
        self.assertIn(0x400017, imm)  # mov ecx, [0x402000] displacement
        self.assertIn(0x400044, imm)  # dword table entry
        only_calls = Cli.json(self.arguments("refs", "0x402000", "--kind", "calls"), self.cache)
        self.assertEqual(only_calls["counts"]["imm32"], 0)
        only_imm = Cli.json(self.arguments("refs", "0x402000", "--kind", "imm"), self.cache)
        self.assertEqual(only_imm["counts"]["calls"], 0)

    def test_callsites_reports_sites_window_and_pushes(self):
        result = Cli.json(self.arguments("callsites", "0x402000"), self.cache)
        self.assertEqual([site["address"] for site in result["sites"]], [0x400005, 0x400060])
        self.assertEqual(result["source"], image_query.SWEEP_SOURCE)
        self.assertFalse(result["prologue_validated"])
        code, out, _ = Cli.run(self.arguments("callsites", "0x402000", "--args", "--limit", "1"),
                               self.cache)
        self.assertEqual(code, 0)
        self.assertIn("source: linear-sweep (heuristic boundaries); prologue_validated: false", out)
        self.assertIn("push 0x2a", out)
        self.assertIn("call 0x402000", out)

    def test_funcstart_finds_prologue_and_answers_unknown(self):
        result = Cli.json(self.arguments("funcstart", "0x400005"), self.cache)
        self.assertEqual(result["candidate"], 0x400000)
        self.assertEqual(result["pattern"], "55 8b ec")
        self.assertEqual(result["confidence"], "heuristic")
        unknown = Cli.json(self.arguments("funcstart", "0x400075", "--limit", "0x10"), self.cache)
        self.assertIsNone(unknown["candidate"])
        self.assertEqual(unknown["confidence"], "heuristic")

    def test_jumptable_resolves_and_refuses_garbage(self):
        result = Cli.json(self.arguments("jumptable", "0x400040", "--count", "4", "--width", "4"),
                          self.cache)
        self.assertEqual(result["resolved"], 3)
        self.assertEqual(result["resolved_ratio"], 0.75)
        self.assertTrue(result["entries"][0]["resolved"])
        self.assertFalse(result["entries"][2]["resolved"])
        byte_table = Cli.json(self.arguments("jumptable", "0x400030", "--count", "4", "--width", "1"),
                              self.cache)
        self.assertEqual([row["value"] for row in byte_table["entries"]], [0, 1, 2, 3])
        code, out, err = Cli.run(self.arguments("jumptable", "0x400080", "--count", "4",
                                                "--width", "4"), self.cache)
        self.assertEqual(code, 1)
        self.assertIn("resolves", err)
        code, out, _ = Cli.run(["--json", *self.arguments("jumptable", "0x400080", "--count", "4",
                                                          "--width", "4")], self.cache)
        self.assertEqual(code, 1)
        self.assertJSONError(out, "resolves")
        code, _, err = Cli.run(self.arguments("jumptable", "0x40fff0", "--count", "0x100",
                                              "--width", "4"), self.cache)
        self.assertEqual(code, 1)
        self.assertIn("outside the image", err)

    def test_backwalk_returns_previous_instructions(self):
        result = Cli.json(self.arguments("backwalk", "0x400005", "--count", "4"), self.cache)
        self.assertEqual([row["address"] for row in result["instructions"]],
                         [0x400000, 0x400001, 0x400003])
        self.assertEqual(result["instructions"][2]["mnemonic"], "push")
        self.assertEqual(result["instructions"][2]["op_str"], "0x2a")

    def test_strings_ascii_wide_regex_and_limits(self):
        result = Cli.json(self.arguments("strings", "--min", "5"), self.cache)
        texts = {row["address"]: row["text"] for row in result["entries"]}
        self.assertEqual(texts[0x400020], "HelloQeon")
        filtered = Cli.json(self.arguments("strings", "--match", "Qeon"), self.cache)
        self.assertEqual(filtered["total"], 1)
        wide = Cli.json(self.arguments("strings", "--match", "Wide", "--wide"), self.cache)
        self.assertEqual([row["text"] for row in wide["entries"]], ["WideName.cpp"])
        self.assertEqual(wide["entries"][0]["address"], 0x400090)
        narrow = Cli.json(self.arguments("strings", "--match", "Wide"), self.cache)
        self.assertEqual(narrow["total"], 0)
        limited = Cli.json(self.arguments("strings", "--limit", "0"), self.cache)
        self.assertEqual(limited["shown"], 0)
        self.assertTrue(limited["truncated"])

    def test_pattern_with_wildcards(self):
        result = Cli.json(self.arguments("pattern", "e8 ?? ?? ?? ?? 84 c0"), self.cache)
        self.assertEqual(result["addresses"], [0x400060])
        self.assertEqual(result["total"], 1)
        with self.assertRaises(SystemExit) as caught:
            Cli.run(self.arguments("pattern", "zz"), self.cache)
        self.assertEqual(caught.exception.code, 2)

    def test_json_flag_works_before_and_after_the_subcommand(self):
        before = Cli.json(self.arguments("refs", "0x402000"), self.cache)
        code, out, _ = Cli.run([*self.arguments("refs", "0x402000"), "--json"], self.cache)
        self.assertEqual(code, 0)
        self.assertEqual(before["total"], json.loads(out)["total"])

    def test_missing_image_exits_with_hint(self):
        code, out, err = Cli.run(["disasm", "0x400000", "--image", str(self.root / "nope.bin")])
        self.assertEqual(code, 3)
        self.assertIn("hint", err)
        code, out, _ = Cli.run(["--json", "disasm", "0x400000",
                                "--image", str(self.root / "nope.bin")])
        self.assertEqual(code, 3)
        self.assertIn("QEON_IMAGE", json.loads(out)["hint"])

    def assertJSONError(self, out, needle):
        payload = json.loads(out)
        self.assertIn(needle, payload["error"])
        return payload["error"]


@unittest.skipUnless(image_query.capstone, "capstone not installed")
class SweepCacheTest(unittest.TestCase):
    """QDASM1 round trip, corruption recovery, and hash-keyed identity."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="image-cache-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.cache = self.root / "cache"
        self.image_file = self.root / "image.bin"
        self.image_file.write_bytes(synthetic_image())
        self.image = Image.load(self.image_file)

    def test_build_then_load_round_trip(self):
        built = open_sweep(self.image, cache_dir=self.cache, note=lambda message: None)
        path = cache_path(self.image, self.cache)
        self.assertTrue(path.exists())
        self.assertEqual(path.name, f"disasm-{self.image.sha256[:16]}.bin")
        loaded = load_sweep(self.image, path)
        self.assertEqual(len(loaded), len(built))
        self.assertGreater(len(loaded), 0)
        self.assertEqual(loaded.addrs[0], built.addrs[0])
        self.assertEqual(loaded.addrs[-1], built.addrs[-1])
        for index in (0, 1, len(built) // 2, len(built) - 1):
            self.assertEqual(loaded.instruction(index), built.instruction(index))

    def test_corrupt_cache_is_rebuilt_not_crashed(self):
        path = cache_path(self.image, self.cache)
        path.parent.mkdir(parents=True, exist_ok=True)
        sweep = open_sweep(self.image, cache_dir=self.cache, note=lambda message: None)
        good_size = len(sweep)
        path.write_bytes(b"not a QDASM1 cache at all")
        with self.assertRaises(ValueError):
            load_sweep(self.image, path)
        rebuilt = open_sweep(self.image, cache_dir=self.cache, note=lambda message: None)
        self.assertEqual(len(rebuilt), good_size)
        self.assertEqual(len(load_sweep(self.image, path)), good_size)
        path.write_bytes(path.read_bytes()[:100])
        truncated = open_sweep(self.image, cache_dir=self.cache, note=lambda message: None)
        self.assertEqual(len(truncated), good_size)

    def test_cache_from_another_image_is_rejected(self):
        open_sweep(self.image, cache_dir=self.cache, note=lambda message: None)
        other_file = self.root / "other.bin"
        other_file.write_bytes(synthetic_image() + b"\x00" * 16)
        other = Image.load(other_file)
        self.assertNotEqual(cache_path(other, self.cache), cache_path(self.image, self.cache))
        shutil.copyfile(cache_path(self.image, self.cache), cache_path(other, self.cache))
        with self.assertRaises(ValueError):
            load_sweep(other, cache_path(other, self.cache))
        rebuilt = open_sweep(other, cache_dir=self.cache, note=lambda message: None)
        self.assertEqual(len(load_sweep(other, cache_path(other, self.cache))), len(rebuilt))

    def test_no_cache_does_not_touch_disk(self):
        sweep = open_sweep(self.image, use_cache=False, cache_dir=self.cache,
                           note=lambda message: None)
        self.assertGreater(len(sweep), 0)
        self.assertFalse(self.cache.exists())
        code, out, _ = Cli.run(["backwalk", "0x400005", "--no-cache",
                                "--image", str(self.image_file)], self.cache)
        self.assertEqual(code, 0)
        self.assertFalse(self.cache.exists())


@unittest.skipUnless(PRIMARY_IMAGE.exists(), "primary Qeon image dump not present")
@unittest.skipUnless(image_query.capstone, "capstone not installed")
class PrimaryImageTest(unittest.TestCase):
    """Integration against qeon/artifacts/boot-original-04/image.bin."""

    def test_disasm_assert_path_contains_expected_call(self):
        code, out, _ = Cli.run(["disasm", "0x4f7546", "0x40", "--image", str(PRIMARY_IMAGE)])
        self.assertEqual(code, 0)
        self.assertIn("call 0x43cc00", out)

    def test_jumptable_composition_matches_dispatcher(self):
        image = Image.load(PRIMARY_IMAGE)
        byte_table = image_query.read_table(image, 0x4D22F6, 0x100, 1)
        dword_table = image_query.read_table(image, 0x4D2166, 0x100, 4)
        resolved = 0
        stubs = set()
        for opcode in range(0xF1):
            stub = dword_table[byte_table[opcode]]
            stubs.add(stub)
            if 0 < stub < image.end:
                resolved += 1
        # 241 opcodes (0..0xf0) resolve through 100 distinct in-image stubs; the
        # byte table has 0xf1 live entries and the dword table 0xe9, code follows
        # the dword table after index 0xe8 (0x4d2166 + 0xe9*4 == 0x4d250a).
        self.assertEqual(resolved, 241)
        self.assertEqual(len(stubs), 100)
        table = Cli.json(["jumptable", "0x4d2166", "--count", "0x100", "--width", "4",
                          "--image", str(PRIMARY_IMAGE)])
        self.assertEqual(table["resolved"], 104)
        self.assertLess(table["resolved_ratio"], 1.0)
        for opcode, handler in ((0x15, 0x4DF197), (0x16, 0x4DC5BC), (0x23, 0x4E8349)):
            stub = dword_table[byte_table[opcode]]
            code, out, _ = Cli.run(["disasm", hex(stub), "0x10", "--image", str(PRIMARY_IMAGE)])
            self.assertEqual(code, 0)
            match = re.search(r"call (0x[0-9a-f]+)", out)
            self.assertIsNotNone(match, f"no call in stub for opcode {opcode:#x}")
            self.assertEqual(int(match.group(1), 16), handler)

    def test_refs_finds_the_known_call_site(self):
        code, out, _ = Cli.run(["refs", "0x4f0f76", "--image", str(PRIMARY_IMAGE)])
        self.assertEqual(code, 0)
        self.assertIn("0x406223", out)

    def test_strings_finds_source_paths(self):
        code, out, _ = Cli.run(["strings", "--match", "AObjChar.cpp", "--image", str(PRIMARY_IMAGE)])
        self.assertEqual(code, 0)
        self.assertIn("AObjChar.cpp", out)
        code, out, _ = Cli.run(["strings", "--match", "AItem", "--image", str(PRIMARY_IMAGE)])
        self.assertEqual(code, 0)
        self.assertIn("AItemDice", out)
        # The AItem.cpp assert path is stored UTF-16LE, so only --wide finds it.
        code, out, _ = Cli.run(["strings", "--match", "AItem.cpp", "--wide",
                                "--image", str(PRIMARY_IMAGE)])
        self.assertEqual(code, 0)
        self.assertIn("AItem.cpp", out)

    def test_callsites_args_runs_on_the_real_image(self):
        code, out, _ = Cli.run(["callsites", "0x4f0f76", "--args", "--limit", "3",
                                "--image", str(PRIMARY_IMAGE)])
        self.assertEqual(code, 0)
        self.assertIn("source: linear-sweep (heuristic boundaries); prologue_validated: false", out)
        self.assertIn("push", out)


if __name__ == "__main__":
    unittest.main()
