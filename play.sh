#!/usr/bin/env bash
# Double-click launcher (Linux). See apps/play.py for what it checks.
set -e
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
exec python3 -B apps/play.py "$@"
