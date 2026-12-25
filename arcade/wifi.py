"""The optional Wi-Fi code: guests scan it to get on the Wi-Fi, then scan the game code.

The host types the password once. It is locked with the Windows account (DPAPI) before it is saved,
never written to the log, and only pages open on this PC can load the code.
"""

import base64
import ctypes
import logging
import re
import subprocess

from .netinfo import qr_svg
from .windows import NO_WINDOW

log = logging.getLogger("arcade")

NO_QUESTIONS = 0x1          # Windows must not open a window of its own


def code_text(name, password):
    """What phones expect in a Wi-Fi QR code."""
    def safe(text):
        return re.sub(r'([\\;,:"])', r"\\\1", text)
    if not password:
        return f"WIFI:T:nopass;S:{safe(name)};;"
    return f"WIFI:T:WPA;S:{safe(name)};P:{safe(password)};;"


def problem(name, password):
    """Why these can't be right, in plain words, or "" if they look fine."""
    if not name:
        return "Type the name of your Wi-Fi."
    if len(name.encode("utf-8")) > 32:
        return "That Wi-Fi name is too long."
    if password and not 8 <= len(password) <= 63:
        return "A Wi-Fi password has 8 to 63 characters. Leave it empty if there is none."
    return ""


def name_from_netsh(text):
    found = re.search(r"^\s*SSID\s*:\s?(.+?)\s*$", text, re.MULTILINE)
    return found.group(1) if found else ""


def current_name():
    """The Wi-Fi this PC is on, or "" if it is on a cable or Windows will not say."""
    try:
        done = subprocess.run(["netsh", "wlan", "show", "interfaces"], capture_output=True, timeout=5,
                              creationflags=NO_WINDOW, stdin=subprocess.DEVNULL)
        return name_from_netsh(done.stdout.decode("utf-8", "replace"))
    except Exception:
        return ""


class _Blob(ctypes.Structure):
    _fields_ = [("size", ctypes.c_ulong), ("data", ctypes.c_void_p)]


def _dpapi(call, data):
    source = ctypes.create_string_buffer(data, len(data))
    given, result = _Blob(len(data), ctypes.addressof(source)), _Blob()
    if not call(ctypes.byref(given), None, None, None, None, NO_QUESTIONS, ctypes.byref(result)):
        raise OSError("Windows could not lock or unlock the password")
    try:
        return ctypes.string_at(result.data, result.size)
    finally:
        free = ctypes.windll.kernel32.LocalFree
        free.argtypes = [ctypes.c_void_p]
        free(result.data)


def lock(text):
    return base64.b64encode(_dpapi(ctypes.windll.crypt32.CryptProtectData, b"=" + text.encode("utf-8"))).decode("ascii")


def unlock(text):
    return _dpapi(ctypes.windll.crypt32.CryptUnprotectData, base64.b64decode(text))[1:].decode("utf-8")


class Wifi:
    """The saved Wi-Fi code. `version` is 0 when there is none, and changes with every new code."""

    def __init__(self, store):
        self.store = store
        self.name, self.password, self.version = "", "", 0
        saved = store.load_wifi()
        if saved:
            try:
                self.name, self.password = str(saved["name"]), unlock(saved["password"])
                self.version = 1
            except Exception:           # another Windows account, or a damaged file
                self.name = self.password = ""
                log.warning("the saved Wi-Fi code could not be read")

    def set(self, name, password):
        name, password = str(name or "").strip(), str(password or "")
        wrong = problem(name, password)
        if wrong:
            return {"error": wrong}
        self.name, self.password = name, password
        self.version += 1
        try:
            self.store.save_wifi({"name": name, "password": lock(password)})
        except Exception:
            log.warning("the Wi-Fi code could not be saved")
            return {"ok": True, "message": "The Wi-Fi code works for now, but could not be saved for next time."}
        return {"ok": True, "message": "Wi-Fi code added. Scan it once with your own phone to check it."}

    def forget(self):
        self.name, self.password, self.version = "", "", 0
        self.store.clear_wifi()
        return {"ok": True, "message": "Wi-Fi code removed."}

    def svg(self):
        return qr_svg(code_text(self.name, self.password)) if self.version else None
