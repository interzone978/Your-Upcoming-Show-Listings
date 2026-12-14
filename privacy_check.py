"""Run by build.bat / build.command before building.

Stops the build if anything personal could end up inside ShowList.exe / ShowList.app:
  * saved-data files (settings, scan results, saved shows, Last.fm lists, logs, browser profiles)
  * anything that looks like a real email address or a Last.fm API key / secret in the source
  * built-in defaults that aren't empty (usernames, email addresses, passwords, keys)
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SKIP_DIRS = {".venv", "build", "dist", "dmg", "__pycache__", ".git"}
DATA_FILES = {"config.json", "shows.json", "seen.json", "saved.json", "lastfm.json", "lastfm_debug.html",
              "showlist.log", "schedule.log"}
DATA_DIRS = {"lastfm-browser"}
TEXT_EXT = {".py", ".pyw", ".md", ".txt", ".bat", ".command", ".iss", ".json", ".html", ".cfg", ".ini", ".spec"}
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
ALLOWED_EMAIL = re.compile(r"@(example\.(com|org|net)|anthropic\.com)$", re.I)
HEX32 = re.compile(r"(?<![0-9a-fA-F])[0-9a-fA-F]{32}(?![0-9a-fA-F])")


def main() -> int:
    problems = []
    for path in ROOT.rglob("*"):
        rel = path.relative_to(ROOT)
        if any(part in SKIP_DIRS for part in rel.parts):
            continue
        if path.is_dir() and path.name in DATA_DIRS:
            problems.append(f"{rel}  (a saved browser profile)")
        if not path.is_file():
            continue
        if path.name in DATA_FILES or path.suffix == ".log":
            problems.append(f"{rel}  (a personal data file)")
            continue
        if path.suffix.lower() not in TEXT_EXT or path.name == "privacy_check.py":
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        for m in EMAIL.finditer(text):
            if not ALLOWED_EMAIL.search(m.group(0)):
                problems.append(f"{rel}  contains an email address: {m.group(0)}")
        for m in HEX32.finditer(text):
            problems.append(f"{rel}  contains something that looks like an API key: {m.group(0)[:6]}…")

    sys.path.insert(0, str(ROOT))
    try:
        from showlist import storage
        cfg = storage.DEFAULT_CONFIG
        for key in ("lastfm_user", "lastfm_api_key", "ticketmaster_api_key"):
            if cfg.get(key):
                problems.append(f"built-in setting '{key}' is not empty")
        for key in ("to", "from", "username", "password"):
            if cfg["email"].get(key):
                problems.append(f"built-in email setting '{key}' is not empty")
    except Exception as e:  # noqa: BLE001
        problems.append(f"couldn't check the built-in settings ({e})")

    if problems:
        print("\n PRIVACY CHECK FAILED – these could put personal information into the app:\n")
        for p in problems:
            print("   - " + p)
        print("\n Remove them from this folder, then build again.\n")
        return 1
    print(" Privacy check passed – no personal information in the build.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
