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
from profile_art_config import DEFAULT_CONFIG, load_config, project_path

GRAPHQL_URL = "https://api.github.com/graphql"
FETCH_ATTEMPTS = 3
REPOSITORY_PAGE = 100

BACKGROUND, INK, MUTED = "#0D1117", "#F0F6FC", "#9AA4AF"
# Ordered from most to least used. The last shade is for everything else.
SHADES = ("#2F81FF", "#74ADFF", "#B5D3FF", "#F0F6FC", "#A9B4C0", "#6E7985", "#39424D")
WIDTH, HEIGHT, MARGIN = 1200, 372, 48
COLUMNS, ROWS, PITCH, PIXEL = 92, 12, 12, 9
GRID_TOP = 48
GRID_WIDTH = (COLUMNS - 1) * PITCH + PIXEL
NAME_SIZE, SHARE_SIZE, SWATCH = 20, 34, 22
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
    """Split the grid by share, giving leftover pixels to the largest remainders."""
    pixels = COLUMNS * ROWS
    exact = [share * pixels for share in shares]
    counts = [int(value) for value in exact]
    by_remainder = sorted(
        range(len(exact)), key=lambda i: exact[i] - counts[i], reverse=True
    )
    for index in by_remainder[: pixels - sum(counts)]:
        counts[index] += 1
    return counts


def label_positions(entries: list[tuple[str, float]]) -> list[float]:
    """Space the labels evenly, from the left edge of the grid to the right edge."""
    widths = [
        max(
            SWATCH + measure(name, NAME_SIZE),
            measure(f"{share * 100:.1f}%", SHARE_SIZE, "display"),
        )
        for name, share in entries
    ]
    gap = (GRID_WIDTH - sum(widths)) / max(len(entries) - 1, 1)
    if gap < 0:
        raise ValueError("The language labels do not fit in one row")
    return [MARGIN + sum(widths[:i]) + gap * i for i in range(len(entries))]


def render(report: Report) -> str:
    entries = [(language.name, language.share) for language in report.languages]
    rest = 1 - sum(share for _, share in entries)
    if rest > 0.0005:
        entries.append(("Other", rest))
    shades = [*SHADES[: len(report.languages)], SHADES[-1]]

    parts = []
    pixel = 0
    for count, shade in zip(pixel_counts([share for _, share in entries]), shades):
        # Pixels fill column by column, so each language is one solid region.
        squares = "".join(
            f"M{MARGIN + index // ROWS * PITCH} {GRID_TOP + index % ROWS * PITCH}"
            f"h{PIXEL}v{PIXEL}h-{PIXEL}z"
            for index in range(pixel, pixel + count)
        )
        parts.append(f'<path fill="{shade}" d="{squares}"/>')
        pixel += count

    label_y = GRID_TOP + ROWS * PITCH + 46
    for (name, share), shade, x in zip(entries, shades, label_positions(entries)):
        parts.append(
            f'<rect x="{x:.1f}" y="{label_y - 14}" width="13" height="13" fill="{shade}"/>'
        )
        parts.append(draw(name, x + SWATCH, label_y, NAME_SIZE, MUTED))
        parts.append(
            draw(f"{share * 100:.1f}%", x, label_y + 42, SHARE_SIZE, INK, "display")
        )

    repositories = report.public + report.private
    footer = (
        f"{human_size(report.total)} of code across {repositories} repositories, "
        f"updated {report.stamp}"
    )
    parts.append(draw(footer, MARGIN, HEIGHT - 34, 18, MUTED))
    description = ", ".join(f"{name} {share * 100:.1f}%" for name, share in entries)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}" viewBox="0 0 {WIDTH} {HEIGHT}" role="img" aria-labelledby="title desc">
<title id="title">Language usage</title>
<desc id="desc">{description}</desc>
<rect width="{WIDTH}" height="{HEIGHT}" rx="12" fill="{BACKGROUND}"/>
{"".join(parts)}
</svg>
"""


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
