"""
Wallstreet-Online forum scraper.

Scrapes posts from a specific discussion thread, filtering by date range,
and saves results as JSON.
"""

import os
import time
import json
import re
from dataclasses import dataclass, field
from typing import Callable, Optional
from datetime import datetime, timedelta

import requests
from bs4 import BeautifulSoup

from config.settings import BASE_URL, HEADERS, MAX_PAGES, DATA_INPUT_DIR, DEFAULT_POLITE_SLEEP
from src.ingestion.data_parser import parse_german_date
from src.utils.logger import setup_logger

logger = setup_logger("Scraper")


@dataclass
class IngestionResult:
    """Result of a scraping run."""
    success: bool
    started_at: str
    finished_at: str
    days: Optional[int] = None
    pages_scanned: int = 0
    pages_saved: int = 0
    posts_saved: int = 0
    output_file: Optional[str] = None
    error: Optional[str] = None


class WallstreetScraper:
    """Scrapes forum posts from wallstreet-online.de discussion threads."""

    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update(HEADERS)

    def get_total_pages(self) -> int:
        """Detect total number of pages in the thread."""
        try:
            r = self.session.get(BASE_URL.format(1), timeout=15)
            r.raise_for_status()
            m = re.search(r"Seite\s+\d+\s+von\s+(\d+)", r.text)
            if m:
                total = int(m.group(1))
                logger.info(f"Total pages detected: {total}")
                return total
        except Exception as e:
            logger.error(f"Could not determine total pages: {e}")

        logger.warning(f"Falling back to MAX_PAGES={MAX_PAGES}")
        return MAX_PAGES

    def _fetch_page_soup(self, page_num: int) -> BeautifulSoup:
        """Fetch and parse a single page."""
        r = self.session.get(BASE_URL.format(page_num), timeout=15)
        logger.debug(f"GET page {page_num} -> status={r.status_code}, bytes={len(r.content)}")
        r.raise_for_status()
        return BeautifulSoup(r.text, "html.parser")

    def _extract_posts_from_page(
        self, soup: BeautifulSoup, page_num: int, cutoff: datetime
    ) -> tuple[list[dict], bool]:
        """
        Extract posts from a parsed page.

        Returns:
            (posts_list, reached_cutoff) — posts newer than cutoff, and whether
            any post older than cutoff was found.
        """
        blocks = soup.find_all("div", class_="posting")
        posts = []
        reached_cutoff = False

        for post in blocks:
            head = post.find("div", class_="postingHead")
            body = post.find("div", class_="postingText")
            if not head or not body:
                continue

            header_text = head.get_text(" ", strip=True)
            dt = parse_german_date(header_text)
            if not dt:
                continue

            if dt < cutoff:
                reached_cutoff = True
                continue

            posts.append({
                "page": page_num,
                "date": dt.strftime("%Y-%m-%d %H:%M:%S"),
                "content": body.get_text(separator=" ", strip=True),
            })

        return posts, reached_cutoff

    def scrape_last_days(
        self,
        days: int = 7,
        output_name: Optional[str] = None,
        polite_sleep: float = DEFAULT_POLITE_SLEEP,
        progress_cb: Optional[Callable[[int, int], None]] = None,
    ) -> IngestionResult:
        """
        Scrape posts from the last N days.

        Args:
            days: Number of days to look back
            output_name: Output JSON filename (auto-generated if None)
            polite_sleep: Seconds to wait between page requests
            progress_cb: Optional callback(pages_done, total_pages)

        Returns:
            IngestionResult with scraping outcome details
        """
        started = datetime.now()

        try:
            cutoff = datetime.now() - timedelta(days=days)
            total_pages = self.get_total_pages()

            if output_name is None:
                output_name = f"{datetime.now():%Y%m%d}_wallstreet.json"

            logger.info(f"Scraping last {days} days (cutoff: {cutoff:%Y-%m-%d %H:%M:%S})")

            all_posts = []
            pages_scanned = 0

            for p in range(1, total_pages + 1):
                pages_scanned += 1
                soup = self._fetch_page_soup(p)
                page_posts, reached_cutoff = self._extract_posts_from_page(soup, p, cutoff)

                all_posts.extend(page_posts)

                if progress_cb:
                    progress_cb(p, total_pages)
                else:
                    logger.info(f"Scraped page {p}. Found {len(page_posts)} recent posts.")

                if reached_cutoff:
                    logger.info(f"Reached cutoff on page {p}. Stopping.")
                    break

                time.sleep(polite_sleep)

            self._save_posts(all_posts, output_name)

            return IngestionResult(
                success=True,
                started_at=started.strftime("%Y-%m-%d %H:%M:%S"),
                finished_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                days=days,
                pages_scanned=pages_scanned,
                pages_saved=pages_scanned,
                posts_saved=len(all_posts),
                output_file=str(DATA_INPUT_DIR / output_name),
            )

        except Exception as e:
            logger.error(f"Ingestion failed: {e}")
            return IngestionResult(
                success=False,
                started_at=started.strftime("%Y-%m-%d %H:%M:%S"),
                finished_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                days=days,
                error=str(e),
            )

    def _save_posts(self, posts: list[dict], output_name: str) -> None:
        """Save posts to JSON file."""
        output_file = DATA_INPUT_DIR / output_name
        with open(output_file, "w", encoding="utf-8") as f:
            json.dump(posts, f, indent=2, ensure_ascii=False)
        logger.info(f"Saved {len(posts)} posts to {output_file}")