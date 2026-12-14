"""ShowList desktop window (tkinter – part of the standard Python install)."""
from __future__ import annotations

import calendar
import os
import queue
import re
import sys
import threading
import tkinter as tk
import webbrowser
from datetime import date, datetime, timedelta
from tkinter import filedialog, messagebox, ttk
from typing import Callable, Dict, List, Optional, Tuple

from . import __version__, emailer, engine, icsfile, lastfm, matching, schedule, storage
from .core import Show

APP_NAME = "ShowList"

# ---------------------------------------------------------------- look & feel
BG = "#f4f6f9"
CARD = "#ffffff"
BORDER = "#e2e6ed"
TEXT = "#1f2937"
MUTED = "#6b7280"
FAINT = "#9ca3af"
ACCENT = "#2f6fed"
ACCENT_DARK = "#1f56c9"
ACCENT_SOFT = "#e8f0fe"
SIDEBAR = "#161b26"
SIDEBAR_HOVER = "#1f2635"
SIDEBAR_ACTIVE = "#283143"
SIDEBAR_TEXT = "#aeb7c4"
NEW_BG = "#fff6d5"
STRIPE = "#fafbfc"
ERROR = "#c62828"
OUT_DAY = "#f8f9fb"
MUST = "#d9480f"

WIN = sys.platform == "win32"
MAC = sys.platform == "darwin"
FONT = "Segoe UI" if WIN else ("Helvetica Neue" if MAC else "Helvetica")
SEMI = "Segoe UI Semibold" if WIN else FONT
SEMI_W = "normal" if WIN else "bold"          # Segoe UI Semibold is already semi-bold
MONO = ("Consolas", 9) if WIN else (("Menlo", 9) if MAC else ("Courier", 9))
F_BODY = (FONT, 10)
F_SMALL = (FONT, 9)
F_TINY = (FONT, 8)

DEFAULT_SIZE = (1200, 760)      # a typical desktop-app size; fits a 1366×768 laptop
SCALE = 1.0                     # display scaling (125% → 1.25), set when the window opens


def px(n: float) -> int:
    """Pixel sizes are designed at 100% display scaling; scale them for the real display."""
    return int(round(n * SCALE))


def resource(name: str) -> str:
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return os.path.join(base, name)


def run_in_thread(widget: tk.Misc, work: Callable, done: Callable, progress: Optional[Callable] = None):
    """Run work(progress_cb) in a thread; call done(result, error) back on the Tk thread."""
    q: "queue.Queue" = queue.Queue()

    def target():
        try:
            q.put(("done", work(lambda m: q.put(("progress", m))), None))
        except Exception as e:  # noqa: BLE001 – shown to the user
            q.put(("done", None, e))

    def poll():
        try:
            while True:
                item = q.get_nowait()
                if item[0] == "progress":
                    if progress:
                        progress(item[1])
                else:
                    done(item[1], item[2])
                    return
        except queue.Empty:
            pass
        widget.after(150, poll)

    threading.Thread(target=target, daemon=True).start()
    widget.after(150, poll)


def when_text(iso: Optional[str]) -> str:
    if not iso:
        return "never"
    d = datetime.fromisoformat(iso)
    return f"{d:%a}, {d:%b} {d.day} at {engine.fmt_time(d.strftime('%Y-%m-%dT%H:%M'))}"


def short(text: str, n: int) -> str:
    return text if len(text) <= n else text[: n - 1].rstrip() + "…"


def card(parent: tk.Misc, **kw) -> tk.Frame:
    return tk.Frame(parent, bg=CARD, highlightthickness=1, highlightbackground=BORDER,
                    highlightcolor=BORDER, **kw)


def link_label(parent: tk.Misc, url: str, bg: str = CARD) -> tk.Label:
    lbl = tk.Label(parent, text=url, bg=bg, fg=ACCENT, cursor="hand2", font=(FONT, 9, "underline"), anchor="w")
    lbl.bind("<Button-1>", lambda e: webbrowser.open(lbl.cget("text")) if lbl.cget("text") else None)
    return lbl


def bind_menu(widget: tk.Misc, handler: Callable) -> None:
    """Right-click menu (Windows: right button; Mac: Control-click or two-finger click)."""
    widget.bind("<Button-3>", handler)
    if MAC:
        widget.bind("<Button-2>", handler)
        widget.bind("<Control-Button-1>", handler)


def open_tickets(show: Optional[Show]):
    if show is not None and show.url:
        webbrowser.open(show.url)


def setup_style(root: tk.Tk) -> None:
    style = ttk.Style(root)
    style.theme_use("clam")
    root.option_add("*Font", F_BODY)
    style.configure(".", font=F_BODY, background=CARD, foreground=TEXT, bordercolor=BORDER,
                    lightcolor=CARD, darkcolor=CARD, troughcolor=BG, focuscolor=ACCENT)
    style.configure("TFrame", background=CARD)
    style.configure("TLabel", background=CARD, foreground=TEXT)
    style.configure("Muted.TLabel", background=CARD, foreground=MUTED, font=F_SMALL)
    style.configure("Section.TLabel", background=CARD, foreground=TEXT, font=(SEMI, 12, SEMI_W))
    style.configure("TCheckbutton", background=CARD, foreground=TEXT)
    style.map("TCheckbutton", background=[("active", CARD)], indicatorcolor=[("selected", ACCENT), ("!selected", CARD)])

    style.configure("TButton", background=CARD, foreground=TEXT, bordercolor="#cfd5df", lightcolor=CARD,
                    darkcolor=CARD, padding=(px(12), px(5)), relief="flat", focusthickness=0)
    style.map("TButton", background=[("disabled", BG), ("pressed", "#e9edf3"), ("active", "#f1f4f8")],
              foreground=[("disabled", FAINT)], bordercolor=[("active", "#b9c1cd")])
    style.configure("Accent.TButton", background=ACCENT, foreground="white", bordercolor=ACCENT,
                    lightcolor=ACCENT, darkcolor=ACCENT, padding=(px(14), px(6)), font=(SEMI, 10, SEMI_W))
    style.map("Accent.TButton", background=[("disabled", "#9db8f3"), ("pressed", ACCENT_DARK), ("active", ACCENT_DARK)],
              foreground=[("disabled", "#eef3fd")], bordercolor=[("active", ACCENT_DARK)])

    style.configure("Flash.TButton", background=ACCENT_DARK, foreground="white", bordercolor=ACCENT_DARK,
                    lightcolor=ACCENT_DARK, darkcolor=ACCENT_DARK, padding=(px(14), px(6)), font=(SEMI, 10, SEMI_W))
    style.map("Flash.TButton", background=[("active", ACCENT_DARK)])
    style.configure("TEntry", fieldbackground=CARD, bordercolor="#cfd5df", lightcolor=CARD, darkcolor=CARD,
                    padding=(px(8), px(5)), insertcolor=TEXT)
    style.map("TEntry", bordercolor=[("focus", ACCENT)], lightcolor=[("focus", ACCENT)])
    style.configure("Search.TEntry", padding=(px(12), px(8)))
    style.configure("TCombobox", fieldbackground=CARD, background=CARD, bordercolor="#cfd5df", lightcolor=CARD,
                    darkcolor=CARD, arrowcolor=MUTED, padding=(px(8), px(5)))
    style.map("TCombobox", fieldbackground=[("readonly", CARD)], selectbackground=[("readonly", CARD)],
              selectforeground=[("readonly", TEXT)], bordercolor=[("focus", ACCENT)])

    style.configure("Vertical.TScrollbar", background="#d6dbe3", troughcolor=CARD, bordercolor=CARD,
                    lightcolor="#d6dbe3", darkcolor="#d6dbe3", arrowcolor=MUTED, gripcount=0, arrowsize=px(12))
    style.map("Vertical.TScrollbar", background=[("active", "#bcc3ce")])
    style.configure("Side.Horizontal.TProgressbar", troughcolor=SIDEBAR_ACTIVE, background=ACCENT,
                    bordercolor=SIDEBAR, lightcolor=ACCENT, darkcolor=ACCENT, thickness=px(4))

    for name, height in (("Shows.Treeview", 30), ("List.Treeview", 34), ("Compact.Treeview", 28)):
        style.configure(name, background=CARD, fieldbackground=CARD, foreground=TEXT, rowheight=px(height),
                        borderwidth=0, font=F_BODY)
        style.layout(name, [(name + ".treearea", {"sticky": "nswe"})])
        style.configure(name + ".Heading", background=CARD, foreground=MUTED, font=(SEMI, 9, SEMI_W), relief="flat",
                        borderwidth=0, padding=(px(6), px(7)), lightcolor=CARD, darkcolor=CARD, bordercolor=BORDER)
        style.map(name + ".Heading", background=[("active", STRIPE)])
        style.map(name, background=[("selected", "#dbe6fd")], foreground=[("selected", TEXT)])
    style.map("List.Treeview", background=[("selected", ACCENT_SOFT)], foreground=[("selected", ACCENT_DARK)])


# =====================================================================  reusable widgets

class NavItem(tk.Frame):
    def __init__(self, parent: tk.Misc, label: str, command: Callable):
        super().__init__(parent, bg=SIDEBAR, cursor="hand2")
        self.active = False
        self.bar = tk.Frame(self, bg=SIDEBAR, width=px(3))
        self.bar.pack(side="left", fill="y")
        self.lbl = tk.Label(self, text=label, bg=SIDEBAR, fg=SIDEBAR_TEXT, font=(FONT, 10), anchor="w",
                            padx=px(16), pady=px(8), cursor="hand2")
        self.lbl.pack(side="left", fill="x", expand=True)
        for w in (self, self.lbl):
            w.bind("<Button-1>", lambda e: command())
            w.bind("<Enter>", lambda e: self._paint(hover=True))
            w.bind("<Leave>", lambda e: self._paint())
        self.pack(fill="x")

    def set_text(self, text: str):
        self.lbl.configure(text=text)

    def set_active(self, active: bool):
        self.active = active
        self._paint()

    def _paint(self, hover: bool = False):
        bg = SIDEBAR_ACTIVE if self.active else (SIDEBAR_HOVER if hover else SIDEBAR)
        self.configure(bg=bg)
        self.lbl.configure(bg=bg, fg="white" if self.active else SIDEBAR_TEXT,
                           font=(SEMI, 10, SEMI_W) if self.active else (FONT, 10))
        self.bar.configure(bg=ACCENT if self.active else bg)


