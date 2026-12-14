"""Ticketmaster Discovery API source.

Most Live Nation / Crossroads Presents venues sell through Ticketmaster, and the
Discovery API returns their full calendar as clean JSON. A free key is available
at https://developer.ticketmaster.com/ (5,000 calls/day).
"""
from __future__ import annotations

import time

import requests

from .core import Show

API = "https://app.ticketmaster.com/discovery/v2"


def _get(path: str, params: dict, session: requests.Session) -> dict:
    for attempt in range(3):
        r = session.get(f"{API}/{path}", params=params, timeout=30)
        if r.status_code == 429:  # rate limited
            time.sleep(2 + attempt * 2)
            continue
        r.raise_for_status()
        return r.json()
    r.raise_for_status()
    return {}


def show_from_event(ev: dict, venue_name: str) -> Show:
    start_info = (ev.get("dates") or {}).get("start") or {}
    day, clock = start_info.get("localDate"), start_info.get("localTime")
    start = f"{day}T{clock[:5]}" if day and clock else day

    name = ev.get("name") or "Untitled"
    attractions = [a.get("name") for a in (ev.get("_embedded") or {}).get("attractions", []) if a.get("name")]
    support = [a for a in attractions[1:] if a.lower() not in name.lower()]

    status_code = ((ev.get("dates") or {}).get("status") or {}).get("code", "")
    status = {"cancelled": "Cancelled", "postponed": "Postponed",
              "rescheduled": "Rescheduled", "offsale": "Off Sale"}.get(status_code)

    images = sorted((i for i in ev.get("images", []) if i.get("ratio") == "16_9"),
                    key=lambda i: i.get("width", 0))
    image = next((i["url"] for i in images if i.get("width", 0) >= 600), images[-1]["url"] if images else None)

    price = None
    if ev.get("priceRanges"):
        pr = ev["priceRanges"][0]
        lo, hi = pr.get("min"), pr.get("max")
        if lo is not None:
            price = f"${lo:,.0f}" + (f"–${hi:,.0f}" if hi and hi != lo else "")

    return Show(title=name, venue=venue_name, start=start, url=ev.get("url"), support=support,
                image=image, price=price, status=status, source="ticketmaster")


def fetch_venue(venue_id: str, api_key: str, venue_name: str, max_pages: int = 5) -> list[Show]:
    session = requests.Session()
    shows, page = [], 0
    while page < max_pages:
        data = _get("events.json", {"venueId": venue_id, "apikey": api_key, "size": 200,
                                    "page": page, "sort": "date,asc"}, session)
        for ev in (data.get("_embedded") or {}).get("events", []):
            shows.append(show_from_event(ev, venue_name))
        page += 1
        if page >= (data.get("page") or {}).get("totalPages", 0):
            break
        time.sleep(0.25)
    return shows


def find_venues(query: str, api_key: str, state: str | None = None) -> list[dict]:
    params = {"keyword": query, "apikey": api_key, "size": 20}
    if state:
        params["stateCode"] = state
    data = _get("venues.json", params, requests.Session())
    out = []
    for v in (data.get("_embedded") or {}).get("venues", []):
        out.append({
            "id": v.get("id"),
            "name": v.get("name"),
            "city": (v.get("city") or {}).get("name"),
            "state": (v.get("state") or {}).get("stateCode"),
            "upcoming": (v.get("upcomingEvents") or {}).get("_total"),
            "url": v.get("url"),
        })
    return out
