"""Renders the visual identity assets (docs/assets/*.png) from the tokens of web/src/styles/tokens.css.

Text is converted to outlines, so the SVGs need no installed font. Run it with `./build.sh`.
Usage: build.py FONTS_DIR OUT_DIR  (FONTS_DIR holds Outfit.ttf and Jakarta.ttf, the variable Google fonts)
"""

import subprocess
import sys
from pathlib import Path

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

FONTS, OUT = Path(sys.argv[1]), Path(sys.argv[2])
OUT.mkdir(parents=True, exist_ok=True)

SAGE, BUTTER, PAPER, NIGHT = "#3E5A44", "#E8D58B", "#F3F0E8", "#18241A"
INK, SAGE_LIGHT, SURFACE, MUTED = "#1E2A20", "#7A9A6C", "#FBFAF6", "#56624F"
BOLT = "M21.35 14.55 16.95 20.85h2.8l-1.1 4.6 4.4-6.3h-2.8z"

_fonts: dict[tuple[str, int], TTFont] = {}


def font(name: str, weight: int) -> TTFont:
    if (name, weight) not in _fonts:
        _fonts[name, weight] = instantiateVariableFont(TTFont(FONTS / f"{name}.ttf"), {"wght": weight})
    return _fonts[name, weight]


def text(
    s: str, x: float, y: float, size: float, fill: str, family="Outfit", weight=800, spacing=-0.03
) -> tuple[str, float]:
    """Outlined text with its baseline at y; returns the SVG path and the advance width."""
    f = font(family, weight)
    glyphs, cmap, scale = f.getGlyphSet(), f.getBestCmap(), size / f["head"].unitsPerEm
    pen, cx = SVGPathPen(glyphs), x
    for ch in s:
        name = cmap[ord(ch)]
        glyphs[name].draw(TransformPen(pen, (scale, 0, 0, -scale, cx, y)))
        cx += glyphs[name].width * scale + spacing * size
    return f'<path d="{pen.getCommands()}" fill="{fill}"/>', cx - x - spacing * size


def mark(x=0, y=0, size=40, ring=SAGE, dot=BUTTER, bolt=SAGE, halo=0.5, halo_color=None) -> str:
    return (
        f'<g transform="translate({x} {y}) scale({size / 40})">'
        f'<circle cx="20" cy="20" r="18.6" fill="none" stroke="{halo_color or dot}" stroke-width="1" opacity="{halo}"/>'
        f'<circle cx="20" cy="20" r="14.5" fill="none" stroke="{ring}" stroke-width="4"/>'
        f'<circle cx="20" cy="20" r="7.2" fill="{dot}"/><path d="{BOLT}" fill="{bolt}" opacity=".85"/></g>'
    )


def wordmark(x, y, size, er, clair):
    a, w = text("er", x, y, size, er)
    b, w2 = text("clair", x + w, y, size, clair)
    return a + b, w + w2


def svg(w, h, body, bg=None, radius=0) -> str:
    rect = f'<rect width="{w}" height="{h}" rx="{radius}" fill="{bg}"/>' if bg else ""
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}">{rect}{body}</svg>'


def render(name: str, doc: str, width: int):
    tmp = OUT / f"{name}.svg"
    tmp.write_text(doc)
    subprocess.run(["rsvg-convert", "-w", str(width), "-o", str(OUT / f"{name}.png"), str(tmp)], check=True)
    tmp.unlink()


# Lockups ------------------------------------------------------------------------------------------------------
LIGHT = {
    "ring": SAGE,
    "dot": BUTTER,
    "bolt": SAGE,
    "halo": 0.35,
    "halo_color": SAGE,
}  # as in the invitation e-mail banner
ON_SAGE = {"ring": "#FFFFFF", "dot": BUTTER, "bolt": SAGE}  # on sage and night forest


def horizontal(er, clair, **mk):
    wm, w = wordmark(48, 29, 34, er, clair)
    return svg(48 + w + 4, 40, mark(**mk) + wm)


render("logo-mark", svg(40, 40, mark(**LIGHT)), 1024)
render("logo-mark-white", svg(40, 40, mark(**ON_SAGE)), 1024)
render("logo-mark-mono-sage", svg(40, 40, mark(ring=SAGE, dot=SAGE, bolt=SURFACE, halo=0.35)), 1024)
render("app-icon-sage", svg(40, 40, mark(6, 6, 28, **ON_SAGE), SAGE, 9), 1024)
render("app-icon-night", svg(40, 40, mark(6, 6, 28, **ON_SAGE), NIGHT, 9), 1024)
render(
    "app-icon-sage-square", svg(40, 40, mark(6, 6, 28, **ON_SAGE), SAGE), 1024
)  # full bleed, for stores that round it
# The default icons: the light tile of the login page. The sage and night-forest tiles follow.
render("app-icon", svg(40, 40, mark(6, 6, 28, **LIGHT), SURFACE, 9), 1024)
render("app-icon-square", svg(40, 40, mark(6, 6, 28, **LIGHT), SURFACE), 1024)
render("favicon-32", svg(40, 40, mark(6, 6, 28, **LIGHT), SURFACE, 9), 32)
render("favicon-180", svg(40, 40, mark(6, 6, 28, **LIGHT), SURFACE, 9), 180)
render("favicon-sage-32", svg(40, 40, mark(6, 6, 28, **ON_SAGE), SAGE, 9), 32)
render("favicon-sage-180", svg(40, 40, mark(6, 6, 28, **ON_SAGE), SAGE, 9), 180)

