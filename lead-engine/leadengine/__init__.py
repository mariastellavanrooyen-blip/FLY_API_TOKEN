"""Seamwise Lead Engine.

On a server, settings come from the environment (systemd reads /etc/seamwise-leads.env).
On a Windows laptop there is no systemd, so settings are read from a plain file instead:
%LOCALAPPDATA%\\SeamwiseLeads\\settings.env (or the file named by LEAD_SETTINGS_FILE).
Values already in the environment always win."""
import os
from pathlib import Path


def settings_file() -> Path | None:
    if os.environ.get("LEAD_SETTINGS_FILE"):
        return Path(os.environ["LEAD_SETTINGS_FILE"])
    if os.name == "nt" and os.environ.get("LOCALAPPDATA"):
        return Path(os.environ["LOCALAPPDATA"]) / "SeamwiseLeads" / "settings.env"
    return None


def load_settings(path: Path | None = None) -> None:
    path = path or settings_file()
    if not path or not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        os.environ.setdefault(key, value)


load_settings()
