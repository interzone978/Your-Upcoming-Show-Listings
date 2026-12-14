"""Generic website crawler.

Pages are rendered in headless Chromium (Playwright) so JavaScript-built event
lists show up, then several extractors run and their results are merged:

  1. selectors     – CSS selectors you give in config.yaml (most precise)
  2. jsonld        – schema.org Event / MusicEvent markup
  3. network-json  – JSON the page fetched in the background (XHR/fetch)
  4. dom           – heuristics: cards that contain one date plus a ticket link
"""
from __future__ import annotations

import copy
import json
import sys
import re
import urllib.robotparser
from typing import List, Tuple
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup, Tag

from .core import DATE_RE, ONSALE_RE, TIME_RE, Show, clean, parse_when, to_start

UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/124.0 Safari/537.36 showlist/1.0 (personal show-listing crawler)")

TICKET_HOST_RE = re.compile(
    r"ticketmaster\.|livenation\.|axs\.com|dice\.fm|eventbrite\.|seetickets\.|etix\.com|tixr\.com|"
    r"ticketweb\.|showclix\.|prekindle\.|universe\.com|eventim\.|holdmyticket\.|ticketfly\.|"
    r"songkick\.com|bandsintown\.com|tickets?\.", re.I)
CTA_RE = re.compile(r"^\s*(?:buy\s+|get\s+|purchase\s+)?tickets?\b|^\s*(?:more\s+info|rsvp|details|buy\s+now|on\s+sale)\b", re.I)
CARD_CLASS_RE = re.compile(r"event|show|concert|gig|listing|performance", re.I)
STATUS_RE = re.compile(r"sold[\s-]*out|cancel+ed|postponed|rescheduled|low\s+tickets|moved\s+to\s+[A-Z][\w ]+", re.I)
PRICE_RE = re.compile(r"\$\s?\d+(?:\.\d{2})?(?:\s*[-–]\s*\$?\d+(?:\.\d{2})?)?")
NOT_TITLE_RE = re.compile(
    r"^(?:doors?|show|ages?|all ages|\d+\+|\$|tickets?|buy|more info|rsvp|details|on sale|sold out|"
    r"upcoming|events?|shows?|calendar|view all|presents?|featuring)\b", re.I)


# ---------------------------------------------------------------- fetching

def robots_allows(url: str) -> bool:
    parts = urlparse(url)
    rp = urllib.robotparser.RobotFileParser()
    try:
        r = requests.get(f"{parts.scheme}://{parts.netloc}/robots.txt", timeout=15, headers={"User-Agent": UA})
        if r.status_code >= 400:
            return True
        rp.parse(r.text.splitlines())
        return rp.can_fetch(UA, url)
    except requests.RequestException:
        return True


def fetch_static(url: str) -> tuple[str, list]:
    r = requests.get(url, timeout=30, headers={"User-Agent": UA})
    r.raise_for_status()
    if "charset" not in r.headers.get("content-type", "").lower():
        m = re.search(rb'<meta[^>]+charset=["\']?([\w-]+)', r.content[:4000], re.I)
        r.encoding = m.group(1).decode() if m else "utf-8"
    return r.text, []


def browser_channels():
    """Installed browsers to try, in order (None = Playwright's own Chromium, if installed)."""
    if sys.platform == "darwin":
        return ("chrome", "msedge", None)
    return ("msedge", "chrome", None)                # Edge ships with Windows


