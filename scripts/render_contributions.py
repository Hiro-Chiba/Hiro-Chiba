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
from profile_art_config import DEFAULT_CONFIG, load_config, project_path

BACKGROUND, INK, MUTED = "#0D1117", "#F0F6FC", "#9AA4AF"
IDLE, UPCOMING = "#202832", "#12171E"
LEVELS = ("#12408C", "#1F66D6", "#4A97FF", "#8CC2FF")
WIDTH, HEIGHT, MARGIN = 1200, 232, 48
PIXEL, GRID_TOP = 8, 100
YEAR_SIZE, TOTAL_SIZE, MONTH_SIZE = 34, 18, 15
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
    x = float(WIDTH - MARGIN)
    for text, shades in (("More", LEVELS[::-1]), ("Less", ()), ("No activity", (IDLE,))):
        x -= measure(text, MONTH_SIZE)
        parts.append(draw(text, x, 76, MONTH_SIZE, MUTED))
        x -= 6
        for shade in shades:
            x -= step
            parts.append(
                f'<rect x="{x + 2:.1f}" y="67" width="{PIXEL}" height="{PIXEL}" '
                f'fill="{shade}"/>'
            )
        x -= 6 if text == "More" else 18
    return "".join(parts)


def render(days: dict[str, dict], years: list[int], today: dt.date) -> str:
    first, last = dt.date(years[0], 1, 1), dt.date(years[-1], 12, 31)
    start = first - dt.timedelta(days=(first.weekday() + 1) % 7)  # weeks open on Sunday
    weeks = (last - start).days // 7 + 1
    pitch = (WIDTH - 2 * MARGIN - PIXEL) / (weeks - 1)

    limits = level_limits(days)
    squares: dict[str, list[str]] = {}
    labels = []
    for offset in range((last - first).days + 1):
        date = first + dt.timedelta(days=offset)
        week, weekday = divmod((date - start).days, 7)
        x = MARGIN + week * pitch
        y = GRID_TOP + weekday * pitch
        count = int(days.get(date.isoformat(), {}).get("count", 0))
        if date > today:
            shade = UPCOMING
        elif not count:
            shade = IDLE
        else:
            shade = LEVELS[bisect.bisect_left(limits, count)]
        squares.setdefault(shade, []).append(
            f"M{x:.1f} {y:.1f}h{PIXEL}v{PIXEL}h-{PIXEL}z"
        )
        if date.day != 1:
            continue
        # A month is named over its first full week, but the strip starts flush left.
        label_x = x if weekday == 0 or date == first else x + pitch
        labels.append(
            draw(date.strftime("%b"), label_x, GRID_TOP + 7 * pitch + 22, MONTH_SIZE, MUTED)
        )
        if date.month == 1:
            labels.append(draw(str(date.year), label_x, 76, YEAR_SIZE, INK, "display"))
            if date <= today:
                total = sum(
                    int(day["count"])
                    for key, day in days.items()
                    if key.startswith(f"{date.year}-") and key <= today.isoformat()
                )
                total_x = label_x + measure(str(date.year), YEAR_SIZE, "display") + 16
                labels.append(
                    draw(f"{total:,} contributions", total_x, 76, TOTAL_SIZE, MUTED)
                )

    grid = "".join(
        f'<path fill="{shade}" d="{"".join(path)}"/>' for shade, path in squares.items()
    )
    span = " and ".join(str(year) for year in years)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}" viewBox="0 0 {WIDTH} {HEIGHT}" role="img" aria-labelledby="title">
<title id="title">GitHub contributions in {span}</title>
<rect width="{WIDTH}" height="{HEIGHT}" rx="12" fill="{BACKGROUND}"/>
{grid}{"".join(labels)}{legend()}
</svg>
"""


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
