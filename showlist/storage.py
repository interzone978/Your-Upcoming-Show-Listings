"""Where settings and scan results live: %APPDATA%\\ShowList on Windows."""
from __future__ import annotations

import copy
import json
import os
import sys
from pathlib import Path

DEFAULT_VENUES = [
    {"name": "Brighton Music Hall",
     "url": "https://bostonshows.org/venues/brighton-music-hall.html",
     "ticketmaster_venue_id": "KovZpapwne"},
    {"name": "MGM Music Hall at Fenway",
     "url": "https://bostonshows.org/venues/mgm-music-hall.html"},
    {"name": "Roadrunner",
     "url": "https://bostonshows.org/venues/roadrunner.html"},
    {"name": "The Middle East",
     "url": "https://mideastclub.com/",
     # Sonia has its own entry below, so its shows are skipped here
     "exclude": r"@\s*Sonia\b",
     # "@ Middle East - Zuzu" -> room "Zuzu"
     "room_pattern": r"@\s*(?:the\s+)?(?:middle\s+east\s*[-–—]?\s*)?([A-Za-z][A-Za-z /&']{1,30})"},
    {"name": "Sonia",
     "url": "https://mideastclub.com/sonia/"},
    {"name": "Crystal Ballroom",
     "url": "https://bostonshows.org/venues/crystal-ballroom.html"},
    {"name": "The Sinclair",
     "url": "https://bostonshows.org/venues/the-sinclair.html"},
    {"name": "O'Brien's Pub",
     "url": "https://bostonshows.org/venues/obriens-pub.html"},
    {"name": "Paradise Rock Club",
     "url": "https://bostonshows.org/venues/paradise-rock-club.html"},
    {"name": "Arts at the Armory",
     "url": "https://bostonshows.org/venues/arts-at-the-armory.html"},
    {"name": "Deep Cuts",
     "url": "https://bostonshows.org/venues/deep-cuts.html"},
    {"name": "House of Blues",
     "url": "https://bostonshows.org/venues/house-of-blues.html"},
    {"name": "Leader Bank Pavilion",
     "url": "https://bostonshows.org/venues/leader-bank-pavilion.html"},
    {"name": "Rockwell",
     "url": "https://bostonshows.org/venues/the-rockwell.html"},
    {"name": "Royale",
     "url": "https://bostonshows.org/venues/royale.html"},
    {"name": "Suffolk Downs",
     "url": "https://bostonshows.org/venues/suffolk-downs.html"},
    {"name": "Warehouse XI",
     "url": "https://bostonshows.org/venues/warehouse-xi.html"},
]
_ADDED_IN_V5 = ["Arts at the Armory", "Deep Cuts", "House of Blues", "Leader Bank Pavilion", "Rockwell", "Royale",
                "Suffolk Downs", "Warehouse XI"]

CONFIG_VERSION = 5
_OLD_CRYSTAL = "https://www.crystalballroomboston.com/events/"

VENUE_DEFAULTS = {
    "name": "", "url": "", "enabled": True,
    "follow_pages": True,       # follow "Next »" links on paginated listings
    "max_pages": 12,
    "exclude": "",              # regex: skip shows whose text matches
    "room_pattern": "",         # regex with one group: room/stage name
    "match": "",                # regex: keep only shows whose text matches
    "ticketmaster_venue_id": "",
    "click": "",                # e.g. "text=View All Shows"
    "selectors": {},            # optional CSS selectors (card/title/date/time/support)
}

DEFAULT_CONFIG = {
    "version": CONFIG_VERSION,
    "venues": DEFAULT_VENUES,
    "auto_scan_hours": 12,      # rescan on startup if results are older than this
    "new_days": 7,              # how long a newly listed show is marked NEW
    "ticketmaster_api_key": "",
    "lastfm_user": "",          # filled in by the user in Settings
    "lastfm_api_key": "",       # optional, the user's own key (stored encrypted)
    "window": {},               # remembered window size/position
    "venue_sort": "custom",     # custom (Venues page order) | az | za
    "email": {
        "enabled": False,
        "to": "",
        "from": "",
        "smtp_server": "smtp.gmail.com",
        "smtp_port": 587,
        "security": "STARTTLS",  # STARTTLS | SSL | None
        "username": "",
        "password": "",          # stored encrypted (Windows DPAPI)
        "day": "Monday",
        "time": "08:00",
        "days_ahead": 0,         # 0 = all upcoming shows
    },
}


def data_dir() -> Path:
    base = os.environ.get("SHOWLIST_HOME")
    if base:
        d = Path(base)
    elif sys.platform == "win32":
        d = Path(os.environ.get("APPDATA", Path.home())) / "ShowList"
    elif sys.platform == "darwin":
        d = Path.home() / "Library" / "Application Support" / "ShowList"
    else:
        d = Path.home() / ".showlist"
    d.mkdir(parents=True, exist_ok=True)
    return d


