"""Scraper for Hood Museum of Art at Dartmouth College."""

import re

from scrapers.base import BaseScraper

# Since 2026-12-19 the Hood's site has answered scrapers with a Cloudflare bot
# challenge (403). While that lasts, scrape() returns this hand-kept list. When
# the site is readable again, live results win and this only fills in the dates
# that the Hood's listing page leaves out. Update both when shows change.
KNOWN_CHECKED = "2026-12-28"
KNOWN_EXHIBITIONS = [
    {
        "title": "Always Already: Abstraction in the United States",
        "start_date": "2025-04-26",
        "end_date": "2028-03-04",
        "url": "https://hoodmuseum.dartmouth.edu/explore/exhibitions/always-already",
        "image_url": "https://hoodmuseum.dartmouth.edu/sites/hoodmuseum.prod/files/styles/max_320/public/hoodmuseum/images/always_already_install-16x9-photo_by_rob_strong_0.jpg?itok=lQrFZ5VJ",
    },
    {
        "title": "From Mastodon to Mosaic: Building an Academic Art Collection in America",
        "start_date": "2025-06-14",
        "end_date": "2027-03-06",
        "url": "https://hoodmuseum.dartmouth.edu/explore/exhibitions/mastodon-mosaic",
        "image_url": "https://hoodmuseum.dartmouth.edu/sites/hoodmuseum.prod/files/styles/max_320/public/hoodmuseum/images/exhibition_images/mastodon_to_mosaic_install1_photo_by_rob_strong_16x9.jpg?itok=W7ZsHJlc",
    },
    {
        "title": "Community and Exile: Artists in Paris, 1910–1939",
        "start_date": "2026-08-08",
        "end_date": "2027-09-11",
        "url": "https://hoodmuseum.dartmouth.edu/explore/exhibitions/community-and-exile",
        "image_url": "https://hoodmuseum.dartmouth.edu/sites/hoodmuseum.prod/files/styles/max_320/public/hoodmuseum/images/exhibition_images/community_and_exile_installation_1_0.jpeg?itok=9TfZkCFI",
    },
    {
        "title": "The Changing Figure in American Art",
        "start_date": "2026-09-26",
        "end_date": "2027-12-11",
        "url": "https://hoodmuseum.dartmouth.edu/explore/exhibitions/changing-figure-american-art",
        "image_url": "https://hoodmuseum.dartmouth.edu/sites/hoodmuseum.prod/files/styles/max_320/public/hoodmuseum/images/exhibition_images/changing_figure_install_1.jpeg?itok=12or-E0a",
    },
    {
        "title": "Holding Knowledge: The Tenenbaum Family Collection",
        "start_date": None,
        "end_date": None,
        "url": "https://hoodmuseum.dartmouth.edu/explore/exhibitions/holding-knowledge",
        "image_url": "https://hoodmuseum.dartmouth.edu/sites/hoodmuseum.prod/files/styles/max_320/public/hoodmuseum/images/exhibition_images/tenenbaum_install_1.jpeg?itok=bK-xZkg-",
    },
    {
        "title": "Asian Art at Dartmouth: Highlights from the Hood Museum of Art",
        "start_date": "2027-01-09",
        "end_date": "2027-11-13",
        "url": "https://hoodmuseum.dartmouth.edu/news/2026/05/hood-museum-will-present-first-major-exhibition-its-asian-art-collection-january-2027",
        "image_url": None,
    },
]


class HoodScraper(BaseScraper):
    school_id = "hood"
    exhibitions_url = "https://hoodmuseum.dartmouth.edu/explore/on-view"

    def scrape(self):
        try:
            live = self.scrape_live()
            reason = "no exhibitions found on the page"
        except Exception as e:  # noqa: BLE001 - any fetch failure uses the list
            live = []
            reason = str(e)

        if live:
            known = {ex["url"]: ex for ex in KNOWN_EXHIBITIONS}
            for ex in live:
                if not ex["start_date"] and not ex["end_date"] and ex["url"] in known:
                    ex["start_date"] = known[ex["url"]]["start_date"]
                    ex["end_date"] = known[ex["url"]]["end_date"]
            return live

        print(f"  [{self.school_id}] WARNING: live scrape failed ({reason}); "
              f"using the hand-kept list last checked {KNOWN_CHECKED}")
        return [
            {**ex, "description": None, "scraped_at": f"{KNOWN_CHECKED}T00:00:00Z"}
            for ex in KNOWN_EXHIBITIONS
        ]

    def scrape_live(self):
        soup = self.fetch()
        exhibitions = []

        # Hood Museum uses Drupal; exhibition cards link to /explore/exhibitions/slug
        for link in soup.select('a[href*="/exhibitions/"]'):
            href = link.get("href", "")
            if href in ("/explore/exhibitions", "/explore/exhibitions/"):
                continue

            # Get title from heading inside the link or link text
            title_el = link.select_one("h2, h3, h4")
            title = title_el.get_text(strip=True) if title_el else link.get_text(strip=True)

            if not title or len(title) < 3:
                continue
            if title.lower() in ("learn more", "learn more >", "view all"):
                continue

            url = href if href.startswith("http") else f"https://hoodmuseum.dartmouth.edu{href}"

            img = link.select_one("img")
            image_url = self.get_img_url(img, "https://hoodmuseum.dartmouth.edu")
            # Also check parent article for images
            if not image_url:
                article = link.find_parent("article")
                if article:
                    img = article.select_one("img")
                    image_url = self.get_img_url(img, "https://hoodmuseum.dartmouth.edu")

            # Find date in surrounding container
            container = link.find_parent(["div", "article", "section"])
            start, end = None, None
            description = None

            if container:
                text = container.get_text(" ", strip=True)
                # Hood uses "Month DD – Month DD, YYYY"
                date_match = re.search(
                    r"(\w+ \d{1,2})\s*[-–—]\s*(\w+ \d{1,2},?\s*\d{4})",
                    text,
                )
                if date_match:
                    date_str = f"{date_match.group(1)} - {date_match.group(2)}"
                    start, end = self.parse_date_range(date_str)

                # Try to get description from <p> tags
                for p in container.select("p"):
                    p_text = p.get_text(strip=True)
                    if p_text and p_text != title and len(p_text) > 20:
                        description = p_text[:300]
                        break

            exhibitions.append({
                "title": title,
                "start_date": start,
                "end_date": end,
                "url": url,
                "image_url": image_url,
                "description": description,
            })

        # Deduplicate by URL
        seen = set()
        unique = []
        for ex in exhibitions:
            if ex["url"] not in seen:
                seen.add(ex["url"])
                unique.append(ex)

        return unique
