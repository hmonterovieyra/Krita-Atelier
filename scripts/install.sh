#!/usr/bin/env bash
# Install Krita Atelier into Krita's Python plugin folder (as symlinks, so edits apply on restart)
# and enable it in kritarc. `--uninstall` removes the symlinks and disables the plugin.
set -euo pipefail

repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
pykrita="${KRITA_PYKRITA_DIR:-$HOME/.local/share/krita/pykrita}"
kritarc="${KRITA_RC:-$HOME/.config/kritarc}"

usage() {
  cat <<'EOF'
Usage: scripts/install.sh [--uninstall | --help]

  no option    link the plugin into Krita and enable it in kritarc
  --uninstall  remove the links and disable the plugin in kritarc
  --help       show this help
EOF
}

case "${1:-}" in
  --help | -h)
    usage
    exit 0
    ;;
  --uninstall)
    uninstall=1
    ;;
  "")
    uninstall=0
    ;;
  *)
    echo "krita-atelier: unknown option '$1'" >&2
    usage >&2
    exit 2
    ;;
esac

if [[ "$uninstall" == 1 ]]; then
  rm -f "$pykrita/krita_atelier" "$pykrita/krita_atelier.desktop"
  if [[ -f "$kritarc" ]] && grep -q '^enable_krita_atelier=' "$kritarc"; then
    sed -i 's/^enable_krita_atelier=.*/enable_krita_atelier=false/' "$kritarc"
  fi
  echo "Krita Atelier uninstalled from $pykrita. Restart Krita."
  exit 0
fi

mkdir -p "$pykrita"
ln -sfn "$repo/krita_atelier" "$pykrita/krita_atelier"
ln -sfn "$repo/krita_atelier.desktop" "$pykrita/krita_atelier.desktop"

touch "$kritarc"
if grep -q '^enable_krita_atelier=' "$kritarc"; then
  sed -i 's/^enable_krita_atelier=.*/enable_krita_atelier=true/' "$kritarc"
elif grep -q '^\[python\]' "$kritarc"; then
  sed -i '/^\[python\]/a enable_krita_atelier=true' "$kritarc"
else
  printf '\n[python]\nenable_krita_atelier=true\n' >> "$kritarc"
fi

echo "Krita Atelier installed in $pykrita. Restart Krita, then open Settings > Dockers > Krita Atelier."
