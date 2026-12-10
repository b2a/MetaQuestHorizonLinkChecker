"""Konstanten und persistente Benutzereinstellungen."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

APP_NAME = "Meta Quest 3  –  Link Checker"
APP_VERSION = "1.2.0"
GITHUB_REPO = "b2a/MetaQuestHorizonLinkChecker"

SETTINGS_DIR = Path(os.environ.get("APPDATA", ".")) / "MetaQuestChecker"
SETTINGS_FILE = SETTINGS_DIR / "settings.json"

OVR_SERVICES = ["OVRService"]

# Alle Prozessnamen kleingeschrieben für case-insensitive Abgleich unter Windows
OVR_PROCESSES_LOWER = {
    "ovrserver_x64.exe",
    "oculusclient.exe",
    "client.exe",           # neuerer Name seit Meta-Rebranding
    "oculusdash.exe",
    "ovrservicelauncher.exe",
    "ovrredir.exe",
    "ovrlibraryservice.exe",
}

STEAMVR_PROCS_LOWER = {
    "vrserver.exe",
    "vrmonitor.exe",
    "vrwebhelper.exe",
}

OCULUS_PATHS = [
    r"C:\Program Files\Oculus\Support\oculus-client\Client.exe",
    r"C:\Program Files\Oculus\Support\oculus-client\OculusClient.exe",
    r"C:\Program Files (x86)\Oculus\Support\oculus-client\Client.exe",
    r"C:\Program Files (x86)\Oculus\Support\oculus-client\OculusClient.exe",
]

NVIDIA_APP_PATHS = [
    r"C:\Program Files\NVIDIA Corporation\NVIDIA App\CEF\NVIDIA App.exe",
    r"C:\Program Files\NVIDIA Corporation\NVIDIA GeForce Experience\NVIDIA GeForce Experience.exe",
    r"C:\Program Files (x86)\NVIDIA Corporation\NVIDIA GeForce Experience\NVIDIA GeForce Experience.exe",
]

AMD_RS_PATHS = [
    r"C:\Program Files\AMD\CNext\CNext\RadeonSoftware.exe",
    r"C:\Program Files (x86)\AMD\CNext\CNext\RadeonSoftware.exe",
]

# Farben
C_OK = "#22c55e"
C_WARN = "#f97316"
C_ERR = "#ef4444"
C_GRAY = "#94a3b8"
C_ACCENT = "#7c3aed"
C_RED = "#dc2626"
C_DARK = "#7c2d12"
C_INFO = "#38bdf8"


def resource_path(relative: str) -> Path:
    """Gibt den Pfad zu einer eingebetteten Ressource zurück (PyInstaller-kompatibel)."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / relative


class Settings:
    def __init__(self) -> None:
        self.lan_adapter_name: str = "Ethernet"
        self.quest_ip: str = ""
        self.checked_tips: list[str] = []
        self.auto_refresh: bool = False
        self._load()

    def _load(self) -> None:
        if SETTINGS_FILE.exists():
            try:
                data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
                self.lan_adapter_name = data.get("lan_adapter_name", "Ethernet")
                self.quest_ip = data.get("quest_ip", "")
                self.checked_tips = list(data.get("checked_tips", []))
                self.auto_refresh = bool(data.get("auto_refresh", False))
            except Exception:
                pass

    def save(self) -> None:
        SETTINGS_DIR.mkdir(parents=True, exist_ok=True)
        SETTINGS_FILE.write_text(
            json.dumps(
                {
                    "lan_adapter_name": self.lan_adapter_name,
                    "quest_ip": self.quest_ip,
                    "checked_tips": self.checked_tips,
                    "auto_refresh": self.auto_refresh,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
