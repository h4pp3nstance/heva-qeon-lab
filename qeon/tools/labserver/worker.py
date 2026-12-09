"""Persistent Node reply-worker subprocess for generated S2C frames (moved verbatim)."""

from __future__ import annotations

import json
import select
import subprocess
import threading
from pathlib import Path

from .constants import ROOT, WORKER_TIMEOUT
from .session import log

class PurchaseReplyWorker:
    """Persistent Node encoder for generated S2C replies (world_packets.cjs).

    Handles both generated reply kinds: qash-shop purchases (default) and
    item-use answers ("kind": "use": 0x50 effect + 0x16 subtype-3 blob).
    """

    def __init__(self, root: Path, log_path: Path):
        self.log = log_path.open("xb")
        self.lock = threading.Lock()
        self.worker = subprocess.Popen(
            ["node", str(root / "tools" / "world_packets.cjs"), "--reply-worker"],
            cwd=root, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=self.log, text=True, bufsize=1,
        )

    def _request(self, payload: dict) -> dict:
        with self.lock:
            self.worker.stdin.write(json.dumps(payload) + "\n")
            self.worker.stdin.flush()
            ready, _, _ = select.select([self.worker.stdout], [], [], WORKER_TIMEOUT)
            if not ready:
                raise RuntimeError("purchase worker did not reply in time")
            line = self.worker.stdout.readline()
            if not line:
                raise RuntimeError("purchase worker exited; inspect purchase-worker.log")
            result = json.loads(line)
        if not result.get("ok"):
            raise ValueError(result.get("error", "purchase worker rejected the request"))
        return result

    def warmup(self) -> None:
        self._request({"warmup": True})

    def build(self, options: dict) -> dict:
        result = self._request(options)
        if not result.get("ok"):
            # The worker reports failures as {"ok": false, "error": ...}; raise so
            # callers hit their existing handled-error path instead of a KeyError.
            raise RuntimeError(result.get("error", "reply worker rejected the request"))
        return {**result, "wire": bytes.fromhex(result["response_hex"])}

    def close(self) -> None:
        try:
            self.worker.stdin.close()
            self.worker.wait(timeout=5)
        except (subprocess.TimeoutExpired, ValueError):
            self.worker.kill()
            self.worker.wait(timeout=5)
        finally:
            self.worker.stdout.close()
            self.log.close()

def open_reply_worker(out: Path, events: list, lock: threading.Lock,
                      log_name: str = "reply-worker.log") -> PurchaseReplyWorker | None:
    """Start and warm the Node encoder without shop state.

    The tutorial driver builds its S2C 0x6c frames through the same worker the
    shop uses; runs that do not need the shop (no ``--shop``) still need this one
    when the fixture enters map 36.
    """
    try:
        worker = PurchaseReplyWorker(ROOT, out / log_name)
        worker.warmup()
    except (OSError, RuntimeError, ValueError) as error:
        log(events, lock, {"kind": "worker_unavailable", "error": str(error)})
        print(f"Reply worker unavailable ({error}); generated frames disabled.", flush=True)
        return None
    log(events, lock, {"kind": "worker_ready", "log": log_name})
    return worker
