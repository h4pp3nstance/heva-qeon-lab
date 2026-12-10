#!/usr/bin/env bash
# Keep archived-client execution on private loopback with project-local writes.
set -euo pipefail
# Repository root by marker walk-up (apps/ is one level below the root).
base="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
while [ "$base" != "/" ] && ! { [ -f "$base/package.json" ] && { [ -d "$base/data/catalog" ]; }; do
  base="$(dirname -- "$base")"
done
wine="${QEON_WINE:-$HOME/.local/share/lutris/runners/wine/wine-GE-Proton8-26/bin/wine}"
work="$base/var/work"
artifacts="$base/var/artifacts"
mkdir -p "$work" "$artifacts"
if [ ! -d "$work/client" ]; then
  echo "client not found at $work/client; see docs/lab-readme.md" >&2
  exit 2
fi
exec bwrap --unshare-user --unshare-net --unshare-pid --die-with-parent --new-session \
  --ro-bind / / --bind "$work" "$work" \
  --bind "$artifacts" "$artifacts" \
  --proc /proc --dev /dev --tmpfs /tmp \
  --setenv QEON_ISOLATED 1 --setenv HOME "$work/home" \
  --setenv XDG_CACHE_HOME "$work/home/.cache" \
  --setenv XDG_CONFIG_HOME "$work/home/.config" \
  --setenv XDG_DATA_HOME "$work/home/.local/share" \
  /usr/bin/python3 -B "$base/tools/research/boot_probe.py" \
  --client "$work/client" --wine "$wine" \
  --prefix "$work/wineprefix" "$@"