class Browser:
    """One headless Chromium shared by all venues in a run."""

    def __enter__(self):
        from playwright.sync_api import sync_playwright
        self._pw = sync_playwright().start()
        errors = []
        for channel in browser_channels():
            try:
                self.browser = self._pw.chromium.launch(channel=channel) if channel else self._pw.chromium.launch()
                self.channel = channel or "chromium"
                return self
            except Exception as e:
                errors.append(f"{channel or 'chromium'}: {str(e).splitlines()[0]}")
        self._pw.stop()
        raise RuntimeError("No browser could be started (" + "; ".join(errors) + ")")

    def __exit__(self, *exc):
        self.browser.close()
        self._pw.stop()

    def render(self, url: str, wait_ms: int = 2500, scrolls: int = 5, click: list[str] | None = None,
               idle_ms: int = 15_000, wait_for: str | None = None):
        from playwright.sync_api import TimeoutError as PWTimeout
        ctx = self.browser.new_context(user_agent=UA, viewport={"width": 1366, "height": 900})
        page = ctx.new_page()
        responses = []
        page.on("response", lambda r: responses.append(r)
                if r.request.resource_type in ("xhr", "fetch") else None)
        try:
            resp = page.goto(url, wait_until="domcontentloaded", timeout=60_000)
            if resp is not None and resp.status >= 400:
                raise RuntimeError(f"HTTP {resp.status} for {url}")
            try:
                page.wait_for_load_state("networkidle", timeout=idle_ms)
            except PWTimeout:
                pass
            if wait_for:
                try:
                    page.wait_for_selector(wait_for, timeout=12_000)
                except PWTimeout:
                    pass
            page.wait_for_timeout(wait_ms)
            for sel in click or []:
                try:
                    page.click(sel, timeout=4000)
                    page.wait_for_timeout(1500)
                except Exception:
                    pass
            for _ in range(scrolls):
                page.mouse.wheel(0, 5000)
                page.wait_for_timeout(600)
            more = re.compile(r"load more|show more|view more|more (?:shows|events|dates)", re.I)
            for _ in range(15):
                btn = page.locator("button:visible", has_text=more)
                if btn.count() == 0:
                    break
                try:
                    btn.first.click(timeout=3000)
                    page.wait_for_timeout(1500)
                except Exception:
                    break
            html = page.content()
            captured = []
            for r in responses:
                try:
                    if "json" in (r.headers.get("content-type") or ""):
                        captured.append((r.url, r.json()))
                except Exception:
                    pass
            return html, captured
        finally:
            ctx.close()


# ---------------------------------------------------------------- helpers

