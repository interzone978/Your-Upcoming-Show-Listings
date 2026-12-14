"""Scanning: crawl each venue, clean up, sort, remember what's new."""
from __future__ import annotations

import logging
import re
from datetime import date, datetime, timedelta
from typing import Any, Callable, Dict, List, Optional

from . import crawl, storage, ticketmaster
from .core import Show, dedupe

log = logging.getLogger("showlist")
Progress = Callable[[str], None]


class Scanner:
    """Holds one shared headless browser for a whole scan."""

    def __init__(self, progress: Optional[Progress] = None):
        self.progress = progress or (lambda msg: None)
        self._browser = None
        self._browser_failed = False

    def close(self):
        if self._browser is not None:
            try:
                self._browser.__exit__(None, None, None)
            except Exception:
                pass
            self._browser = None

    def _fetch(self, url: str, venue: dict):
        if not self._browser_failed and self._browser is None:
            try:
                self._browser = crawl.Browser().__enter__()
            except Exception as e:
                log.warning("Headless browser unavailable, using plain downloads: %s", e)
                self._browser_failed = True
        if self._browser is not None:
            try:
                click = venue.get("click") or None
                return self._browser.render(url, click=[click] if click else None)
            except RuntimeError:
                raise                      # HTTP errors such as 404
            except Exception as e:
                log.warning("Browser failed on %s (%s); trying a plain download", url, e)
        return crawl.fetch_static(url)

    def scan_venue(self, venue: dict, cfg: dict) -> List[Show]:
        """All shows found for one venue (unfiltered by date)."""
        name, url = venue["name"], venue["url"]
        key = cfg.get("ticketmaster_api_key")
        if venue.get("ticketmaster_venue_id") and key:
            self.progress(f"{name}: asking Ticketmaster…")
            try:
                shows = ticketmaster.fetch_venue(venue["ticketmaster_venue_id"], key, name)
                for s in shows:
                    s.price = None
                if shows:
                    return dedupe(shows)
            except Exception as e:
                log.warning("Ticketmaster lookup failed for %s: %s", name, e)

        if not url:
            raise RuntimeError("No URL set")
        exclude = re.compile(venue["exclude"], re.I) if venue.get("exclude") else None
        match = re.compile(venue["match"], re.I) if venue.get("match") else None
        room_rx = re.compile(venue["room_pattern"], re.I) if venue.get("room_pattern") else None

        shows: List[Show] = []
        seen_keys = set()
        page_url: Optional[str] = url
        visited = set()
        max_pages = int(venue.get("max_pages") or 1) if venue.get("follow_pages", True) else 1
        for page_no in range(1, max_pages + 1):
            if not page_url or page_url in visited:
                break
            visited.add(page_url)
            self.progress(f"{name}: reading page {page_no}…")
            html, captured = self._fetch(page_url, venue)
            added = 0
            for show, raw in crawl.extract_candidates(html, captured, page_url, name, venue.get("selectors")):
                if exclude and exclude.search(raw):
                    continue
                if match and not match.search(raw):
                    continue
                if room_rx:
                    m = room_rx.search(raw)
                    if m:
                        show.room = m.group(1).strip(" -–—").strip()
                show.price = None
                if show.key not in seen_keys:
                    seen_keys.add(show.key)
                    added += 1
                shows.append(show)
            if page_no > 1 and added == 0:
                break               # pagination stopped producing new shows
            page_url = crawl.find_next_page(html, page_url) if page_no < max_pages else None
        return dedupe(shows)


def upcoming(shows: List[Show], today: date) -> List[Show]:
    t0 = today.isoformat()
    keep = [s for s in shows if s.day and s.day >= t0]
    keep.sort(key=lambda s: (s.start or "", s.title.lower()))
    return keep


def scan_all(cfg: dict, progress: Optional[Progress] = None,
             only: Optional[List[str]] = None) -> dict:
    """Scan every enabled venue, save and return the results."""
    progress = progress or (lambda m: None)
    today = date.today()
    previous = storage.load_results()
    seen = storage.load_seen()
    now = datetime.now().isoformat(timespec="seconds")
    baseline = seen.setdefault("_first_run", now)
    new_cut = datetime.now() - timedelta(days=int(cfg.get("new_days", 7)))

    results: Dict[str, Any] = {"scanned_at": now, "venues": {}}
    scanner = Scanner(progress)
    try:
        for venue in cfg["venues"]:
            name = venue["name"]
            if not venue.get("enabled", True) or (only and name not in only):
                if name in previous.get("venues", {}):
                    results["venues"][name] = previous["venues"][name]
                continue
            entry = {"url": venue["url"], "scanned_at": now, "error": None, "stale": False, "shows": []}
            try:
                shows = upcoming(scanner.scan_venue(venue, cfg), today)
                if not shows:
                    raise RuntimeError("No shows were recognised on the page")
            except Exception as e:
                log.error("%s: %s", name, e)
                prev = previous.get("venues", {}).get(name)
                entry["error"] = str(e)
                if prev and prev.get("shows"):
                    entry["stale"] = True
                    entry["scanned_at"] = prev.get("scanned_at")
                    shows = upcoming([Show.from_dict(d) for d in prev["shows"]], today)
                else:
                    shows = []
            for s in shows:
                s.first_seen = seen.setdefault(s.key, now)
                s.is_new = s.first_seen != baseline and datetime.fromisoformat(s.first_seen) > new_cut
            entry["shows"] = [s.to_dict() for s in shows]
            results["venues"][name] = entry
            note = ""
            if entry["error"]:
                note = " (scan failed – kept the previous results)" if entry["stale"] else " (scan failed)"
            progress(f"{name}: {len(shows)} shows{note}")
    finally:
        scanner.close()
    storage.save_seen(seen)
    storage.save_results(results)
    return results


def test_url(venue: dict, cfg: dict, progress: Optional[Progress] = None) -> List[Show]:
    """Crawl one venue definition without saving anything (for the 'Test' button)."""
    scanner = Scanner(progress)
    try:
        return upcoming(scanner.scan_venue(storage.venue_with_defaults(venue), cfg), date.today())
    finally:
        scanner.close()


# ---------------------------------------------------------------- display helpers

def fmt_date(start: Optional[str]) -> str:
    if not start:
        return "TBA"
    d = datetime.fromisoformat(start[:10])
    return f"{d:%a}, {d:%b} {d.day}" + (f", {d.year}" if d.year != date.today().year else "")


def fmt_time(start: Optional[str]) -> str:
    if not start or "T" not in start:
        return ""
    h, m = int(start[11:13]), int(start[14:16])
    return f"{(h % 12) or 12}:{m:02d} {'AM' if h < 12 else 'PM'}"


def notes(show: Show) -> str:
    bits = []
    if show.room:
        bits.append(show.room)
    if show.status:
        bits.append(show.status)
    if show.is_new:
        bits.append("NEW")
    return " · ".join(bits)
