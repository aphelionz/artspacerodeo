#!/usr/bin/env python3
"""Find open calls, residencies, grants and juried shows for visual artists.

Writes data/opportunities.json (machine-readable) and data/opportunities.md
(a digest sorted by deadline). Neither is published on artspacerodeo.com:
build.py only reads exhibitions.json and schools.json.

Run on its own (python3 scrapers/opportunities/run.py) or as the last step
of scrapers/run_all.py. If every source fails, the previous files are kept.
"""

from __future__ import annotations

import json
import sys
from datetime import date
from urllib.parse import urlsplit
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from scrapers.base import write_json  # noqa: E402
from scrapers.opportunities.artsake import ArtSakeScraper  # noqa: E402

DATA_DIR = Path(__file__).parent.parent.parent / "data"
SOURCES = [ArtSakeScraper()]

# Keep only calls whose text mentions visual work (painting, prints, juried
# shows, public art, "all disciplines"...). Dance, theater, writing and music
# calls, and roundup items such as surveys, are dropped.
VISUAL = "visual"


def run_sources() -> tuple[list[dict], list[str]]:
    items, failed = [], []
    for src in SOURCES:
        try:
            found = src.scrape()
            print(f"  [{src.school_id}] found {len(found)} opportunities")
            items.extend(found)
        except Exception as e:  # noqa: BLE001 - one bad source shouldn't stop the rest
            print(f"  [{src.school_id}] ERROR: {e}")
            failed.append(src.school_id)
    return items, failed


def select(items: list[dict], today: date) -> list[dict]:
    """Keep open, visual-art-relevant calls, one per link, soonest deadline first."""
    by_url: dict[str, dict] = {}
    for it in items:
        if it["deadline"] < today.isoformat():
            continue
        if VISUAL not in it["disciplines"] or "survey" in it["label"].lower():
            continue
        parts = urlsplit(it["url"])
        key = f"{parts.netloc.lower().removeprefix('www.')}{parts.path.rstrip('/')}"
        prev = by_url.get(key)
        # Same call repeats in several weekly roundups; keep the newest write-up.
        if prev is None or it["posted"] > prev["posted"]:
            by_url[key] = it
    return sorted(by_url.values(), key=lambda x: (x["deadline"], x["label"]))


def to_markdown(items: list[dict], today: date) -> str:
    lines = [
        f"# Open calls for visual artists, as of {today:%B %-d, %Y}",
        "",
        f"{len(items)} open calls, soonest deadline first. ★ = mentions New England.",
        "Source: Mass Cultural Council ArtSake roundups.",
        "",
    ]
    for it in items:
        star = "★ " if it["new_england"] else ""
        when = date.fromisoformat(it["deadline"]).strftime("%b %-d")
        fee = f" · {it['fee']}" if it["fee"] else ""
        desc = it["description"]
        if len(desc) > 280:
            desc = desc[:277].rsplit(" ", 1)[0] + "…"
        lines.append(f"- **{when}** · {star}[{it['label']}]({it['url']}){fee}  ")
        lines.append(f"  {desc}")
    lines.append("")
    return "\n".join(lines)


def main() -> None:
    print("\nScraping artist opportunities...\n")
    today = date.today()
    items, failed = run_sources()
    if not items and failed:
        print("  All opportunity sources failed; keeping the previous files.")
        return
    if not items:
        print("  No opportunities parsed; keeping the previous files. Check the ArtSake markup.")
        return
    chosen = select(items, today)

    write_json(DATA_DIR / "opportunities.json", chosen)
    (DATA_DIR / "opportunities.md").write_text(to_markdown(chosen, today))
    print(f"\n  {len(chosen)} open visual-art opportunities → data/opportunities.md")


if __name__ == "__main__":
    main()