def _walk(obj):
    if isinstance(obj, dict):
        yield obj
        for v in obj.values():
            yield from _walk(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _walk(v)


def _lists(obj):
    if isinstance(obj, list):
        yield obj
        for v in obj:
            yield from _lists(v)
    elif isinstance(obj, dict):
        for v in obj.values():
            yield from _lists(v)


def _names(v) -> list[str]:
    if isinstance(v, str):
        return [v]
    if isinstance(v, dict):
        return [v["name"]] if isinstance(v.get("name"), str) else []
    if isinstance(v, list):
        return [n for x in v for n in _names(x)]
    return []


def _image(v) -> str | None:
    if isinstance(v, str):
        return v
    if isinstance(v, list) and v:
        return _image(v[0])
    if isinstance(v, dict):
        return v.get("url") or v.get("src")
    return None


def _split_support(text: str) -> list[str]:
    text = re.sub(r"^\s*(?:with|w/|special guests?:?|feat\.?|featuring|support:?)\s*", "", clean(text), flags=re.I)
    parts = re.split(r",\s*|\s+/\s+|\s+\+\s+|\s*\|\s*", text)
    return [p.strip() for p in parts if 1 < len(p.strip()) < 80]


# A candidate is (Show, raw_text) – raw text is used for the optional `match` filter.
Candidate = Tuple[Show, str]


# ---------------------------------------------------------------- 1. selectors

def extract_selectors(soup: BeautifulSoup, base: str, venue: str, sel: dict) -> list[Candidate]:
    out = []
    for card in soup.select(sel["card"]):
        def pick(key):
            if not sel.get(key):
                return None
            el = card.select_one(sel[key])
            return el
        t = pick("title")
        title = clean(t.get_text(" ", strip=True)) if t else _card_title(card, venue)
        d = pick("date")
        date_text = (d.get("datetime") or d.get("content") or d.get_text(" ", strip=True)) if d else card.get_text(" ", strip=True)
        start = to_start(date_text) or parse_when(card.get_text("\n", strip=True))
        link = pick("link") or card.find("a", href=True)
        if card.name == "a" and not sel.get("link"):
            link = card
        url = urljoin(base, link["href"]) if link is not None and link.get("href") else None
        s = pick("support")
        support = _split_support(s.get_text(" ", strip=True)) if s else []
        img = pick("image") or card.find("img")
        image = urljoin(base, img.get("src") or img.get("data-src") or "") if img is not None else None
        text = card.get_text("\n", strip=True)
        status = STATUS_RE.search(text)
        price = PRICE_RE.search(text)
        if title and start:
            out.append((Show(title=title, venue=venue, start=start, url=url, support=support, image=image or None,
                             status=status.group(0).title() if status else None,
                             price=price.group(0) if price else None, source="selectors"), text))
    return out


# ---------------------------------------------------------------- 2. JSON-LD

def extract_jsonld(soup: BeautifulSoup, base: str, venue: str) -> list[Candidate]:
    out = []
    for tag in soup.find_all("script", type=re.compile(r"ld\+json", re.I)):
        try:
            data = json.loads(tag.string or tag.get_text() or "")
        except (json.JSONDecodeError, TypeError):
            continue
        for obj in _walk(data):
            types = obj.get("@type")
            types = types if isinstance(types, list) else [types]
            if not any(isinstance(t, str) and t.endswith("Event") for t in types):
                continue
            name, start = clean(obj.get("name")), to_start(obj.get("startDate"))
            if not name or not start:
                continue
            offers = obj.get("offers")
            offers = offers[0] if isinstance(offers, list) and offers else offers
            url = (offers.get("url") if isinstance(offers, dict) else None) or obj.get("url")
            performers = _names(obj.get("performer"))
            support = [p for p in performers if p.lower() not in name.lower()]
            status = str(obj.get("eventStatus") or "").rsplit("/", 1)[-1].replace("Event", "")
            status = None if status in ("", "Scheduled") else status
            if isinstance(offers, dict) and "SoldOut" in str(offers.get("availability", "")):
                status = status or "Sold Out"
            price = None
            if isinstance(offers, dict) and offers.get("price"):
                price = f"${offers['price']}"
            out.append((Show(title=name, venue=venue, start=start, url=urljoin(base, url) if url else None,
                             support=support, image=_image(obj.get("image")), status=status, price=price,
                             source="jsonld"), json.dumps(obj)))
    return out


# ---------------------------------------------------------------- 3. network JSON

TITLE_KEYS = ["title", "name", "eventname", "event_name", "headline", "headliner", "artist",
              "artistname", "artist_name", "displayname", "display_name"]
DATE_KEYS = ["startdate", "start_date", "startdatetime", "start_datetime", "localdatetime", "datetime",
             "date_time", "showdate", "show_date", "eventdate", "event_date", "starts_at", "startsat",
             "start", "starttime", "start_time", "localdate", "local_date", "date", "begin", "doors"]
TIME_KEYS = ["localtime", "local_time", "showtime", "show_time", "time", "starttime", "start_time"]
URL_KEYS = ["ticketurl", "ticket_url", "ticketlink", "ticket_link", "tickets_url", "purchaseurl", "buyurl",
            "url", "link", "href", "permalink", "event_url", "eventurl", "slug_url"]
SUPPORT_KEYS = ["support", "supporting", "supporting_acts", "supportingacts", "openers", "opener",
                "subtitle", "sub_title", "tagline", "with"]


def _flatten(d: dict, prefix=(), depth=0, out=None):
    out = [] if out is None else out
    for k, v in d.items():
        path = prefix + (str(k).lower(),)
        if isinstance(v, dict) and depth < 3:
            _flatten(v, path, depth + 1, out)
        else:
            out.append((path, v))
    return out


def _first(flat, keys, ok):
    best = None
    for path, v in flat:
        if path[-1] in keys and ok(v):
            rank = (len(path), keys.index(path[-1]))
            if best is None or rank < best[0]:
                best = (rank, path, v)
    return (best[1], best[2]) if best else (None, None)


def _item_to_show(d: dict, base: str, venue: str) -> Show | None:
    flat = _flatten(d)
    _, title = _first(flat, TITLE_KEYS, lambda v: isinstance(v, str) and 1 < len(v.strip()) < 200
                      and not v.startswith(("http", "/")))
    dpath, dval = _first(flat, DATE_KEYS, lambda v: to_start(v) is not None)
    if not title or not dval:
        return None
    start = to_start(dval)
    if start and "T" not in start:  # look for a sibling time field
        for path, v in flat:
            if path[:-1] == dpath[:-1] and path[-1] in TIME_KEYS and isinstance(v, str):
                from .core import _clock
                c = _clock(v)
                if c:
                    start = f"{start}T{c}"
                    break
    _, url = _first(flat, URL_KEYS, lambda v: isinstance(v, str) and v.startswith(("http", "/")))
    _, image = _first(flat, ["image", "image_url", "imageurl", "img", "thumbnail", "poster", "photo", "src"],
                      lambda v: isinstance(v, str) and v.startswith(("http", "//", "/")))
    support = []
    for path, v in flat:
        if path[-1] in SUPPORT_KEYS:
            support = _split_support(v) if isinstance(v, str) else _names(v)
            if support:
                break
    status = None
    for path, v in flat:
        if path[-1] in ("status", "eventstatus", "event_status", "state") and isinstance(v, str):
            m = STATUS_RE.search(v.replace("_", " "))
            if m:
                status = m.group(0).title()
        if path[-1] in ("soldout", "sold_out", "is_sold_out", "issoldout") and v is True:
            status = "Sold Out"
    return Show(title=clean(title), venue=venue, start=start, url=urljoin(base, url) if url else None,
                support=[s for s in support if s.lower() not in title.lower()],
                image=urljoin(base, image) if image else None, status=status, source="network-json")


def extract_network_json(captured: list, base: str, venue: str) -> list[Candidate]:
    out = []
    for _url, data in captured:
        for lst in _lists(data):
            items = [x for x in lst if isinstance(x, dict)]
            if len(items) < 2:
                continue
            got = [(s, json.dumps(it)) for it in items if (s := _item_to_show(it, base, venue))]
            if len(got) >= max(2, 0.6 * len(items)):
                out.extend(got)
    return out


# ---------------------------------------------------------------- 4. DOM heuristics

def _days(text: str) -> set[str]:
    text = ONSALE_RE.sub(" ", text)
    found = set()
    for m in DATE_RE.finditer(text):
        d = parse_when(m.group(0))
        if d:
            found.add(d[:10])
    return found


def _good_title(t: str, venue: str) -> bool:
    if not 2 <= len(t) <= 160 or NOT_TITLE_RE.match(t) or CTA_RE.match(t):
        return False
    if venue and t.lower() == venue.lower():
        return False
    if re.search(r"\bpresents?:?$", t, re.I) or t.startswith("@"):
        return False
    stripped = DATE_RE.sub("", t)
    stripped = re.sub(r"\b\d{1,2}(:\d{2})?\s*[ap]\.?m\.?|\bdoors?\b|\bshow\b|[^\w]", "", stripped, flags=re.I)
    return len(stripped) >= 2 and not STATUS_RE.fullmatch(t.strip())


def _card_title(card: Tag, venue: str) -> str | None:
    for h in card.find_all(re.compile(r"^h[1-6]$")):
        t = clean(h.get_text(" ", strip=True))
        if _good_title(t, venue):
            return t
    for el in card.find_all(class_=re.compile(r"title|name|artist|headlin|performer", re.I)):
        t = clean(el.get_text(" ", strip=True))
        if _good_title(t, venue):
            return t
    for a in sorted(card.find_all("a"), key=lambda a: -len(a.get_text(strip=True))):
        t = clean(a.get_text(" ", strip=True))
        if _good_title(t, venue):
            return t
    for line in card.get_text("\n", strip=True).split("\n"):
        t = clean(line)
        if _good_title(t, venue) and not DATE_RE.search(t):
            return t
    return None


def _card_support(card: Tag, title: str) -> list[str]:
    for el in card.find_all(class_=re.compile(r"support|opener|opening|subtitle|supporting|with|lineup|tagline", re.I)):
        t = clean(el.get_text(" ", strip=True))
        if t and t != title and title not in t:
            return _split_support(t)
    for line in card.get_text("\n", strip=True).split("\n"):
        if re.match(r"\s*(?:with\b|w/|special guests?\b|feat\.|featuring\b)", line, re.I):
            return _split_support(line)
    return []


def _is_ticket_link(a: Tag) -> bool:
    return bool(TICKET_HOST_RE.search(a.get("href", "")) or CTA_RE.match(a.get_text(" ", strip=True)))


INFO_LINE_RE = re.compile(r"^\s*(?:\$|free\b|all\s+ages|\d{1,2}\s*\+|tickets?\b|sold\s*out|doors?\b|tba\b|"
                          r"ages?\b|\(?\d{1,2}\+)", re.I)


def _cell_lines(cell: Tag) -> List[str]:
    """Text of a table cell split at <br>/<p>, keeping links on the same line."""
    c = copy.copy(cell)
    for br in c.find_all("br"):
        br.replace_with("\n")
    for blk in c.find_all(["p", "div", "li"]):
        blk.insert_after("\n")
    return [clean(line) for line in c.get_text("").split("\n") if clean(line)]


def _residue(cell: Tag) -> int:
    t = cell.get_text(" ", strip=True)
    t = TIME_RE.sub("", DATE_RE.sub("", t))
    return len(re.sub(r"[\W_]+", "", t))


def extract_table_rows(soup: BeautifulSoup, base: str, venue: str):
    """Calendar tables (e.g. bostonshows.org): one row per show, a date/time cell
    and an event cell whose first line is the comma-separated lineup."""
    out: List[Candidate] = []
    rows: List[Tag] = []
    for tr in soup.find_all("tr"):
        cells = tr.find_all(["td", "th"], recursive=False)
        if len(cells) < 2:
            continue
        text = tr.get_text("\n", strip=True)
        if len(_days(text)) != 1:
            continue
        start = parse_when(text)
        event = max(cells, key=_residue)
        if not start or _residue(event) < 2:
            continue
        lines = [ln for ln in _cell_lines(event) if not INFO_LINE_RE.match(ln) and not
                 (DATE_RE.search(ln) and len(DATE_RE.sub("", ln).strip()) < 4)]
        if not lines:
            continue
        acts = [a.strip() for a in re.split(r",\s+|\s+/\s+", lines[0]) if a.strip()]
        title = acts[0]
        support = [re.sub(r"^(?:with|w/|feat\.?|featuring)\s+", "", a, flags=re.I) for a in acts[1:]]
        if not _good_title(title, venue):
            continue
        link = event.find("a", href=True)
        status = STATUS_RE.search(text)
        out.append((Show(title=title, venue=venue, start=start,
                         url=urljoin(base, link["href"]) if link is not None else None,
                         support=support, status=clean(status.group(0)).title() if status else None,
                         source="table"), text))
        rows.append(tr)
    return out, rows


def extract_dom(soup: BeautifulSoup, base: str, venue: str) -> list[Candidate]:
    for junk in soup(["script", "style", "noscript", "template", "svg"]):
        junk.decompose()
    table_cands, table_rows = extract_table_rows(soup, base, venue)
    row_ids = {id(r) for r in table_rows}
    candidates: dict[int, Tag] = {}

    # (a) climb from each ticket/CTA link to the smallest ancestor that holds a date
    for a in soup.find_all("a", href=True):
        if not _is_ticket_link(a):
            continue
        el = a
        for _ in range(8):
            if el.parent is None or el.parent.name in ("body", "html", "[document]"):
                break
            el = el.parent
            days = _days(el.get_text("\n", strip=True))
            if len(days) == 1:
                candidates[id(el)] = el
                break
            if len(days) > 1:
                break

    # (b) elements whose class looks like an event card and that hold exactly one date
    for el in soup.find_all(class_=CARD_CLASS_RE):
        if el.name in ("div", "li", "article", "section", "a", "tr") and len(el.get_text(strip=True)) < 1500:
            if len(_days(el.get_text("\n", strip=True))) == 1:
                candidates[id(el)] = el

    # keep the outermost single-date container (an inner 'event-date' div is not a card)
    cards = [el for el in candidates.values()
             if not any(id(p) in candidates for p in el.parents)]
    # rows already handled by the table reader
    cards = [el for el in cards if id(el) not in row_ids and not any(id(p) in row_ids for p in el.parents)
             and not (el.name in ("table", "tbody") or any(id(r) in row_ids for r in el.find_all("tr")))]

    out = list(table_cands)
    for card in cards:
        text = card.get_text("\n", strip=True)
        title = _card_title(card, venue)
        start = parse_when(text)
        if not title or not start:
            continue
        links = card.find_all("a", href=True) if card.name != "a" else [card]
        tix = next((a for a in links if _is_ticket_link(a)), None)
        link = tix or next((a for a in links if not a["href"].startswith(("#", "javascript", "mailto", "tel"))), None)
        img = card.find("img")
        src = None
        if img is not None:
            src = img.get("src") or img.get("data-src") or (img.get("srcset") or "").split(" ")[0] or None
        status = STATUS_RE.search(text)
        price = PRICE_RE.search(text)
        out.append((Show(title=title, venue=venue, start=start,
                         url=urljoin(base, link["href"]) if link is not None else None,
                         support=_card_support(card, title), image=urljoin(base, src) if src else None,
                         status=clean(status.group(0)).title() if status else None,
                         price=price.group(0) if price else None, source="dom"), text))
    return out


# ---------------------------------------------------------------- entry point

def make_soup(html: str) -> BeautifulSoup:
    try:
        return BeautifulSoup(html, "lxml")
    except Exception:  # lxml not installed
        return BeautifulSoup(html, "html.parser")


NEXT_TEXT_RE = re.compile(r"^\s*(?:next(?:\s+page)?|older(?:\s+(?:events|posts))?|more\s+events)\s*[»›>]*\s*$"
                          r"|^\s*[»›]\s*$", re.I)


def find_next_page(html: str, current: str) -> str | None:
    """URL of the 'Next »' page of a paginated listing, if there is one."""
    soup = make_soup(html)
    link = soup.find("a", href=True, rel=lambda r: bool(r) and "next" in r)
    if link is None:
        link = next((a for a in soup.find_all("a", href=True)
                     if NEXT_TEXT_RE.match(a.get_text(" ", strip=True))), None)
    if link is None:
        return None
    url = urljoin(current, link["href"])
    if urlparse(url).netloc != urlparse(current).netloc or url.rstrip("/") == current.rstrip("/"):
        return None
    return url


def extract_candidates(html: str, captured: list, base: str, venue: str,
                       selectors: dict | None = None) -> list[Candidate]:
    soup = make_soup(html)
    cands: list[Candidate] = []
    if selectors and selectors.get("card"):
        cands += extract_selectors(soup, base, venue, selectors)
    cands += extract_jsonld(soup, base, venue)
    cands += extract_network_json(captured, base, venue)
    if not any(s.source == "selectors" for s, _ in cands):
        cands += extract_dom(soup, base, venue)
    return cands


def extract_all(html: str, captured: list, base: str, venue: str, selectors: dict | None = None,
                match: str | None = None) -> list[Show]:
    cands = extract_candidates(html, captured, base, venue, selectors)
    if match:
        rx = re.compile(match, re.I)
        cands = [c for c in cands if rx.search(c[1])]
    return [s for s, _ in cands]