class ScrollFrame(tk.Frame):
    """A vertically scrolling area; put content in .inner."""

    def __init__(self, parent: tk.Misc, bg: str = BG):
        super().__init__(parent, bg=bg)
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0)
        sb = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.inner = tk.Frame(self.canvas, bg=bg)
        self._win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.canvas.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.inner.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self._win, width=e.width))
        self.bind("<Enter>", lambda e: self.bind_all("<MouseWheel>", self._wheel))
        self.bind("<Leave>", lambda e: self.unbind_all("<MouseWheel>"))

    def _wheel(self, e):
        self.canvas.yview_scroll(-1 if e.delta > 0 else 1, "units")


class PlaceholderEntry(ttk.Entry):
    """Entry that shows grey hint text while it is empty."""

    def __init__(self, parent: tk.Misc, variable: tk.StringVar, placeholder: str, **kw):
        super().__init__(parent, textvariable=variable, **kw)
        self.var = variable
        self.hint = tk.Label(self, text=placeholder, bg=CARD, fg=FAINT, font=F_BODY, cursor="xterm")
        self.hint.bind("<Button-1>", lambda e: self.focus_set())
        self.bind("<FocusIn>", lambda e: self._update(True), add="+")
        self.bind("<FocusOut>", lambda e: self._update(), add="+")
        variable.trace_add("write", lambda *a: self._update())
        self._update()

    def _update(self, focused: bool = False):
        if self.var.get() or focused:
            self.hint.place_forget()
        else:
            self.hint.place(x=px(9), rely=0.5, anchor="w")


class ShowTable(tk.Frame):
    """A Treeview of shows with a ♥ column: click the heart to save to My Calendar."""
    COLS = {"star": ("♥", 34, False, "center"), "date": ("DATE", 128, False, "w"), "time": ("TIME", 74, False, "w"),
            "show": ("SHOW", 210, True, "w"), "with": ("WITH", 150, True, "w"), "venue": ("VENUE", 150, False, "w"),
            "notes": ("NOTES", 100, False, "w"), "match": ("YOUR ARTIST", 180, False, "w")}

    def __init__(self, parent: tk.Misc, app: "App", columns: List[str]):
        super().__init__(parent, bg=CARD)
        self.app, self.columns = app, columns
        sb = ttk.Scrollbar(self, orient="vertical")
        sb.pack(side="right", fill="y")             # packed first so it is never squeezed out
        self.tree = ttk.Treeview(self, columns=columns, show="headings", style="Shows.Treeview", selectmode="browse",
                                 yscrollcommand=sb.set)
        sb.configure(command=self.tree.yview)
        for c in columns:
            title, width, stretch, anchor = self.COLS[c]
            self.tree.heading(c, text=title, anchor=anchor)  # type: ignore[arg-type]
            self.tree.column(c, width=px(width), minwidth=px(34), stretch=stretch, anchor=anchor)  # type: ignore[arg-type]
        self.tree.tag_configure("odd", background=STRIPE)
        self.tree.tag_configure("new", background=NEW_BG)
        self.tree.tag_configure("off", foreground=FAINT)
        self.tree.tag_configure("empty", foreground=MUTED)
        self.tree.pack(side="left", fill="both", expand=True)
        self.rows: Dict[str, Show] = {}
        self.labels: Dict[str, str] = {}
        self.listeners: List[Callable] = []
        self.tree.bind("<Double-1>", self._double)
        self.tree.bind("<Button-1>", self._heart_click, add="+")
        bind_menu(self.tree, self._menu)
        self.tree.bind("<<TreeviewSelect>>", lambda e: self.changed())

    def changed(self):
        for fn in self.listeners:
            fn()

    def _values(self, s: Show) -> list:
        m = {"star": "♥" if s.key in self.app.saved else "♡", "date": engine.fmt_date(s.start),
             "time": engine.fmt_time(s.start), "show": s.title, "with": ", ".join(s.support), "venue": s.venue,
             "notes": engine.notes(s), "match": self.labels.get(s.key, "")}
        return [m[c] if c == "star" else " " + m[c] for c in self.columns]

    def load(self, shows: List[Show], empty_text: str = "No upcoming shows.", labels: Optional[Dict[str, str]] = None):
        self.labels = labels or {}
        self.tree.delete(*self.tree.get_children())
        self.rows = {}
        for i, s in enumerate(shows):
            tags = ["odd"] if i % 2 else []
            if s.is_new:
                tags.append("new")
            if s.status and re.search(r"cancel|postpon", s.status, re.I):
                tags.append("off")
            iid = self.tree.insert("", "end", values=self._values(s), tags=tags)
            self.rows[iid] = s
        if not shows:
            self.tree.insert("", "end", values=[" " + empty_text if c == "show" else "" for c in self.columns],
                             tags=["empty"])
        self.changed()

    def refresh_stars(self):
        if "star" in self.columns:
            for iid, s in self.rows.items():
                self.tree.set(iid, "star", "♥" if s.key in self.app.saved else "♡")
        self.changed()

    def selected(self) -> Optional[Show]:
        sel = self.tree.selection()
        return self.rows.get(sel[0]) if sel else None

    def _heart_click(self, e):
        """A single click on the ♡/♥ saves or removes the show."""
        if "star" not in self.columns or self.tree.identify_region(e.x, e.y) != "cell":
            return
        col = self.tree.identify_column(e.x)                     # "#1", "#2", …
        if col != f"#{self.columns.index('star') + 1}":
            return
        iid = self.tree.identify_row(e.y)
        if iid in self.rows:
            self.tree.selection_set(iid)
            self.app.toggle_saved(self.rows[iid])
            return "break"

    def _double(self, e):
        if "star" in self.columns and self.tree.identify_column(e.x) == f"#{self.columns.index('star') + 1}":
            return                                                # already handled by the single click
        if self.tree.identify_region(e.x, e.y) not in ("cell", "tree"):
            return
        s = self.selected()
        if s:
            self.app.toggle_saved(s)

    def _menu(self, e):
        iid = self.tree.identify_row(e.y)
        if not iid or iid not in self.rows:
            return
        self.tree.selection_set(iid)
        s = self.rows[iid]
        m = tk.Menu(self, tearoff=0)
        m.add_command(label="Remove from My Calendar" if s.key in self.app.saved else "Save to My Calendar",
                      command=lambda: self.app.toggle_saved(s))
        if s.url:
            m.add_command(label="Open ticket page", command=lambda: open_tickets(s))
        m.add_separator()
        m.add_command(label=f"Search all venues for “{short(s.title, 40)}”", command=lambda: self.app.search_for(s.title))
        m.tk_popup(e.x_root, e.y_root)


class TicketButton(ttk.Button):
    """Grey when nothing is selected, solid blue when the selected show has a ticket link
    (with a short flash when the selection changes), 'No ticket link' otherwise."""

    def __init__(self, parent: tk.Misc, selected: Callable[[], Optional[Show]]):
        super().__init__(parent, text="Tickets ↗", width=14, command=lambda: open_tickets(selected()))
        self.selected = selected
        self._key: Optional[str] = None
        self._flash: Optional[str] = None
        self.state(["disabled"])

    def update_state(self):
        s = self.selected()
        key = s.key if s is not None else None
        changed = key != self._key
        self._key = key
        if self._flash:
            self.after_cancel(self._flash)
            self._flash = None
        if s is None:
            self.configure(text="Tickets ↗", style="TButton")
            self.state(["disabled"])
        elif not s.url:
            self.configure(text="No ticket link", style="TButton")
            self.state(["disabled"])
        else:
            self.configure(text="Tickets ↗", style="Accent.TButton")
            self.state(["!disabled"])
            if changed:
                self._blink(4)

    def _blink(self, n: int):
        if n <= 0:
            self.configure(style="Accent.TButton")
            self._flash = None
            return
        self.configure(style="Flash.TButton" if n % 2 == 0 else "Accent.TButton")
        self._flash = self.after(140, lambda: self._blink(n - 1))


class ShowActions(tk.Frame):
    """'Tickets' and 'Save to My Calendar' buttons that follow a table's selection."""

    def __init__(self, parent: tk.Misc, app: "App", selected: Callable[[], Optional[Show]]):
        super().__init__(parent, bg=CARD)
        self.app, self.selected = app, selected
        self.save = ttk.Button(self, text="♡  Save to My Calendar", command=self._save)
        self.save.pack(side="right")
        self.tix = TicketButton(self, self.selected)
        self.tix.pack(side="right", padx=(0, px(8)))
        self.update_state()

    def _save(self):
        s = self.selected()
        if s:
            self.app.toggle_saved(s)

    def update_state(self):
        s = self.selected()
        self.tix.update_state()
        if s is None:
            self.save.configure(text="♡  Save to My Calendar")
            self.save.state(["disabled"])
            return
        self.save.state(["!disabled"])
        self.save.configure(text="♥  Remove from My Calendar" if s.key in self.app.saved else "♡  Save to My Calendar")


class Page(tk.Frame):
    def __init__(self, parent: tk.Misc, app: "App", title: str, subtitle: str = ""):
        super().__init__(parent, bg=BG)
        self.app = app
        head = tk.Frame(self, bg=BG)
        head.pack(fill="x", padx=px(24), pady=(px(20), px(12)))
        self.actions = tk.Frame(head, bg=BG)
        self.actions.pack(side="right", anchor="s")          # packed first: never squeezed out
        left = tk.Frame(head, bg=BG)
        left.pack(side="left", fill="x", expand=True)
        tk.Label(left, text=title, bg=BG, fg=TEXT, font=(SEMI, 18, SEMI_W)).pack(anchor="w")
        self.subtitle = tk.Label(left, text=subtitle, bg=BG, fg=MUTED, font=F_BODY, anchor="w", justify="left")
        self.subtitle.pack(anchor="w", fill="x")
        self.body = tk.Frame(self, bg=BG)
        self.body.pack(fill="both", expand=True, padx=px(24), pady=(0, px(20)))

    def on_show(self):
        pass

    def refresh(self):
        pass


def table_card(parent: tk.Misc, app: "App", columns: List[str]) -> Tuple[tk.Frame, tk.Frame, tk.Label, ShowTable, ShowActions]:
    """Card with a header (info text + action buttons), a show table and a hint line."""
    box = card(parent)
    head = tk.Frame(box, bg=CARD)
    head.pack(fill="x", padx=px(18), pady=(px(14), px(10)))
    hint = tk.Label(box, text="Click ♡ (or double-click a show) to save it to My Calendar · right-click for more",
                    bg=CARD, fg=FAINT, font=F_TINY, anchor="w")
    hint.pack(side="bottom", fill="x", padx=px(18), pady=(0, px(8)))
    table = ShowTable(box, app, columns)
    actions = ShowActions(head, app, table.selected)
    actions.pack(side="right", anchor="n")
    table.listeners.append(actions.update_state)
    info = tk.Frame(head, bg=CARD)
    info.pack(side="left", fill="x", expand=True)
    tk.Frame(box, bg=BORDER, height=1).pack(fill="x")
    table.pack(fill="both", expand=True, padx=(px(6), 0), pady=(0, px(4)))
    count = tk.Label(info, text="", bg=CARD, fg=MUTED, font=F_BODY, anchor="w", justify="left")
    return box, info, count, table, actions


