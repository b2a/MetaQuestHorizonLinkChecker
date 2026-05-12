"""Meta Quest 3 – Link Checker  |  Windows Troubleshooting Tool"""

# ── Dependency check (show friendly error before customtkinter import) ─────────
import sys, subprocess as _sp

try:
    import customtkinter  # noqa: F401
    import psutil          # noqa: F401
    import requests        # noqa: F401
except ImportError as _e:
    import tkinter.messagebox as _mb
    _mb.showerror(
        "Fehlende Abhängigkeiten",
        f"Bitte zuerst im Projektordner ausführen:\n\n"
        f"  pip install -r requirements.txt\n\nDetails: {_e}",
    )
    sys.exit(1)

# ── Imports ────────────────────────────────────────────────────────────────────
import ctypes
import json
import os
import re
import socket
import subprocess
import threading
import time
import winreg
from datetime import datetime
from pathlib import Path

import customtkinter as ctk
import psutil
import requests

# ── Constants ──────────────────────────────────────────────────────────────────

APP_NAME    = "Meta Quest 3  –  Link Checker"
APP_VERSION = "1.0.0"

SETTINGS_DIR  = Path(os.environ.get("APPDATA", ".")) / "MetaQuestChecker"
SETTINGS_FILE = SETTINGS_DIR / "settings.json"

OVR_SERVICES = ["OVRService"]

OVR_PROCESSES = {
    "OVRServer_x64.exe",
    "OculusClient.exe",
    "Client.exe",           # neuerer Name seit Meta-Rebranding
    "OVRServiceLauncher.exe",
    "OVRRedir.exe",
    "OVRLibraryService.exe",
}

STEAMVR_PROCS = {"vrserver.exe", "vrmonitor.exe", "vrwebhelper.exe"}

OCULUS_PATHS = [
    r"C:\Program Files\Oculus\Support\oculus-client\Client.exe",
    r"C:\Program Files\Oculus\Support\oculus-client\OculusClient.exe",
    r"C:\Program Files (x86)\Oculus\Support\oculus-client\Client.exe",
    r"C:\Program Files (x86)\Oculus\Support\oculus-client\OculusClient.exe",
]

NVIDIA_GFE_PATHS = [
    r"C:\Program Files\NVIDIA Corporation\NVIDIA GeForce Experience\NVIDIA GeForce Experience.exe",
    r"C:\Program Files (x86)\NVIDIA Corporation\NVIDIA GeForce Experience\NVIDIA GeForce Experience.exe",
]

AMD_RS_PATHS = [
    r"C:\Program Files\AMD\CNext\CNext\RadeonSoftware.exe",
    r"C:\Program Files (x86)\AMD\CNext\CNext\RadeonSoftware.exe",
]

# Colours
C_OK     = "#22c55e"
C_WARN   = "#f97316"
C_ERR    = "#ef4444"
C_GRAY   = "#94a3b8"
C_ACCENT = "#7c3aed"
C_RED    = "#dc2626"
C_DARK   = "#7c2d12"

# ── Admin helpers ──────────────────────────────────────────────────────────────

def is_admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def restart_as_admin() -> None:
    args = " ".join(f'"{a}"' for a in sys.argv)
    ctypes.windll.shell32.ShellExecuteW(None, "runas", sys.executable, args, None, 1)
    sys.exit()

# ── Settings ──────────────────────────────────────────────────────────────────

