#!/usr/bin/env bash
# Start, stop or check the user-space Ollama server used by Krita Atelier.
# No sudo and no systemd: this is the same server the docker talks to at 127.0.0.1:11434.
#
# Usage: scripts/ollama.sh [start|stop|status]
set -euo pipefail

OLLAMA_BIN="${OLLAMA_BIN:-$HOME/.local/opt/ollama/bin/ollama}"
LOG="${ATELIER_OLLAMA_LOG:-/tmp/atelier-ollama.log}"
URL="${ATELIER_OLLAMA_URL:-http://127.0.0.1:11434}"

running() { curl -s -m 2 "$URL/api/version" >/dev/null 2>&1; }

status() {
  if running; then
    echo "ollama: running at $URL ($("$OLLAMA_BIN" --version 2>/dev/null | tail -1))"
  else
    echo "ollama: stopped (start it with: scripts/ollama.sh start)"
  fi
}

start() {
  [ -x "$OLLAMA_BIN" ] || { echo "ollama is not installed at $OLLAMA_BIN" >&2; exit 2; }
  if running; then status; return; fi
  nohup "$OLLAMA_BIN" serve >"$LOG" 2>&1 &
  for _ in $(seq 1 60); do
    if running; then status; return; fi
    sleep 1
  done
  echo "ollama did not start; see $LOG" >&2
  exit 1
}

stop() {
  if ! running; then echo "ollama: already stopped"; return; fi
  pgrep -f "$OLLAMA_BIN serve" | xargs -r kill
  for _ in $(seq 1 20); do
    if ! running; then echo "ollama: stopped"; return; fi
    sleep 0.5
  done
  echo "ollama is still running" >&2
  exit 1
}

case "${1:-start}" in
  start) start ;;
  stop) stop ;;
  status) status ;;
  *) echo "usage: $0 [start|stop|status]" >&2; exit 2 ;;
esac
