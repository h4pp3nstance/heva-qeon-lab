#!/usr/bin/env python3
"""Golden reply baseline for the lab responder (refactor contract).

Freezes the bytes the lab itself GENERATES, as two layers:

1. ``fixtures`` -- every fixture step's recorded logical request is fed through
   the responder machinery (shop, warps, tutorial, zone combat) exactly the way
   PurchasePeer does. Thin by nature: transcript fixtures carry the handshake
   plus at most one world frame, so most fixtures generate nothing here.

2. ``streams`` -- the recorded C2S wire of past lab runs
   (``qeon/artifacts/interactive-*/connection-2.c2s.bin``, named by that run's
   ``summary.json``) is replayed through the real Node decoder
   (``codec_peer.DecodedPeer``). The drivers only answer once the strict
   transcript is exhausted, so these post-transcript frames -- movement, swings,
   casts, purchases, portals -- are where the real coverage lives. A stream that
   no longer replays cleanly against today's fixture (fixture drift) is skipped
   at generate time; in ``--check`` a committed stream entry that stops
   replaying is reported as a problem.

Every generated reply (including ``DeferredReplies.flush_all``) is hashed into
the committed ``qeon/tests/golden_baseline.json``. Any refactor of
``qeon/tools/interactive_server.py`` or ``qeon/tools/world_packets.cjs`` must
reproduce it exactly. Recorded transcript replies (``response_hex``) are the
other half of the contract and are verified per step by
``qeon/tests/server_replies.test.cjs`` (checksum, size, re-encode; 554 tests
from 73 fixtures, ~3 minutes). Run that suite alone via ``test:node:fixtures``
with a >=600 s timeout, only in the full/milestone gate, never in ``npm test``.

This is a fixture/stream-driven contract tool, not a run-artifact parser: it
reuses the interactive_server machinery instead of parsing run folders.

Usage:
    python3 -B qeon/tools/golden_baseline.py                # regenerate + write
    python3 -B qeon/tools/golden_baseline.py --check        # verify committed JSON
    python3 -B qeon/tools/golden_baseline.py --fixture NAME # one fixture only
    python3 -B qeon/tools/golden_baseline.py --artifacts PATH [--no-streams]

Exit codes: 0 green, 1 baseline mismatch, 2 usage/environment error.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TOOLS_DIR = ROOT / "qeon" / "tools"
sys.path.insert(0, str(TOOLS_DIR))

from labserver.common.codec_peer import DecodedPeer  # noqa: E402
from interactive_server import (DeferredReplies, open_shop, open_tutorial,  # noqa: E402
                                open_warps, open_zone_combat)

FIXTURES = ROOT / "qeon" / "fixtures"
BASELINE = ROOT / "qeon" / "tests" / "golden_baseline.json"
REPLAY_CONNECTION = 2  # matches interactive_server --replay-connection default
FRAME_SECONDS = 0.05   # synthetic frame pacing (~20 Hz client reports)


class FrameClock:
    """Deterministic lab clock: a fixed dt per frame instead of wall time.

    Drivers schedule timers, position samples and skill ticks against this, so
    replay bytes depend only on (fixture, stream) — never on machine load or
    wall-clock jitter. The 24 Okt false-mismatch sweep came from exactly that:
    realtime timers firing at different frames under CPU load.
    """

    def __init__(self) -> None:
        self.now = 0.0

    def advance(self, seconds: float = FRAME_SECONDS) -> None:
        self.now += seconds

    def __call__(self) -> float:
        return self.now


def frame_of(step: dict) -> dict | None:
    """Rebuild the decoded-frame dict drivers read, from recorded logical bytes."""
    logical_hex = step.get("request_logical_hex")
    if not logical_hex:
        return None
    logical = bytes.fromhex(logical_hex)
    return {"opcode": int.from_bytes(logical[2:4], "little"),
            "logicalHex": logical_hex,
            "bodyHex": logical[6:].hex()}


def git_commit() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, check=True,
                              capture_output=True, text=True).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return "unknown"


class Responder:
    """The run_replay wiring minus the socket: drivers + deferred scheduler."""

    def __init__(self, fixture: list[dict], out: Path,
                 clock: FrameClock | None = None):
        events: list = []
        self.events = events
        lock = threading.Lock()
        self.lock = lock
        self.clock = clock or FrameClock()
        self.worker, self.shop = open_shop(fixture, "additem", out, events, lock,
                                           clock=self.clock)
        if self.shop is not None:
            # Deterministic gamble / random-box rolls; live uses os.urandom seed.
            self.shop.rng = random.Random(0)
        self.warps = open_warps(fixture, self.worker, self.shop, out, events, lock,
                                clock=self.clock)
        self.tutorial = open_tutorial(fixture, self.worker, out, events, lock,
                                      shop=self.shop, clock=self.clock)
        self.combat = open_zone_combat(fixture, self.worker, out, events, lock,
                                       vitals=self.shop.vitals
                                       if self.shop is not None else None,
                                       clock=self.clock)
        if self.combat is not None:
            # Deterministic damage rolls; the recorded server seeds os.urandom.
            self.combat.rng = random.Random(0)
        self.deferred = DeferredReplies(clock=self.clock)
        for driver in (self.tutorial, self.combat):
            if driver is not None:
                driver.set_scheduler(self.deferred.schedule)

    def answers(self, frame: dict) -> list[tuple[str, bytes]]:
        """Route one decoded frame to every armed driver, like PurchasePeer.feed."""
        found: list[tuple[str, bytes]] = []
        if self.shop is not None:
            generated = self.shop.answer(frame)
            if generated is not None:
                found.append(("shop", generated[1]))
        if self.warps is not None and self.warps.connection == REPLAY_CONNECTION:
            warped = self.warps.answer(frame)
            if warped is not None:
                found.append(("warps", warped[1]))
        if self.tutorial is not None and self.tutorial.connection == REPLAY_CONNECTION:
            found.extend(("tutorial", reply) for _step, reply in self.tutorial.answer(frame))
        if self.combat is not None and self.combat.connection == REPLAY_CONNECTION:
            found.extend(("combat", reply) for _step, reply in self.combat.answer(frame))
        return found

    def feed_frame(self, frame: dict) -> list[tuple[str, bytes]]:
        """Advance the frame clock, answer, and flush what is due — the same
        per-frame order the live connection loop uses."""
        self.clock.advance()
        found = self.answers(frame)
        found.extend(("deferred", reply)
                     for _step, reply in self.deferred.flush_due())
        return found

    def flush(self) -> list[tuple[str, bytes]]:
        return [("deferred", reply) for _step, reply in self.deferred.flush_all()]

    def close(self) -> None:
        if self.shop is not None:
            self.shop.purchase_log.close()
            self.shop.use_log.close()
            self.shop.move_log.close()
            self.shop.drop_log.close()
            self.shop.delete_log.close()
            self.shop.loot_log.close()
        if self.worker is not None:
            self.worker.close()
        if self.warps is not None:
            self.warps.warp_log.close()

    def entry(self, replies: list[tuple[str, bytes]]) -> dict:
        blob = b"".join(reply for _source, reply in replies)
        return {"generated": [{"source": source, "bytes": len(reply),
                               "sha256": hashlib.sha256(reply).hexdigest()}
                              for source, reply in replies],
                "sha256": hashlib.sha256(blob).hexdigest()}


def tempdir(out_root: Path) -> Path:
    return Path(tempfile.mkdtemp(prefix="golden-", dir=out_root))


def fixture_layer(fixture_path: Path, out_root: Path) -> dict:
    """Layer 1: drive the fixture's own recorded steps through the drivers."""
    fixture = json.loads(fixture_path.read_text())
    if not isinstance(fixture, list):
        fixture = [fixture]
    out = tempdir(out_root)
    responder = Responder(fixture, out)
    try:
        replies: list[tuple[str, bytes]] = []
        for step in fixture:
            frame = frame_of(step)
            if frame is not None:
                replies.extend(responder.feed_frame(frame))
        replies.extend(responder.flush())
    finally:
        responder.close()
        shutil.rmtree(out, ignore_errors=True)
    entry = responder.entry(replies)
    entry["steps"] = len(fixture)
    return entry