class Settings:
    def __init__(self):
        self.lan_adapter_name: str = "Ethernet"
        self._load()

    def _load(self) -> None:
        if SETTINGS_FILE.exists():
            try:
                data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
                self.lan_adapter_name = data.get("lan_adapter_name", "Ethernet")
            except Exception:
                pass

    def save(self) -> None:
        SETTINGS_DIR.mkdir(parents=True, exist_ok=True)
        SETTINGS_FILE.write_text(
            json.dumps({"lan_adapter_name": self.lan_adapter_name},
                       ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

# ── Network checks ────────────────────────────────────────────────────────────

def _run_ps(cmd: str, timeout: int = 12) -> str:
    try:
        r = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", cmd],
            capture_output=True, text=True, timeout=timeout, encoding="utf-8",
            errors="ignore",
        )
        return r.stdout.strip()
    except Exception:
        return ""


def _get_active_adapters() -> list:
    out = _run_ps(
        "Get-NetAdapter | Where-Object {$_.Status -eq 'Up'} | "
        "Select-Object Name, MediaType, InterfaceDescription | ConvertTo-Json -Compress"
    )
    if not out:
        return []
    try:
        data = json.loads(out)
        return [data] if isinstance(data, dict) else data
    except Exception:
        return []


def _get_wifi_details() -> dict:
    details: dict = {}
    try:
        out = subprocess.run(
            ["netsh", "wlan", "show", "interfaces"],
            capture_output=True, text=True, timeout=6,
            encoding="utf-8", errors="ignore",
        ).stdout

        m = re.search(r"^\s*SSID\s*:\s*(.+)$", out, re.MULTILINE)
        if m:
            details["ssid"] = m.group(1).strip()

        m = re.search(r"Channel\s*:\s*(\d+)", out)
        if m:
            ch = int(m.group(1))
            details["frequency"] = "2.4 GHz" if ch <= 13 else ("6 GHz" if ch > 177 else "5 GHz")

        m = re.search(r"Receive rate \(Mbps\)\s*:\s*([\d.]+)", out)
        if m:
            details["rate_mbps"] = float(m.group(1))
    except Exception:
        pass
    return details


def check_network(lan_name: str) -> dict:
    r = dict(type="keine", adapter="", match=False,
             ssid=None, frequency=None, rate_mbps=None)

    adapters = _get_active_adapters()
    if not adapters:
        _netsh_fallback(r, lan_name)
        return r

    lan  = [a for a in adapters if a.get("MediaType") == "802.3"]
    wifi = [a for a in adapters if a.get("MediaType") == "Native 802.11"]

    if lan:
        r["type"]    = "LAN"
        r["adapter"] = lan[0]["Name"]
        r["match"]   = lan[0]["Name"].lower() == lan_name.lower()
    elif wifi:
        r["type"]    = "WLAN"
        r["adapter"] = wifi[0]["Name"]
        r.update(_get_wifi_details())

    return r


def _netsh_fallback(r: dict, lan_name: str) -> None:
    try:
        out = subprocess.run(
            ["netsh", "interface", "show", "interface"],
            capture_output=True, text=True, timeout=6,
            encoding="utf-8", errors="ignore",
        ).stdout
        for line in out.splitlines():
            if "Connected" not in line and "Verbunden" not in line:
                continue
            parts = line.split()
            if len(parts) < 4:
                continue
            name  = " ".join(parts[3:])
            lower = name.lower()
            if any(k in lower for k in ("ethernet", "lan", "wired")):
                r.update(type="LAN", adapter=name,
                         match=name.lower() == lan_name.lower())
                return
            if any(k in lower for k in ("wi-fi", "wifi", "wlan", "wireless")):
                r.update(type="WLAN", adapter=name)
                r.update(_get_wifi_details())
                return
    except Exception:
        pass


def check_internet() -> bool:
    try:
        requests.head("https://www.google.com", timeout=5)
        return True
    except Exception:
        pass
    try:
        socket.setdefaulttimeout(3)
        socket.socket(socket.AF_INET, socket.SOCK_STREAM).connect(("1.1.1.1", 53))
        return True
    except Exception:
        return False

# ── OVR helpers ───────────────────────────────────────────────────────────────

def _reg_open(hive, path: str):
    """Try both 64-bit and 32-bit registry views."""
    for flag in (winreg.KEY_READ | winreg.KEY_WOW64_64KEY,
                 winreg.KEY_READ | winreg.KEY_WOW64_32KEY,
                 winreg.KEY_READ):
        try:
            return winreg.OpenKey(hive, path, 0, flag)
        except OSError:
            pass
    return None


def find_oculus_client() -> str | None:
    for reg_path in (
        r"SOFTWARE\WOW6432Node\Oculus VR, LLC\Oculus",
        r"SOFTWARE\Oculus VR, LLC\Oculus",
    ):
        key = _reg_open(winreg.HKEY_LOCAL_MACHINE, reg_path)
        if key:
            try:
                install_dir, _ = winreg.QueryValueEx(key, "InstallDir")
                winreg.CloseKey(key)
                base = os.path.join(install_dir, "Support", "oculus-client")
                for exe in ("Client.exe", "OculusClient.exe"):
                    path = os.path.join(base, exe)
                    if os.path.exists(path):
                        return path
            except Exception:
                winreg.CloseKey(key)

    for p in OCULUS_PATHS:
        if os.path.exists(p):
            return p
    return None


def get_oculus_version() -> str | None:
    for reg_path in (
        r"SOFTWARE\WOW6432Node\Oculus VR, LLC\Oculus",
        r"SOFTWARE\Oculus VR, LLC\Oculus",
    ):
        key = _reg_open(winreg.HKEY_LOCAL_MACHINE, reg_path)
        if key:
            try:
                ver, _ = winreg.QueryValueEx(key, "Version")
                winreg.CloseKey(key)
                return ver
            except Exception:
                winreg.CloseKey(key)
    return None


def kill_ovr_processes() -> dict:
    """Stop OVR Windows service first, then kill all OVR processes."""
    r: dict = dict(services_stopped=[], processes_killed=[], errors=[])

    # Step 1: stop service so it cannot immediately restart processes
    for svc in OVR_SERVICES:
        try:
            ret = subprocess.run(
                ["sc", "stop", svc], capture_output=True, text=True,
                timeout=15, encoding="utf-8", errors="ignore",
            )
            if ret.returncode == 0:
                r["services_stopped"].append(svc)
            else:
                msg = (ret.stderr or ret.stdout).strip()
                if msg:
                    r["errors"].append(f"{svc}: {msg}")
        except Exception as e:
            r["errors"].append(f"{svc}: {e}")

    time.sleep(1.5)

    # Step 2: kill remaining processes
    for proc in psutil.process_iter(["name", "pid"]):
        if proc.info["name"] in OVR_PROCESSES:
            try:
                proc.kill()
                r["processes_killed"].append(proc.info["name"])
            except (psutil.NoSuchProcess, psutil.AccessDenied) as e:
                r["errors"].append(str(e))

    return r

# ── System utilities ──────────────────────────────────────────────────────────

def detect_gpu_vendor() -> str:
    out = _run_ps(
        "Get-WmiObject Win32_VideoController | "
        "Select-Object -First 1 Name | ConvertTo-Json -Compress"
    )
    if out:
        try:
            name = json.loads(out).get("Name", "").lower()
            if "nvidia" in name:
                return "nvidia"
            if "amd" in name or "radeon" in name:
                return "amd"
        except Exception:
            pass
    return ""

# ── GUI helpers ───────────────────────────────────────────────────────────────

def _confirm_dialog(parent, title: str, message: str,
                    ok_text: str = "Bestätigen",
                    ok_color: str = C_ACCENT) -> bool:
    result = [False]
    dlg = ctk.CTkToplevel(parent)
    dlg.title(title)
    dlg.geometry("440x165")
    dlg.resizable(False, False)
    dlg.grab_set()
    dlg.lift()
    dlg.focus_force()

    ctk.CTkLabel(dlg, text=message, font=("Segoe UI", 12),
                 wraplength=400, justify="center").pack(pady=22)
    btn_frame = ctk.CTkFrame(dlg, fg_color="transparent")
    btn_frame.pack()

    def _ok():
        result[0] = True
        dlg.destroy()

    ctk.CTkButton(btn_frame, text="Abbrechen", width=120,
                  command=dlg.destroy).pack(side="left", padx=10)
    ctk.CTkButton(btn_frame, text=ok_text, width=140,
                  fg_color=ok_color, hover_color="#6d28d9",
                  command=_ok).pack(side="left", padx=10)

    parent.wait_window(dlg)
    return result[0]

# ── GUI widgets ───────────────────────────────────────────────────────────────

class StatusCard(ctk.CTkFrame):
    def __init__(self, parent, title: str, **kwargs):
        super().__init__(parent, corner_radius=10, **kwargs)

        ctk.CTkLabel(self, text=title,
                     font=("Segoe UI", 11, "bold")).pack(pady=(11, 1), padx=12)
        self._sym = ctk.CTkLabel(self, text="–",
                                 font=("Segoe UI", 22, "bold"), text_color=C_GRAY)
        self._sym.pack(pady=1, padx=12)
        self._det = ctk.CTkLabel(self, text="Warte …", font=("Segoe UI", 10),
                                 text_color=C_GRAY, wraplength=175, justify="center")
        self._det.pack(pady=(1, 11), padx=12)

    def set(self, symbol: str, label: str,
            detail: str = "", color: str = "white") -> None:
        self._sym.configure(text=f"{symbol}  {label}", text_color=color)
        self._det.configure(text=detail)


class SettingsDialog(ctk.CTkToplevel):
    def __init__(self, parent, settings: Settings, on_save=None):
        super().__init__(parent)
        self.title("Einstellungen")
        self.geometry("430x215")
        self.resizable(False, False)
        self.grab_set()
        self.lift()
        self.focus_force()
        self._settings = settings
        self._on_save  = on_save

        ctk.CTkLabel(self, text="LAN-Adaptername:",
                     font=("Segoe UI", 13, "bold")).pack(pady=(22, 4))
        self._entry = ctk.CTkEntry(self, width=310, font=("Segoe UI", 12))
        self._entry.insert(0, settings.lan_adapter_name)
        self._entry.pack(pady=4)
        ctk.CTkLabel(
            self,
            text='z. B. "Ethernet", "LAN" oder der exakte Adaptername\n'
                 'aus dem Windows Netzwerk-Check',
            font=("Segoe UI", 10), text_color=C_GRAY,
        ).pack(pady=4)
        ctk.CTkButton(self, text="Speichern", width=160,
                      command=self._save).pack(pady=14)

    def _save(self) -> None:
        self._settings.lan_adapter_name = self._entry.get().strip() or "Ethernet"
        self._settings.save()
        if self._on_save:
            self._on_save()
        self.destroy()

# ── Main application ──────────────────────────────────────────────────────────

class QuestCheckerApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title(APP_NAME)
        self.geometry("710x860")
        self.minsize(620, 740)
        self._settings = Settings()
        self._admin     = is_admin()
        self._cancel_btn: ctk.CTkButton | None = None
        self._build_ui()
        self.after(400, self.run_all_checks)

    # ── Build UI ─────────────────────────────────────────────────────────────

    def _build_ui(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(5, weight=1)   # tips section expands

        # ── Header ──
        hdr = ctk.CTkFrame(self, fg_color="transparent")
        hdr.grid(row=0, column=0, sticky="ew", padx=16, pady=(16, 5))
        hdr.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(hdr, text="🔷  Meta Quest 3  –  Link Checker",
                     font=("Segoe UI", 19, "bold")).grid(row=0, column=0, sticky="w")
        ctk.CTkButton(hdr, text="⚙  Einstellungen", width=148,
                      command=self.open_settings).grid(row=0, column=1, sticky="e")

        # ── Admin banner ──
        if not self._admin:
            ban = ctk.CTkFrame(self, fg_color=C_DARK, corner_radius=8)
            ban.grid(row=1, column=0, sticky="ew", padx=16, pady=(0, 6))
            ban.grid_columnconfigure(0, weight=1)
            ctk.CTkLabel(
                ban,
                text="⚠  Einige Funktionen benötigen Adminrechte  "
                     "(Dienst stoppen, PC neu starten)",
                font=("Segoe UI", 11),
            ).grid(row=0, column=0, sticky="w", padx=12, pady=8)
            ctk.CTkButton(
                ban, text="Als Administrator neu starten",
                width=240, fg_color=C_RED, hover_color="#b91c1c",
                command=restart_as_admin,
            ).grid(row=0, column=1, padx=12, pady=8)

        # ── Status cards ──
        cards = ctk.CTkFrame(self, fg_color="transparent")
        cards.grid(row=2, column=0, sticky="ew", padx=16, pady=5)
        cards.grid_columnconfigure((0, 1, 2), weight=1)

        self._card_net  = StatusCard(cards, "🌐 Netzwerk")
        self._card_net.grid(row=0, column=0, sticky="nsew", padx=(0, 5))

        self._card_inet = StatusCard(cards, "🔗 Internet")
        self._card_inet.grid(row=0, column=1, sticky="nsew", padx=5)

        self._card_link = StatusCard(cards, "🥽 Quest Link")
        self._card_link.grid(row=0, column=2, sticky="nsew", padx=(5, 0))
        self._refresh_link_card()

        # ── Action buttons ──
        acts = ctk.CTkFrame(self, fg_color="transparent")
        acts.grid(row=3, column=0, sticky="ew", padx=16, pady=5)
        acts.grid_columnconfigure((0, 1, 2), weight=1)

        ctk.CTkButton(acts, text="🔄  Alle Checks",
                      command=self.run_all_checks
                      ).grid(row=0, column=0, sticky="ew", padx=(0, 5))
        ctk.CTkButton(acts, text="🔄  Quest Link neu starten",
                      command=self.restart_link_ui
                      ).grid(row=0, column=1, sticky="ew", padx=5)
        ctk.CTkButton(acts, text="🔍  Nach Updates suchen",
                      command=self.open_updates_ui
                      ).grid(row=0, column=2, sticky="ew", padx=(5, 0))

        # ── Troubleshooting tips ──
        ctk.CTkLabel(self, text="Troubleshooting-Tipps",
                     font=("Segoe UI", 13, "bold"), anchor="w"
                     ).grid(row=4, column=0, sticky="w", padx=18, pady=(8, 1))

        self._tips = ctk.CTkScrollableFrame(self, height=215)
        self._tips.grid(row=5, column=0, sticky="nsew", padx=16, pady=(2, 5))
        self._tips.grid_columnconfigure(1, weight=1)
        self._build_tips()

        # ── Log ──
        ctk.CTkLabel(self, text="Log-Ausgabe",
                     font=("Segoe UI", 12, "bold"), anchor="w"
                     ).grid(row=6, column=0, sticky="w", padx=18, pady=(5, 1))

        self._log = ctk.CTkTextbox(self, height=148, font=("Consolas", 10),
                                   state="disabled", wrap="word")
        self._log.grid(row=7, column=0, sticky="ew", padx=16, pady=(1, 5))

        # ── Restart PC ──
        self._restart_pc_btn = ctk.CTkButton(
            self, text="⚠  PC neu starten  (letzter Ausweg)",
            fg_color=C_DARK, hover_color="#991b1b",
            command=self.restart_pc_ui,
        )
        self._restart_pc_btn.grid(row=8, column=0, padx=16,
                                   pady=(0, 16), sticky="ew")

    # ── Troubleshooting tips ──────────────────────────────────────────────────

    def _build_tips(self) -> None:
        tips = [
            (
                "Brille neu starten",
                "Power-Taste ca. 10 Sekunden gedrückt halten, bis die Brille neu startet.",
                None,
            ),
            (
                "Meta Quest Link neu starten",
                "Alle OVR-Dienste und -Prozesse beenden und Meta Quest Link neu starten.",
                ("🔄 Neu starten", self.restart_link_ui),
            ),
            (
                "OVR-Prozesse auf anderen PCs beenden",
                "Falls die Brille sich mit einem anderen PC im Netzwerk koppelt, "
                "müssen dort ebenfalls die OVR-Prozesse beendet werden.\n"
                "Auf dem anderen PC: Taskmanager öffnen (Strg+Shift+Esc) → "
                "Reiter 'Details' → OVRServer_x64.exe und OculusClient.exe beenden.",
                None,
            ),
            (
                "USB-Kabel prüfen (USB 3.0, blaue Buchse)",
                "Für Oculus Link ein USB 3.0-Kabel verwenden (blaue Buchse am PC). "
                "Mindestens 3 m Active-Kabel empfohlen. "
                "USB-Hubs und Verlängerungen vermeiden.",
                None,
            ),
            (
                "USB-Energieverwaltung deaktivieren",
                "Gerätemanager → USB-Controller → Eigenschaften → "
                "Energieverwaltung → Häkchen bei 'Computer darf Gerät ausschalten' entfernen.",
                ("Gerätemanager öffnen",
                 lambda: os.startfile("devmgmt.msc")),
            ),
            (
                "SteamVR / andere VR-Software schließen",
                "SteamVR und andere VR-Anwendungen können mit Meta Quest Link kollidieren. "
                "Alle VR-Software vor dem Start von Quest Link schließen.",
                ("SteamVR beenden", self._kill_steamvr),
            ),
            (
                "Windows Firewall – Oculus freigeben",
                "Die Windows Firewall kann Oculus-Verbindungen blockieren. "
                "Systemsteuerung → Windows Defender Firewall → App zulassen → "
                "OculusClient eintragen.",
                ("Firewall-Einstellungen",
                 lambda: subprocess.Popen(["control", "firewall.cpl"])),
            ),
            (
                "WLAN: 5 GHz / 6 GHz für Air Link",
                "Air Link benötigt ein 5-GHz- oder 6-GHz-WLAN (WiFi 5 / WiFi 6 / WiFi 6E). "
                "2,4-GHz-WLAN ist zu langsam. "
                "Der PC sollte per LAN am Router angeschlossen sein; "
                "nur die Brille über WLAN. Empfohlene Empfangsrate: ≥ 866 Mbps.",
                None,
            ),
            (
                "Grafiktreiber aktualisieren",
                "Veraltete GPU-Treiber können VR-Verbindungen instabil machen. "
                "NVIDIA GeForce Experience oder AMD Radeon Software für Updates öffnen.",
                ("Treiber-Software öffnen", self._open_gpu_software),
            ),
            (
                "Windows-Energieplan auf Höchstleistung",
                "Im Energiesparmodus wird die GPU gedrosselt. "
                "Einstellungen → System → Netzbetrieb & Energie → Höchstleistung wählen.",
                ("Höchstleistung aktivieren", self._set_high_performance),
            ),
            (
                "Quest Link in der Brille aktivieren",
                "In der Brille: Einstellungen → System → Quest Link → "
                "Sicherstellen, dass Quest Link aktiviert ist.",
                None,
            ),
            (
                "Anderen USB-Port / USB-Controller probieren",
                "Manche USB-Controller (ältere ASMedia-Chips) haben Kompatibilitätsprobleme. "
                "Intel- oder AMD-USB-Ports direkt am Mainboard bevorzugen. "
                "USB-Hubs vermeiden.",
                None,
            ),
            (
                "Windows HDR deaktivieren",
                "HDR kann unter bestimmten Umständen VR-Verbindungen stören. "
                "Einstellungen → System → Anzeige → Windows HD Color deaktivieren.",
                None,
            ),
            (
                "Virenschutz temporär deaktivieren (Test)",
                "Manche Antivirenprogramme blockieren OVR-Prozesse. "
                "Testweise temporär deaktivieren und Quest Link neu starten.",
                None,
            ),
            (
                "PC neu starten (letzter Ausweg)",
                "Falls alle obigen Schritte nicht helfen: PC vollständig neu starten.",
                ("⚠ PC neu starten", self.restart_pc_ui),
            ),
        ]

        for i, (title, desc, action) in enumerate(tips):
            row_f = ctk.CTkFrame(self._tips, fg_color="transparent")
            row_f.grid(row=i, column=0, sticky="ew", pady=4, padx=4)
            row_f.grid_columnconfigure(1, weight=1)

            ctk.CTkCheckBox(row_f, text="", width=24,
                            checkbox_width=18, checkbox_height=18
                            ).grid(row=0, column=0, padx=(0, 8),
                                   sticky="n", pady=3)

            col = ctk.CTkFrame(row_f, fg_color="transparent")
            col.grid(row=0, column=1, sticky="ew")
            col.grid_columnconfigure(0, weight=1)

            ctk.CTkLabel(col, text=title, font=("Segoe UI", 12, "bold"),
                         anchor="w").grid(row=0, column=0, sticky="w")
            ctk.CTkLabel(col, text=desc, font=("Segoe UI", 10),
                         text_color=C_GRAY, anchor="w",
                         wraplength=500, justify="left"
                         ).grid(row=1, column=0, sticky="w")

            if action:
                btn_label, btn_cmd = action
                ctk.CTkButton(col, text=btn_label, width=185, height=26,
                              font=("Segoe UI", 10), command=btn_cmd
                              ).grid(row=2, column=0, sticky="w", pady=(4, 0))

    # ── Logging ───────────────────────────────────────────────────────────────

    def log(self, msg: str) -> None:
        ts = datetime.now().strftime("%H:%M:%S")
        self._log.configure(state="normal")
        self._log.insert("end", f"[{ts}]  {msg}\n")
        self._log.see("end")
        self._log.configure(state="disabled")

    # ── Checks ────────────────────────────────────────────────────────────────

    def run_all_checks(self) -> None:
        self.log("─" * 52)
        self.log("Starte alle Checks …")
        threading.Thread(target=self._net_thread,  daemon=True).start()
        threading.Thread(target=self._inet_thread, daemon=True).start()

    # Network
    def _net_thread(self) -> None:
        self.after(0, lambda: self._card_net.set("⏳", "Prüfe …", color=C_GRAY))
        r = check_network(self._settings.lan_adapter_name)
        self.after(0, lambda: self._apply_net(r))

    def _apply_net(self, r: dict) -> None:
        t       = r["type"]
        adapter = r["adapter"]

        if t == "LAN":
            if r["match"]:
                self._card_net.set("✅", "LAN", adapter, C_OK)
                self.log(f"✅ LAN-Verbindung aktiv: {adapter}")
            else:
                self._card_net.set(
                    "🟡", "LAN",
                    f"{adapter}\n(erwartet: {self._settings.lan_adapter_name})",
                    C_WARN,
                )
                self.log(
                    f"🟡 LAN aktiv: {adapter}  "
                    f"(konfigurierter Name: {self._settings.lan_adapter_name})"
                )

        elif t == "WLAN":
            ssid = r.get("ssid") or ""
            freq = r.get("frequency") or "?"
            rate = r.get("rate_mbps")
            detail = f"SSID: {ssid}  ·  {freq}"
            if rate:
                detail += f"  ·  {rate:.0f} Mbps"

            if freq in ("5 GHz", "6 GHz") and rate and rate >= 866:
                self._card_net.set("🟡", "WLAN", detail, C_WARN)
                self.log(
                    f"🟡 WLAN ({freq}, {rate:.0f} Mbps)  –  "
                    f"Air Link möglich, aber LAN bevorzugt"
                )
            else:
                self._card_net.set("🔴", "WLAN", detail, C_ERR)
                if freq == "2.4 GHz":
                    self.log(
                        "🔴 WLAN 2,4 GHz  –  zu langsam für Air Link! "
                        "Bitte 5-GHz/6-GHz-WLAN oder LAN verwenden."
                    )
                else:
                    rate_str = f"{rate:.0f} Mbps" if rate else "unbekannte Rate"
                    self.log(
                        f"🔴 WLAN: {freq}, {rate_str}  –  "
                        f"Verbindungsqualität möglicherweise unzureichend für Air Link."
                    )
        else:
            self._card_net.set("❌", "Keine Verbindung", "", C_ERR)
            self.log("❌ Keine aktive Netzwerkverbindung gefunden")

    # Internet
    def _inet_thread(self) -> None:
        self.after(0, lambda: self._card_inet.set("⏳", "Prüfe …", color=C_GRAY))
        ok = check_internet()
        self.after(0, lambda: self._apply_inet(ok))

    def _apply_inet(self, ok: bool) -> None:
        if ok:
            self._card_inet.set("✅", "Verbunden", "", C_OK)
            self.log("✅ Internetverbindung vorhanden")
        else:
            self._card_inet.set("❌", "Kein Internet", "", C_ERR)
            self.log("❌ Keine Internetverbindung erkannt")

    # Link card (synchronous, registry only)
    def _refresh_link_card(self) -> None:
        path = find_oculus_client()
        ver  = get_oculus_version()
        if path:
            self._card_link.set(
                "✅", "Installiert",
                f"v{ver}" if ver else "installiert",
                C_OK,
            )
        else:
            self._card_link.set("❌", "Nicht gefunden",
                                 "Oculus / Meta nicht installiert?", C_ERR)

    # ── Actions ───────────────────────────────────────────────────────────────

    def restart_link_ui(self) -> None:
        if not _confirm_dialog(
            self,
            "Quest Link neu starten",
            "OVR-Dienste und -Prozesse werden beendet\n"
            "und Meta Quest Link anschließend neu gestartet.",
            ok_text="Neu starten",
        ):
            return
        threading.Thread(target=self._restart_link_thread, daemon=True).start()

    def _restart_link_thread(self) -> None:
        self.after(0, lambda: self.log("Beende OVR-Dienste und -Prozesse …"))
        r = kill_ovr_processes()

        for s in r["services_stopped"]:
            self.after(0, lambda x=s: self.log(f"  Dienst gestoppt:   {x}"))
        for p in r["processes_killed"]:
            self.after(0, lambda x=p: self.log(f"  Prozess beendet:   {x}"))
        for e in r["errors"]:
            self.after(0, lambda x=e: self.log(f"  ⚠  {x}"))

        if not r["services_stopped"] and not r["processes_killed"]:
            self.after(0, lambda: self.log(
                "ℹ  Keine OVR-Prozesse gefunden  "
                "(möglicherweise Adminrechte erforderlich)"
            ))

        time.sleep(2)
        path = find_oculus_client()
        if path:
            subprocess.Popen([path])
            self.after(0, lambda: self.log("✅ Meta Quest Link gestartet"))
        else:
            self.after(0, lambda: self.log(
                "❌ Meta Quest Link nicht gefunden – bitte manuell starten"
            ))

    def open_updates_ui(self) -> None:
        self.log("Öffne Meta Quest Link für Update-Check …")
        try:
            os.startfile("oculus://library/updates")
            self.log("ℹ  In der App: Einstellungen → Allgemein → Nach Updates suchen")
            self.log("ℹ  Für Brille: USB-Kabel anschließen und Firmware-Update starten")
        except Exception:
            path = find_oculus_client()
            if path:
                subprocess.Popen([path])
                self.log("Meta Quest Link geöffnet → bitte unter Einstellungen nach Updates suchen")
            else:
                self.log("❌ Meta Quest Link nicht installiert oder nicht gefunden")

        ver = get_oculus_version()
        if ver:
            self.log(f"ℹ  Installierte PC-Software-Version: {ver}")

    def restart_pc_ui(self) -> None:
        if not _confirm_dialog(
            self,
            "PC neu starten",
            "PC wirklich neu starten?\n\n"
            "Der PC startet in 60 Sekunden neu.\n"
            "Alle ungespeicherten Daten gehen verloren!",
            ok_text="PC neu starten",
            ok_color=C_RED,
        ):
            return

        try:
            subprocess.run(
                ["shutdown", "/r", "/t", "60", "/c",
                 "Meta Quest Link Checker: Neustart zur Fehlerbehebung"],
                check=True,
            )
            self.log("⚠  PC startet in 60 Sekunden neu …")
            self._restart_pc_btn.configure(state="disabled")

            # Show cancel button below restart button
            self._cancel_btn = ctk.CTkButton(
                self, text="Neustart abbrechen  ✕",
                fg_color=C_RED, hover_color="#b91c1c",
                command=self._cancel_restart,
            )
            self._cancel_btn.grid(row=9, column=0, padx=16, pady=(0, 10), sticky="ew")

        except subprocess.CalledProcessError as e:
            self.log(f"❌ Neustart fehlgeschlagen: {e}  –  Bitte manuell neu starten.")

    def _cancel_restart(self) -> None:
        subprocess.run(["shutdown", "/a"])
        self.log("✅ Neustart abgebrochen")
        self._restart_pc_btn.configure(state="normal")
        if self._cancel_btn:
            self._cancel_btn.destroy()
            self._cancel_btn = None

    def open_settings(self) -> None:
        def _saved():
            self.log(
                f"⚙  Einstellungen gespeichert  –  "
                f"LAN-Adapter: {self._settings.lan_adapter_name}"
            )
            self.run_all_checks()

        SettingsDialog(self, self._settings, on_save=_saved)

    # ── Tip helpers ───────────────────────────────────────────────────────────

    def _kill_steamvr(self) -> None:
        killed = []
        for proc in psutil.process_iter(["name"]):
            if proc.info["name"] in STEAMVR_PROCS:
                try:
                    proc.kill()
                    killed.append(proc.info["name"])
                except Exception:
                    pass
        if killed:
            self.log(f"SteamVR-Prozesse beendet: {', '.join(killed)}")
        else:
            self.log("ℹ  Keine SteamVR-Prozesse gefunden")

    def _open_gpu_software(self) -> None:
        vendor   = detect_gpu_vendor()
        launched = False

        if vendor == "nvidia":
            for path in NVIDIA_GFE_PATHS:
                if os.path.exists(path):
                    subprocess.Popen([path])
                    self.log("✅ NVIDIA GeForce Experience geöffnet – Treiber aktualisieren")
                    launched = True
                    break

        elif vendor == "amd":
            for path in AMD_RS_PATHS:
                if os.path.exists(path):
                    subprocess.Popen([path])
                    self.log("✅ AMD Radeon Software geöffnet – Treiber aktualisieren")
                    launched = True
                    break

        if not launched:
            self.log(
                "ℹ  GPU-Software nicht gefunden. "
                "Bitte NVIDIA GeForce Experience oder AMD Radeon Software manuell öffnen."
            )

    def _set_high_performance(self) -> None:
        try:
            r = subprocess.run(
                ["powercfg", "/setactive", "SCHEME_MIN"],
                capture_output=True, text=True, encoding="utf-8", errors="ignore",
            )
            if r.returncode == 0:
                self.log("✅ Energieplan auf 'Höchstleistung' gesetzt")
            else:
                self.log(f"⚠  Energieplan: {(r.stderr or r.stdout).strip()}")
        except Exception as e:
            self.log(f"❌ Energieplan-Fehler: {e}")


# ── Entry point ────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    ctk.set_appearance_mode("dark")
    ctk.set_default_color_theme("blue")
    app = QuestCheckerApp()
    app.mainloop()
