"""Weekly email: builds the venue-by-venue list and sends it over SMTP."""
from __future__ import annotations

import base64
import logging
import re
import smtplib
import socket
import ssl
import subprocess
import sys
from datetime import date, timedelta
from email.message import EmailMessage
from html import escape
from typing import List, Optional

from . import matching

log = logging.getLogger("showlist")
from .core import Show
from .engine import fmt_date, fmt_time, notes

# ---------------------------------------------------------------- password protection
# On Windows the SMTP password is encrypted with DPAPI, so only your Windows
# account on this PC can decrypt it.

if sys.platform == "win32":
    import ctypes
    from ctypes import wintypes

    class _Blob(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    def _dpapi(data: bytes, encrypt: bool) -> bytes:
        buf = ctypes.create_string_buffer(data, len(data))
        blob_in = _Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
        blob_out = _Blob()
        fn = ctypes.windll.crypt32.CryptProtectData if encrypt else ctypes.windll.crypt32.CryptUnprotectData
        if not fn(ctypes.byref(blob_in), None, None, None, None, 0, ctypes.byref(blob_out)):
            raise OSError("Windows could not encrypt/decrypt the password")
        try:
            return ctypes.string_at(blob_out.pbData, blob_out.cbData)
        finally:
            ctypes.windll.kernel32.LocalFree(ctypes.cast(blob_out.pbData, ctypes.c_void_p))


# On a Mac the password goes into the login Keychain.
KEYCHAIN_SERVICE = "ShowList email"
KEYCHAIN_ACCOUNT = "smtp"


def _keychain(*args: str) -> "subprocess.CompletedProcess":
    return subprocess.run(["security", *args], capture_output=True, text=True)


def protect(password: str, account: str = KEYCHAIN_ACCOUNT) -> str:
    """Encrypt a secret for storage in config.json (Windows DPAPI / Mac Keychain)."""
    if not password:
        return ""
    if sys.platform == "win32":
        return "dpapi:" + base64.b64encode(_dpapi(password.encode("utf-8"), True)).decode()
    if sys.platform == "darwin":
        r = _keychain("add-generic-password", "-U", "-a", account, "-s", KEYCHAIN_SERVICE, "-w", password)
        if r.returncode == 0:
            return "keychain:" + account
    return "b64:" + base64.b64encode(password.encode("utf-8")).decode()


def clean_password(pw: str) -> str:
    """App passwords (Gmail/Yahoo: 16 letters, iCloud: xxxx-xxxx-xxxx-xxxx) are shown in groups and,
    copied from a web page, often contain invisible non-breaking spaces. Remove all spacing from
    those; other passwords keep inner spaces but lose surrounding ones and odd space characters."""
    if not pw:
        return ""
    squeezed = re.sub(r"\s+", "", pw)                   # \s also matches non-breaking spaces
    if re.fullmatch(r"[A-Za-z]{16}|[A-Za-z]{4}(?:-[A-Za-z]{4}){3}", squeezed):
        return squeezed
    return re.sub(r"\s", " ", pw).strip()


def _from_keychain_output(out: str) -> str:
    """`security -w` prints the password – or, if it contains unusual characters, its bytes in hex."""
    out = out.rstrip("\n")
    if len(out) >= 2 and len(out) % 2 == 0 and re.fullmatch(r"[0-9a-f]+", out):
        try:
            decoded = bytes.fromhex(out).decode("utf-8")
            if any(ord(c) > 126 or ord(c) < 32 for c in decoded):
                return decoded
        except ValueError:
            pass
    return out


def describe(stored: str) -> str:
    """Safe description for the log – never the secret itself."""
    kind = (stored or "").partition(":")[0]
    where = {"dpapi": "Windows encrypted", "keychain": "Keychain", "b64": "local"}.get(kind, "plain")
    try:
        n = len(unprotect(stored))
    except Exception:
        return f"unreadable ({where})"
    return f"{n} characters ({where})"


def forget(stored: str) -> None:
    """Delete a secret saved with protect() (only the Mac Keychain keeps a separate copy)."""
    kind, _, data = (stored or "").partition(":")
    if kind == "keychain" and sys.platform == "darwin":
        _keychain("delete-generic-password", "-a", data, "-s", KEYCHAIN_SERVICE)


def unprotect(stored: str) -> str:
    if not stored:
        return ""
    kind, _, data = stored.partition(":")
    if kind == "dpapi" and sys.platform == "win32":
        return _dpapi(base64.b64decode(data), False).decode("utf-8")
    if kind == "keychain" and sys.platform == "darwin":
        r = _keychain("find-generic-password", "-a", data or KEYCHAIN_ACCOUNT, "-s", KEYCHAIN_SERVICE, "-w")
        if r.returncode != 0:
            raise OSError("A saved password or key couldn't be read from the Keychain – enter it again in Settings.")
        return clean_password(_from_keychain_output(r.stdout))
    if kind == "b64":
        return base64.b64decode(data).decode("utf-8")
    return stored


# ---------------------------------------------------------------- message

PRESETS = {
    "Gmail": ("smtp.gmail.com", 587, "STARTTLS"),
    "Yahoo": ("smtp.mail.yahoo.com", 465, "SSL"),
    "iCloud": ("smtp.mail.me.com", 587, "STARTTLS"),
    "Other": ("", 587, "STARTTLS"),
}


def _venue_shows(results: dict, venues: List[dict], days_ahead: int):
    horizon = (date.today() + timedelta(days=days_ahead)).isoformat() if days_ahead else "9999"
    for v in venues:
        if not v.get("enabled", True):
            continue
        entry = results.get("venues", {}).get(v["name"], {})
        shows = [Show.from_dict(d) for d in entry.get("shows", [])]
        shows = [s for s in shows if (s.day or "") <= horizon]
        yield v["name"], entry.get("url") or v["url"], shows, entry


def short_url(url: str) -> str:
    """ticketweb.com/event/some-show… – readable text for a ticket link."""
    u = re.sub(r"^https?://(www\.)?", "", url).split("?")[0].rstrip("/")
    return u if len(u) <= 60 else u[:59] + "…"


def build_message(results: dict, venues: List[dict], days_ahead: int = 0, saved: Optional[dict] = None,
                  lastfm: Optional[dict] = None):
    today = date.today()
    subject = f"Upcoming shows – week of {today:%b} {today.day}, {today.year}"
    data = list(_venue_shows(results, venues, days_ahead))
    new = [(name, s) for name, _, shows, _ in data for s in shows if s.is_new]
    mine = sorted((Show.from_dict(d) for d in (saved or {}).values()), key=lambda s: s.start or "")
    mine = [s for s in mine if (s.day or "") >= today.isoformat()]
    must = matching.must_see([s for _, _, shows, _ in data for s in shows], lastfm)

    # ---- plain text
    def tline(s: Show, indent: str) -> List[str]:
        return [f"{indent}Tickets: {s.url}"] if s.url else []

    lines = [subject, ""]
    if must:
        lines.append(f"MATCHED ARTISTS – YOUR LAST.FM ARTISTS ({len(must)})")
        for s, a, w in must:
            lines.append(f"  {fmt_date(s.start):16} {fmt_time(s.start):9} {s.title} – {s.venue}  [{matching.match_label(a, w)}]")
            lines += tline(s, " " * 28)
        lines.append("")
    if mine:
        lines.append(f"YOUR SAVED SHOWS ({len(mine)})")
        for s in mine:
            lines.append(f"  {fmt_date(s.start):16} {fmt_time(s.start):9} {s.title} – {s.venue}")
            lines += tline(s, " " * 28)
        lines.append("")
    if new:
        lines.append(f"NEW THIS WEEK ({len(new)})")
        lines += [f"  {fmt_date(s.start):16} {name}: {s.title}" for name, s in new]
        lines.append("")
    for name, url, shows, entry in data:
        lines += ["=" * 60, name.upper(), url]
        if entry.get("error"):
            lines.append(f"(Last scan failed: {entry['error']})")
        lines.append("")
        if not shows:
            lines.append("  No upcoming shows found.")
        for s in shows:
            extra = f"  with {', '.join(s.support)}" if s.support else ""
            n = notes(s)
            lines.append(f"  {fmt_date(s.start):16} {fmt_time(s.start):9} {s.title}{extra}" + (f"  [{n}]" if n else ""))
            lines += tline(s, " " * 28)
        lines.append("")
    text = "\n".join(lines)

    # ---- HTML
    td = 'style="padding:6px 10px;border-bottom:1px solid #e5e5e5;vertical-align:top"'
    small = "font-size:11px;color:#555;margin-top:2px"

    def thtml(s: Show) -> str:
        if not s.url:
            return ""
        return (f'<div style="{small}">Tickets: <a href="{escape(s.url)}" style="color:#1a5fb4">'
                f'{escape(short_url(s.url))}</a></div>')

    def box(title: str, bg: str, items: List[str]) -> str:
        return (f'<div style="background:{bg};padding:10px 14px;margin-bottom:12px"><b>{escape(title)}</b>'
                + "".join(f'<div style="margin-top:6px">{i}</div>' for i in items) + "</div>")

    h = ['<div style="font-family:Segoe UI,Arial,sans-serif;font-size:14px;color:#222;max-width:820px">',
         f'<h1 style="font-size:22px;margin:0 0 16px">{escape(subject)}</h1>']
    if must:
        h.append(box(f"Matched Artists – your Last.fm artists ({len(must)})", "#fde8e8", [
            f"{escape(fmt_date(s.start))} {escape(fmt_time(s.start))} – <b>{escape(s.title)}</b> at {escape(s.venue)}"
            f' <span style="color:#a33">({escape(matching.match_label(a, w))})</span>{thtml(s)}' for s, a, w in must]))
    if mine:
        h.append(box(f"Your saved shows ({len(mine)})", "#e8f0fe", [
            f"{escape(fmt_date(s.start))} {escape(fmt_time(s.start))} – <b>{escape(s.title)}</b> at "
            f"{escape(s.venue)}{thtml(s)}" for s in mine]))
    if new:
        h.append(box(f"New this week ({len(new)})", "#fff6d6", [
            f"{escape(fmt_date(s.start))} – {escape(name)}: <b>{escape(s.title)}</b>" for name, s in new]))
    for name, url, shows, entry in data:
        h.append(f'<h2 style="font-size:18px;margin:26px 0 2px">{escape(name)}</h2>')
        h.append(f'<div style="font-size:12px;margin-bottom:8px"><a href="{escape(url)}" style="color:#1a5fb4">{escape(url)}</a></div>')
        if entry.get("error"):
            h.append(f'<div style="color:#b00;font-size:12px">Last scan failed: {escape(entry["error"])}</div>')
        if not shows:
            h.append('<div style="color:#777">No upcoming shows found.</div>')
            continue
        h.append('<table style="border-collapse:collapse;width:100%;table-layout:fixed">'
                 '<col style="width:150px"><col style="width:85px"><col><col style="width:140px">')
        for s in shows:
            n = notes(s)
            sup = f'<div style="color:#666;font-size:12px">with {escape(", ".join(s.support))}</div>' if s.support else ""
            style = ' style="background:#fff6d6"' if s.is_new else ""
            h.append(f"<tr{style}><td {td} nowrap>{escape(fmt_date(s.start))}</td>"
                     f"<td {td} nowrap>{escape(fmt_time(s.start))}</td>"
                     f"<td {td}><b>{escape(s.title)}</b>{sup}{thtml(s)}</td>"
                     f"<td {td}>{escape(n)}</td></tr>")
        h.append("</table>")
    h.append('<p style="color:#999;font-size:11px;margin-top:30px">Sent by ShowList</p></div>')
    return subject, text, "".join(h)


class EmailError(Exception):
    """A plain-English explanation of why the email couldn't be sent."""


def local_hostname() -> str:
    """The name ShowList introduces itself with (SMTP EHLO).

    Python normally asks the network for this computer's full name (socket.getfqdn). On some
    Macs that lookup is slow, triggers the "local network" permission prompt, and returns a
    meaningless "…ip6.arpa" name – and Gmail then hangs up. The plain computer name is
    instant and good enough; if it looks odd, use the standard address placeholder."""
    name = (socket.gethostname() or "").strip().rstrip(".")
    if re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*",
                    name) and not name.lower().endswith(".arpa") and len(name) <= 200:
        return name
    return "[127.0.0.1]"