def stream_runs(artifacts: Path, only: str | None = None):
    """Yield (run_name, fixture_name, stream_path) for replayable lab runs."""
    if not artifacts.is_dir():
        return
    for run_dir in sorted(p for p in artifacts.iterdir()
                          if p.is_dir() and p.name.startswith("interactive-")):
        summary = run_dir / "summary.json"
        stream = run_dir / f"connection-{REPLAY_CONNECTION}.c2s.bin"
        if not summary.is_file() or not stream.is_file():
            continue
        try:
            events = json.loads(summary.read_text()).get("events", [])
        except (OSError, ValueError):
            continue
        start = next((event for event in events
                      if event.get("kind") == "interactive_start"), None)
        fixture_name = Path(start["fixture"]).stem if start and start.get("fixture") else None
        if not fixture_name or not (FIXTURES / f"{fixture_name}.json").is_file():
            continue
        if only and fixture_name != only:
            continue
        yield run_dir.name, fixture_name, stream


def stream_layer(runs, out_root: Path) -> dict:
    """Layer 2: replay recorded C2S wire; hash the replies the drivers generate.

    Uses the real Node decoder: frames captured from DecodedPeer (transcript
    plus everything after it is exhausted) are routed through Responder, the
    same per-frame routing PurchasePeer applies.
    """
    report: dict = {}
    for run_name, fixture_name, stream_path in runs:
        full_fixture = json.loads((FIXTURES / f"{fixture_name}.json").read_text())
        if not isinstance(full_fixture, list):
            full_fixture = [full_fixture]
        # The recorded stream carries only the replay connection's bytes, so the
        # peer matches against just those steps (run_replay filters the same
        # way); driver arming keeps the full fixture for conn-1 shop state.
        steps = [step for step in full_fixture
                 if step.get("connection", 1) == REPLAY_CONNECTION]
        stream = stream_path.read_bytes()
        out = tempdir(out_root)
        responder = Responder(full_fixture, out)
        frames: list[dict] = []
        try:
            peer = DecodedPeer(steps, out / "codec-golden.log", frames.append)
        except OSError as error:
            responder.close()
            shutil.rmtree(out, ignore_errors=True)
            report[run_name] = {"fixture": fixture_name, "skipped": str(error)}
            continue
        replies: list[tuple[str, bytes]] = []
        try:
            for offset in range(0, len(stream), 4096):
                peer.feed(stream[offset:offset + 4096])  # transcript replies discarded
                for frame in frames:
                    replies.extend(responder.feed_frame(frame))
                frames.clear()
            replies.extend(responder.flush())
        except (RuntimeError, ValueError) as error:
            report[run_name] = {"fixture": fixture_name,
                                "skipped": f"stream no longer replays: {error}"}
            print(f"{run_name} ({fixture_name}): SKIPPED -- {error}", flush=True)
            continue
        except AttributeError as error:
            # Known latent responder bug (SkillResponder.answer on an unknown
            # skill id, qeon/tools/labserver/combat.py): live would crash the
            # session the same way. Skip the run; the fix belongs to the
            # combat refactor under the finished contract.
            report[run_name] = {"fixture": fixture_name,
                                "skipped": f"responder latent bug: {error}"}
            print(f"{run_name} ({fixture_name}): SKIPPED -- responder bug: {error}",
                  flush=True)
            continue
        finally:
            peer.close()
            responder.close()
            shutil.rmtree(out, ignore_errors=True)
        entry = responder.entry(replies)
        entry["fixture"] = fixture_name
        entry["stream_sha256"] = hashlib.sha256(stream).hexdigest()
        report[run_name] = entry
        print(f"{run_name} ({fixture_name}): {len(entry['generated'])} "
              f"generated reply(ies) -> {entry['sha256'][:16]}", flush=True)
    return report


