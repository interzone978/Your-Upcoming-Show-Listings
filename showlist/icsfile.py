"""Export saved shows as an .ics file (opens in Outlook, Google Calendar, Apple Calendar)."""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import List

from .core import Show


def _esc(s: str) -> str:
    return s.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def _fold(line: str) -> str:
    out, b = [], line.encode()
    while len(b) > 74:
        cut = 74
        while (b[cut] & 0xC0) == 0x80:
            cut -= 1
        out.append(b[:cut].decode())
        b = b" " + b[cut:]
    out.append(b.decode())
    return "\r\n".join(out)


def write_ics(shows: List[Show], path: str, tz: str = "America/New_York") -> int:
    stamp = datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//ShowList//EN", "CALSCALE:GREGORIAN",
             "X-WR-CALNAME:My shows", f"X-WR-TIMEZONE:{tz}"]
    n = 0
    for s in shows:
        if not s.start:
            continue
        n += 1
        lines += ["BEGIN:VEVENT", f"UID:{s.key}@showlist", f"DTSTAMP:{stamp}"]
        if "T" in s.start:
            dt = datetime.fromisoformat(s.start)
            lines += [f"DTSTART;TZID={tz}:{dt:%Y%m%dT%H%M%S}",
                      f"DTEND;TZID={tz}:{dt + timedelta(hours=3):%Y%m%dT%H%M%S}"]
        else:
            d = datetime.fromisoformat(s.start)
            lines += [f"DTSTART;VALUE=DATE:{d:%Y%m%d}", f"DTEND;VALUE=DATE:{d + timedelta(days=1):%Y%m%d}"]
        lines.append(f"SUMMARY:{_esc(s.title)}")
        lines.append(f"LOCATION:{_esc(s.venue + (' – ' + s.room if s.room else ''))}")
        desc = []
        if s.support:
            desc.append("With " + ", ".join(s.support))
        if s.url:
            desc.append("Tickets: " + s.url)
            lines.append(f"URL:{s.url}")
        if desc:
            lines.append(f"DESCRIPTION:{_esc(chr(10).join(desc))}")
        lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write("\r\n".join(_fold(x) for x in lines) + "\r\n")
    return n
