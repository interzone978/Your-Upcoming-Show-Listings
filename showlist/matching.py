"""Match show listings against a list of favourite artists (from Last.fm).

Deliberately conservative: a short one-word artist name ("Low", "Cleo") only
matches when it is the whole act name; longer names may also match inside a
billing such as "Curtis Harding: North American Tour"."""
from __future__ import annotations

import re
import unicodedata
from typing import Dict, List, Optional, Tuple

from .core import Show

_SPLIT = re.compile(r"\s*(?::|\s[-–—|]\s|\bw/|\bwith\b|\bfeat\.?|\bfeaturing\b|\bpresents?\b|[()\[\],/+]|"
                    r"\s(?:and|&)\s(?=[A-Z]))\s*", re.I)


def norm(name: str) -> str:
    s = unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode().lower()
    s = s.replace("&", " and ")
    s = re.sub(r"[^a-z0-9]+", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    s = re.sub(r"^the ", "", s)
    return s


def _distinctive(n: str) -> bool:
    words = n.split()
    return len(n) >= 8 or (len(words) >= 2 and len(n) >= 6)


def _acts(text: str) -> List[str]:
    parts = [text] + [p for p in _SPLIT.split(text) if p and p.strip()]
    out, seen = [], set()
    for p in parts:
        n = norm(p)
        if n and n not in seen:
            seen.add(n)
            out.append(n)
    return out


class ArtistIndex:
    def __init__(self, artists: List[dict]):
        self.exact: Dict[str, dict] = {}
        self.long: List[Tuple[str, dict]] = []
        for a in sorted(artists, key=lambda a: a.get("rank") or 10**6):
            n = norm(a.get("name", ""))
            if not n or n in self.exact:
                continue
            self.exact[n] = a
            if _distinctive(n):
                self.long.append((n, a))

    def __len__(self):
        return len(self.exact)

    def _find(self, texts: List[str]) -> Optional[dict]:
        best = None
        for text in texts:
            for c in _acts(text):
                hit = self.exact.get(c)
                if hit is None:
                    padded = f" {c} "
                    for n, a in self.long:
                        if f" {n} " in padded:
                            if hit is None or (a.get("rank") or 10**6) < (hit.get("rank") or 10**6):
                                hit = a
                if hit is not None and (best is None or (hit.get("rank") or 10**6) < (best.get("rank") or 10**6)):
                    best = hit
        return best

    def match(self, show: Show) -> Optional[Tuple[dict, str]]:
        """(artist, 'headliner' | 'support') for the best-ranked matching artist, or None."""
        head = self._find([show.title])
        sup = self._find(show.support) if show.support else None
        if head is not None and (sup is None or (head.get("rank") or 10**6) <= (sup.get("rank") or 10**6)):
            return head, "headliner"
        if sup is not None:
            return sup, "support"
        return None


def must_see(shows: List[Show], lastfm: Optional[dict]) -> List[Tuple[Show, dict, str]]:
    if not lastfm or not lastfm.get("artists"):
        return []
    index = ArtistIndex(lastfm["artists"])
    out = []
    for s in shows:
        m = index.match(s)
        if m:
            out.append((s, m[0], m[1]))
    out.sort(key=lambda t: (t[0].start or "", t[0].venue))
    return out


def match_label(artist: dict, where: str) -> str:
    rank = f"#{artist['rank']} " if artist.get("rank") else ""
    return f"{rank}{artist['name']}" + (" (support)" if where == "support" else "")
