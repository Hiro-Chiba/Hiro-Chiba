#!/usr/bin/env python3
"""Build the hero: the ASCII portrait assembling itself character by character."""

from __future__ import annotations

import html
import random

from lettering import draw
from make_ascii_svg import read_rows
from profile_art_config import load_config, project_path

WIDTH, HEIGHT = 1200, 640
BACKGROUND, INK, MUTED, ACCENT = "#0D1117", "#F0F6FC", "#9AA4AF", "#2F81FF"
SCALE = 0.585
OFFSET_X, OFFSET_Y = 508, -14
ADVANCE = 0.602  # Menlo's advance width, which the source portrait was drawn with
GROUPS = 26
LOOP = 20.0
HOLD_END, ARRIVAL_START, ARRIVAL_END = 8.0, 9.0, 17.5
RAMP = " .,:;irsXA253hMHG#"
ROLE = ("Full-stack engineer who also", "builds terminal tools in Rust.")


def arrival_groups(rows) -> list[list[list[int]]]:
    """Assign each character an arrival group. Bright ones tend to arrive first."""
    # A fixed seed keeps the output reproducible, so CI can compare it.
    rng = random.Random(7)
    arrivals = []
    for row, (_, _, line) in enumerate(rows):
        for column, char in enumerate(line):
            if not char.isspace():
                weight = 1 + max(RAMP.find(char), 0)
                arrivals.append((rng.expovariate(weight), row, column))
    arrivals.sort()
    groups = [[[] for _ in rows] for _ in range(GROUPS)]
    for order, (_, row, column) in enumerate(arrivals):
        groups[order * GROUPS // len(arrivals)][row].append(column)
    return groups


def row_text(row, size: float, columns: list[int] | None = None) -> str:
    x, y, line = row
    if columns is not None:
        if not columns:
            return ""
        kept = set(columns)
        first, last = min(columns), max(columns)
        line = "".join(
            char if index in kept else "\u00a0"
            for index, char in enumerate(line[: last + 1])
        )[first:]
        x += first * size / SCALE * ADVANCE
    # textLength pins the grid, because the fallback monospace font differs by OS.
    length = len(line) * size * ADVANCE
    return (
        f'<text x="{OFFSET_X + x * SCALE:.1f}" y="{OFFSET_Y + y * SCALE:.1f}" '
        f'textLength="{length:.1f}">{html.escape(line)}</text>'
    )


def arrival_group(content: str, index: int) -> str:
    arrive = ARRIVAL_START + (ARRIVAL_END - ARRIVAL_START) * index / (GROUPS - 1)
    times = [0, HOLD_END, HOLD_END + 0.7, arrive, arrive + 0.05, arrive + 0.9, LOOP]
    keys = ";".join(f"{value / LOOP:.4f}" for value in times)
    timing = f'keyTimes="{keys}" dur="{LOOP:g}s" repeatCount="indefinite"'
    return (
        f'<g><animate attributeName="opacity" values="1;1;0;0;1;1;1" {timing}/>'
        f'<animate attributeName="fill" '
        f'values="{INK};{INK};{INK};{ACCENT};{ACCENT};{INK};{INK}" {timing}/>'
        f"{content}</g>"
    )


def main() -> None:
    config = load_config(
        required={"display_name", "portrait_source", "hero_output"}
    )
    _, source_size, rows = read_rows(project_path(config["portrait_source"]))
    size = source_size * SCALE
    still = "".join(row_text(row, size) for row in rows)
    motion = "".join(
        arrival_group(
            "".join(row_text(row, size, columns) for row, columns in zip(rows, group)),
            index,
        )
        for index, group in enumerate(arrival_groups(rows))
    )
    name = "".join(
        draw(line, 40, 270 + index * 152, 168, INK, "display")
        for index, line in enumerate(config["display_name"].split())
    )
    role = "".join(
        draw(line, 48, 500 + index * 42, 31, MUTED)
        for index, line in enumerate(ROLE)
    )
    title = html.escape(config["display_name"])
    description = " ".join(ROLE)
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}" viewBox="0 0 {WIDTH} {HEIGHT}" role="img" aria-labelledby="title desc">
<title id="title">{title}</title>
<desc id="desc">{html.escape(description)} An ASCII portrait assembles itself.</desc>
<style>
.portrait{{font-family:Menlo,ui-monospace,SFMono-Regular,Consolas,monospace;font-size:{size:.2f}px;white-space:pre}}
.still{{display:none}}
@media (prefers-reduced-motion:reduce){{.motion{{display:none}}.still{{display:inline}}}}
</style>
<rect width="{WIDTH}" height="{HEIGHT}" rx="12" fill="{BACKGROUND}"/>
<g class="portrait" fill="{INK}"><g opacity=".13">{still}</g><g class="still">{still}</g><g class="motion">{motion}</g></g>
{name}{role}
</svg>
"""
    output = project_path(config["hero_output"])
    output.write_text(svg, encoding="utf-8")
    print(f"wrote {output} ({output.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
