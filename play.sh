#!/usr/bin/env bash
# Double-click launcher (Linux). See qeon/tools/play.py for what it checks.
set -e
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
exec python3 -B qeon/tools/play.py "$@"
