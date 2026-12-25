"""Windows-only helpers: keep the PC awake, open the TV window, firewall, desktop shortcut.

Everything here is optional. If a call fails the games still run.
"""

import ctypes
import logging
import os
import subprocess
import sys
import webbrowser
from pathlib import Path

from .store import data_dir

log = logging.getLogger("arcade")

ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001
ES_DISPLAY_REQUIRED = 0x00000002
NO_WINDOW = 0x08000000
RULE_NAME = "Couch Arcade"


def packaged():
    """True when running as CouchArcade.exe."""
    return bool(getattr(sys, "frozen", False))


def keep_awake():
    """Stop the PC and its screen going to sleep. Lasts as long as the thread that calls it."""
    try:
        ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED | ES_DISPLAY_REQUIRED)
    except Exception:
        log.warning("could not keep the PC awake")


# ------------------------------------------------------------------ the TV window
def find_edge():
    for base in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles")):
        if base:
            edge = Path(base) / "Microsoft" / "Edge" / "Application" / "msedge.exe"
            if edge.is_file():
                return edge
    return None


def edge_command(edge, url, profile):
    """Edge with its own small profile. If it shared the normal one, an Edge window that is
    already open would take over and ignore the full screen and sound switches."""
    return [str(edge), f"--app={url}", f"--user-data-dir={profile}", "--start-fullscreen", "--no-first-run",
            "--no-default-browser-check", "--autoplay-policy=no-user-gesture-required",
            "--disable-background-mode", "--hide-crash-restore-bubble", "--disable-features=Translate,msEdgeSidebarV2"]


def open_tv(port):
    """Open the TV screen full screen in Edge, or in the normal browser if Edge is missing.

    Returns the Edge program it started, so it can be closed again, or None.
    """
    url = f"http://127.0.0.1:{port}/tv"
    edge = find_edge()
    if edge:
        try:
            return subprocess.Popen(edge_command(edge, url, data_dir() / "tv-window"))
        except OSError:
            log.warning("could not start Edge")
    webbrowser.open(url)
    return None


def close_tv(window, wait=5):
    """Close the TV window this program opened. The user's own Edge windows are separate programs."""
    if window is None or window.poll() is not None:
        return
    try:
        # Without /F this asks nicely, the same as pressing the X.
        subprocess.run(["taskkill", "/PID", str(window.pid)], timeout=wait, creationflags=NO_WINDOW,
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        window.wait(wait)
    except (OSError, subprocess.TimeoutExpired):
        window.terminate()


# ------------------------------------------------------------------ firewall
def firewall_command(program, port):
    """The two Windows commands that let phones on the same network reach this program.

    Pressing Cancel on the Windows question leaves "block" rules behind, and those win over any
    "allow" rule, so the old rules for this program go first.
    """
    program = str(program)
    if '"' in program:
        raise ValueError("bad path")
    return (f'netsh advfirewall firewall delete rule name=all program="{program}" & '
            f'netsh advfirewall firewall add rule name="{RULE_NAME}" dir=in action=allow protocol=TCP '
            f'localport={int(port)} remoteip=localsubnet profile=any program="{program}"')


def allow_phones(port):
    """Ask Windows to let phones in. Windows shows its own yes/no question first."""
    try:
        command = firewall_command(sys.executable, port)
        result = ctypes.windll.shell32.ShellExecuteW(None, "runas", "cmd.exe", f"/c {command}", None, 0)
    except Exception:
        log.exception("firewall request failed")
        result = 0
    if result > 32:
        return {"ok": True, "message": "Done. Try the phone again now."}
    return {"error": "Windows did not make the change. Press the button again and choose Yes."}


# ------------------------------------------------------------------ desktop shortcut
def shortcut_script(target):
    quoted = str(target).replace("'", "''")
    folder = str(Path(target).parent).replace("'", "''")
    return ("$s = (New-Object -ComObject WScript.Shell).CreateShortcut("
            "[IO.Path]::Combine([Environment]::GetFolderPath('Desktop'), 'Couch Arcade.lnk')); "
            f"$s.TargetPath = '{quoted}'; $s.WorkingDirectory = '{folder}'; "
            "$s.Description = 'Party games on the TV, phones as controllers'; $s.Save()")


def add_shortcut():
    if not packaged():
        return {"error": "This only works from CouchArcade.exe."}
    try:
        subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", shortcut_script(sys.executable)],
                       check=True, timeout=20, creationflags=NO_WINDOW, stdin=subprocess.DEVNULL,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return {"ok": True, "message": "Couch Arcade is on your desktop. Keep the exe where it is now."}
    except Exception:
        log.exception("shortcut failed")
        return {"error": "Could not make the desktop icon."}