# =====================================================================  pages

class ShowsPage(Page):
    SORTS = {"custom": "My order", "az": "A–Z", "za": "Z–A"}

    def __init__(self, parent, app):
        super().__init__(parent, app, "Upcoming Shows")
        self.current: Optional[str] = None

        left = card(self.body, width=px(210))
        left.pack(side="left", fill="y", padx=(0, px(14)))
        left.pack_propagate(False)
        vhead = tk.Frame(left, bg=CARD)
        vhead.pack(fill="x", padx=(px(14), px(8)), pady=(px(10), px(4)))
        self.sort = tk.StringVar(value=self.SORTS.get(app.cfg.get("venue_sort", "custom"), "My order"))
        sort = ttk.Combobox(vhead, textvariable=self.sort, values=list(self.SORTS.values()), state="readonly", width=9)
        sort.pack(side="right")
        sort.bind("<<ComboboxSelected>>", self._sort_changed)
        tk.Label(vhead, text="VENUES", bg=CARD, fg=MUTED, font=(SEMI, 9, SEMI_W), anchor="w").pack(side="left")
        self.venues = ttk.Treeview(left, columns=("count",), show="tree", style="List.Treeview", selectmode="browse")
        self.venues.column("#0", width=px(150), stretch=True)
        self.venues.column("count", width=px(40), stretch=False, anchor="e")
        self.venues.tag_configure("err", foreground=ERROR)
        self.venues.pack(fill="both", expand=True, padx=px(4), pady=(0, px(8)))
        self.venues.bind("<<TreeviewSelect>>", self._pick)

        box, info, _, self.table, self.acts = table_card(self.body, app, ["star", "date", "time", "show", "with", "notes"])
        box.pack(side="left", fill="both", expand=True)
        self.name = tk.Label(info, text="", bg=CARD, fg=TEXT, font=(SEMI, 15, SEMI_W), anchor="w")
        self.name.pack(fill="x")
        self.url = link_label(info, "")
        self.url.pack(fill="x")
        self.info = tk.Label(info, text="", bg=CARD, fg=MUTED, font=F_SMALL, anchor="w")
        self.info.pack(fill="x", pady=(px(3), 0))
        self.error = tk.Label(info, text="", bg=CARD, fg=ERROR, font=F_SMALL, anchor="w", justify="left", wraplength=px(520))
        self.add_btn = ttk.Button(info, text="+  Add Venue", style="Accent.TButton", command=self._add_venue)

    def _add_venue(self):
        page = self.app.pages["venues"]
        self.app.show_page("venues")
        if isinstance(page, VenuesPage):
            page.add()

    def _sort_changed(self, _e=None):
        mode = next(k for k, label in self.SORTS.items() if label == self.sort.get())
        self.app.cfg["venue_sort"] = mode
        storage.save_config(self.app.cfg)
        self.refresh()

    def refresh(self):
        venues = storage.ordered_venues(self.app.cfg)
        total = sum(len(self.app.shows_for(v["name"])) for v in venues)
        self.subtitle.configure(text=f"{total} shows across {len(venues)} venues · last scanned "
                                     f"{when_text(self.app.results.get('scanned_at'))}")
        self.venues.delete(*self.venues.get_children())
        for v in venues:
            entry = self.app.results.get("venues", {}).get(v["name"], {})
            n = len(entry.get("shows", []))
            self.venues.insert("", "end", iid=v["name"], text="  " + v["name"], values=(str(n) + "  ",),
                               tags=["err"] if entry.get("error") else [])
        names = [v["name"] for v in venues]
        if names:
            pick = self.current if self.current in names else names[0]
            self.venues.selection_set(pick)
            self.venues.see(pick)
            self.show_venue(pick)
        else:
            self.name.configure(text="No venues yet")
            self.url.configure(text="")
            self.info.configure(text="Add the web page of a venue's show listings to get started.")
            self.error.pack_forget()
            self.add_btn.pack(anchor="w", pady=(px(8), 0))
            self.table.load([], "No venues yet – click Add Venue.")
            return
        self.add_btn.pack_forget()

    def _pick(self, _e=None):
        sel = self.venues.selection()
        if sel and sel[0] != self.current:
            self.show_venue(str(sel[0]))

    def show_venue(self, name: str):
        self.current = name
        venue = next((v for v in self.app.cfg["venues"] if v["name"] == name), {"url": ""})
        entry = self.app.results.get("venues", {}).get(name, {})
        shows = self.app.shows_for(name)
        self.name.configure(text=name)
        self.url.configure(text=entry.get("url") or venue.get("url", ""))
        new = sum(1 for s in shows if s.is_new)
        self.info.configure(text=f"{len(shows)} upcoming shows" + (f" · {new} new" if new else "")
                                 + f" · scanned {when_text(entry.get('scanned_at'))}")
        if entry.get("error"):
            msg = "Last scan failed: " + entry["error"]
            if entry.get("stale"):
                msg += " — showing the previous results."
            self.error.configure(text=msg)
            self.error.pack(fill="x")
        else:
            self.error.pack_forget()
        self.table.load(shows, "No upcoming shows found yet — try Scan Now.")

    def saved_changed(self):
        self.table.refresh_stars()


class MustSeePage(Page):
    def __init__(self, parent, app):
        super().__init__(parent, app, "Matched Artists", "Upcoming shows by your top Last.fm artists.")
        self.update_btn = ttk.Button(self.actions, text="Update LastFM Profile", style="Accent.TButton",
                                     command=app.update_lastfm)
        self.update_btn.pack(side="right")
        ttk.Button(self.actions, text="Your artists…", command=self.show_artists).pack(side="right", padx=(0, px(8)))
        app.lastfm_buttons.append(self.update_btn)
        box, info, self.count, self.table, self.acts = table_card(self.body, app,
                                                                  ["star", "date", "time", "show", "venue", "match"])
        box.pack(fill="both", expand=True)
        self.count.pack(fill="x")
        self.source = tk.Label(info, text="", bg=CARD, fg=FAINT, font=F_SMALL, anchor="w")
        self.source.pack(fill="x", pady=(px(2), 0))
        self.goto = ttk.Button(info, text="Open Settings", command=lambda: app.show_page("settings", focus="lastfm"))

    def refresh(self):
        user = (self.app.cfg.get("lastfm_user") or "").strip()
        data = self.app.lastfm
        items = self.app.must
        self.goto.pack_forget()
        if not user:
            self.count.configure(text="Add your Last.fm username in Settings to see shows by your favourite artists.")
            self.source.configure(text="")
            self.goto.pack(anchor="w", pady=(px(6), 0))
            self.table.load([], "No Last.fm profile yet.")
            return
        if not data.get("artists"):
            self.count.configure(text=f"Click “Update LastFM Profile” to load {user}'s top 1,000 artists "
                                      "(all time).")
            self.source.configure(text="")
            self.table.load([], "Artists not loaded yet.")
            return
        n_art = len(data["artists"])
        self.count.configure(text=f"{len(items)} upcoming show{'s' if len(items) != 1 else ''} by your top artists"
                             if items else "None of your top artists have upcoming shows at these venues yet.")
        src = f"Based on {data.get('username')}'s top {n_art:,} artists (all time) · " \
              f"updated {when_text(data.get('updated_at'))}"
        if data.get("username", "").lower() != user.lower():
            src += f"  –  click Update to load {user}'s artists"
        self.source.configure(text=src)
        labels = {s.key: matching.match_label(a, w) for s, a, w in items}
        self.table.load([s for s, _, _ in items], "No matches yet – check back after the next scan.", labels)

    def saved_changed(self):
        self.table.refresh_stars()

    def show_artists(self):
        ArtistList(self, self.app.lastfm)


class SearchPage(Page):
    def __init__(self, parent, app):
        super().__init__(parent, app, "Search", "Find a band or artist across every venue.")
        box = card(self.body)
        box.pack(fill="x", pady=(0, px(12)))
        inner = tk.Frame(box, bg=CARD)
        inner.pack(fill="x", padx=px(16), pady=px(14))
        self.support = tk.BooleanVar(value=True)
        ttk.Checkbutton(inner, text="Include support acts", variable=self.support,
                        command=self.run_search).pack(side="right", padx=(px(14), 0))
        self.q = tk.StringVar()
        self.entry = PlaceholderEntry(inner, self.q, "Band or artist name…", style="Search.TEntry", font=(FONT, 12))
        self.entry.pack(side="left", fill="x", expand=True)
        self.q.trace_add("write", lambda *a: self._debounce())
        self._after: Optional[str] = None

        res, _, self.count, self.table, self.acts = table_card(self.body, app,
                                                               ["star", "date", "time", "show", "with", "venue"])
        res.pack(fill="both", expand=True)
        self.count.pack(fill="x")

    def on_show(self):
        self.entry.focus_set()
        self.entry.icursor("end")

    def _debounce(self):
        if self._after:
            self.after_cancel(self._after)
        self._after = self.after(250, self.run_search)

    def run_search(self):
        self._after = None
        q = self.q.get().strip().lower()
        venues = self.app.enabled_venues()
        if not q:
            self.count.configure(text=f"Type a band or artist name to search {len(venues)} venues.")
            self.table.load([], "")
            return
        words = q.split()
        hits = []
        for v in venues:
            for s in self.app.shows_for(v["name"]):
                hay = s.title.lower() + (" " + " ".join(s.support).lower() if self.support.get() else "")
                if all(w in hay for w in words):
                    hits.append(s)
        hits.sort(key=lambda s: (s.start or "", s.venue))
        n_venues = len({s.venue for s in hits})
        self.count.configure(text=f"{len(hits)} show{'s' if len(hits) != 1 else ''} matching “{self.q.get().strip()}”"
                                  + (f" at {n_venues} venue{'s' if n_venues != 1 else ''}" if hits else ""))
        self.table.load(hits, "No upcoming shows match.")

    def refresh(self):
        self.run_search()

    def saved_changed(self):
        self.table.refresh_stars()