def tls_context() -> ssl.SSLContext:
    """Verify servers with ShowList's own certificate list (certifi), so Macs don't depend
    on Python's "Install Certificates" step; fall back to the system's list."""
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl.create_default_context()


def connection_settings(email_cfg: dict):
    """(port, security) with mismatches corrected: 465 always uses SSL, 587/25/2525 use STARTTLS."""
    port = int(email_cfg.get("smtp_port") or 587)
    security = email_cfg.get("security", "STARTTLS") or "STARTTLS"
    if port == 465:
        security = "SSL"
    elif port in (25, 587, 2525) and security == "SSL":
        security = "STARTTLS"
    return port, security


def send(email_cfg: dict, subject: str, text: str, html: Optional[str] = None) -> None:
    recipients = [a.strip() for a in email_cfg.get("to", "").replace(";", ",").split(",") if a.strip()]
    if not recipients:
        raise EmailError("No address to send to – fill in “Send to” in Settings.")
    server = (email_cfg.get("smtp_server") or "").strip()
    if not server:
        raise EmailError("No SMTP server is set – choose your provider in Settings.")
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = email_cfg.get("from") or email_cfg.get("username")
    msg["To"] = ", ".join(recipients)
    msg.set_content(text)
    if html:
        msg.add_alternative(html, subtype="html")
    port, security = connection_settings(email_cfg)
    ctx = tls_context()
    me = local_hostname()
    where = f"{server}, port {port}, {security}"
    log.info("Sending email via %s (as %s) to %s", where, me, msg["To"])

    step = "connecting to the mail server"
    try:
        if security == "SSL":
            conn = smtplib.SMTP_SSL(server, port, local_hostname=me, context=ctx, timeout=30)
        else:
            conn = smtplib.SMTP(server, port, local_hostname=me, timeout=30)
        with conn:
            step = "greeting the mail server"
            conn.ehlo()
            if security == "STARTTLS":
                step = "switching to an encrypted connection"
                conn.starttls(context=ctx)
                conn.ehlo()
            user = email_cfg.get("username")
            if user:
                step = "signing in"
                password = clean_password(unprotect(email_cfg.get("password", "")))
                log.info("Signing in as %s, password %s", user, describe(email_cfg.get("password", "")))
                conn.login(user, password)
            step = "sending the message"
            conn.send_message(msg)
    except EmailError:
        raise
    except Exception as e:  # noqa: BLE001 – turned into a readable message below
        log.exception("Email failed while %s (%s)", step, where)
        raise EmailError(_explain(e, step, server, port, security)) from e
    log.info("Email sent")