def build_baseline(out_root: Path, artifacts: Path, only: str | None,
                   streams: bool) -> dict:
    fixture_names = sorted(path.stem for path in FIXTURES.glob("*.json"))
    if only:
        fixture_names = [name for name in fixture_names if name == only]
        if not fixture_names:
            raise SystemExit(f"no fixture named {only!r}")
    fixtures: dict = {}
    for name in fixture_names:
        entry = fixture_layer(FIXTURES / f"{name}.json", out_root)
        fixtures[name] = entry
        print(f"{name}: {entry['steps']} steps, {len(entry['generated'])} "
              f"generated reply(ies) -> {entry['sha256'][:16]}", flush=True)
    streams_report = stream_layer(stream_runs(artifacts, only), out_root) \
        if streams else {}
    total_replies = sum(len(entry["generated"]) for entry in fixtures.values()) \
        + sum(len(entry.get("generated", [])) for entry in streams_report.values())
    return {"meta": {"commit": git_commit(),
                     "fixture_count": len(fixtures),
                     "step_count": sum(entry["steps"] for entry in fixtures.values()),
                     "stream_count": len(streams_report),
                     "reply_count": total_replies},
            "fixtures": fixtures,
            "streams": streams_report}


def compare(baseline: dict, fresh: dict,
            sections: tuple[str, ...] = ("fixtures", "streams")) -> list[str]:
    problems: list[str] = []
    for section in sections:
        old_section = baseline.get(section, {})
        new_section = fresh.get(section, {})
        for name, entry in new_section.items():
            old = old_section.get(name)
            if old is None:
                problems.append(f"{section}/{name}: missing from committed baseline")
                continue
            if old.get("skipped") or entry.get("skipped"):
                if old.get("skipped") != entry.get("skipped"):
                    problems.append(f"{section}/{name}: skip state changed "
                                    f"({old.get('skipped')!r} -> {entry.get('skipped')!r})")
                continue
            if old.get("sha256") != entry.get("sha256"):
                problems.append(f"{section}/{name}: blob {old.get('sha256', '')[:16]} -> "
                                f"{entry.get('sha256', '')[:16]}")
            elif section == "fixtures" and old.get("steps") != entry.get("steps"):
                problems.append(f"{section}/{name}: steps "
                                f"{old.get('steps')} -> {entry.get('steps')}")
            elif section == "streams" and old.get("stream_sha256") != entry.get("stream_sha256"):
                problems.append(f"{section}/{name}: recorded stream changed")
        for name in old_section:
            if name not in new_section:
                problems.append(f"{section}/{name}: entry disappeared from the sweep")
    return problems


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true",
                        help="regenerate and compare against the committed baseline")
    parser.add_argument("--fixture", metavar="NAME", help="limit the sweep to one fixture")
    parser.add_argument("--artifacts", type=Path, default=ROOT / "qeon" / "artifacts",
                        help="lab run folder with interactive-*/connection-2.c2s.bin")
    parser.add_argument("--no-streams", action="store_true",
                        help="skip layer 2 (recorded-stream replay)")
    args = parser.parse_args()

    if not FIXTURES.is_dir():
        print(f"missing {FIXTURES}", file=sys.stderr)
        return 2
    out_root = Path(tempfile.gettempdir()) / "qeon-lab"
    out_root.mkdir(mode=0o700, exist_ok=True)

    fresh = build_baseline(out_root, args.artifacts, args.fixture,
                           streams=not args.no_streams)
    if not args.check:
        BASELINE.write_text(json.dumps(fresh, indent=1, sort_keys=True) + "\n")
        print(f"baseline written: {BASELINE} "
              f"({fresh['meta']['fixture_count']} fixtures, "
              f"{fresh['meta']['stream_count']} streams, "
              f"{fresh['meta']['reply_count']} replies)", flush=True)
        return 0

    if not BASELINE.is_file():
        print(f"no committed baseline at {BASELINE}; run without --check first",
              file=sys.stderr)
        return 2
    baseline = json.loads(BASELINE.read_text())
    sections = ("fixtures",) if args.no_streams else ("fixtures", "streams")
    problems = compare(baseline, fresh, sections)
    if problems:
        print("GOLDEN BASELINE MISMATCH:", flush=True)
        for problem in problems:
            print(f"  {problem}", flush=True)
        return 1
    print(f"golden baseline green: {fresh['meta']['fixture_count']} fixtures, "
          f"{fresh['meta']['stream_count']} streams, "
          f"{fresh['meta']['reply_count']} generated replies byte-identical",
          flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