class CalendarPage(Page):
    def __init__(self, parent, app):
        super().__init__(parent, app, "My Calendar", "Shows you've saved.")
        today = date.today()
        self.year, self.month = today.year, today.month
        ttk.Button(self.actions, text="Export to Outlook / Google (.ics)", command=self.export).pack(side="right")

        # ---- saved list (packed first so it keeps its width)
        side = card(self.body, width=px(330))
        side.pack(side="right", fill="y")
        side.pack_propagate(False)
        top = tk.Frame(side, bg=CARD)
        top.pack(fill="x", padx=px(14), pady=(px(12), px(6)))
        self.show_past = tk.BooleanVar(value=False)
        ttk.Checkbutton(top, text="Include past", variable=self.show_past, command=self.refresh).pack(side="right")
        tk.Label(top, text="Saved shows", bg=CARD, fg=TEXT, font=(SEMI, 12, SEMI_W)).pack(side="left")
        btns = tk.Frame(side, bg=CARD)
        btns.pack(side="bottom", fill="x", padx=px(14), pady=px(10))
        self.tix_btn = TicketButton(btns, lambda: self._selected())
        self.tix_btn.pack(side="left")
        ttk.Button(btns, text="Remove", command=self.remove_selected).pack(side="left", padx=(px(6), 0))
        ttk.Button(btns, text="Show in calendar", command=self.goto_selected).pack(side="left", padx=(px(6), 0))
        self.list = ttk.Treeview(side, columns=("when", "show"), show="headings", style="Compact.Treeview",
                                 selectmode="browse")
        self.list.heading("when", text="DATE", anchor="w")
        self.list.heading("show", text="SHOW · VENUE", anchor="w")
        self.list.column("when", width=px(116), stretch=False)
        self.list.column("show", width=px(180), stretch=True)
        self.list.tag_configure("past", foreground=FAINT)
        self.list.tag_configure("odd", background=STRIPE)
        self.list.pack(fill="both", expand=True, padx=px(6))
        self.list.bind("<Double-1>", lambda e: self.goto_selected())
        self.list.bind("<<TreeviewSelect>>", lambda e: self._sel_changed())
        bind_menu(self.list, self._menu)
        self.empty = tk.Label(side, text="Nothing saved yet.\nDouble-click a show on any list\nto add it here.",
                              bg=CARD, fg=MUTED, font=F_SMALL, justify="center")
        self.rows: Dict[str, Show] = {}

        # ---- month grid
        cal = card(self.body)
        cal.pack(side="left", fill="both", expand=True, padx=(0, px(14)))
        nav = tk.Frame(cal, bg=CARD)
        nav.pack(fill="x", padx=px(16), pady=(px(12), px(8)))
        ttk.Button(nav, text="Today", command=self.go_today).pack(side="right")
        ttk.Button(nav, text="›", width=3, command=lambda: self.step(1)).pack(side="right", padx=(0, px(8)))
        ttk.Button(nav, text="‹", width=3, command=lambda: self.step(-1)).pack(side="right", padx=(0, px(4)))
        self.month_lbl = tk.Label(nav, text="", bg=CARD, fg=TEXT, font=(SEMI, 14, SEMI_W), anchor="w")
        self.month_lbl.pack(side="left")
        heads = tk.Frame(cal, bg=CARD)
        heads.pack(fill="x", padx=px(16))
        for i, d in enumerate(["SUN", "MON", "TUE", "WED", "THU", "FRI", "SAT"]):
            heads.columnconfigure(i, weight=1, uniform="c")
            tk.Label(heads, text=d, bg=CARD, fg=MUTED, font=(SEMI, 8, SEMI_W)).grid(row=0, column=i, sticky="ew", pady=(0, px(4)))
        self.grid_frame = tk.Frame(cal, bg=BORDER)
        self.grid_frame.pack(fill="both", expand=True, padx=px(16), pady=(0, px(16)))

    def saved_shows(self) -> List[Show]:
        return sorted((Show.from_dict(d) for d in self.app.saved.values()), key=lambda s: (s.start or "", s.title))

    def refresh(self):
        shows = self.saved_shows()
        today = date.today().isoformat()
        upcoming = [s for s in shows if (s.day or "") >= today]
        self.subtitle.configure(text=f"{len(upcoming)} upcoming saved show{'s' if len(upcoming) != 1 else ''}.")
        self.list.delete(*self.list.get_children())
        self.rows = {}
        visible = shows if self.show_past.get() else upcoming
        for i, s in enumerate(visible):
            tags = ["odd"] if i % 2 else []
            if (s.day or "") < today:
                tags.append("past")
            when = engine.fmt_date(s.start) + ("  " + engine.fmt_time(s.start) if engine.fmt_time(s.start) else "")
            iid = self.list.insert("", "end", values=(" " + when, f" {s.title} · {s.venue}"), tags=tags)
            self.rows[iid] = s
        if visible:
            self.empty.place_forget()
        else:
            self.empty.place(relx=0.5, rely=0.45, anchor="center")
        self._sel_changed()
        self.draw_month(shows)

    def _sel_changed(self):
        self.tix_btn.update_state()

    def _menu(self, e):
        iid = self.list.identify_row(e.y)
        if not iid or iid not in self.rows:
            return
        self.list.selection_set(iid)
        s = self.rows[iid]
        m = tk.Menu(self, tearoff=0)
        if s.url:
            m.add_command(label="Open ticket page", command=lambda: open_tickets(s))
        m.add_command(label="Show in calendar", command=self.goto_selected)
        m.add_command(label="Remove from My Calendar", command=lambda: self.app.toggle_saved(s))
        m.tk_popup(e.x_root, e.y_root)

    def draw_month(self, shows: Optional[List[Show]] = None):
        shows = self.saved_shows() if shows is None else shows
        for w in self.grid_frame.winfo_children():
            w.destroy()
        by_day: Dict[str, List[Show]] = {}
        for s in shows:
            if s.day:
                by_day.setdefault(s.day, []).append(s)
        self.month_lbl.configure(text=f"{calendar.month_name[self.month]} {self.year}")
        weeks = calendar.Calendar(firstweekday=6).monthdatescalendar(self.year, self.month)
        today = date.today()
        for c in range(7):
            self.grid_frame.columnconfigure(c, weight=1, uniform="c", minsize=px(56))
        for r in range(6):
            used = r < len(weeks)
            self.grid_frame.rowconfigure(r, weight=1 if used else 0, uniform="r" if used else "",
                                         minsize=px(72) if used else 0)
        for r, week in enumerate(weeks):
            for c, d in enumerate(week):
                inside = d.month == self.month
                cell = tk.Frame(self.grid_frame, bg=CARD if inside else OUT_DAY)
                cell.grid(row=r, column=c, sticky="nsew", padx=(0 if c == 0 else 1, 0), pady=(0 if r == 0 else 1, 0))
                cell.pack_propagate(False)
                is_today = d == today
                tk.Label(cell, text=str(d.day), font=(SEMI, 9, SEMI_W) if is_today else F_SMALL,
                         bg=ACCENT if is_today else cell.cget("bg"),
                         fg="white" if is_today else (TEXT if inside else FAINT), padx=px(5)).pack(anchor="ne", padx=px(4), pady=px(3))
                items = sorted(by_day.get(d.isoformat(), []), key=lambda s: s.start or "")
                for s in items[:2]:
                    t = engine.fmt_time(s.start).replace(":00", "").replace(" PM", "p").replace(" AM", "a")
                    lbl = tk.Label(cell, text=short(f"{t} {s.title}".strip(), 22), bg=ACCENT_SOFT, fg=ACCENT_DARK,
                                   font=F_TINY, anchor="w", padx=px(4), cursor="hand2")
                    lbl.pack(fill="x", padx=px(3), pady=(0, px(2)))
                    lbl.bind("<Button-1>", lambda e, k=s.key: self.select_key(k))
                if len(items) > 2:
                    tk.Label(cell, text=f"+{len(items) - 2} more", bg=cell.cget("bg"), fg=MUTED,
                             font=F_TINY, anchor="w").pack(fill="x", padx=px(5))

    def step(self, delta: int):
        m = self.month + delta
        self.year += (m - 1) // 12
        self.month = (m - 1) % 12 + 1
        self.draw_month()

    def go_today(self):
        self.year, self.month = date.today().year, date.today().month
        self.draw_month()

    def select_key(self, key: str):
        for iid, s in self.rows.items():
            if s.key == key:
                self.list.selection_set(iid)
                self.list.see(iid)
                self._sel_changed()
                return
        if not self.show_past.get():          # a past show – reveal it
            self.show_past.set(True)
            self.refresh()
            self.select_key(key)

    def _selected(self) -> Optional[Show]:
        sel = self.list.selection()
        return self.rows.get(sel[0]) if sel else None

    def goto_selected(self):
        s = self._selected()
        if s and s.day:
            d = datetime.fromisoformat(s.day)
            self.year, self.month = d.year, d.month
            self.draw_month()

    def remove_selected(self):
        s = self._selected()
        if s:
            self.app.toggle_saved(s)

    def export(self):
        shows = [s for s in self.saved_shows() if (s.day or "") >= date.today().isoformat()]
        if not shows:
            messagebox.showinfo(APP_NAME, "There are no upcoming saved shows to export.", parent=self)
            return
        path = filedialog.asksaveasfilename(parent=self, title="Export saved shows", defaultextension=".ics",
                                            initialfile="My shows.ics", filetypes=[("Calendar file", "*.ics")])
        if path:
            n = icsfile.write_ics(shows, path)
            messagebox.showinfo(APP_NAME, f"Exported {n} shows.\n\nOpen the file to add them to Outlook, or import it "
                                          "into Google Calendar (Settings → Import).", parent=self)

    def saved_changed(self):
        self.refresh()