def _explain(e: Exception, step: str, server: str, port: int, security: str) -> str:
    detail = f"\n\n(While {step}: {e.__class__.__name__}: {e})"
    if isinstance(e, socket.gaierror):
        return f"Couldn't find the mail server “{server}”. Check the SMTP server name and the internet connection." + detail
    if isinstance(e, (socket.timeout, TimeoutError)):
        return (f"The mail server {server} didn't answer on port {port}. The network may be blocking outgoing email "
                "(common on work or public Wi-Fi) – try another network." + detail)
    if isinstance(e, ConnectionRefusedError):
        return f"{server} refused the connection on port {port}. Check the port in Settings (Gmail: 587)." + detail
    if isinstance(e, ssl.SSLCertVerificationError):
        return ("The mail server's security certificate couldn't be verified. If you use a VPN or antivirus "
                "“email protection”, try turning it off for a moment." + detail)
    if isinstance(e, ssl.SSLError):
        return (f"The encrypted connection failed. Port {port} with {security} may not be what {server} expects "
                "(Gmail: 587 + STARTTLS, or 465 + SSL)." + detail)
    if isinstance(e, smtplib.SMTPAuthenticationError):
        return ("The mail server didn't accept the email address and password. For Gmail, use an App Password "
                "(Google Account → Security → 2-Step Verification → App passwords), not your normal password." + detail)
    if isinstance(e, smtplib.SMTPRecipientsRefused):
        return "The mail server refused the “Send to” address. Check it for typos." + detail
    if isinstance(e, smtplib.SMTPSenderRefused):
        return "The mail server refused the “Send from” address. Leave it blank to use your email address." + detail
    if isinstance(e, smtplib.SMTPServerDisconnected):
        return (f"The mail server closed the connection while {step}. Check the server and port in Settings; if they're "
                "right, a VPN or security program may be interfering." + detail)
    if isinstance(e, OSError) and "Keychain" in str(e):
        return str(e)
    return f"The email couldn't be sent while {step}." + detail
