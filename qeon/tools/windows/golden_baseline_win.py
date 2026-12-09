"""Windows wrapper for the refactor gate (``golden_baseline.py``).

``golden_baseline.py`` replays captured C2S streams through the real Node codec
(``codec_peer.DecodedPeer``), which waits for each reply with ``select`` on a
pipe — impossible on Windows (WinError 10038). ``pipe_compat`` installs the
pipe wait from the outside, so the gate itself stays untouched.

    python qeon/tools/windows/golden_baseline_win.py --check
    python qeon/tools/windows/golden_baseline_win.py --check --no-streams

Same arguments and exit codes as the original; the byte contract it compares
comes from the committed ``qeon/tests/golden_baseline.json``.
"""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOLS = HERE.parent
sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(HERE))

import pipe_compat  # noqa: E402

if not pipe_compat.install():
    print("pipe_compat: tidak dipasang (POSIX?); jalur select asli dipakai.",
          file=sys.stderr)

import golden_baseline  # noqa: E402  (imported after the patch on purpose)

if __name__ == "__main__":
    raise SystemExit(golden_baseline.main())
