"""Shared measurements and parts, so every panel is built on the same grid."""

from __future__ import annotations

import html

from lettering import draw, measure

BACKGROUND, INK, MUTED, RULE = "#0D1117", "#F0F6FC", "#9AA4AF", "#262D36"
WIDTH, HEIGHT, MARGIN = 1200, 296, 48
RIGHT = WIDTH - MARGIN
CAP = 0.686  # height of a capital letter, as a share of the font size

# Type scale
TITLE, FIGURE, NAME, META, SMALL = 34, 28, 22, 18, 16

# Every panel has a heading, then a body that ends one margin from the bottom.
HEADING_Y = MARGIN + TITLE * CAP
BODY_TOP, BODY_BOTTOM = 104, HEIGHT - MARGIN

# The strip of pixels. Two calendar years span 105 weeks, one column each.
COLUMNS, ROWS, PIXEL = 105, 7, 8
PITCH = (WIDTH - 2 * MARGIN - PIXEL) / (COLUMNS - 1)
STRIP_HEIGHT = (ROWS - 1) * PITCH + PIXEL
# Under a strip come small labels, then large figures.
LABEL_Y = BODY_TOP + STRIP_HEIGHT + 31
FIGURE_Y = BODY_BOTTOM


def pixels(cells: list[tuple[int, int]], fill: str, top: float = BODY_TOP) -> str:
    """Fill the given (column, row) cells of a strip."""
    path = "".join(
        f"M{MARGIN + column * PITCH:.1f} {top + row * PITCH:.1f}"
        f"h{PIXEL}v{PIXEL}h-{PIXEL}z"
        for column, row in cells
    )
    return f'<path fill="{fill}" d="{path}"/>'


def heading(title: str, note: str) -> str:
    note_x = MARGIN + measure(title, TITLE, "display") + 16
    return draw(title, MARGIN, HEADING_Y, TITLE, INK, "display") + draw(
        note, note_x, HEADING_Y, META, MUTED
    )


def frame(title: str, description: str, body: str) -> str:
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}" viewBox="0 0 {WIDTH} {HEIGHT}" role="img" aria-labelledby="title desc">
<title id="title">{html.escape(title)}</title>
<desc id="desc">{html.escape(description)}</desc>
<rect width="{WIDTH}" height="{HEIGHT}" rx="12" fill="{BACKGROUND}"/>
{body}
</svg>
"""