class VenuesPage(Page):
    def __init__(self, parent, app):
        super().__init__(parent, app, "Venues", "The websites ShowList reads. Shows are listed in this order.")
        ttk.Button(self.actions, text="+  Add Venue", style="Accent.TButton", command=self.add).pack(side="right")
        box = card(self.body)
        box.pack(fill="both", expand=True)
        inner = tk.Frame(box, bg=CARD)
        inner.pack(fill="both", expand=True, padx=px(8), pady=px(8))
        btns = tk.Frame(inner, bg=CARD)
        btns.pack(side="right", fill="y", padx=(px(12), px(6)), pady=px(4))      # first: never squeezed out
        for text, cmd in [("Edit…", self.edit), ("Scan this venue", self.scan_one), ("Remove", self.remove),
                          ("Move up", lambda: self.move(-1)), ("Move down", lambda: self.move(1)),
                          ("Remove all venues…", self.remove_all)]:
            ttk.Button(btns, text=text, command=cmd, width=15).pack(fill="x", pady=px(3))
        tk.Label(btns, text="Double-click a venue\nto edit it.", bg=CARD, fg=FAINT, font=F_TINY,
                 justify="left").pack(anchor="w", pady=(px(12), 0))
        cols = ("on", "name", "url", "shows")
        self.tree = ttk.Treeview(inner, columns=cols, show="headings", style="List.Treeview", selectmode="browse")
        for c, title, w, stretch in [("on", "ON", 44, False), ("name", "VENUE", 190, False),
                                     ("url", "WEBSITE ADDRESS", 330, True), ("shows", "LAST SCAN", 150, False)]:
            self.tree.heading(c, text=title, anchor="w")
            self.tree.column(c, width=px(w), stretch=stretch, anchor="w")
        self.tree.tag_configure("off", foreground=FAINT)
        self.tree.tag_configure("err", foreground=ERROR)
        self.tree.tag_configure("odd", background=STRIPE)
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.bind("<Double-1>", lambda e: self.edit())

    def refresh(self, select: Optional[int] = None):
        if select is None:
            sel = self.tree.selection()
            select = int(sel[0]) if sel else None
        self.tree.delete(*self.tree.get_children())
        for i, v in enumerate(self.app.cfg["venues"]):
            entry = self.app.results.get("venues", {}).get(v["name"], {})
            if not v.get("enabled", True):
                status, tags = "Turned off", ["off"]
            elif entry.get("error"):
                status, tags = "Failed – see Upcoming Shows", ["err"]
            elif entry:
                status, tags = f"{len(entry.get('shows', []))} shows", []
            else:
                status, tags = "Not scanned yet", []
            if i % 2:
                tags.append("odd")
            self.tree.insert("", "end", iid=str(i), tags=tags,
                             values=(" ✓" if v.get("enabled", True) else "", " " + v["name"], " " + v["url"], " " + status))
        if select is not None and 0 <= select < len(self.app.cfg["venues"]):
            self.tree.selection_set(str(select))
            self.tree.see(str(select))

    def _sel(self) -> Optional[int]:
        sel = self.tree.selection()
        return int(sel[0]) if sel else None

    def _changed(self, touched: Optional[str] = None, select: Optional[int] = None):
        storage.save_config(self.app.cfg)
        self.app.refresh_all()
        self.refresh(select)
        if touched and messagebox.askyesno(APP_NAME, f"Scan {touched} now?", parent=self):
            self.app.start_scan(only=[touched])

    def add(self):
        ed = VenueEditor(self, storage.venue_with_defaults({}), self.app.cfg)
        self.wait_window(ed)
        if ed.result:
            self.app.cfg["venues"].append(ed.result)
            self._changed(ed.result["name"], len(self.app.cfg["venues"]) - 1)

    def edit(self):
        i = self._sel()
        if i is None:
            return
        old = self.app.cfg["venues"][i]
        ed = VenueEditor(self, dict(old), self.app.cfg, index=i)
        self.wait_window(ed)
        if ed.result and ed.result != old:
            self.app.cfg["venues"][i] = ed.result
            if ed.result["name"] != old["name"]:
                self.app.results.get("venues", {}).pop(old["name"], None)
                storage.save_results(self.app.results)
            self._changed(ed.result["name"], i)

    def remove(self):
        i = self._sel()
        if i is None:
            return
        name = self.app.cfg["venues"][i]["name"]
        if messagebox.askyesno("Remove venue", f"Remove {name}?", parent=self):
            del self.app.cfg["venues"][i]
            self.app.results.get("venues", {}).pop(name, None)
            storage.save_results(self.app.results)
            self._changed(select=min(i, len(self.app.cfg["venues"]) - 1))

    def remove_all(self):
        vs = self.app.cfg["venues"]
        if not vs:
            messagebox.showinfo(APP_NAME, "There are no venues to remove.", parent=self)
            return
        n = len(vs)
        if not messagebox.askyesno("Remove all venues",
                                   f"Remove all {n} venue{'s' if n != 1 else ''} and their show lists?\n\n"
                                   "Your saved shows in My Calendar are kept. Built-in venues won't be added back "
                                   "by updates – add your own with “Add Venue”.", parent=self):
            return
        self.app.cfg["venues"] = []
        self.app.cfg["venues_cleared"] = True
        self.app.results["venues"] = {}
        storage.save_results(self.app.results)
        self._changed()

    def move(self, step: int):
        i = self._sel()
        vs = self.app.cfg["venues"]
        if i is None or not 0 <= i + step < len(vs):
            return
        vs[i], vs[i + step] = vs[i + step], vs[i]
        self._changed(select=i + step)

    def scan_one(self):
        i = self._sel()
        if i is not None:
            self.app.start_scan(only=[self.app.cfg["venues"][i]["name"]])


