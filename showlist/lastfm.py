"""Read a Last.fm user's top artists (all time) from their public library pages:
https://www.last.fm/user/<name>/library/artists?page=N  – 50 artists per page.

Last.fm protects its pages with a "Client Challenge" (a CAPTCHA). ShowList does
not try to get around it: the pages are opened in a *visible* browser window and,
if Last.fm asks, the user completes the check themselves. The window keeps its
own profile, so Last.fm usually remembers the user and doesn't ask every time.
No Last.fm API is used."""
from __future__ import annotations

import logging
import re
import sys
import time
from datetime import datetime
from typing import Callable, List, Optional
from urllib.parse import quote

from . import crawl, storage
from .core import clean

log = logging.getLogger("showlist")

LIBRARY = "https://www.last.fm/user/{user}/library/artists"
PER_PAGE = 50
MAX_ARTISTS = 1000
SOLVE_TIMEOUT = 120          # seconds the user has to sign in / complete Last.fm's check
MUSIC_LINK = re.compile(r"/music/[^/?#]+/?$")

# Progress messages starting with this tell the window to ask the user to complete the check.
CHALLENGE = "CHALLENGE:"


class LastFmError(Exception):
    pass


class ApiFailed(LastFmError):
    """The API couldn't be used (bad key, Last.fm down…) – the browser method may still work."""


API_URL = "https://ws.audioscrobbler.com/2.0/"
KEY_PAGE = "https://www.last.fm/api/account/create"
_API_ERRORS = {
    6: None,                                   # user not found – handled separately
    10: "Last.fm says the API key isn't valid. Check it in Settings (copy the “API key”, not the “Shared secret”).",
    26: "Last.fm has suspended this API key.",
    29: "Last.fm is limiting requests right now (rate limit). Try again in a few minutes.",
    11: "Last.fm's API is temporarily offline.",
    16: "Last.fm had a temporary problem. Try again in a minute.",
}


