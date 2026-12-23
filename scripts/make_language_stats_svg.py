#!/usr/bin/env python3
"""Build the language panel, drawn as a grid of pixels."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from lettering import draw, measure
from panel import (
    BODY_TOP,
    COLUMNS,
    FIGURE,
    FIGURE_Y,
    HEADING_Y,
    INK,
    LABEL_Y,
    MARGIN,
    MUTED,
    PITCH,
    PIXEL,
    RIGHT,
    ROWS,
    SMALL,
    STRIP_HEIGHT,
    frame,
    heading,
    pixels,
)
from profile_art_config import DEFAULT_CONFIG, load_config, project_path

GRAPHQL_URL = "https://api.github.com/graphql"
FETCH_ATTEMPTS = 3
REPOSITORY_PAGE = 100

# Ordered from most to least used. The last shade is for everything else.
SHADES = ("#2F81FF", "#74ADFF", "#B5D3FF", "#F0F6FC", "#A9B4C0", "#6E7985", "#39424D")
SWATCH = 14
LIGHT_WIDTH, LIGHT_LOOP, LIGHT_PASS = 300, 9.0, 0.6
JST = timezone(timedelta(hours=9))

QUERY = """
query($login: String!, $page: Int!) {
  user(login: $login) {
    repositories(first: $page, ownerAffiliations: OWNER, isFork: false) {
      totalCount
      nodes {
        isPrivate
        languages(first: 12, orderBy: {field: SIZE, direction: DESC}) {
          edges { size node { name } }
        }
      }
    }
  }
}
"""


@dataclass(frozen=True)
class Language:
    name: str
    size: int
    share: float


@dataclass(frozen=True)
class Report:
    languages: list[Language]
    public: int
    private: int
    total: int
    stamp: str


def human_size(value: int) -> str:
    if value >= 1_000_000:
        return f"{value / 1_000_000:.2f} MB"
    if value >= 1_000:
        return f"{value / 1_000:.1f} kB"
    return f"{value} B"


def github_token() -> str:
    """A token with repo scope, so private repositories are counted too."""
    token = (os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or "").strip()
    if token:
        return token
    try:
        result = subprocess.run(
            ["gh", "auth", "token"], capture_output=True, text=True, check=True
        )
    except (OSError, subprocess.CalledProcessError) as error:
        raise RuntimeError(
            "A GitHub token is required. Set GITHUB_TOKEN or run 'gh auth login'."
        ) from error
    return result.stdout.strip()


def fetch_languages(user: str, token: str) -> tuple[dict[str, int], int, int]:
    request = urllib.request.Request(
        GRAPHQL_URL,
        data=json.dumps(
            {"query": QUERY, "variables": {"login": user, "page": REPOSITORY_PAGE}}
        ).encode("utf-8"),
        headers={
            "Authorization": f"bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "Hiro-Chiba profile SVG generator",
        },
    )
    payload = None
    for attempt in range(FETCH_ATTEMPTS):
        try:
            with urllib.request.urlopen(request, timeout=25) as response:
                payload = json.load(response)
            break
        except urllib.error.HTTPError as error:
            # A rejected token will be rejected again, so say so instead of retrying.
            detail = error.read().decode("utf-8", "replace").strip()[:200]
            raise RuntimeError(
                f"GitHub refused the request with HTTP {error.code}: {detail}. "
                "Check that the token in GITHUB_TOKEN is valid and has access to "
                "private repositories."
            ) from error
        except (TimeoutError, urllib.error.URLError, json.JSONDecodeError) as error:
            if attempt == FETCH_ATTEMPTS - 1:
                raise RuntimeError(
                    f"Language data request failed after {FETCH_ATTEMPTS} attempts"
                ) from error
            time.sleep(2**attempt)
    if payload is None:
        raise RuntimeError("Language data request returned no payload")
    if "errors" in payload:
        raise RuntimeError(f"Language data request returned errors: {payload['errors']}")

    repositories = payload["data"]["user"]["repositories"]
    nodes = repositories["nodes"]
    if len(nodes) < int(repositories["totalCount"]):
        raise RuntimeError(
            f"{repositories['totalCount']} repositories exceed the {REPOSITORY_PAGE} "
            "fetched in one page; the query needs pagination before it stays accurate"
        )
    sizes: dict[str, int] = {}
    private = 0
    for node in nodes:
        private += bool(node["isPrivate"])
        for edge in node["languages"]["edges"]:
            name = edge["node"]["name"]
            sizes[name] = sizes.get(name, 0) + int(edge["size"])
    return sizes, len(nodes) - private, private


def rank_languages(
    sizes: dict[str, int], excluded: set[str], top: int
) -> tuple[list[Language], int]:
    kept = {name: size for name, size in sizes.items() if name not in excluded}
    total = sum(kept.values())
    if not total:
        raise RuntimeError("No language data left after applying the exclusion list")
    ordered = sorted(kept.items(), key=lambda item: item[1], reverse=True)[:top]
    return [
        Language(name, size, size / total) for name, size in ordered
    ], total


def pixel_counts(shares: list[float]) -> list[int]:
    """Split the strip by share, giving leftover pixels to the largest remainders."""
    cells = COLUMNS * ROWS
    exact = [share * cells for share in shares]
    counts = [int(value) for value in exact]
    by_remainder = sorted(
        range(len(exact)), key=lambda i: exact[i] - counts[i], reverse=True
    )
    for index in by_remainder[: cells - sum(counts)]:
        counts[index] += 1
    return counts


def label_positions(entries: list[tuple[str, float]]) -> list[float]:
    """Space the labels evenly, from the left edge of the strip to the right edge."""
    widths = [
        max(
            SWATCH + measure(name, SMALL),
            measure(f"{share * 100:.1f}%", FIGURE, "display"),
        )
        for name, share in entries
    ]
    gap = (RIGHT - MARGIN - sum(widths)) / max(len(entries) - 1, 1)
    if gap < 0:
        raise ValueError("The language labels do not fit in one row")
    return [MARGIN + sum(widths[:i]) + gap * i for i in range(len(entries))]


def passing_light() -> str:
    """A soft light that crosses the strip, then rests before the next pass."""
    # The clip keeps the light on the pixels, so the gaps stay dark.
    squares = "".join(
        f"M{MARGIN + column * PITCH:.1f} {BODY_TOP + row * PITCH:.1f}"
        f"h{PIXEL}v{PIXEL}h-{PIXEL}z"
        for column in range(COLUMNS)
        for row in range(ROWS)
    )
    start, end = MARGIN - LIGHT_WIDTH, RIGHT
    return (
        "<style>@media (prefers-reduced-motion:reduce){.light{display:none}}</style>"
        f'<defs><clipPath id="strip"><path d="{squares}"/></clipPath>'
        '<linearGradient id="glow"><stop offset="0" stop-color="#FFF" stop-opacity="0"/>'
        '<stop offset=".5" stop-color="#FFF" stop-opacity=".6"/>'
        '<stop offset="1" stop-color="#FFF" stop-opacity="0"/></linearGradient></defs>'
        f'<g class="light" clip-path="url(#strip)"><rect x="{start}" y="{BODY_TOP}" '
        f'width="{LIGHT_WIDTH}" height="{STRIP_HEIGHT:.1f}" fill="url(#glow)">'
        f'<animate attributeName="x" values="{start};{end};{end}" '
        f'keyTimes="0;{LIGHT_PASS};1" dur="{LIGHT_LOOP:g}s" repeatCount="indefinite"/>'
        "</rect></g>"
    )


def render(report: Report) -> str:
    entries = [(language.name, language.share) for language in report.languages]
    rest = 1 - sum(share for _, share in entries)
    if rest > 0.0005:
        entries.append(("Other", rest))
    shades = [*SHADES[: len(report.languages)], SHADES[-1]]

    repositories = report.public + report.private
    note = f"{human_size(report.total)} of code across {repositories} repositories"
    updated = f"Updated {report.stamp}"
    parts = [
        heading("Languages", note),
        draw(updated, RIGHT - measure(updated, SMALL), HEADING_Y, SMALL, MUTED),
    ]
    first = 0
    for count, shade in zip(pixel_counts([share for _, share in entries]), shades):
        # Pixels fill column by column, so each language is one solid region.
        cells = [divmod(index, ROWS) for index in range(first, first + count)]
        parts.append(pixels(cells, shade))
        first += count
    parts.append(passing_light())

    for (name, share), shade, x in zip(entries, shades, label_positions(entries)):
        parts.append(
            f'<rect x="{x:.1f}" y="{LABEL_Y - 9.5:.1f}" width="{PIXEL}" '
            f'height="{PIXEL}" fill="{shade}"/>'
        )
        parts.append(draw(name, x + SWATCH, LABEL_Y, SMALL, MUTED))
        parts.append(
            draw(f"{share * 100:.1f}%", x, FIGURE_Y, FIGURE, INK, "display")
        )

    description = ", ".join(f"{name} {share * 100:.1f}%" for name, share in entries)
    return frame("Language usage", description, "".join(parts))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--out", type=Path)
    options = parser.parse_args()

    config = load_config(
        options.config,
        {"github_user", "language_stats_output", "language_stats"},
    )
    settings = config["language_stats"]
    sizes, public, private = fetch_languages(
        config["github_user"], github_token()
    )
    languages, total = rank_languages(
        sizes,
        set(settings.get("excluded", [])),
        int(settings.get("top", 6)),
    )
    report = Report(
        languages=languages,
        public=public,
        private=private,
        total=total,
        stamp=datetime.now(JST).strftime("%Y-%m-%d"),
    )
    output = options.out or project_path(str(config["language_stats_output"]))
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(render(report), encoding="utf-8")
    print(f"wrote {output} ({len(languages)} languages, {public + private} repos)")


if __name__ == "__main__":
    main()