class SettingsPage(Page):
    def __init__(self, parent, app):
        super().__init__(parent, app, "Settings", "Last.fm, weekly email and scanning options.")
        ttk.Button(self.actions, text="Save Settings", style="Accent.TButton", command=self.save).pack(side="right")
        self.v: Dict[str, tk.Variable] = {}
        self._row = 1
        sf = ScrollFrame(self.body)
        sf.pack(fill="both", expand=True)
        cols = sf.inner
        cols.columnconfigure(0, weight=1, uniform="s")
        cols.columnconfigure(1, weight=1, uniform="s")

        # ---- Last.fm
        c0 = card(cols)
        c0.grid(row=0, column=0, columnspan=2, sticky="nsew", pady=(0, px(14)), padx=(0, px(4)))
        f0 = self._form(c0, "Last.fm")
        self.lastfm_user = tk.StringVar()
        ttk.Label(f0, text="Last.fm username").grid(row=1, column=0, sticky="w", pady=px(4), padx=(0, px(12)))
        row = ttk.Frame(f0)
        row.grid(row=1, column=1, sticky="ew", pady=px(4))
        self.lastfm_btn = ttk.Button(row, text="Update LastFM Profile", command=self.update_lastfm)
        self.lastfm_btn.pack(side="right", padx=(px(10), 0))
        app.lastfm_buttons.append(self.lastfm_btn)
        self.lastfm_entry = PlaceholderEntry(row, self.lastfm_user, "your Last.fm username")
        self.lastfm_entry.pack(side="left", fill="x", expand=True)
        self.lastfm_key = tk.StringVar()
        ttk.Label(f0, text="API key (optional)").grid(row=2, column=0, sticky="w", pady=px(4), padx=(0, px(12)))
        krow = ttk.Frame(f0)
        krow.grid(row=2, column=1, sticky="ew", pady=px(4))
        link = tk.Label(krow, text="Get a free key ↗", bg=CARD, fg=ACCENT, cursor="hand2", font=(FONT, 9, "underline"))
        link.pack(side="right", padx=(px(10), 0))
        link.bind("<Button-1>", lambda e: webbrowser.open(lastfm.KEY_PAGE))
        self.lastfm_key_entry = PlaceholderEntry(krow, self.lastfm_key, "paste your free Last.fm API key", show="●")
        self.lastfm_key_entry.pack(side="left", fill="x", expand=True)
        self.key_hint = ttk.Label(f0, text="", style="Muted.TLabel", wraplength=px(620), justify="left")
        self.key_hint.grid(row=3, column=1, sticky="w")
        self.lastfm_status = ttk.Label(f0, text="", style="Muted.TLabel", wraplength=px(620), justify="left")
        self.lastfm_status.grid(row=4, column=1, sticky="w", pady=(px(4), 0))
        lbar = ttk.Frame(f0)
        lbar.grid(row=5, column=1, sticky="w", pady=(px(8), 0))
        ttk.Button(lbar, text="Forget Last.fm profile", command=self.forget_lastfm).pack(side="left")

        # ---- weekly email
        c1 = card(cols)
        c1.grid(row=1, column=0, sticky="nsew", padx=(0, px(7)), pady=(0, px(14)))
        f1 = self._form(c1, "Weekly email")
        self._check(f1, "enabled", "Email me the show list every week")
        self._combo(f1, "day", "Day", schedule.DAYS)
        self._entry(f1, "time", "Time (24-hour)", width=8,
                    hint="Your PC must be on and signed in. If it was off, the email is sent the next time you sign in.")
        self._entry(f1, "to", "Send to", hint="Separate several addresses with commas.")
        self._entry(f1, "days_ahead", "Shows in the next", width=8, hint="days  (0 = all upcoming shows)")
        bar = ttk.Frame(f1)
        bar.grid(row=self._row, column=0, columnspan=2, sticky="w", pady=(px(12), 0))
        self._row += 1
        self.send_btn = ttk.Button(bar, text="Send email now", command=self.send_now)
        self.send_btn.pack(side="left")
        self.send_status = ttk.Label(bar, text="", style="Muted.TLabel")
        self.send_status.pack(side="left", padx=px(10))

        # ---- account
        c2 = card(cols)
        c2.grid(row=1, column=1, sticky="nsew", padx=(px(7), px(4)), pady=(0, px(14)))
        f2 = self._form(c2, "Email account")
        self.provider = tk.StringVar()
        cb = self._combo(f2, None, "Provider", list(emailer.PRESETS), var=self.provider)
        cb.bind("<<ComboboxSelected>>", self._apply_preset)
        self._entry(f2, "username", "Your email address")
        self.pw_hint = self._entry(f2, "password", "Password", show="●",
                                   hint="Gmail needs an App Password: Google Account → Security → "
                                        "2-Step Verification → App passwords.")
        self._entry(f2, "from", "Send from (optional)")
        self._entry(f2, "smtp_server", "SMTP server")
        self._entry(f2, "smtp_port", "Port", width=8)
        self._combo(f2, "security", "Security", ["STARTTLS", "SSL", "None"])

        # ---- scanning
        c3 = card(cols)
        c3.grid(row=2, column=0, columnspan=2, sticky="nsew", padx=(0, px(4)), pady=(0, px(6)))
        f3 = self._form(c3, "Scanning")
        f3.columnconfigure(1, weight=0)
        f3.columnconfigure(3, weight=1)
        self.auto_hours = tk.StringVar()
        self.new_days = tk.StringVar()
        self.tm_key = tk.StringVar()
        ttk.Label(f3, text="Rescan on startup if older than").grid(row=1, column=0, sticky="w", pady=px(4))
        ttk.Entry(f3, textvariable=self.auto_hours, width=6).grid(row=1, column=1, sticky="w", padx=(px(10), px(4)))
        ttk.Label(f3, text="hours  (0 = only when you click Scan Now)", style="Muted.TLabel").grid(row=1, column=2, sticky="w")
        ttk.Label(f3, text="Mark shows as NEW for").grid(row=2, column=0, sticky="w", pady=px(4))
        ttk.Entry(f3, textvariable=self.new_days, width=6).grid(row=2, column=1, sticky="w", padx=(px(10), px(4)))
        ttk.Label(f3, text="days", style="Muted.TLabel").grid(row=2, column=2, sticky="w")
        ttk.Label(f3, text="Ticketmaster API key (optional)").grid(row=3, column=0, sticky="w", pady=px(4))
        ttk.Entry(f3, textvariable=self.tm_key).grid(row=3, column=1, columnspan=3, sticky="ew", padx=(px(10), 0))
        ttk.Label(f3, text="Free from developer.ticketmaster.com – lets Ticketmaster venues (e.g. Brighton Music Hall) "
                           "be read straight from Ticketmaster.", style="Muted.TLabel", wraplength=px(560),
                  justify="left").grid(row=4, column=1, columnspan=3, sticky="w", padx=(px(10), 0))
        ttk.Button(f3, text="Open data folder", command=self.open_folder).grid(row=5, column=0, sticky="w", pady=(px(12), 0))
        self.load()

    def on_show(self, focus: Optional[str] = None):
        if focus == "lastfm":
            self.lastfm_entry.focus_set()

    # ---- form helpers
    def _form(self, parent: tk.Frame, title: str) -> ttk.Frame:
        f = ttk.Frame(parent)
        f.pack(fill="both", expand=True, padx=px(18), pady=px(14))
        f.columnconfigure(1, weight=1)
        ttk.Label(f, text=title, style="Section.TLabel").grid(row=0, column=0, columnspan=4, sticky="w", pady=(0, px(8)))
        self._row = 1
        return f

    def _var(self, key: Optional[str], var: Optional[tk.Variable], boolean: bool = False) -> tk.Variable:
        if var is None:
            var = tk.BooleanVar() if boolean else tk.StringVar()
        if key:
            self.v[key] = var
        return var

    def _entry(self, f, key, label, width=None, show=None, hint=None):
        var = self._var(key, None)
        ttk.Label(f, text=label).grid(row=self._row, column=0, sticky="w", pady=px(4), padx=(0, px(12)))
        if width and show:
            e = ttk.Entry(f, textvariable=var, width=width, show=show)
        elif width:
            e = ttk.Entry(f, textvariable=var, width=width)
        elif show:
            e = ttk.Entry(f, textvariable=var, show=show)
        else:
            e = ttk.Entry(f, textvariable=var)
        e.grid(row=self._row, column=1, sticky="w" if width else "ew", pady=px(4))
        self._row += 1
        hint_lbl = None
        if hint:
            hint_lbl = ttk.Label(f, text=hint, style="Muted.TLabel", wraplength=px(300), justify="left")
            hint_lbl.grid(row=self._row, column=1, sticky="w")
            self._row += 1
        return hint_lbl

    def _combo(self, f, key, label, values, var=None):
        var = self._var(key, var)
        ttk.Label(f, text=label).grid(row=self._row, column=0, sticky="w", pady=px(4), padx=(0, px(12)))
        cb = ttk.Combobox(f, textvariable=var, values=values, state="readonly", width=14)
        cb.grid(row=self._row, column=1, sticky="w", pady=px(4))
        self._row += 1
        return cb

    def _check(self, f, key, label):
        var = self._var(key, None, boolean=True)
        ttk.Checkbutton(f, text=label, variable=var).grid(row=self._row, column=0, columnspan=2, sticky="w", pady=(0, px(8)))
        self._row += 1

    # ---- data
    def load(self):
        e = self.app.cfg["email"]
        for k, var in self.v.items():
            if k == "password":
                var.set("")
            elif isinstance(var, tk.BooleanVar):
                var.set(bool(e.get(k)))
            else:
                var.set(str(e.get(k, "")))
        self.provider.set(next((n for n, (h, _, _) in emailer.PRESETS.items() if h and h == e.get("smtp_server")), "Other"))
        if self.pw_hint is not None and e.get("password"):
            self.pw_hint.configure(text="A password is saved – leave blank to keep it. Gmail needs an App Password "
                                        "(Google Account → Security → 2-Step Verification → App passwords).")
        self.auto_hours.set(str(self.app.cfg.get("auto_scan_hours", 12)))
        self.new_days.set(str(self.app.cfg.get("new_days", 7)))
        self.tm_key.set(self.app.cfg.get("ticketmaster_api_key", ""))
        self.lastfm_user.set(self.app.cfg.get("lastfm_user", ""))
        self.lastfm_key.set("")
        self.refresh()

    def refresh(self):
        data = self.app.lastfm
        if data.get("artists"):
            how = " via the API" if data.get("source") == "api" else ""
            self.lastfm_status.configure(text=f"Loaded {len(data['artists']):,} artists for {data.get('username')}{how} · "
                                              f"updated {when_text(data.get('updated_at'))}")
        else:
            self.lastfm_status.configure(text="No artists loaded yet.")
        if self.app.cfg.get("lastfm_api_key"):
            self.key_hint.configure(text="A key is saved – Update LastFM Profile uses the API (quick, no browser). "
                                         "Paste a new key to replace it.")
        else:
            self.key_hint.configure(text="With a key, updates take a few seconds and need no browser. Without one, "
                                         "a browser window opens and Last.fm may ask you to sign in.")

    def _save_lastfm_fields(self):
        """Store the username and (if one was pasted) the API key."""
        cfg = self.app.cfg
        cfg["lastfm_user"] = self.lastfm_user.get().strip()
        key = re.sub(r"\s+", "", self.lastfm_key.get())
        if key:
            emailer.forget(cfg.get("lastfm_api_key", ""))
            cfg["lastfm_api_key"] = emailer.protect(key, account="lastfm-api-key")
            self.lastfm_key.set("")
        storage.save_config(cfg)
        self.refresh()

    def forget_lastfm(self):
        if not messagebox.askyesno(APP_NAME, "Forget the Last.fm profile?\n\nThis clears the username, the API key, "
                                             "the downloaded artist list and the Last.fm window's sign-in.", parent=self):
            return
        cfg = self.app.cfg
        emailer.forget(cfg.get("lastfm_api_key", ""))
        cfg["lastfm_user"] = ""
        cfg["lastfm_api_key"] = ""
        storage.save_config(cfg)
        lastfm.forget()
        self.app.lastfm = {}
        self.lastfm_user.set("")
        self.lastfm_key.set("")
        self.app.refresh_all()
        messagebox.showinfo(APP_NAME, "The Last.fm profile was forgotten.", parent=self)

    def update_lastfm(self):
        user = self.lastfm_user.get().strip()
        if not user:
            messagebox.showinfo(APP_NAME, "Enter your Last.fm username first.", parent=self)
            self.lastfm_entry.focus_set()
            return
        self._save_lastfm_fields()
        self.app.update_lastfm()

    def _apply_preset(self, _e=None):
        host, port, sec = emailer.PRESETS[self.provider.get()]
        if host:
            self.v["smtp_server"].set(host)
        self.v["smtp_port"].set(str(port))
        self.v["security"].set(sec)

    def _email_cfg(self) -> Optional[dict]:
        e = dict(self.app.cfg["email"])
        for k, var in self.v.items():
            val = var.get()
            e[k] = val.strip() if isinstance(val, str) else val
        if not re.match(r"^([01]?\d|2[0-3]):[0-5]\d$", e["time"]):
            messagebox.showwarning(APP_NAME, "Time must look like 08:00 or 18:30.", parent=self)
            return None
        try:
            e["smtp_port"] = int(e["smtp_port"])
            e["days_ahead"] = int(e["days_ahead"] or 0)
        except ValueError:
            messagebox.showwarning(APP_NAME, "Port and days must be numbers.", parent=self)
            return None
        hh, mm = e["time"].split(":")
        e["time"] = f"{int(hh):02d}:{mm}"
        pw = emailer.clean_password(self.v["password"].get())
        e["password"] = emailer.protect(pw) if pw else self.app.cfg["email"].get("password", "")
        return e

    def send_now(self):
        e = self._email_cfg()
        if not e:
            return
        if not e.get("to") or not e.get("smtp_server"):
            messagebox.showinfo(APP_NAME, "Fill in “Send to” and the email account details first.", parent=self)
            return
        self.send_btn.state(["disabled"])
        self.send_status.configure(text="Sending…")
        app = self.app

        def work(_p):
            subject, text, html = emailer.build_message(app.results, storage.ordered_venues(app.cfg), e["days_ahead"],
                                                        app.saved, app.lastfm)
            emailer.send(e, subject, text, html)

        def done(_r, error):
            self.send_btn.state(["!disabled"])
            self.send_status.configure(text="Failed" if error else f"Sent to {e['to']}")
            if error:
                messagebox.showerror(APP_NAME, f"The email could not be sent:\n{error}", parent=self)

        run_in_thread(self, work, done)

    def save(self):
        e = self._email_cfg()
        if not e:
            return
        try:
            auto = float(self.auto_hours.get() or 0)
            new_days = int(self.new_days.get() or 7)
        except ValueError:
            messagebox.showwarning(APP_NAME, "Hours and days must be numbers.", parent=self)
            return
        if e["enabled"] and not e["to"]:
            messagebox.showwarning(APP_NAME, "Enter an address to send the weekly email to.", parent=self)
            return
        cfg = self.app.cfg
        cfg["auto_scan_hours"], cfg["new_days"] = auto, new_days
        cfg["ticketmaster_api_key"] = self.tm_key.get().strip()
        cfg["email"] = e
        self._save_lastfm_fields()
        storage.save_config(cfg)
        msg = "Settings saved."
        try:
            if e["enabled"]:
                msg += "\n\n" + schedule.install(e["day"], e["time"])
            else:
                schedule.remove()
        except OSError as err:
            messagebox.showerror(APP_NAME, f"Settings were saved, but the weekly email could not be scheduled:\n{err}",
                                 parent=self)
            msg = ""
        self.load()
        self.app.refresh_all()
        if msg:
            messagebox.showinfo(APP_NAME, msg, parent=self)

    def open_folder(self):
        path = str(storage.data_dir())
        if WIN:
            os.startfile(path)  # type: ignore[attr-defined]
        elif MAC:
            import subprocess
            subprocess.run(["open", path])
        else:
            webbrowser.open("file://" + path)


