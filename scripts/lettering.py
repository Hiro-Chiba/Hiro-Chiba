"""Draw text as outlines, because GitHub blocks web fonts inside SVG images."""

from __future__ import annotations

import json
from functools import cache

from profile_art_config import PROJECT_ROOT

# Archivo (SIL Open Font License), exported once as glyph outlines.
SOURCE = PROJECT_ROOT / "assets" / "lettering.json"


@cache
def styles() -> dict:
    return json.loads(SOURCE.read_text(encoding="utf-8"))


def measure(text: str, size: float, style: str = "text") -> float:
    face = styles()[style]
    advance = sum(face["glyphs"][char][0] for char in text) / face["units"]
    return (advance + face["tracking"] * len(text)) * size


def draw(
    text: str, x: float, y: float, size: float, fill: str, style: str = "text"
) -> str:
    face = styles()[style]
    scale = size / face["units"]
    parts = []
    cursor = 0.0
    for char in text:
        advance, path = face["glyphs"][char]
        if path:
            parts.append(f'<path transform="translate({cursor:.0f})" d="{path}"/>')
        cursor += advance + face["tracking"] * face["units"]
    return (
        f'<g fill="{fill}" transform="translate({x:.1f} {y:.1f}) '
        f'scale({scale:.5f} {-scale:.5f})">{"".join(parts)}</g>'
    )
