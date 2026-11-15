"""Scraper for Brattleboro Museum & Art Center."""

from __future__ import annotations

from scrapers.base import BaseScraper


class BrattleboroScraper(BaseScraper):
    school_id = "brattleboro"
    exhibitions_url = "https://www.brattleboromuseum.org/exhibitions/"

    def scrape(self) -> list[dict]:
        soup = self.fetch()
        exhibitions = []

        # Each exhibition is a card wrapped in a link to /exhibition/<slug>/.
        # Inside the card: an image, then an h6 date line ("May 1 - October
        # 30, 2026" or "Ongoing"), an h3 title, and a p with the artist.
        for h3 in soup.find_all("h3"):
            link = h3.find_parent("a", href=True)
            if not link or "/exhibition/" not in link["href"]:
                continue

            url = link["href"]
            if not url.startswith("http"):
                url = f"https://www.brattleboromuseum.org{url}"

            date_el = h3.find_previous_sibling("h6")
            date_text = date_el.get_text(strip=True) if date_el else ""
            start_date, end_date = None, None
            if date_text and date_text.lower() != "ongoing":
                start_date, end_date = self.parse_date_range(date_text)

            artist_el = h3.find_next_sibling("p")
            description = artist_el.get_text(strip=True) if artist_el else None

            exhibitions.append({
                "title": h3.get_text(strip=True),
                "start_date": start_date,
                "end_date": end_date,
                "url": url,
                "image_url": self.get_img_url(link.find("img"), "https://www.brattleboromuseum.org"),
                "description": description or None,
            })

        return exhibitions