for name, er, clair in (("wordmark", INK, SAGE_LIGHT), ("wordmark-on-dark", BUTTER, "#FFFFFF")):
    wm, w = wordmark(0, 28, 34, er, clair)
    render(name, svg(w, 40, wm), 1600)

render("logo-horizontal", horizontal(INK, SAGE_LIGHT, **LIGHT), 1800)
render("logo-horizontal-on-dark", horizontal(BUTTER, "#FFFFFF", **ON_SAGE), 1800)


# Banners ------------------------------------------------------------------------------------------------------
def banner(w, h, bg, tagline, er, clair, mk, ink, fill=0.62):
    """The lockup of the invitation e-mail banner (scripts/mail-banner/banner.svg): mark, wordmark and tagline
    left-aligned on one block, centred in the canvas and scaled to `fill` of its width."""
    wm, ww = wordmark(100, 42, 46, er, clair)
    t, tw = text(tagline, 101, 72, 16, ink, "Jakarta", 500, 0)
    block = max(100 + ww, 101 + tw)
    s = min(w * fill / block, h * 0.6 / 80)  # a short tagline must not push the mark past the edges
    x, y = (w - block * s) / 2, (h - 80 * s) / 2
    return svg(w, h, f'<g transform="translate({x} {y}) scale({s})">{mark(0, 0, 80, **mk)}{wm}{t}</g>', bg)


TAG = "Shared in a flash."
render("banner", banner(1120, 320, "#FFFFFF", TAG, INK, SAGE_LIGHT, LIGHT, MUTED, 0.78), 2240)
render("banner-paper", banner(1600, 800, PAPER, TAG, INK, SAGE_LIGHT, LIGHT, MUTED), 1600)
render("banner-sage", banner(1600, 800, SAGE, TAG, BUTTER, "#FFFFFF", ON_SAGE, "#DCE6D2"), 1600)
render("banner-night", banner(1600, 800, NIGHT, TAG, BUTTER, "#FFFFFF", ON_SAGE, "#B3BEA9"), 1600)
render("social-card", banner(1200, 630, SAGE, TAG, BUTTER, "#FFFFFF", ON_SAGE, "#DCE6D2", 0.7), 1200)
render("github-banner", banner(1280, 340, SAGE, TAG, BUTTER, "#FFFFFF", ON_SAGE, "#DCE6D2", 0.84), 1280)

# Palette ------------------------------------------------------------------------------------------------------
SWATCHES = [
    ("Sage", SAGE, "Brand, top bar", "#FFFFFF"),
    ("Butter", BUTTER, "Accent, live", INK),
    ("Paper", PAPER, "Page background", INK),
    ("Night forest", NIGHT, "Dark surfaces", "#F2EFE5"),
    ("Ink", INK, "Text", "#F2EFE5"),
    ("Moss", SAGE_LIGHT, "Wordmark “clair”", INK),
    ("Surface", SURFACE, "Cards", INK),
    ("Muted", MUTED, "Secondary text", "#FFFFFF"),
    ("Line", "#DCD7C8", "Borders", INK),
    ("Pill", "#E3EAD6", "Tints, status", INK),
    ("Live", "#5E8A62", "Camera connected", "#FFFFFF"),
    ("Danger", "#A4452F", "Errors", "#FFFFFF"),
]
cols, cw, ch, pad = 4, 400, 300, 40
rows = -(-len(SWATCHES) // cols)
W, H = cols * cw + 2 * pad, 150 + rows * ch + pad
body = (
    text("erclair palette", pad, 80, 44, INK)[0]
    + text(
        "Sage and butter on paper. Plain CSS variables in tokens.css.", pad, 118, 18, MUTED, "Jakarta", 500, 0
    )[0]
)
for i, (name, hexv, role, fg) in enumerate(SWATCHES):
    x, y = pad + (i % cols) * cw, 150 + (i // cols) * ch
    body += f'<rect x="{x}" y="{y}" width="{cw - 20}" height="{ch - 20}" rx="18" fill="{hexv}" stroke="#C9C3B1" stroke-width="1"/>'
    body += text(name, x + 24, y + ch - 112, 30, fg)[0]
    body += text(hexv, x + 24, y + ch - 76, 20, fg, "Jakarta", 600, 0)[0]
    body += text(role, x + 24, y + ch - 48, 15, fg, "Jakarta", 500, 0)[0]
render("palette", svg(W, H, body, "#FFFFFF"), W)

# Typography ---------------------------------------------------------------------------------------------------
body = text("Typography", 40, 80, 44, INK)[0]
y = 160
for label, fam, wt, sample in (
    ("Outfit ExtraBold: headings and wordmark", "Outfit", 800, "Déclenchez. C'est déjà là."),
    ("Outfit Bold", "Outfit", 700, "Voir · Partager · Rapporter"),
    ("Plus Jakarta Sans Medium: text", "Jakarta", 500, "Every shot goes to the cloud as it is taken."),
    ("Plus Jakarta Sans Bold", "Jakarta", 700, "See it. Share it. Take it home."),
):
    body += text(label, 40, y, 16, SAGE_LIGHT, "Jakarta", 700, 0)[0]
    body += text(sample, 40, y + 64, 56, INK, fam, wt, -0.02 if fam == "Outfit" else 0)[0]
    y += 150
render("typography", svg(1400, y + 10, body, PAPER), 1400)
