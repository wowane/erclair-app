#!/bin/sh
# Renders the default invitation e-mail banners (web/public/mail-banner-<locale>.png) and the logos (mail-logo*.png), served as static files, from the SVGs here.
# Needs rsvg-convert (brew install librsvg).
set -eu
cd "$(dirname "$0")"
out=../../web/public

render() { # locale slogan
  sed "s|__SLOGAN__|$2|" banner.svg | rsvg-convert -w 1120 -h 320 -o "$out/mail-banner-$1.png"
}
render en "Shared in a flash."
render fr "Partagé en un éclair."

# The logo for the e-mail footer and for templates ({{logo}}, {{logo_wordmark}}): 2x, transparent, language-free.
rsvg-convert -w 96 -h 96 -o "$out/mail-logo.png" logo.svg
rsvg-convert -w 366 -h 120 -o "$out/mail-logo-wordmark.png" logo-wordmark.svg
