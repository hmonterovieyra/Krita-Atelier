#!/usr/bin/env bash
# Install Krita Atelier into Krita's Python plugin folder (as symlinks, so edits apply on restart)
# and enable it in kritarc.
set -euo pipefail

repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
pykrita="${KRITA_PYKRITA_DIR:-$HOME/.local/share/krita/pykrita}"
kritarc="${KRITA_RC:-$HOME/.config/kritarc}"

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
