"""Scraper for Mass Cultural Council's ArtSake artist opportunity roundups.

ArtSake (artsake.massculturalcouncil.org) posts a roundup of calls,
residencies, grants and juried shows about once a week. Each roundup is a
WordPress post where every opportunity is one <p>: a bold label, a short
description, a "Learn more" link and a "Deadline: ..." line. Paragraphs
without a deadline are news or workshops, not opportunities, and are skipped.

The WordPress REST API returns the post HTML as JSON, which is steadier than
scraping the themed pages.
"""

from __future__ import annotations

import html
import re
from datetime import date, datetime, timedelta

from bs4 import BeautifulSoup

from scrapers.base import BaseScraper

import requests

# The WordPress API answers a plainly identified client; the browser-like
# headers the museum scrapers use get a 403 here.
USER_AGENT = "artspacerodeo-scraper (+https://artspacerodeo.com)"


API = "https://artsake.massculturalcouncil.org/wp-json/wp/v2/posts"
CALL_TO_ARTISTS = 37  # WordPress category id for "call to artists"
LOOKBACK_DAYS = 70    # roundups repeat open calls for weeks; ~10 weeks covers them

MONTH_DATE = re.compile(
    r"(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})",
    re.I,
)

# Discipline keywords, checked against label + description (lowercased).
DISCIPLINES = {
    "visual": [
        "visual art", "visual artist", "painting", "painter", "drawing", "print",
        "photograph", "sculpt", "ceramic", "juried", "exhibition", "exhibit",
        "call for art", "call to artists", "call for entry", "gallery", "mural",
        "public art", "artwork", "craft", "fiber", "mixed media", "illustrat",
        "studio", "any medium", "all media", "all disciplines", "visual",
        "artist-in-residence", "artist residency", "residency program", "artist fellowship",
    ],
    "film": ["film", "video", "media-maker", "cinemat", "animat"],
    "writing": ["writer", "writing", "poet", "poetry", "playwright", "fiction", "literary"],
    "performing": ["dance", "dancer", "choreograph", "theater", "theatre", "dramatist", "actor"],
    "music": ["music", "composer", "songwrit", "musician", "lyricist"],
}

NEW_ENGLAND = [
    "massachusetts", " ma ", " ma,", "boston", "gloucester", "cape ann", "rockport",
    "salem", "cape cod", "provincetown", "new bedford", "worcester", "lowell",
    "new england", "maine", "new hampshire", " nh", "vermont", " vt", "rhode island",
    "connecticut",
]


MONTH_DAY = re.compile(
    r"(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\.?\s+(\d{1,2})(?:st|nd|rd|th)?\b",
    re.I,
)

# The deadline sits on its own line after a <br>: "Deadline: January 4, 2027",
# sometimes "Extended: ..." or "Deadline (Eligibility Review): ...".
# Some lines lead with a qualifier: "Proposal Deadline: ...", "Phase 1
# Application Deadline (Eligibility Review): ...".
DEADLINE_LINE = re.compile(
    r"^\s*(?:[A-Za-z0-9 ]{0,40}\b)?(?:Deadline|Extended)\b[^:\n]{0,40}?:?\s*(.+)$", re.I
)


def parse_deadline(text: str, posted: str) -> str | None:
    """First date in the deadline text, as YYYY-MM-DD.

    A date with no year takes the year of the post, or the next year when
    that would put it before the post (a December roundup listing "Jan 5").
    """
    m = MONTH_DATE.search(text)
    if m:
        month, day, year = m.groups()
    else:
        m = MONTH_DAY.search(text)
        if not m:
            return None
        month, day = m.groups()
        year = posted[:4]
    try:
        d = datetime.strptime(f"{month[:3]} {day} {year}", "%b %d %Y").date()
    except ValueError:
        return None
    if not MONTH_DATE.search(text) and d.isoformat() < posted:
        d = d.replace(year=d.year + 1)
    return d.isoformat()


def unwrap_link(url: str) -> str:
    """Undo Proofpoint urldefense wrapping: https://urldefense.com/v3/__URL__;..."""
    m = re.match(r"https?://urldefense\.com/v3/__(.+?)__;", url)
    if not m:
        return url
    inner = m.group(1)
    # urldefense collapses "https://" to "https:/" in some links
    return re.sub(r"^(https?):/(?!/)", r"\1://", inner)


def tag_disciplines(text: str) -> list[str]:
    t = text.lower()
    return [name for name, words in DISCIPLINES.items() if any(w in t for w in words)]


def is_new_england(text: str) -> bool:
    t = f" {text.lower()} "
    return any(w in t for w in NEW_ENGLAND)


def fee_text(text: str) -> str | None:
    if re.search(r"\bno (?:entry |application )?fee\b|\bfree to (?:apply|enter)\b", text, re.I):
        return "No fee"
    m = re.search(r"\bfees?\b[^.$]{0,40}\$\s?(\d[\d,]*(?:\.\d\d)?)", text, re.I)
    if m:
        return f"${m.group(1).removesuffix('.00')} fee"
    return None


def parse_post(post_html: str, source_url: str, posted: str) -> list[dict]:
    """Turn one roundup post into opportunity dicts."""
    soup = BeautifulSoup(post_html, "lxml")
    out = []
    for p in soup.find_all("p"):
        label_el = p.find("strong")
        for br in p.find_all("br"):
            br.replace_with("\n")
        lines = p.get_text(" ", strip=False).split("\n")
        dl = next((DEADLINE_LINE.match(ln) for ln in lines[1:] if DEADLINE_LINE.match(ln)), None)
        if not label_el or not dl:
            continue
        deadline_raw = " ".join(dl.group(1).split())
        deadline = parse_deadline(deadline_raw, posted)
        if not deadline:
            continue
        label = " ".join(label_el.get_text(" ", strip=True).split()).rstrip(":")
        body = " ".join(lines[0].split())
        body = body[len(label):].strip() if body.startswith(label) else body
        body = re.sub(r"\s*Learn more\.?\s*$", "", body).strip()

        link = None
        for a in p.find_all("a", href=True):
            if "learn more" in a.get_text(strip=True).lower():
                link = a["href"]
        if not link:
            anchors = p.find_all("a", href=True)
            link = anchors[-1]["href"] if anchors else source_url

        out.append({
            "label": label,
            "description": html.unescape(body),
            "deadline": deadline,
            "deadline_text": deadline_raw,
            "fee": fee_text(body),
            "disciplines": tag_disciplines(f"{label} {body}"),
            "new_england": is_new_england(f"{label} {body}"),
            "url": unwrap_link(link),
            "source": "artsake",
            "source_url": source_url,
            "posted": posted,
        })
    return out


class ArtSakeScraper(BaseScraper):
    school_id = "artsake"

    def fetch_posts(self) -> list[dict]:
        after = (date.today() - timedelta(days=LOOKBACK_DAYS)).isoformat() + "T00:00:00"
        resp = requests.get(
            API,
            params={
                "categories": CALL_TO_ARTISTS,
                "after": after,
                "per_page": 20,
                "_fields": "date,link,title,content",
            },
            headers={"User-Agent": USER_AGENT},
            timeout=self.FETCH_TIMEOUT,
        )
        resp.raise_for_status()
        return resp.json()

    def scrape(self) -> list[dict]:
        items = []
        for post in self.fetch_posts():
            items.extend(parse_post(post["content"]["rendered"], post["link"], post["date"][:10]))
        return items