# =====================================================================  dialogs

class ArtistList(tk.Toplevel):
    def __init__(self, parent: tk.Misc, data: dict):
        super().__init__(parent)
        self.title("Your top artists")
        self.configure(bg=CARD)
        self.geometry(f"{px(460)}x{px(560)}")
        self.transient(parent.winfo_toplevel())  # type: ignore[arg-type]
        artists = data.get("artists", [])
        head = (f"{data.get('username')}'s top {len(artists):,} artists (all time)"
                if artists else "No artists loaded yet – click Update LastFM Profile.")
        ttk.Label(self, text=head, style="Muted.TLabel", wraplength=px(420)).pack(anchor="w", padx=px(16), pady=(px(14), px(8)))
        f = tk.Frame(self, bg=CARD)
        f.pack(fill="both", expand=True, padx=px(12), pady=(0, px(12)))
        sb = ttk.Scrollbar(f, orient="vertical")
        sb.pack(side="right", fill="y")
        tree = ttk.Treeview(f, columns=("rank", "name", "plays"), show="headings", style="Compact.Treeview",
                            yscrollcommand=sb.set)
        sb.configure(command=tree.yview)
        for c, t, w, a in [("rank", "#", 50, "e"), ("name", "ARTIST", 260, "w"), ("plays", "PLAYS", 80, "e")]:
            tree.heading(c, text=t, anchor=a)  # type: ignore[arg-type]
            tree.column(c, width=px(w), anchor=a, stretch=(c == "name"))  # type: ignore[arg-type]
        tree.tag_configure("odd", background=STRIPE)
        for i, a in enumerate(artists):
            tree.insert("", "end", values=(f"{a.get('rank', '')} ", " " + a["name"],
                                           f"{a['plays']:,} " if a.get("plays") is not None else ""),
                        tags=["odd"] if i % 2 else [])
        tree.pack(side="left", fill="both", expand=True)
        self.bind("<Escape>", lambda e: self.destroy())


class VenueEditor(tk.Toplevel):
    def __init__(self, parent: tk.Misc, venue: dict, cfg: dict, index: Optional[int] = None):
        super().__init__(parent)
        self.venue, self.cfg, self.index = venue, cfg, index
        self.result: Optional[dict] = None
        self.title("Edit venue" if venue.get("name") else "Add venue")
        self.configure(bg=CARD)
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry(f"{min(px(760), sw - px(40))}x{min(px(640), sh - px(80))}")
        self.minsize(min(px(600), sw - px(40)), min(px(520), sh - px(80)))
        self.transient(parent.winfo_toplevel())  # type: ignore[arg-type]
        try:
            self.iconbitmap(resource("showlist.ico"))
        except tk.TclError:
            pass

        f = ttk.Frame(self)
        f.pack(fill="both", expand=True, padx=px(20), pady=px(16))
        f.columnconfigure(1, weight=1)
        self.vars = {
            "name": tk.StringVar(value=venue.get("name", "")),
            "url": tk.StringVar(value=venue.get("url", "")),
            "enabled": tk.BooleanVar(value=venue.get("enabled", True)),
            "follow_pages": tk.BooleanVar(value=venue.get("follow_pages", True)),
            "exclude": tk.StringVar(value=venue.get("exclude", "")),
            "match": tk.StringVar(value=venue.get("match", "")),
            "room_pattern": tk.StringVar(value=venue.get("room_pattern", "")),
            "ticketmaster_venue_id": tk.StringVar(value=venue.get("ticketmaster_venue_id", "")),
            "click": tk.StringVar(value=venue.get("click", "")),
        }
        r = 0
        ttk.Label(f, text="Venue details", style="Section.TLabel").grid(row=r, column=0, columnspan=2, sticky="w", pady=(0, px(8)))
        r += 1

        def row(label, var, hint=None):
            nonlocal r
            ttk.Label(f, text=label).grid(row=r, column=0, sticky="w", pady=px(3), padx=(0, px(12)))
            ttk.Entry(f, textvariable=var).grid(row=r, column=1, sticky="ew", pady=px(3))
            r += 1
            if hint:
                ttk.Label(f, text=hint, style="Muted.TLabel").grid(row=r, column=1, sticky="w")
                r += 1

        row("Venue name", self.vars["name"])
        row("Website address", self.vars["url"], "The page that lists the venue's upcoming shows.")
        ttk.Checkbutton(f, text="Include this venue", variable=self.vars["enabled"]).grid(row=r, column=1, sticky="w", pady=(px(6), 0))
        r += 1
        ttk.Checkbutton(f, text="Follow “Next »” page links (lists spread over several pages)",
                        variable=self.vars["follow_pages"]).grid(row=r, column=1, sticky="w")
        r += 1
        ttk.Label(f, text="Advanced (usually left blank)", style="Section.TLabel").grid(row=r, column=0, columnspan=2,
                                                                                         sticky="w", pady=(px(14), px(6)))
        r += 1
        row("Skip shows matching", self.vars["exclude"], r"Text pattern, e.g. @\s*Sonia skips shows in the Sonia room.")
        row("Only shows matching", self.vars["match"])
        row("Room pattern", self.vars["room_pattern"], "Its first (group) is shown in Notes as the room or stage.")
        row("Button to click first", self.vars["click"], "e.g. text=View All Shows – if the list appears only after a click.")
        row("Ticketmaster venue ID", self.vars["ticketmaster_venue_id"],
            "Used instead of the website when a Ticketmaster API key is set in Settings.")

        btns = ttk.Frame(f)
        tbar = ttk.Frame(f)
        tbar.grid(row=r, column=0, columnspan=2, sticky="ew", pady=(px(12), px(6)))
        r += 1
        self.test_btn = ttk.Button(tbar, text="Test this address", command=self.test)
        self.test_btn.pack(side="left")
        self.test_status = ttk.Label(tbar, text="", style="Muted.TLabel")
        self.test_status.pack(side="left", padx=px(10))
        self.out = tk.Text(f, height=7, wrap="none", relief="flat", bg=STRIPE, fg=TEXT, highlightthickness=1,
                           highlightbackground=BORDER, font=MONO,
                           padx=px(8), pady=px(6))
        self.out.grid(row=r, column=0, columnspan=2, sticky="nsew")
        f.rowconfigure(r, weight=1)
        r += 1
        btns.grid(row=r, column=0, columnspan=2, sticky="e", pady=(px(12), 0))
        ttk.Button(btns, text="Cancel", command=self.destroy).pack(side="right", padx=(px(8), 0))
        ttk.Button(btns, text="Save", style="Accent.TButton", command=self.save).pack(side="right")
        self.bind("<Escape>", lambda e: self.destroy())
        self.grab_set()

    def _collect(self) -> Optional[dict]:
        v = dict(self.venue)
        for k, var in self.vars.items():
            val = var.get()
            v[k] = val.strip() if isinstance(val, str) else val
        if not v["name"] or not v["url"]:
            messagebox.showwarning("Venue", "Please enter a venue name and website address.", parent=self)
            return None
        for i, other in enumerate(self.cfg["venues"]):
            if i != self.index and other["name"].lower() == v["name"].lower():
                messagebox.showwarning("Venue", f"There is already a venue called “{v['name']}”.", parent=self)
                return None
        if not re.match(r"https?://", v["url"], re.I):
            v["url"] = "https://" + v["url"]
        for k in ("exclude", "match", "room_pattern"):
            if v[k]:
                try:
                    re.compile(v[k])
                except re.error as e:
                    messagebox.showwarning("Venue", f"“{k}” is not a valid pattern: {e}", parent=self)
                    return None
        return storage.venue_with_defaults(v)

    def test(self):
        v = self._collect()
        if not v:
            return
        self.test_btn.state(["disabled"])
        self.out.delete("1.0", "end")
        self.test_status.configure(text="Loading the page…")

        def progress(msg):
            if self.winfo_exists():
                self.test_status.configure(text=msg)

        def done(shows, error):
            if not self.winfo_exists():
                return
            self.test_btn.state(["!disabled"])
            if error:
                self.test_status.configure(text="Failed")
                self.out.insert("end", f"Error: {error}\n")
                return
            with_links = sum(1 for s in shows if s.url)
            self.test_status.configure(text=f"Found {len(shows)} upcoming shows ({with_links} with ticket links)")
            for s in shows:
                extra = f"  with {', '.join(s.support)}" if s.support else ""
                n = engine.notes(s)
                self.out.insert("end", f"{engine.fmt_date(s.start):18}{engine.fmt_time(s.start):10}{s.title}{extra}"
                                       + (f"   [{n}]" if n else "") + "\n")
            if not shows:
                self.out.insert("end", "No shows were recognised on this page.\n"
                                       "Try the venue's “calendar” or “events” page instead.\n")

        run_in_thread(self, lambda p: engine.test_url(v, self.cfg, p), done, progress)

    def save(self):
        v = self._collect()
        if v:
            self.result = v
            self.destroy()


# =====================================================================  main window