def venue_with_defaults(v: dict) -> dict:
    out = copy.deepcopy(VENUE_DEFAULTS)
    out.update(v)
    return out


def load_config() -> dict:
    path = data_dir() / "config.json"
    cfg = copy.deepcopy(DEFAULT_CONFIG)
    if path.exists():
        try:
            saved = json.loads(path.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            saved = {}
        email = {**cfg["email"], **saved.get("email", {})}
        cfg.update(saved)
        cfg["email"] = email
        if int(saved.get("version", 1)) < CONFIG_VERSION:
            _migrate(cfg, int(saved.get("version", 1)))
    cfg["venues"] = [venue_with_defaults(v) for v in cfg["venues"]]
    return cfg


def _migrate(cfg: dict, version: int) -> None:
    """Bring a config saved by an older ShowList up to date (keeps the user's own venues).
    Built-in venues are never added back once the user has used “Remove all venues”."""
    cleared = bool(cfg.get("venues_cleared"))
    if version < 2:
        names = {v.get("name", "").lower() for v in cfg["venues"]}
        for v in cfg["venues"]:
            if v.get("url") == _OLD_CRYSTAL:
                v["url"] = "https://bostonshows.org/venues/crystal-ballroom.html"
        for d in DEFAULT_VENUES:
            if d["name"] in ("The Sinclair", "O'Brien's Pub") and d["name"].lower() not in names:
                if not cleared:
                    cfg["venues"].append(copy.deepcopy(d))
    if version < 5:
        names = {v.get("name", "").lower() for v in cfg["venues"]}
        for d in DEFAULT_VENUES:
            if d["name"] in _ADDED_IN_V5 and d["name"].lower() not in names:
                if not cleared:
                    cfg["venues"].append(copy.deepcopy(d))
    if version < 4:
        moved = {"https://crossroadspresents.com/pages/brighton-music-hall":
                 "https://bostonshows.org/venues/brighton-music-hall.html",
                 "https://crossroadspresents.com/pages/mgm-fenway-music-hall":
                 "https://bostonshows.org/venues/mgm-music-hall.html",
                 "https://roadrunnerboston.com/calendar": "https://bostonshows.org/venues/roadrunner.html",
                 "https://roadrunnerboston.com/": "https://bostonshows.org/venues/roadrunner.html"}
        for v in cfg["venues"]:
            if v.get("url") in moved:          # only addresses the user never changed
                v["url"] = moved[v["url"]]
    if version < 3:
        names = {v.get("name", "").lower() for v in cfg["venues"]}
        for d in DEFAULT_VENUES:
            if d["name"] == "Paradise Rock Club" and d["name"].lower() not in names:
                if not cleared:
                    cfg["venues"].append(copy.deepcopy(d))
    cfg["version"] = CONFIG_VERSION
    cfg["_needs_scan"] = True          # rescan once so the new venues/addresses show up
    save_config(cfg)


def save_config(cfg: dict) -> None:
    path = data_dir() / "config.json"
    tmp = path.with_suffix(".tmp")
    data = {k: v for k, v in cfg.items() if not k.startswith("_")}
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def _load(name: str, default):
    path = data_dir() / name
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            pass
    return default


def _save(name: str, data) -> None:
    path = data_dir() / name
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
    os.replace(tmp, path)


def load_results() -> dict:
    return _load("shows.json", {"scanned_at": None, "venues": {}})


def save_results(data: dict) -> None:
    _save("shows.json", data)


def load_seen() -> dict:
    return _load("seen.json", {})


def save_seen(data: dict) -> None:
    _save("seen.json", data)


def load_saved() -> dict:
    """Shows saved to My Calendar, keyed by Show.key."""
    return _load("saved.json", {})


def save_saved(data: dict) -> None:
    _save("saved.json", data)


def load_lastfm() -> dict:
    """Top artists imported from Last.fm (see lastfm.py)."""
    return _load("lastfm.json", {})


def save_lastfm(data: dict) -> None:
    _save("lastfm.json", data)


def _sort_name(name: str) -> str:
    n = name.strip().lower()
    return n[4:] if n.startswith("the ") else n


def ordered_venues(cfg: dict) -> list:
    """Enabled venues in the order chosen with the venue sort (A–Z, Z–A or the Venues page order)."""
    venues = [v for v in cfg["venues"] if v.get("enabled", True)]
    mode = cfg.get("venue_sort", "custom")
    if mode in ("az", "za"):
        venues.sort(key=lambda v: _sort_name(v["name"]), reverse=(mode == "za"))
    return venues
