"""ShowList – upcoming shows from venue websites.

  ShowList.exe                     open the window
  ShowList.exe --scan --email      scan all venues and send the email (used by the weekly schedule)
  ShowList.exe --scan              scan only
  ShowList.exe --test URL          print what a page yields (run from a console)
"""
import logging
import logging.handlers
import sys

from showlist import storage


def setup_logging() -> None:
    handlers = [logging.handlers.RotatingFileHandler(storage.data_dir() / "showlist.log",
                                                     maxBytes=500_000, backupCount=2, encoding="utf-8")]
    if sys.stderr is not None:          # no console in the windowed .exe
        handlers.append(logging.StreamHandler())
    logging.basicConfig(level=logging.INFO, handlers=handlers,
                        format="%(asctime)s %(levelname)s %(message)s", datefmt="%Y-%m-%d %H:%M")


def main() -> int:
    setup_logging()
    log = logging.getLogger("showlist")
    args = sys.argv[1:]

    if "--test" in args:
        from showlist import engine
        url = args[args.index("--test") + 1]
        for s in engine.test_url({"name": "Test", "url": url}, storage.load_config(), print):
            print(f"{engine.fmt_date(s.start):18}{engine.fmt_time(s.start):10}{s.title}   {engine.notes(s)}")
        return 0

    if "--scan" in args or "--email" in args:
        from showlist import emailer, engine
        cfg = storage.load_config()
        try:
            results = engine.scan_all(cfg, log.info) if "--scan" in args else storage.load_results()
            if "--email" in args:
                e = cfg["email"]
                subject, text, html = emailer.build_message(results, storage.ordered_venues(cfg), int(e.get("days_ahead") or 0),
                                                           storage.load_saved(), storage.load_lastfm())
                emailer.send(e, subject, text, html)
                log.info("Email sent to %s", e.get("to"))
        except Exception:
            log.exception("Scheduled run failed")
            return 1
        return 0

    from showlist.gui import run
    run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
