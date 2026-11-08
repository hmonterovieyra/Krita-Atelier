#!/usr/bin/env bash
# Run a Python module with Krita's scripting API, without the GUI, using kritarunner
# from the Krita AppImage.
#
# Usage: scripts/krita-headless.sh <module> [function]
#   The module is resolved from the repository root, Krita's pykrita folder and $KRITA_EXTRA_PATH.
#   kritarunner swallows stdout: modules should write their results to a file.
set -euo pipefail

module="${1:?usage: krita-headless.sh <module> [function]}"
function="${2:-__main__}"
repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
appimage="${KRITA_APPIMAGE:-$(ls -1 "$HOME"/Applications/krita-*-x86_64.AppImage 2>/dev/null | sort -V | tail -1)}"
[ -x "$appimage" ] || { echo "Krita AppImage not found; set KRITA_APPIMAGE" >&2; exit 2; }

mount_log="$(mktemp)"
"$appimage" --appimage-mount >"$mount_log" 2>&1 &
mount_pid=$!
trap 'kill "$mount_pid" 2>/dev/null || true; rm -f "$mount_log"' EXIT
for _ in $(seq 1 50); do [ -s "$mount_log" ] && break; sleep 0.1; done
root="$(head -1 "$mount_log")"
[ -d "$root/usr" ] || { echo "could not mount $appimage" >&2; exit 2; }

# Krita's environment stays inside this command so it never leaks into other Python processes.
env \
  LD_LIBRARY_PATH="$root/usr/lib:$root/usr/lib/x86_64-linux-gnu" \
  QT_QPA_PLATFORM=xcb \
  PYTHONHOME="$root/usr" \
  PYTHONPATH="$repo:${KRITA_EXTRA_PATH:+$KRITA_EXTRA_PATH:}$HOME/.local/share/krita/pykrita:$root/usr/lib/krita-python-libs:$root/usr/lib/python3.13" \
  "$root/usr/bin/kritarunner" -s "$module" -f "$function" >/dev/null 2>&1
