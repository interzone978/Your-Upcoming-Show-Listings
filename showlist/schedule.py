"""Weekly "scan + email" job.

Windows: a Task Scheduler task.  Mac: a launchd LaunchAgent (~/Library/LaunchAgents)."""
from __future__ import annotations

import os
import plistlib
import subprocess
import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path
from typing import List, Tuple
from xml.sax.saxutils import escape

TASK_NAME = "ShowList Weekly Email"
MAC_LABEL = "com.showlist.weekly-email"
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
_NO_WINDOW = 0x08000000  # CREATE_NO_WINDOW


def supported() -> bool:
    return sys.platform in ("win32", "darwin")


def program() -> List[str]:
    """Command that runs a scan + email without opening the window."""
    if getattr(sys, "frozen", False):            # the packaged ShowList.exe / ShowList.app
        return [sys.executable, "--scan", "--email"]
    exe = Path(sys.executable)
    pyw = exe.with_name("pythonw.exe")
    script = str(Path(sys.argv[0]).resolve())
    return [str(pyw if pyw.exists() else exe), script, "--scan", "--email"]


def command() -> Tuple[str, str]:
    """(program, arguments) for Windows Task Scheduler."""
    parts = program()
    args = " ".join(f'"{a}"' if " " in a else a for a in parts[1:])
    return parts[0], args


def _run(args) -> subprocess.CompletedProcess:
    return subprocess.run(args, capture_output=True, text=True,
                          creationflags=_NO_WINDOW if sys.platform == "win32" else 0)


# ---------------------------------------------------------------- Windows

def task_xml(day: str, hhmm: str) -> str:
    h, m = (int(x) for x in hhmm.split(":"))
    target = DAYS.index(day)
    first = date.today() + timedelta(days=(target - date.today().weekday()) % 7)
    prog, args = command()
    return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo><Description>Scans venue websites and emails the upcoming shows list.</Description></RegistrationInfo>
  <Triggers>
    <CalendarTrigger>
      <StartBoundary>{first.isoformat()}T{h:02d}:{m:02d}:00</StartBoundary>
      <Enabled>true</Enabled>
      <ScheduleByWeek><DaysOfWeek><{day} /></DaysOfWeek><WeeksInterval>1</WeeksInterval></ScheduleByWeek>
    </CalendarTrigger>
  </Triggers>
  <Principals><Principal id="Author"><LogonType>InteractiveToken</LogonType><RunLevel>LeastPrivilege</RunLevel></Principal></Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <AllowHardTerminate>true</AllowHardTerminate>
    <StartWhenAvailable>true</StartWhenAvailable>
    <RunOnlyIfNetworkAvailable>true</RunOnlyIfNetworkAvailable>
    <AllowStartOnDemand>true</AllowStartOnDemand>
    <Enabled>true</Enabled>
    <Hidden>false</Hidden>
    <RunOnlyIfIdle>false</RunOnlyIfIdle>
    <WakeToRun>false</WakeToRun>
    <ExecutionTimeLimit>PT1H</ExecutionTimeLimit>
    <Priority>7</Priority>
  </Settings>
  <Actions Context="Author">
    <Exec><Command>{escape(prog)}</Command><Arguments>{escape(args)}</Arguments></Exec>
  </Actions>
</Task>
"""


def _install_windows(day: str, hhmm: str) -> None:
    fd, path = tempfile.mkstemp(suffix=".xml")
    os.close(fd)
    try:
        Path(path).write_text(task_xml(day, hhmm), encoding="utf-16")
        r = _run(["schtasks", "/Create", "/F", "/TN", TASK_NAME, "/XML", path])
    finally:
        os.unlink(path)
    if r.returncode != 0:
        raise OSError((r.stderr or r.stdout).strip())


# ---------------------------------------------------------------- Mac

def mac_plist_path() -> Path:
    return Path.home() / "Library" / "LaunchAgents" / f"{MAC_LABEL}.plist"


def mac_plist(day: str, hhmm: str) -> bytes:
    h, m = (int(x) for x in hhmm.split(":"))
    weekday = (DAYS.index(day) + 1) % 7               # launchd: 0 = Sunday … 6 = Saturday
    from . import storage
    log = str(storage.data_dir() / "schedule.log")
    return plistlib.dumps({
        "Label": MAC_LABEL,
        "ProgramArguments": program(),
        "StartCalendarInterval": {"Weekday": weekday, "Hour": h, "Minute": m},
        "StandardOutPath": log,
        "StandardErrorPath": log,
        "ProcessType": "Background",
    })


def _install_mac(day: str, hhmm: str) -> None:
    path = mac_plist_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    _remove_mac()
    path.write_bytes(mac_plist(day, hhmm))
    uid = os.getuid()  # type: ignore[attr-defined]
    r = _run(["launchctl", "bootstrap", f"gui/{uid}", str(path)])
    if r.returncode != 0:                              # older macOS
        r = _run(["launchctl", "load", "-w", str(path)])
    if r.returncode != 0:
        raise OSError((r.stderr or r.stdout).strip() or "launchctl failed")


def _remove_mac() -> None:
    path = mac_plist_path()
    if path.exists():
        uid = os.getuid()  # type: ignore[attr-defined]
        if _run(["launchctl", "bootout", f"gui/{uid}/{MAC_LABEL}"]).returncode != 0:
            _run(["launchctl", "unload", str(path)])
        try:
            path.unlink()
        except OSError:
            pass


# ---------------------------------------------------------------- public

def install(day: str, hhmm: str) -> str:
    if sys.platform == "win32":
        _install_windows(day, hhmm)
    elif sys.platform == "darwin":
        _install_mac(day, hhmm)
    else:
        raise OSError("Scheduling is only available on Windows and Mac")
    return f"Weekly email scheduled for {day}s at {hhmm}."


def remove() -> None:
    if sys.platform == "win32":
        _run(["schtasks", "/Delete", "/F", "/TN", TASK_NAME])
    elif sys.platform == "darwin":
        _remove_mac()


def is_installed() -> bool:
    if sys.platform == "win32":
        return _run(["schtasks", "/Query", "/TN", TASK_NAME]).returncode == 0
    if sys.platform == "darwin":
        return mac_plist_path().exists()
    return False
