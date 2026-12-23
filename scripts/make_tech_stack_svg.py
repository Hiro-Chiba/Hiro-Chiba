#!/usr/bin/env python3
"""Build the technology list, set in the same lettering as the hero."""

from __future__ import annotations

import re
import time
import urllib.request

from lettering import draw, measure
from panel import (
    BODY_BOTTOM,
    BODY_TOP,
    CAP,
    INK,
    MARGIN,
    META,
    MUTED,
    NAME,
    RIGHT,
    RULE,
    frame,
    heading,
)
from profile_art_config import load_config, project_path

ICON_URL = "https://cdn.jsdelivr.net/npm/simple-icons@{version}/icons/{slug}.svg"
SIMPLE_ICONS_VERSION = "16.28.0"
# Simple Icons dropped the AWS mark in later releases.
ICON_VERSIONS = {"amazonwebservices": "14.15.0"}
ICON_FETCH_ATTEMPTS = 3

ACCENT = "#2F81FF"
ITEMS_X = 220
LOOP = 15.0

# Icons are sized by the area of their drawing, since wide marks look small when
# they are fitted to the same square. The rest fill the whole 24 unit box.
ICON_SIZE, ICON_SLOT = 22, 28
DRAWN_AREA = {
    "tailwindcss": (0, 4.8, 24, 19.2),
    "php": (0, 5.69, 24, 18.31),
    "mysql": (14.2, 3.9, 24, 13.5),
    "amazonwebservices": (0, 4.82, 24, 19.18),
    "docker": (0, 3.39, 24, 20.61),
}

ROWS = (
    (
        "Web",
        (
            ("TypeScript", "typescript"),
            ("JavaScript", "javascript"),
            ("React", "react"),
            ("Next.js", "nextdotjs"),
            ("Tailwind CSS", "tailwindcss"),
        ),
    ),
    (
        "Server",
        (
            ("PHP", "php"),
            ("Laravel", "laravel"),
            ("PostgreSQL", "postgresql"),
            ("MySQL", "mysql"),
        ),
    ),
    (
        "Delivery",
        (
            ("AWS", "amazonwebservices"),
            ("Docker", "docker"),
            ("GitHub Actions", "githubactions"),
            ("Git", "git"),
        ),
    ),
    ("CLI, analysis", (("Rust", "rust"), ("Python", "python"))),
)


def fetch_icon_path(slug: str) -> str:
    version = ICON_VERSIONS.get(slug, SIMPLE_ICONS_VERSION)
    request = urllib.request.Request(
        ICON_URL.format(version=version, slug=slug),
        headers={"User-Agent": "profile-art-generator/1.0"},
    )
    for attempt in range(ICON_FETCH_ATTEMPTS):
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                svg = response.read().decode("utf-8")
            break
        except OSError:
            if attempt == ICON_FETCH_ATTEMPTS - 1:
                raise
            time.sleep(0.5 * 2**attempt)
    match = re.search(r'<path d="([^"]+)"', svg)
    if not match:
        raise ValueError(f"Simple Icons path not found for {slug}")
    path = match.group(1)
    if slug == "mysql":
        # Keep the dolphin. The wordmark under it is unreadable at this size.
        parts = re.findall(r"[Mm][^Zz]*[Zz]", path)
        # Its start is relative to the wordmark, so it is given in absolute terms.
        dolphin = re.sub(r"^m[^a-z]+", "M23.224 11.311", parts[-1])
        path = parts[0] + dolphin
    return path


def icon(slug: str, x: float, middle: float, order: int, count: int) -> str:
    """An icon that turns blue for a moment, one after another."""
    left, top, right, bottom = DRAWN_AREA.get(slug, (0, 0, 24, 24))
    width, height = right - left, bottom - top
    scale = min(ICON_SIZE / (width * height) ** 0.5, ICON_SLOT / width)
    icon_x = x + ICON_SLOT / 2 - (left + width / 2) * scale
    icon_y = middle - (top + height / 2) * scale
    hit = 0.05 + 0.8 * order / count
    return (
        f'<path transform="translate({icon_x:.1f} {icon_y:.1f}) scale({scale:.4f})" '
        f'fill="{INK}" d="{fetch_icon_path(slug)}">'
        f'<animate attributeName="fill" '
        f'values="{INK};{INK};{ACCENT};{INK};{INK}" '
        f'keyTimes="0;{hit:.4f};{hit + 0.005:.4f};{hit + 0.09:.4f};1" '
        f'dur="{LOOP:g}s" repeatCount="indefinite"/></path>'
    )


def column_positions() -> list[float]:
    """Share one set of columns across rows, reaching the right edge."""
    columns = max(len(items) for _, items in ROWS)
    widths = [
        max(
            ICON_SLOT + 10 + measure(items[column][0], NAME)
            for _, items in ROWS
            if column < len(items)
        )
        for column in range(columns)
    ]
    gap = (RIGHT - ITEMS_X - sum(widths)) / (columns - 1)
    if gap < 12:
        raise ValueError("The technologies do not fit in one row")
    return [ITEMS_X + sum(widths[:i]) + gap * i for i in range(columns)]


def main() -> None:
    config = load_config(required={"tech_stack_output"})
    count = sum(len(items) for _, items in ROWS)
    positions = column_positions()
    # The first capitals touch the top of the body, and the last baseline its bottom.
    first = BODY_TOP + NAME * CAP
    step = (BODY_BOTTOM - first) / (len(ROWS) - 1)
    parts = [heading("Stack", f"{count} languages, frameworks, and tools")]
    order = 0
    for index, (label, items) in enumerate(ROWS):
        baseline = first + index * step
        middle = baseline - NAME * CAP / 2
        if index:
            rule_y = middle - step / 2
            parts.append(f'<path d="M{MARGIN} {rule_y:.1f}H{RIGHT}" stroke="{RULE}"/>')
        parts.append(draw(label, MARGIN, baseline, META, MUTED))
        for (name, slug), x in zip(items, positions):
            parts.append(icon(slug, x, middle, order, count))
            parts.append(draw(name, x + ICON_SLOT + 10, baseline, NAME, INK))
            order += 1
    names = ", ".join(name for _, items in ROWS for name, _ in items)
    output = project_path(str(config["tech_stack_output"]))
    output.write_text(frame("Technologies I use", names, "".join(parts)), "utf-8")
    print(f"wrote {output} ({output.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
