#!/bin/sh
# Renders the identity kit (docs/assets/*.png) from the design tokens. Needs uv and rsvg-convert (brew install librsvg).
# Fonts: the variable Outfit and Plus Jakarta Sans from google/fonts (OFL), downloaded to a temporary folder.
set -eu
cd "$(dirname "$0")"
fonts=$(mktemp -d)
trap 'rm -rf "$fonts"' EXIT
base=https://github.com/google/fonts/raw/main/ofl
curl -fsSL -o "$fonts/Outfit.ttf" "$base/outfit/Outfit%5Bwght%5D.ttf"
curl -fsSL -o "$fonts/Jakarta.ttf" "$base/plusjakartasans/PlusJakartaSans%5Bwght%5D.ttf"
uv run --no-project --with fonttools==4.62.1 python build.py "$fonts" ../../docs/assets
