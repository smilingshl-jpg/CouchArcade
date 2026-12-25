"""Files Couch Arcade keeps on the PC: the wins leaderboard and the resume file."""

import json
import os
import sys
import time
from pathlib import Path

RESUME_MAX_AGE = 600  # seconds: a saved game older than this is not offered


def resource_dir():
    """Folder holding web/ and content/ (inside the exe when packaged)."""
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS"))
    return Path(__file__).resolve().parent.parent


def data_dir():
    """Folder for saved files. COUCH_ARCADE_HOME overrides it (used by tests)."""
    override = os.environ.get("COUCH_ARCADE_HOME")
    if override:
        folder = Path(override)
    else:
        base = os.environ.get("LOCALAPPDATA") or str(Path.home())
        folder = Path(base) / "CouchArcade"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


class Store:
    def __init__(self, folder=None):
        self.folder = Path(folder) if folder else data_dir()
        self.folder.mkdir(parents=True, exist_ok=True)
        self.wins_file = self.folder / "wins.json"
        self.resume_file = self.folder / "resume.json"
        self.wifi_file = self.folder / "wifi.json"

    # ---- small helpers ----
    def _read(self, path, default):
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return default

    def _write(self, path, data):
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data), encoding="utf-8")
        os.replace(tmp, path)

    # ---- leaderboard ----
    def _wins(self):
        data = self._read(self.wins_file, {})
        if not isinstance(data, dict):
            data = {}
        data.setdefault("wins", {})
        data.setdefault("games_played", 0)
        return data

    def record_game(self, winner_names):
        """Count one finished game and give each winner one win."""
        data = self._wins()
        data["games_played"] += 1
        for name in winner_names:
            key = name.strip().casefold()
            if not key:
                continue
            entry = data["wins"].setdefault(key, {"name": name.strip(), "wins": 0})
            entry["wins"] += 1
            entry["name"] = name.strip()
        self._write(self.wins_file, data)

    def leaderboard(self, top=5):
        data = self._wins()
        rows = sorted(data["wins"].values(), key=lambda e: (-e["wins"], e["name"].casefold()))
        return {"leaders": rows[:top], "games_played": data["games_played"]}

    def reset_leaderboard(self):
        self._write(self.wins_file, {"wins": {}, "games_played": 0})

    # ---- the Wi-Fi code (the password arrives here already locked) ----
    def save_wifi(self, data):
        self._write(self.wifi_file, data)

    def load_wifi(self):
        data = self._read(self.wifi_file, None)
        return data if isinstance(data, dict) else None

    def clear_wifi(self):
        self.wifi_file.unlink(missing_ok=True)

    # ---- resume after a crash ----
    def save_resume(self, snapshot):
        snapshot = dict(snapshot)
        snapshot["saved_at"] = time.time()
        self._write(self.resume_file, snapshot)

    def load_resume(self):
        data = self._read(self.resume_file, None)
        if not isinstance(data, dict):
            return None
        if time.time() - data.get("saved_at", 0) > RESUME_MAX_AGE:
            return None
        return data

    def clear_resume(self):
        try:
            self.resume_file.unlink()
        except OSError:
            pass
