#!/usr/bin/env bash
# Keep archived-client execution on private loopback with project-local writes.
set -euo pipefail
base="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
wine="${QEON_WINE:-$HOME/.local/share/lutris/runners/wine/wine-GE-Proton8-26/bin/wine}"
mkdir -p "$base/work" "$base/artifacts"
if [ ! -d "$base/work/client" ]; then
  echo "client not found at $base/work/client; see qeon/README.md" >&2
  exit 2
fi
exec bwrap --unshare-user --unshare-net --unshare-pid --die-with-parent --new-session \
  --ro-bind / / --bind "$base/work" "$base/work" \
  --bind "$base/artifacts" "$base/artifacts" \
  --proc /proc --dev /dev --tmpfs /tmp \
  --setenv QEON_ISOLATED 1 --setenv HOME "$base/work/home" \
  --setenv XDG_CACHE_HOME "$base/work/home/.cache" \
  --setenv XDG_CONFIG_HOME "$base/work/home/.config" \
  --setenv XDG_DATA_HOME "$base/work/home/.local/share" \
  /usr/bin/python3 -B "$base/tools/boot_probe.py" \
  --client "$base/work/client" --wine "$wine" \
  --prefix "$base/work/wineprefix" "$@"