def fetch_via_api(user: str, api_key: str, progress: Optional[Callable[[str], None]] = None) -> dict:
    """Top artists (all time) from Last.fm's API: user.getTopArtists, period=overall."""
    import requests
    progress = progress or (lambda m: None)
    user, api_key = (user or "").strip(), (api_key or "").strip()
    if not user:
        raise LastFmError("Enter your Last.fm username first.")
    artists: List[dict] = []
    per_page = 500
    for page in range(1, MAX_ARTISTS // per_page + 1):
        progress(f"Asking Last.fm for your top artists ({len(artists)} so far)…")
        try:
            r = requests.get(API_URL, timeout=30, params={
                "method": "user.gettopartists", "user": user, "api_key": api_key, "format": "json",
                "period": "overall", "limit": per_page, "page": page},
                headers={"User-Agent": "ShowList/1.7"})
            data = r.json()
        except Exception as e:
            raise ApiFailed(f"Couldn't reach the Last.fm API ({e.__class__.__name__}).")
        if "error" in data:
            code = int(data.get("error") or 0)
            if code == 6:
                raise LastFmError(f"There is no Last.fm user called “{user}”.")
            raise ApiFailed(_API_ERRORS.get(code) or f"Last.fm API error {code}: {data.get('message', '')}")
        block = data.get("topartists") or {}
        rows = block.get("artist") or []
        if isinstance(rows, dict):
            rows = [rows]
        for a in rows:
            name = clean(a.get("name"))
            if not name:
                continue
            rank = (a.get("@attr") or {}).get("rank")
            artists.append({"rank": int(rank) if str(rank).isdigit() else len(artists) + 1, "name": name,
                            "plays": int(a["playcount"]) if str(a.get("playcount", "")).isdigit() else None})
        total_pages = int((block.get("@attr") or {}).get("totalPages") or 1)
        if len(rows) < per_page or page >= total_pages or len(artists) >= MAX_ARTISTS:
            break
    if not artists:
        raise LastFmError(f"{user} hasn't listened to any artists on Last.fm yet.")
    artists.sort(key=lambda a: a["rank"])
    return {"username": user, "updated_at": datetime.now().isoformat(timespec="seconds"),
            "scope": "all time", "source": "api", "artists": artists[:MAX_ARTISTS]}


def page_url(user: str, page: int, base: str = LIBRARY) -> str:
    url = base.format(user=quote(user.strip()))
    return url if page == 1 else f"{url}?page={page}"


def parse_page(html: str) -> List[dict]:
    """[{rank, name, plays}] from one library page."""
    soup = crawl.make_soup(html)
    out: List[dict] = []
    rows = soup.select("tr.chartlist-row") or soup.select("[class*=chartlist-row]") or \
        [tr for tr in soup.find_all("tr") if tr.find("a", href=MUSIC_LINK)]
    for tr in rows:
        a = tr.select_one(".chartlist-name a") or tr.find("a", href=MUSIC_LINK)
        if a is None:
            continue
        name = clean(str(a.get("title") or a.get_text(" ", strip=True)))
        if not name:
            continue
        rank = None
        idx = tr.select_one(".chartlist-index")
        if idx is not None and re.search(r"\d", idx.get_text()):
            rank = int(re.sub(r"\D", "", idx.get_text()))
        plays = None
        cnt = tr.select_one(".chartlist-count-bar-value") or tr.select_one(".chartlist-count-bar")
        text = cnt.get_text(" ", strip=True) if cnt is not None else tr.get_text(" ", strip=True)
        m = re.search(r"([\d,.]+)\s*scrobbles?", text, re.I)
        if m:
            plays = int(re.sub(r"\D", "", m.group(1)) or 0)
        out.append({"rank": rank, "name": name, "plays": plays})
    return out


def is_challenge(html: str) -> bool:
    return bool(re.search(r"<title>\s*Client Challenge|id=\"captcha|capForm|_fs-ch-", html[:60000], re.I))


def is_login(html: str, url: str = "") -> bool:
    return "/login" in url or bool(re.search(r"type=[\"']password[\"']", html, re.I))


def _save_debug(html: str) -> None:
    try:
        (storage.data_dir() / "lastfm_debug.html").write_text(html or "(empty page)", encoding="utf-8")
    except OSError:
        pass


class _Window:
    """A visible browser window with its own saved profile (so Last.fm remembers the check)."""

    def __init__(self, headless: bool = False):
        from playwright.sync_api import sync_playwright
        self._pw = sync_playwright().start()
        profile = str(storage.data_dir() / "lastfm-browser")
        errors = []
        for channel in crawl.browser_channels():
            try:
                kw = dict(user_data_dir=profile, headless=headless, no_viewport=True,
                          args=["--window-size=1100,850"])
                self.ctx = self._pw.chromium.launch_persistent_context(channel=channel, **kw) if channel \
                    else self._pw.chromium.launch_persistent_context(**kw)
                break
            except Exception as e:
                errors.append(f"{channel or 'chromium'}: {str(e).splitlines()[0]}")
        else:
            self._pw.stop()
            need = "Google Chrome" if sys.platform == "darwin" else "Microsoft Edge or Google Chrome"
            raise LastFmError(f"Couldn't open a browser window for Last.fm. Please install {need} and try again. "
                              "(" + "; ".join(errors) + ")")
        self.page = self.ctx.pages[0] if self.ctx.pages else self.ctx.new_page()

    def close(self):
        for fn in (self.ctx.close, self._pw.stop):
            try:
                fn()
            except Exception:
                pass

    def html(self) -> str:
        return self.page.content()

    def goto(self, url: str) -> int:
        resp = self.page.goto(url, wait_until="domcontentloaded", timeout=60_000)
        return resp.status if resp is not None else 200

    def wait_for_rows(self, ms: int) -> bool:
        try:
            self.page.wait_for_selector("tr.chartlist-row", timeout=ms)
            return True
        except Exception:
            return False

    def url(self) -> str:
        try:
            return self.page.url
        except Exception:
            return ""

    def needs_user(self) -> bool:
        html = self.html()
        return is_challenge(html) or is_login(html, self.url())

    def closed(self) -> bool:
        try:
            return self.page.is_closed()
        except Exception:
            return True


def _load(win: _Window, url: str, progress: Callable[[str], None], user: str, page: int) -> str:
    """Open one library page. If Last.fm wants the user to sign in or complete its check,
    wait (up to 2 minutes) for them to do it in the window, then carry on."""
    status = win.goto(url)
    if status == 404:
        raise LastFmError(f"There is no Last.fm user called “{user}”.")
    if win.wait_for_rows(2500):
        return win.html()
    if not win.needs_user():
        if win.wait_for_rows(6000):                   # slow page
            return win.html()
        if not win.needs_user():
            return win.html()                         # e.g. past the last page – no rows
    progress(f"{CHALLENGE} Last.fm wants you to sign in or confirm you're a person. Do that in the "
             "Last.fm window – you have 2 minutes – and ShowList will carry on by itself.")
    try:
        win.page.bring_to_front()
    except Exception:
        pass
    deadline = time.time() + SOLVE_TIMEOUT
    while time.time() < deadline:
        if win.closed():
            raise LastFmError("The Last.fm window was closed before your artists were read.")
        if win.wait_for_rows(2000):
            progress(f"Thanks – reading Last.fm page {page}…")
            return win.html()
        if not win.needs_user():
            # signed in / check done, but Last.fm went somewhere else (e.g. its home page) – reopen the library
            time.sleep(1.5)
            if not win.needs_user() and not win.wait_for_rows(500):
                win.goto(url)
    _save_debug(win.html())
    raise LastFmError("Last.fm's sign-in or check wasn't finished within 2 minutes. "
                      "Click Update LastFM Profile to try again.")


def fetch_top_artists(user: str, progress: Optional[Callable[[str], None]] = None, pause: float = 1.5,
                      base: str = LIBRARY, headless: bool = False) -> dict:
    user = (user or "").strip()
    if not user:
        raise LastFmError("Enter your Last.fm username first.")
    progress = progress or (lambda m: None)
    pages = MAX_ARTISTS // PER_PAGE
    progress("Opening Last.fm…")
    win = _Window(headless=headless)
    artists: List[dict] = []
    try:
        for page in range(1, pages + 1):
            progress(f"Reading Last.fm page {page} of {pages}…")
            html = _load(win, page_url(user, page, base), progress, user, page)
            rows = parse_page(html)
            if not rows:
                if page == 1:
                    _save_debug(html)
                    raise LastFmError(f"ShowList couldn't find any artists on {user}'s Last.fm library page. "
                                      "A copy of the page was saved as lastfm_debug.html in the data folder "
                                      "(Settings → Open data folder).")
                break                                  # fewer than 1,000 artists
            for row in rows:
                if row["rank"] is None:
                    row["rank"] = len(artists) + 1
                artists.append(row)
            if len(rows) < PER_PAGE or len(artists) >= MAX_ARTISTS:
                break
            time.sleep(pause)                          # be gentle with Last.fm
    finally:
        win.close()
    seen, unique = set(), []
    for a in sorted(artists, key=lambda a: a["rank"]):
        k = a["name"].lower()
        if k not in seen:
            seen.add(k)
            unique.append(a)
    return {"username": user, "updated_at": datetime.now().isoformat(timespec="seconds"),
            "scope": "all time", "artists": unique[:MAX_ARTISTS]}


def update(user: str, progress: Optional[Callable[[str], None]] = None, api_key: Optional[str] = None) -> dict:
    """Load and save the user's top artists: via the API when a key is given, else the browser window."""
    if api_key:
        data = fetch_via_api(user, api_key, progress)
    else:
        data = fetch_top_artists(user, progress)
        data["source"] = "browser"
    storage.save_lastfm(data)
    log.info("Last.fm profile loaded: %s – %d artists via %s", data["username"], len(data["artists"]),
             "the API" if data.get("source") == "api" else "the browser window")
    return data


def forget() -> None:
    """Remove the saved artist list and the Last.fm browser profile (sign-in cookies)."""
    import shutil
    d = storage.data_dir()
    for name in ("lastfm.json", "lastfm_debug.html"):
        try:
            (d / name).unlink()
        except OSError:
            pass
    shutil.rmtree(d / "lastfm-browser", ignore_errors=True)
    log.info("Last.fm profile forgotten")
