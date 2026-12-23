#!/usr/bin/env python3
"""Build the technology list, set in the same lettering as the hero."""

from __future__ import annotations

import re
import time
import urllib.request

from lettering import draw, measure
from profile_art_config import load_config, project_path

ICON_URL = "https://cdn.jsdelivr.net/npm/simple-icons@{version}/icons/{slug}.svg"
SIMPLE_ICONS_VERSION = "16.28.0"
# Simple Icons dropped the AWS mark in later releases.
ICON_VERSIONS = {"amazonwebservices": "14.15.0"}
ICON_FETCH_ATTEMPTS = 3

BACKGROUND, INK, MUTED, RULE, ACCENT = (
    "#0D1117",
    "#F0F6FC",
    "#9AA4AF",
    "#262D36",
    "#2F81FF",
)
WIDTH, MARGIN, ITEMS_X = 1200, 48, 236
ROW_HEIGHT, TEXT_SIZE, ICON_SIZE, GAP = 92, 27, 26, 32
LOOP = 15.0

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
    return match.group(1)


def icon(slug: str, x: float, y: float, order: int, count: int) -> str:
    """An icon that turns blue for a moment, one after another."""
    hit = 0.05 + 0.8 * order / count
    return (
        f'<path transform="translate({x:.1f} {y:.1f}) scale({ICON_SIZE / 24:.4f})" '
        f'fill="{INK}" d="{fetch_icon_path(slug)}">'
        f'<animate class="hit" attributeName="fill" '
        f'values="{INK};{INK};{ACCENT};{INK};{INK}" '
        f'keyTimes="0;{hit:.4f};{hit + 0.005:.4f};{hit + 0.09:.4f};1" '
        f'dur="{LOOP:g}s" repeatCount="indefinite"/></path>'
    )


def main() -> None:
    config = load_config(required={"tech_stack_output"})
    count = sum(len(items) for _, items in ROWS)
    height = ROW_HEIGHT * len(ROWS) + 24
    parts = []
    order = 0
    for index, (label, items) in enumerate(ROWS):
        top = 12 + index * ROW_HEIGHT
        baseline = top + ROW_HEIGHT / 2 + 9
        if index:
            parts.append(
                f'<path d="M{MARGIN} {top}H{WIDTH - MARGIN}" stroke="{RULE}"/>'
            )
        parts.append(draw(label, MARGIN, baseline, 22, MUTED))
        x = float(ITEMS_X)
        for name, slug in items:
            parts.append(icon(slug, x, baseline - 22.5, order, count))
            x += ICON_SIZE + 11
            parts.append(draw(name, x, baseline, TEXT_SIZE, INK))
            x += measure(name, TEXT_SIZE) + GAP
            order += 1
        if x - GAP > WIDTH - MARGIN:
            raise ValueError(f"The {label} row is too wide")
    names = ", ".join(name for _, items in ROWS for name, _ in items)
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{height}" viewBox="0 0 {WIDTH} {height}" role="img" aria-labelledby="title desc">
<title id="title">Technologies I use</title>
<desc id="desc">{names}</desc>
<rect width="{WIDTH}" height="{height}" rx="12" fill="{BACKGROUND}"/>
{"".join(parts)}
</svg>
"""
    output = project_path(str(config["tech_stack_output"]))
    output.write_text(svg, encoding="utf-8")
    print(f"wrote {output} ({output.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
