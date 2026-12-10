"""Meta Quest 3 – Link Checker  |  Windows Troubleshooting Tool"""

from __future__ import annotations

import sys

# ── Dependency-Check (freundliche Fehlermeldung vor customtkinter-Import) ──────
try:
    import customtkinter as ctk  # noqa: F401
    import psutil  # noqa: F401
    import requests  # noqa: F401
except ImportError as _e:
    import tkinter.messagebox as _mb

    _mb.showerror(
        "Fehlende Abhängigkeiten",
        f"Bitte zuerst im Projektordner ausführen:\n\n"
        f"  pip install -r requirements.txt\n\nDetails: {_e}",
    )
    sys.exit(1)

from ui import QuestCheckerApp


def main() -> None:
    ctk.set_appearance_mode("dark")
    ctk.set_default_color_theme("blue")
    app = QuestCheckerApp()
    app.mainloop()


if __name__ == "__main__":
    main()
