#!/usr/bin/env bash
# Run a Python module with Krita's scripting API, without the GUI, using kritarunner
# from the Krita AppImage.
#
# Usage: scripts/krita-headless.sh <module> [function]
#   The module is resolved from the repository root, Krita's pykrita folder and $KRITA_EXTRA_PATH.
#   kritarunner swallows stdout: modules should write their results to a file.
#   The AppImage only ships Qt's xcb platform, so Krita needs an X display. When Xvfb is installed
#   a hidden one is started for the run (no window or error dialog reaches the desktop); without it
#   the current $DISPLAY is used. ATELIER_VISIBLE=1 forces the current display.
set -euo pipefail

module="${1:?usage: krita-headless.sh <module> [function]}"
function="${2:-__main__}"
repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
appimage="${KRITA_APPIMAGE:-$(ls -1 "$HOME"/Applications/krita-*-x86_64.AppImage 2>/dev/null | sort -V | tail -1)}"
[ -x "$appimage" ] || { echo "Krita AppImage not found; set KRITA_APPIMAGE" >&2; exit 2; }

mount_log="$(mktemp)"
"$appimage" --appimage-mount >"$mount_log" 2>&1 &
mount_pid=$!
xvfb_pid=""
trap 'kill "$mount_pid" $xvfb_pid 2>/dev/null || true; rm -f "$mount_log"' EXIT
for _ in $(seq 1 50); do [ -s "$mount_log" ] && break; sleep 0.1; done
root="$(head -1 "$mount_log")"
[ -d "$root/usr" ] || { echo "could not mount $appimage" >&2; exit 2; }

display="${DISPLAY:-}"
if [ "${ATELIER_VISIBLE:-0}" != "1" ] && command -v Xvfb >/dev/null; then
  for n in $(seq 90 130); do
    [ -e "/tmp/.X11-unix/X$n" ] || [ -e "/tmp/.X$n-lock" ] && continue
    Xvfb ":$n" -screen 0 1920x1080x24 -nolisten tcp >/dev/null 2>&1 &
    xvfb_pid=$!
    for _ in $(seq 1 50); do [ -e "/tmp/.X11-unix/X$n" ] && break; sleep 0.1; done
    if kill -0 "$xvfb_pid" 2>/dev/null; then display=":$n"; break; fi
    xvfb_pid=""
  done
fi

# Krita's environment stays inside this command so it never leaks into other Python processes.
env \
  LD_LIBRARY_PATH="$root/usr/lib:$root/usr/lib/x86_64-linux-gnu" \
  DISPLAY="$display" \
  QT_QPA_PLATFORM=xcb \
  PYTHONHOME="$root/usr" \
  PYTHONPATH="$repo:${KRITA_EXTRA_PATH:+$KRITA_EXTRA_PATH:}$HOME/.local/share/krita/pykrita:$root/usr/lib/krita-python-libs:$root/usr/lib/python3.13" \
  "$root/usr/bin/kritarunner" -s "$module" -f "$function" >"${ATELIER_KRITA_LOG:-/dev/null}" 2>&1
