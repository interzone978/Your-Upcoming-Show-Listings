"""Shared data model, date parsing and de-duplication."""
from __future__ import annotations

import hashlib
import re
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timedelta

from dateutil import parser as dparser


@dataclass
class Show:
    title: str
    venue: str
    start: str | None = None          # "YYYY-MM-DDTHH:MM" or "YYYY-MM-DD" (venue-local time)
    url: str | None = None
    support: list[str] = field(default_factory=list)
    image: str | None = None
    price: str | None = None
    status: str | None = None         # Sold Out / Cancelled / Postponed ...
    room: str | None = None           # e.g. "Upstairs" at the Middle East
    source: str = ""                  # ticketmaster / jsonld / network-json / dom / selectors
    first_seen: str | None = None
    is_new: bool = False
    stale: bool = False               # carried over because the venue failed this run

    @property
    def day(self) -> str | None:
        return (self.start or "")[:10] or None

    @property
    def key(self) -> str:
        raw = f"{self.venue.lower()}|{self.day or ''}|{norm_title(self.title)}"
        return hashlib.sha1(raw.encode()).hexdigest()[:16]

    def to_dict(self) -> dict:
        d = asdict(self)
        d["key"] = self.key
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "Show":
        return cls(**{k: v for k, v in d.items() if k in cls.__dataclass_fields__})


# ---------------------------------------------------------------- titles

_TITLE_SPLIT = re.compile(r"\s*(?::|\s[-–—|]\s|\bw/|\bwith\b|\bfeat\.?|\(|\[)\s*", re.I)


def norm_title(title: str) -> str:
    """Headliner-ish normalised form, so 'Curtis Harding: North American Tour'
    and 'Curtis Harding' are treated as the same show."""
    head = _TITLE_SPLIT.split(title or "", maxsplit=1)[0] or title or ""
    return re.sub(r"[^a-z0-9]+", "", head.lower())[:30]


def clean(text: str | None) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


# ---------------------------------------------------------------- dates

_MON = (r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|"
        r"sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\.?")
_DOW = r"(?:mon|tues?|wed(?:nes)?|thu(?:rs?)?|fri|sat(?:ur)?|sun)(?:day)?\.?,?\s*"

DATE_RE = re.compile("|".join([
    r"\b\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2})?)?",
    rf"\b(?:{_DOW})?{_MON}\s+\d{{1,2}}(?:st|nd|rd|th)?\b(?:,?\s+\d{{4}})?",
    rf"\b(?:{_DOW})?\d{{1,2}}(?:st|nd|rd|th)?\s+{_MON}\b(?:,?\s+\d{{4}})?",
    rf"\b(?:{_DOW})?\d{{1,2}}/\d{{1,2}}(?:/\d{{2,4}})?\b",
    rf"\b{_DOW}\d{{1,2}}\.\d{{1,2}}(?:\.\d{{2,4}})?\b",          # "Fri 11.20" (weekday required)
]), re.I)
TIME_RE = re.compile(r"\b(\d{1,2})(?::(\d{2}))?\s*([ap])\.?\s?m\b\.?", re.I)
SHOW_TIME_RE = re.compile(r"\bshow(?:time)?s?\b[^0-9]{0,12}(\d{1,2}(?::\d{2})?\s*[ap]\.?\s?m)", re.I)
ONSALE_RE = re.compile(r"\b(?:on[\s-]*sale|pre[\s-]*sale|announced?|added)\b[^\n|]{0,40}", re.I)
_DOW_IDX = {"mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6}


def _clock(s: str) -> str | None:
    m = TIME_RE.search(s)
    if not m:
        m24 = re.search(r"\b([01]?\d|2[0-3]):([0-5]\d)(?::\d{2})?\b", s)
        return f"{int(m24.group(1)):02d}:{m24.group(2)}" if m24 else None
    h, mi, ap = int(m.group(1)), int(m.group(2) or 0), m.group(3).lower()
    if h > 12:
        return None
    h = h % 12 + (12 if ap == "p" else 0)
    return f"{h:02d}:{mi:02d}"


def parse_when(text: str | None, today: date | None = None) -> str | None:
    """Find the first event date (and show time) in free text such as
    'Fri, Dec 5 · Doors 7PM / Show 8PM'. Year-less dates roll forward."""
    if not text:
        return None
    today = today or date.today()
    text = ONSALE_RE.sub(" ", text)
    for m in DATE_RE.finditer(text):
        s = m.group(0)
        if not re.match(r"\d{4}-", s):
            s = re.sub(r"(\d{1,2})\.(\d{1,2})", r"\1/\2", s)   # 11.20 -> 11/20
        try:
            dt = dparser.parse(s, default=datetime(today.year, 1, 1), fuzzy=True)
        except (ValueError, OverflowError):
            continue
        has_year = bool(re.search(r"\d{4}|\d{1,2}/\d{1,2}/\d{2}", s))
        if not has_year:
            dow = re.match(r"\s*([a-z]{3})", s, re.I)
            want = _DOW_IDX.get(dow.group(1).lower()) if dow else None
            for yr in (today.year, today.year + 1, today.year - 1):
                try:
                    cand = dt.replace(year=yr)
                except ValueError:
                    continue
                if want is not None and cand.weekday() != want:
                    continue
                if cand.date() >= today - timedelta(days=60) or want is not None:
                    dt = cand
                    break
        day = dt.date().isoformat()
        if re.search(r"[T ]\d{2}:\d{2}", s):
            return f"{day}T{dt:%H:%M}"
        sm = SHOW_TIME_RE.search(text)
        clock = _clock(sm.group(1)) if sm else _clock(text)
        return f"{day}T{clock}" if clock else day
    return None


def to_start(value, today: date | None = None) -> str | None:
    """Normalise a structured date value (ISO string, epoch, free text)."""
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)) and value > 10**8:
        ts = value / 1000 if value > 10**11 else value
        return datetime.fromtimestamp(ts).strftime("%Y-%m-%dT%H:%M")
    if not isinstance(value, str):
        return None
    v = value.strip()
    if re.match(r"^\d{4}-\d{2}-\d{2}", v):
        try:
            dt = dparser.isoparse(v)
        except ValueError:
            return v[:10]
        if len(v) <= 10:
            return dt.date().isoformat()
        return dt.replace(tzinfo=None).strftime("%Y-%m-%dT%H:%M")
    return parse_when(v, today)


# ---------------------------------------------------------------- merging

def dedupe(shows: list[Show]) -> list[Show]:
    """Merge duplicates (same venue, day and headliner). Earlier entries win,
    later ones only fill in missing fields."""
    out: dict[str, Show] = {}
    for s in shows:
        k = s.key
        if k not in out:
            out[k] = s
            continue
        keep = out[k]
        for f in ("start", "url", "image", "price", "status"):
            cur, new = getattr(keep, f), getattr(s, f)
            if not cur and new:
                setattr(keep, f, new)
            elif f == "start" and cur and new and len(new) > len(cur) and new.startswith(cur):
                keep.start = new  # gained a time
        if not keep.support and s.support:
            keep.support = s.support
    return list(out.values())
