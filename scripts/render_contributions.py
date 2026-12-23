#!/usr/bin/env python3
"""Render the contribution calendar as one continuous strip of whole years."""

from __future__ import annotations

import argparse
import bisect
import datetime as dt
import json
import statistics
import time
import urllib.error
import urllib.request
from pathlib import Path

from lettering import draw, measure
from panel import (
    BODY_BOTTOM,
    BODY_TOP,
    CAP,
    COLUMNS,
    HEADING_Y,
    INK,
    MARGIN,
    MUTED,
    NAME,
    PITCH,
    PIXEL,
    RIGHT,
    SMALL,
    STRIP_HEIGHT,
    frame,
    heading,
    pixels,
)
from profile_art_config import DEFAULT_CONFIG, load_config, project_path

IDLE, UPCOMING = "#202832", "#12171E"
LEVELS = ("#12408C", "#1F66D6", "#4A97FF", "#8CC2FF")
# Years sit above the strip and months below it, filling the body exactly.
YEAR_Y, MONTH_Y = BODY_TOP + NAME * CAP, BODY_BOTTOM
STRIP_TOP = (YEAR_Y + MONTH_Y - SMALL * CAP - STRIP_HEIGHT) / 2
JST = dt.timezone(dt.timedelta(hours=9))


def fetch_calendar(user: str, years: list[int], attempts: int) -> dict[str, dict]:
    query = "&".join(f"y={year}" for year in years)
    request = urllib.request.Request(
        f"https://github-contributions-api.jogruber.de/v4/{user}?{query}",
        headers={"User-Agent": "profile-art-generator/1.0"},
    )
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(request, timeout=25) as response:
                days = json.load(response)["contributions"]
            break
        except (OSError, json.JSONDecodeError, KeyError) as error:
            if attempt == attempts - 1:
                raise RuntimeError(
                    f"Contribution request failed after {attempts} attempts"
                ) from error
            time.sleep(2**attempt)
    if not days:
        raise RuntimeError("Contribution request returned no days")
    return {day["date"]: day for day in days}


def level_limits(days: dict[str, dict]) -> list[float]:
    """Split the active days into quarters.

    GitHub's own levels scale with the busiest days, which leaves almost every
    other day in the lowest one.
    """
    active = [int(day["count"]) for day in days.values() if int(day["count"])]
    if len(active) < 2:
        return []
    return statistics.quantiles(active, n=len(LEVELS), method="inclusive")


def legend() -> str:
    """The key, set flush with the right edge of the strip."""
    step = PIXEL + 4
    parts = []
    x = float(RIGHT)
    for text, shades in (("More", LEVELS[::-1]), ("Less", ()), ("No activity", (IDLE,))):
        x -= measure(text, SMALL)
        parts.append(draw(text, x, HEADING_Y, SMALL, MUTED))
        x -= 6
        for shade in shades:
            x -= step
            parts.append(
                f'<rect x="{x + 2:.1f}" y="{HEADING_Y - 9.5:.1f}" width="{PIXEL}" height="{PIXEL}" '
                f'fill="{shade}"/>'
            )
        x -= 6 if text == "More" else 18
    return "".join(parts)


def render(days: dict[str, dict], years: list[int], today: dt.date) -> str:
    first, last = dt.date(years[0], 1, 1), dt.date(years[-1], 12, 31)
    start = first - dt.timedelta(days=(first.weekday() + 1) % 7)  # weeks open on Sunday
    if (last - start).days // 7 >= COLUMNS:
        raise ValueError(f"The strip holds {COLUMNS} weeks, which is two years")

    limits = level_limits(days)
    cells: dict[str, list[tuple[int, int]]] = {}
    labels = []
    for offset in range((last - first).days + 1):
        date = first + dt.timedelta(days=offset)
        week, weekday = divmod((date - start).days, 7)
        count = int(days.get(date.isoformat(), {}).get("count", 0))
        if date > today:
            shade = UPCOMING
        elif not count:
            shade = IDLE
        else:
            shade = LEVELS[bisect.bisect_left(limits, count)]
        cells.setdefault(shade, []).append((week, weekday))
        if date.day != 1:
            continue
        # A month is named over its first full week, but the strip starts flush left.
        column = week if weekday == 0 or date == first else week + 1
        x = MARGIN + column * PITCH
        labels.append(draw(date.strftime("%b"), x, MONTH_Y, SMALL, MUTED))
        if date.month == 1:
            labels.append(draw(str(date.year), x, YEAR_Y, NAME, INK, "display"))

    strip = "".join(pixels(group, shade, STRIP_TOP) for shade, group in cells.items())
    year = min(today.year, years[-1])
    total = sum(
        int(day["count"])
        for key, day in days.items()
        if key.startswith(f"{year}-") and key <= today.isoformat()
    )
    span = " and ".join(str(year) for year in years)
    return frame(
        f"GitHub contributions in {span}",
        "One square per day, brighter on busier days.",
        heading("Contributions", f"{total:,} in {year}")
        + strip
        + "".join(labels)
        + legend(),
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--out", type=Path)
    options = parser.parse_args()

    config = load_config(
        options.config,
        {
            "github_user",
            "contributions_output",
            "contribution_fetch_attempts",
            "contribution_years",
        },
    )
    years = [int(year) for year in config["contribution_years"]]
    days = fetch_calendar(
        config["github_user"], years, int(config["contribution_fetch_attempts"])
    )
    output = options.out or project_path(config["contributions_output"])
    output.parent.mkdir(parents=True, exist_ok=True)
    svg = render(days, years, dt.datetime.now(JST).date())
    output.write_text(svg, encoding="utf-8")
    print(f"wrote {output} ({len(days)} days)")


if __name__ == "__main__":
    main()