class App(tk.Tk):
    def __init__(self):
        super().__init__()
        global SCALE
        if MAC:
            self.tk.call("tk", "scaling", 96 / 72)    # same text size as on Windows
        try:
            SCALE = max(1.0, float(self.winfo_fpixels("1i")) / 96.0)
        except (tk.TclError, ValueError, TypeError):
            SCALE = 1.0
        self.title(APP_NAME)
        self.configure(bg=BG)
        try:
            self.iconbitmap(default=resource("showlist.ico"))
        except tk.TclError:
            pass
        self.cfg = storage.load_config()
        self.results = storage.load_results()
        self.saved: Dict[str, dict] = storage.load_saved()
        self.lastfm: dict = storage.load_lastfm()
        self.must: List[Tuple[Show, dict, str]] = []
        self.scanning = False
        self.lastfm_busy = False
        self.lastfm_buttons: List[ttk.Button] = []
        self._cache: Dict[str, List[Show]] = {}
        self._place_window()
        setup_style(self)
        self._build()
        self.refresh_all()
        self.show_page("shows")
        self.bind_all("<Control-f>", lambda e: self.show_page("search"))
        if MAC:
            self.bind_all("<Command-f>", lambda e: self.show_page("search"))
            self.createcommand("tk::mac::Quit", self._close)      # ⌘Q also remembers the window size
        self.protocol("WM_DELETE_WINDOW", self._close)
        self.after(700, self._auto_scan)

    # ---------------------------------------------------------------- window size
    def _place_window(self):
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        max_w, max_h = sw - px(40), sh - px(80)            # leave room for the taskbar
        saved = self.cfg.get("window") or {}
        w, h = saved.get("size") or (px(DEFAULT_SIZE[0]), px(DEFAULT_SIZE[1]))
        w, h = min(int(w), max_w), min(int(h), max_h)
        x, y = saved.get("pos") or ((sw - w) // 2, max(0, (sh - h) // 2 - px(20)))
        x = min(max(int(x), 0), max(0, sw - w))
        y = min(max(int(y), 0), max(0, sh - h - px(40)))
        self.geometry(f"{w}x{h}+{x}+{y}")
        self.minsize(min(px(960), max_w), min(px(600), max_h))
        if saved.get("zoomed") and WIN:
            self.state("zoomed")

    def _close(self):
        try:
            zoomed = self.state() == "zoomed"
            win = {"zoomed": zoomed}
            if not zoomed:
                win["size"] = [self.winfo_width(), self.winfo_height()]
                win["pos"] = [self.winfo_x(), self.winfo_y()]
            else:
                win.update({k: v for k, v in (self.cfg.get("window") or {}).items() if k in ("size", "pos")})
            self.cfg["window"] = win
            storage.save_config(self.cfg)
        except Exception:
            pass
        self.destroy()

    # ---------------------------------------------------------------- layout
    def _build(self):
        side = tk.Frame(self, bg=SIDEBAR, width=px(200))
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        brand = tk.Frame(side, bg=SIDEBAR)
        brand.pack(fill="x", padx=px(20), pady=(px(22), px(24)))
        tk.Label(brand, text="ShowList", bg=SIDEBAR, fg="white", font=(SEMI, 17, SEMI_W)).pack(anchor="w")
        tk.Label(brand, text=f"Upcoming live shows · v{__version__}", bg=SIDEBAR, fg=SIDEBAR_TEXT, font=F_SMALL).pack(anchor="w")
        tk.Label(side, text="MENU", bg=SIDEBAR, fg="#6b7585", font=(SEMI, 8, SEMI_W), anchor="w").pack(fill="x", padx=px(20), pady=(0, px(6)))
        self.nav: Dict[str, NavItem] = {}
        for key, label in [("shows", "Upcoming Shows"), ("mustsee", "Matched Artists"), ("search", "Search"),
                           ("calendar", "My Calendar"), ("venues", "Venues"), ("settings", "Settings")]:
            self.nav[key] = NavItem(side, label, lambda k=key: self.show_page(k))

        bottom = tk.Frame(side, bg=SIDEBAR)
        bottom.pack(side="bottom", fill="x", padx=px(18), pady=px(18))
        self.scan_status = tk.Label(bottom, text="", bg=SIDEBAR, fg=SIDEBAR_TEXT, font=F_TINY, wraplength=px(164),
                                    justify="left", anchor="w")
        self.scan_status.pack(side="bottom", fill="x", pady=(px(10), 0))
        self.progress = ttk.Progressbar(bottom, mode="indeterminate", style="Side.Horizontal.TProgressbar")
        self.scan_btn = ttk.Button(bottom, text="Scan Now", style="Accent.TButton", command=lambda: self.start_scan())
        self.scan_btn.pack(side="bottom", fill="x")

        main = tk.Frame(self, bg=BG)
        main.pack(side="left", fill="both", expand=True)
        self.pages: Dict[str, Page] = {
            "shows": ShowsPage(main, self), "mustsee": MustSeePage(main, self), "search": SearchPage(main, self),
            "calendar": CalendarPage(main, self), "venues": VenuesPage(main, self), "settings": SettingsPage(main, self)}
        for p in self.pages.values():
            p.place(relx=0, rely=0, relwidth=1, relheight=1)

    def show_page(self, key: str, focus: Optional[str] = None):
        for k, item in self.nav.items():
            item.set_active(k == key)
        page = self.pages[key]
        page.tkraise()
        if isinstance(page, SettingsPage):
            page.on_show(focus)
        else:
            page.on_show()

    # ---------------------------------------------------------------- data helpers
    def enabled_venues(self) -> List[dict]:
        return [v for v in self.cfg["venues"] if v.get("enabled", True)]

    def shows_for(self, venue: str) -> List[Show]:
        if venue not in self._cache:
            entry = self.results.get("venues", {}).get(venue, {})
            self._cache[venue] = [Show.from_dict(d) for d in entry.get("shows", [])]
        return self._cache[venue]

    def refresh_all(self):
        self._cache = {}
        all_shows = [s for v in self.enabled_venues() for s in self.shows_for(v["name"])]
        # keep saved shows up to date (time changes, ticket links)
        latest = {s.key: s for s in all_shows}
        changed = False
        for key in list(self.saved):
            if key in latest:
                fresh = latest[key].to_dict()
                fresh["is_new"] = False
                if fresh != self.saved[key]:
                    self.saved[key] = fresh
                    changed = True
        if changed:
            storage.save_saved(self.saved)
        self.must = matching.must_see(all_shows, self.lastfm)
        self.nav["mustsee"].set_text(f"Matched Artists  ({len(self.must)})" if self.must else "Matched Artists")
        for p in self.pages.values():
            p.refresh()
        self._status()

    def _status(self):
        if self.scanning or self.lastfm_busy:
            return
        total = sum(len(self.shows_for(v["name"])) for v in self.enabled_venues())
        when = self.results.get("scanned_at")
        self.scan_status.configure(text=f"Last scan {when_text(when)}\n{total} upcoming shows" if when
                                   else "Not scanned yet.")

    def toggle_saved(self, show: Show):
        if show.key in self.saved:
            del self.saved[show.key]
        else:
            d = show.to_dict()
            d["is_new"] = False
            self.saved[show.key] = d
        storage.save_saved(self.saved)
        for p in self.pages.values():
            fn = getattr(p, "saved_changed", None)
            if fn:
                fn()

    def search_for(self, text: str):
        page = self.pages["search"]
        assert isinstance(page, SearchPage)
        self.show_page("search")
        page.q.set(text)
        page.run_search()

    # ---------------------------------------------------------------- Last.fm
    def update_lastfm(self):
        user = (self.cfg.get("lastfm_user") or "").strip()
        settings = self.pages["settings"]
        if isinstance(settings, SettingsPage) and settings.lastfm_user.get().strip() and \
                settings.lastfm_user.get().strip() != user:
            user = settings.lastfm_user.get().strip()
            self.cfg["lastfm_user"] = user
            storage.save_config(self.cfg)
        if not user:
            messagebox.showinfo(APP_NAME, "Add your Last.fm username in Settings first.", parent=self)
            self.show_page("settings", focus="lastfm")
            return
        if self.lastfm_busy:
            return
        self.lastfm_busy = True
        for b in self.lastfm_buttons:
            b.state(["disabled"])
        self.scan_status.configure(text="Contacting Last.fm…")

        def done(data, error):
            self.lastfm_busy = False
            for b in self.lastfm_buttons:
                b.state(["!disabled"])
            if error:
                if isinstance(error, lastfm.ApiFailed) and self._offer_browser(str(error)):
                    self._update_lastfm_browser(user, done, progress)
                    return
                msg = str(error) if isinstance(error, lastfm.LastFmError) else f"Last.fm could not be read:\n{error}"
                messagebox.showerror(APP_NAME, msg, parent=self)
                self._status()
                return
            self.lastfm = data
            self.refresh_all()
            self.show_page("mustsee")
            messagebox.showinfo(APP_NAME, f"Loaded {user}'s top {len(data['artists']):,} artists (all time).\n\n"
                                          f"{len(self.must)} upcoming show{'s' if len(self.must) != 1 else ''} "
                                          "match your artists.", parent=self)

        asked = {"shown": False}

        def progress(msg: str):
            if msg.startswith(lastfm.CHALLENGE):
                text = msg[len(lastfm.CHALLENGE):].strip()
                self.scan_status.configure(text="Waiting for you to complete Last.fm's check…")
                if not asked["shown"]:
                    asked["shown"] = True
                    messagebox.showinfo("Last.fm check", text, parent=self)
            else:
                self.scan_status.configure(text=msg)

        stored = self.cfg.get("lastfm_api_key") or ""
        try:
            api_key = emailer.unprotect(stored) if stored else ""
        except OSError as e:
            messagebox.showwarning(APP_NAME, f"{e}\n\nUsing the browser method this time.", parent=self)
            api_key = ""
        run_in_thread(self, lambda p: lastfm.update(user, p, api_key or None), done, progress)

    def _update_lastfm_browser(self, user: str, done: Callable, progress: Callable):
        self.lastfm_busy = True
        for b in self.lastfm_buttons:
            b.state(["disabled"])
        run_in_thread(self, lambda p: lastfm.update(user, p, None), done, progress)

    def _offer_browser(self, reason: str) -> bool:
        return messagebox.askyesno(APP_NAME, f"{reason}\n\nLoad your artists using a browser window instead?",
                                   parent=self)

    # ---------------------------------------------------------------- scanning
    def _auto_scan(self):
        when = self.results.get("scanned_at")
        hours = float(self.cfg.get("auto_scan_hours", 12) or 0)
        stale = not when or (hours and datetime.fromisoformat(when) < datetime.now() - timedelta(hours=hours))
        updated = self.cfg.get("app_version") != __version__      # first start after installing a new version
        if updated:
            self.cfg["app_version"] = __version__
            storage.save_config(self.cfg)
        if stale or updated or self.cfg.pop("_needs_scan", False):
            self.start_scan()

    def start_scan(self, only: Optional[List[str]] = None):
        if self.scanning:
            return
        self.scanning = True
        self.scan_btn.state(["disabled"])
        self.scan_btn.configure(text="Scanning…")
        self.progress.pack(side="bottom", fill="x", pady=(px(10), 0))
        self.progress.start(12)
        self.scan_status.configure(text="Starting…")
        cfg = self.cfg

        def done(results, error):
            self.scanning = False
            self.progress.stop()
            self.progress.pack_forget()
            self.scan_btn.state(["!disabled"])
            self.scan_btn.configure(text="Scan Now")
            if error:
                messagebox.showerror(APP_NAME, f"Scan failed:\n{error}", parent=self)
            else:
                self.results = results
            self.refresh_all()

        run_in_thread(self, lambda p: engine.scan_all(cfg, p, only), done,
                      lambda m: self.scan_status.configure(text=m))


def _dpi_aware():
    """Crisp text on scaled displays (125%, 150%…) instead of Windows' blurry stretching."""
    if not WIN:
        return
    try:
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (AttributeError, OSError):
            ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


def run():
    _dpi_aware()
    App().mainloop()
