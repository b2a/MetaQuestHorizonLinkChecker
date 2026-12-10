"""Moderne CustomTkinter-GUI für den Meta Quest 3 – Link Checker."""

from __future__ import annotations

import os
import subprocess
import threading
import time
import webbrowser
from typing import Any, Callable
from datetime import datetime

import customtkinter as ctk

from actions import (
    allow_oculus_in_firewall,
    build_diagnostic_report,
    cancel_pc_restart,
    is_admin,
    kill_ovr_processes,
    kill_steamvr,
    launch_oculus_debug_tool,
    open_gpu_software,
    open_oculus_logs_dir,
    open_windows_uri,
    restart_as_admin,
    schedule_pc_restart,
    set_high_performance_power_plan,
    set_network_profile_private,
    start_ovr_service,
)
from checks import (
    check_app_update,
    check_internet,
    check_network,
    check_oculus_firewall,
    check_openxr_runtime,
    check_power_plan,
    check_quest_link,
    check_steamvr_running,
    find_oculus_client,
    get_oculus_version,
    get_recent_oculus_errors,
    list_all_network_adapters,
    ping_quest,
)
from settings import (
    APP_NAME,
    APP_VERSION,
    C_ACCENT,
    C_DARK,
    C_ERR,
    C_GRAY,
    C_INFO,
    C_OK,
    C_RED,
    C_WARN,
    Settings,
    resource_path,
)

AUTO_REFRESH_MS = 20_000


# ── Dialog-Helfer ──────────────────────────────────────────────────────────────

def _confirm_dialog(
    parent,
    title: str,
    message: str,
    ok_text: str = "Bestätigen",
    ok_color: str = C_ACCENT,
) -> bool:
    result = [False]
    dlg = ctk.CTkToplevel(parent)
    dlg.title(title)
    dlg.geometry("450x175")
    dlg.resizable(False, False)
    dlg.grab_set()
    dlg.lift()
    dlg.focus_force()

    ctk.CTkLabel(
        dlg,
        text=message,
        font=("Segoe UI", 12),
        wraplength=410,
        justify="center",
    ).pack(pady=22)

    btn_frame = ctk.CTkFrame(dlg, fg_color="transparent")
    btn_frame.pack()

    def _ok() -> None:
        result[0] = True
        dlg.destroy()

    ctk.CTkButton(btn_frame, text="Abbrechen", width=120, command=dlg.destroy).pack(
        side="left", padx=10
    )
    ctk.CTkButton(
        btn_frame,
        text=ok_text,
        width=145,
        fg_color=ok_color,
        hover_color="#6d28d9" if ok_color == C_ACCENT else "#b91c1c",
        command=_ok,
    ).pack(side="left", padx=10)

    parent.wait_window(dlg)
    return result[0]


# ── Widgets ────────────────────────────────────────────────────────────────────

class StatusCard(ctk.CTkFrame):
    def __init__(self, parent, title: str, **kwargs):
        super().__init__(parent, corner_radius=10, **kwargs)

        ctk.CTkLabel(self, text=title, font=("Segoe UI", 11, "bold")).pack(
            pady=(10, 1), padx=10
        )
        self._sym = ctk.CTkLabel(
            self, text="–", font=("Segoe UI", 19, "bold"), text_color=C_GRAY
        )
        self._sym.pack(pady=1, padx=10)
        self._det = ctk.CTkLabel(
            self,
            text="Warte …",
            font=("Segoe UI", 10),
            text_color=C_GRAY,
            wraplength=205,
            justify="center",
        )
        self._det.pack(pady=(1, 10), padx=10)

    def set(
        self, symbol: str, label: str, detail: str = "", color: str = "white"
    ) -> None:
        self._sym.configure(text=f"{symbol}  {label}", text_color=color)
        self._det.configure(text=detail)


class SettingsDialog(ctk.CTkToplevel):
    """Einstellungsdialog mit Adapter-Dropdown und optionaler Quest-IP für Air-Link-Ping."""

    def __init__(self, parent, settings: Settings, on_save: Callable | None = None):
        super().__init__(parent)
        self.title("Einstellungen")
        self.geometry("470x360")
        self.resizable(False, False)
        self.grab_set()
        self.lift()
        self.focus_force()
        self._settings = settings
        self._on_save = on_save

        ctk.CTkLabel(
            self, text="LAN-Adapter auswählen:", font=("Segoe UI", 13, "bold")
        ).pack(pady=(16, 4))

        self._dropdown_var = ctk.StringVar(value="Lade Adapter …")
        self._dropdown = ctk.CTkOptionMenu(
            self,
            width=350,
            variable=self._dropdown_var,
            values=["Lade Adapter …"],
            command=self._on_dropdown_select,
        )
        self._dropdown.pack(pady=4)

        ctk.CTkLabel(
            self,
            text="Oder Adaptername manuell eingeben:",
            font=("Segoe UI", 11),
            text_color=C_GRAY,
        ).pack(pady=(8, 2))

        self._entry = ctk.CTkEntry(self, width=350, font=("Segoe UI", 12))
        self._entry.insert(0, settings.lan_adapter_name)
        self._entry.pack(pady=4)

        ctk.CTkLabel(
            self,
            text="Quest 3 IP-Adresse (optional für Air-Link-Ping):",
            font=("Segoe UI", 12, "bold"),
        ).pack(pady=(14, 2))

        self._ip_entry = ctk.CTkEntry(
            self,
            width=350,
            font=("Segoe UI", 12),
            placeholder_text="Leer lassen = automatische Erkennung im LAN (ARP)",
        )
        if settings.quest_ip:
            self._ip_entry.insert(0, settings.quest_ip)
        self._ip_entry.pack(pady=4)

        ctk.CTkLabel(
            self,
            text="Zu finden in der Quest unter: Einstellungen → WLAN → verbundenes Netz",
            font=("Segoe UI", 10),
            text_color=C_GRAY,
        ).pack(pady=2)

        ctk.CTkButton(self, text="Speichern", width=165, command=self._save).pack(
            pady=14
        )

        threading.Thread(target=self._load_adapters, daemon=True).start()

    def _load_adapters(self) -> None:
        adapters = list_all_network_adapters()
        names = [a["Name"] for a in adapters if a.get("Name")]
        if self._settings.lan_adapter_name not in names:
            names.insert(0, self._settings.lan_adapter_name)
        if not names:
            names = [self._settings.lan_adapter_name or "Ethernet"]

        def _apply() -> None:
            if not self.winfo_exists():
                return
            self._dropdown.configure(values=names)
            self._dropdown_var.set(self._settings.lan_adapter_name)

        self.after(0, _apply)

    def _on_dropdown_select(self, value: str) -> None:
        self._entry.delete(0, "end")
        self._entry.insert(0, value)

    def _save(self) -> None:
        self._settings.lan_adapter_name = self._entry.get().strip() or "Ethernet"
        self._settings.quest_ip = self._ip_entry.get().strip()
        self._settings.save()
        if self._on_save:
            self._on_save()
        self.destroy()


# ── Hauptanwendung ─────────────────────────────────────────────────────────────

class QuestCheckerApp(ctk.CTk):
    def __init__(self) -> None:
        super().__init__()
        self.title(f"{APP_NAME}  v{APP_VERSION}")
        self.geometry("780x920")
        self.minsize(680, 780)

        icon_file = resource_path("assets/icon.ico")
        if icon_file.exists():
            try:
                self.iconbitmap(str(icon_file))
            except Exception:
                pass

        self._settings = Settings()
        self._admin = is_admin()
        self._cancel_btn: ctk.CTkButton | None = None
        self._update_banner: ctk.CTkFrame | None = None
        self._auto_refresh_job: str | None = None

        # Letzte Diagnose-Ergebnisse für den Diagnose-Bericht & Live-Tipps
        self._last_net: dict[str, Any] | None = None
        self._last_inet: bool | None = None
        self._last_link: dict[str, Any] | None = None
        self._last_ping: dict[str, Any] | None = None
        self._checks_running = False
        self._restart_running = False

        # Referenzen für dynamische Tipp-Status-Badges & Checkboxen
        self._tip_badges: dict[str, ctk.CTkLabel] = {}
        self._tip_checks: dict[str, ctk.CTkCheckBox] = {}
        self._manual_checks: dict[str, ctk.CTkCheckBox] = {}

        self._build_ui()
        self.after(350, self.run_all_checks)
        if self._settings.auto_refresh:
            self._schedule_auto_refresh()
        threading.Thread(target=self._check_update_thread, daemon=True).start()

    # ── UI-Aufbau ──────────────────────────────────────────────────────────────

    def _build_ui(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(6, weight=1)  # Tipps-Bereich wächst dynamisch

        # ── Header (inkl. kompakter Internet-Pill) ──
        hdr = ctk.CTkFrame(self, fg_color="transparent")
        hdr.grid(row=0, column=0, sticky="ew", padx=16, pady=(14, 4))
        hdr.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            hdr,
            text=f"🔷  Meta Quest 3  –  Link Checker  (v{APP_VERSION})",
            font=("Segoe UI", 18, "bold"),
        ).grid(row=0, column=0, sticky="w")

        # Kompakte Internet-Info-Pill (dezent, da lokal ohne Internet völlig OK ist)
        self._inet_pill = ctk.CTkLabel(
            hdr,
            text="🌐 Prüfe …",
            font=("Segoe UI", 11),
            text_color=C_GRAY,
            fg_color="#1e293b",
            corner_radius=12,
            padx=10,
            pady=3,
        )
        self._inet_pill.grid(row=0, column=1, sticky="e", padx=(0, 8))

        ctk.CTkButton(
            hdr, text="⚙  Einstellungen", width=136, command=self.open_settings
        ).grid(row=0, column=2, sticky="e")

        # ── Admin-Banner ──
        if not self._admin:
            ban = ctk.CTkFrame(self, fg_color=C_DARK, corner_radius=8)
            ban.grid(row=1, column=0, sticky="ew", padx=16, pady=(0, 5))
            ban.grid_columnconfigure(0, weight=1)
            ctk.CTkLabel(
                ban,
                text="⚠  Einige Funktionen benötigen Adminrechte  "
                "(Dienst stoppen, Firewall, Netzwerkprofil, PC-Neustart)",
                font=("Segoe UI", 11),
            ).grid(row=0, column=0, sticky="w", padx=12, pady=7)
            ctk.CTkButton(
                ban,
                text="Als Administrator neu starten",
                width=230,
                fg_color=C_RED,
                hover_color="#b91c1c",
                command=self._elevate_ui,
            ).grid(row=0, column=1, padx=12, pady=7)

        # Row 2 reserviert für optionales Update-Banner

        # ── Status-Karten (alle 3 lokal relevant) ──
        cards = ctk.CTkFrame(self, fg_color="transparent")
        cards.grid(row=3, column=0, sticky="ew", padx=16, pady=5)
        cards.grid_columnconfigure((0, 1, 2), weight=1)

        self._card_net = StatusCard(cards, "🌐 Lokales Netzwerk")
        self._card_net.grid(row=0, column=0, sticky="nsew", padx=(0, 5))

        self._card_link = StatusCard(cards, "🥽 Quest Link & USB")
        self._card_link.grid(row=0, column=1, sticky="nsew", padx=5)

        self._card_ping = StatusCard(cards, "📡 Air Link / Quest Ping")
        self._card_ping.grid(row=0, column=2, sticky="nsew", padx=(5, 0))

        # ── Aktions-Buttons (2 Reihen) ──
        acts = ctk.CTkFrame(self, fg_color="transparent")
        acts.grid(row=4, column=0, sticky="ew", padx=16, pady=5)
        acts.grid_columnconfigure((0, 1, 2, 3), weight=1)

        self._btn_checks = ctk.CTkButton(
            acts, text="🔄  Alle Checks", command=self.run_all_checks
        )
        self._btn_checks.grid(row=0, column=0, sticky="ew", padx=(0, 4), pady=(0, 5))

        self._btn_restart_link = ctk.CTkButton(
            acts, text="🔄  Quest Link neu starten", command=self.restart_link_ui
        )
        self._btn_restart_link.grid(row=0, column=1, sticky="ew", padx=4, pady=(0, 5))

        self._btn_updates = ctk.CTkButton(
            acts, text="🔍  App-Updates", command=self.open_updates_ui
        )
        self._btn_updates.grid(row=0, column=2, sticky="ew", padx=4, pady=(0, 5))

        self._btn_report = ctk.CTkButton(
            acts,
            text="📋  Diagnose kopieren",
            fg_color=C_ACCENT,
            hover_color="#6d28d9",
            command=self._copy_report_ui,
        )
        self._btn_report.grid(row=0, column=3, sticky="ew", padx=(4, 0), pady=(0, 5))

        self._btn_odt = ctk.CTkButton(
            acts,
            text="🛠  Oculus Debug Tool",
            fg_color="#334155",
            hover_color="#475569",
            command=self._open_odt_ui,
        )
        self._btn_odt.grid(row=1, column=0, sticky="ew", padx=(0, 4))

        self._btn_logs = ctk.CTkButton(
            acts,
            text="📂  Oculus-Logs",
            fg_color="#334155",
            hover_color="#475569",
            command=self._open_oculus_logs_ui,
        )
        self._btn_logs.grid(row=1, column=1, sticky="ew", padx=4)

        self._btn_profile = ctk.CTkButton(
            acts,
            text="🔒  Netzwerk auf Privat",
            fg_color="#334155",
            hover_color="#475569",
            command=self._set_net_private_ui,
        )
        self._btn_profile.grid(row=1, column=2, sticky="ew", padx=4)

        self._btn_fw = ctk.CTkButton(
            acts,
            text="🛡  Firewall freigeben",
            fg_color="#334155",
            hover_color="#475569",
            command=self._allow_firewall_ui,
        )
        self._btn_fw.grid(row=1, column=3, sticky="ew", padx=(4, 0))

        # ── Troubleshooting-Header mit Auto-Refresh & Reset ──
        tips_hdr = ctk.CTkFrame(self, fg_color="transparent")
        tips_hdr.grid(row=5, column=0, sticky="ew", padx=18, pady=(8, 1))
        tips_hdr.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            tips_hdr,
            text="Troubleshooting-Tipps & Live-Checks",
            font=("Segoe UI", 13, "bold"),
            anchor="w",
        ).grid(row=0, column=0, sticky="w")

        self._auto_var = ctk.BooleanVar(value=self._settings.auto_refresh)
        ctk.CTkSwitch(
            tips_hdr,
            text="Auto-Check (20 s)",
            font=("Segoe UI", 11),
            variable=self._auto_var,
            command=self._toggle_auto_refresh,
        ).grid(row=0, column=1, padx=(0, 12))

        ctk.CTkButton(
            tips_hdr,
            text="↺  Checkliste zurücksetzen",
            width=165,
            height=24,
            font=("Segoe UI", 10),
            fg_color="#334155",
            hover_color="#475569",
            command=self._reset_checklist,
        ).grid(row=0, column=2, sticky="e")

        self._tips = ctk.CTkScrollableFrame(self, height=230)
        self._tips.grid(row=6, column=0, sticky="nsew", padx=16, pady=(2, 5))
        self._tips.grid_columnconfigure(0, weight=1)
        self._build_tips()

        # ── Log ──
        ctk.CTkLabel(
            self, text="Log-Ausgabe", font=("Segoe UI", 12, "bold"), anchor="w"
        ).grid(row=7, column=0, sticky="w", padx=18, pady=(5, 1))

        self._log = ctk.CTkTextbox(
            self, height=140, font=("Consolas", 10), state="disabled", wrap="word"
        )
        self._log.grid(row=8, column=0, sticky="ew", padx=16, pady=(1, 5))

        # ── PC neu starten ──
        self._restart_pc_btn = ctk.CTkButton(
            self,
            text="⚠  PC neu starten  (letzter Ausweg)",
            fg_color=C_DARK,
            hover_color="#991b1b",
            command=self.restart_pc_ui,
        )
        self._restart_pc_btn.grid(row=9, column=0, padx=16, pady=(0, 14), sticky="ew")

    # ── Troubleshooting-Tipps ──────────────────────────────────────────────────

    def _build_tips(self) -> None:
        tips: list[tuple[str | None, str, str, tuple[str, Callable] | None]] = [
            (
                "net_profile",
                "Windows-Netzwerkprofil auf 'Privat' setzen (Air Link)",
                "Bei einem 'Öffentlichen' Netzwerkprofil blockiert die Windows Firewall Air Link. "
                "Für Air Link muss das aktive Netzwerk auf 'Privat' stehen.",
                ("Auf 'Privat' umstellen", self._set_net_private_ui),
            ),
            (
                "firewall",
                "Windows Firewall – Oculus / OVRServer freigeben",
                "Die Windows Firewall kann OVRServer_x64.exe oder Client.exe blockieren. "
                "Regeln können automatisch angelegt oder manuell geprüft werden.",
                ("Oculus freigeben (1-Klick)", self._allow_firewall_ui),
            ),
            (
                "vpn",
                "Aktives VPN deaktivieren (Air Link)",
                "VPN-Verbindungen (WireGuard, NordVPN, Tailscale etc.) leiten den lokalen Netzwerkverkehr um "
                "und verhindern die Verbindung zwischen PC und Quest 3.",
                ("Netzwerk-Einstellungen", lambda: open_windows_uri("ms-settings:network")),
            ),
            (
                "openxr",
                "OpenXR-Runtime auf Meta / Oculus prüfen",
                "Wenn SteamVR oder Virtual Desktop als aktive OpenXR-Runtime eingetragen ist, "
                "starten manche Quest-Link-Spiele nicht korrekt.",
                None,
            ),
            (
                "steamvr",
                "SteamVR / andere VR-Software schließen",
                "SteamVR und andere VR-Anwendungen können mit Meta Quest Link kollidieren. "
                "Alle VR-Software vor dem Start von Quest Link schließen.",
                ("SteamVR beenden", self._kill_steamvr_ui),
            ),
            (
                "power_plan",
                "Windows-Energieplan auf Höchstleistung",
                "Im Energiesparmodus werden GPU und USB gedrosselt. "
                "Energieplan auf 'Höchstleistung' stellen.",
                ("Höchstleistung aktivieren", self._set_high_performance_ui),
            ),
            (
                None,
                "Brille neu starten",
                "Power-Taste ca. 10 Sekunden gedrückt halten, bis die Brille vollständig neu startet.",
                None,
            ),
            (
                None,
                "Meta Quest Link neu starten",
                "OVR-Dienst und alle OVR-Prozesse sauber stoppen, Dienst wieder starten und App öffnen.",
                ("🔄 Neu starten", self.restart_link_ui),
            ),
            (
                None,
                "OVR-Prozesse auf anderen PCs beenden",
                "Falls die Brille sich mit einem anderen PC im Netzwerk koppelt, "
                "dort im Taskmanager (Strg+Shift+Esc → Details) OVRServer_x64.exe und Client.exe beenden.",
                None,
            ),
            (
                None,
                "USB-Kabel prüfen (USB 3.0, blaue Buchse)",
                "Für Quest Link ein USB 3.0-Kabel verwenden (blaue/türkise Buchse direkt am Mainboard). "
                "USB-Hubs und passive Verlängerungen vermeiden.",
                None,
            ),
            (
                None,
                "USB-Energieverwaltung deaktivieren",
                "Gerätemanager → USB-Controller → Eigenschaften → Energieverwaltung → "
                "Häkchen bei 'Computer darf Gerät ausschalten' entfernen.",
                ("Gerätemanager öffnen", lambda: os.startfile("devmgmt.msc")),
            ),
            (
                None,
                "WLAN: 5 GHz / 6 GHz für Air Link",
                "Air Link benötigt 5 GHz oder 6 GHz (WiFi 5/6/6E) mit ≥ 866 Mbps. "
                "Der PC sollte per Gigabit-LAN am Router angeschlossen sein (Internet nicht nötig).",
                None,
            ),
            (
                None,
                "Grafiktreiber aktualisieren",
                "Veraltete GPU-Treiber verursachen häufig schwarze Bildschirme oder Abstürze. "
                "NVIDIA App / GeForce Experience oder AMD Radeon Software öffnen.",
                ("Treiber-Software öffnen", self._open_gpu_software_ui),
            ),
            (
                None,
                "Quest Link in der Brille aktivieren",
                "In der Brille: Einstellungen → System → Quest Link → sicherstellen, dass Quest Link aktiviert ist.",
                None,
            ),
            (
                None,
                "Anderen USB-Port / USB-Controller probieren",
                "Ältere ASMedia-USB-Controller machen oft Probleme. "
                "Intel- oder AMD-USB-Ports direkt am Mainboard bevorzugen.",
                None,
            ),
            (
                None,
                "Windows HDR deaktivieren",
                "HDR kann unter bestimmten Umständen VR-Verbindungen oder Farben stören. "
                "Einstellungen → System → Anzeige → HDR deaktivieren.",
                ("Anzeige-Einstellungen", lambda: open_windows_uri("ms-settings:display")),
            ),
            (
                None,
                "Virenschutz temporär prüfen",
                "Manche Antivirenprogramme blockieren OVR-Prozesse. "
                "Ausnahmen für den Oculus-Ordner prüfen oder testweise deaktivieren.",
                ("Windows-Sicherheit", lambda: open_windows_uri("windowsdefender:")),
            ),
            (
                None,
                "PC neu starten (letzter Ausweg)",
                "Falls alle obigen Schritte nicht helfen: PC vollständig neu starten.",
                ("⚠ PC neu starten", self.restart_pc_ui),
            ),
        ]

        for i, (key, title, desc, action) in enumerate(tips):
            row_f = ctk.CTkFrame(self._tips, fg_color="transparent")
            row_f.grid(row=i, column=0, sticky="ew", pady=4, padx=4)
            row_f.grid_columnconfigure(1, weight=1)

            cb = ctk.CTkCheckBox(
                row_f,
                text="",
                width=24,
                checkbox_width=18,
                checkbox_height=18,
                command=(None if key else lambda t=title: self._on_manual_check_toggle(t)),
            )
            cb.grid(row=0, column=0, padx=(0, 8), sticky="n", pady=3)
            if key:
                self._tip_checks[key] = cb
            else:
                self._manual_checks[title] = cb
                if title in self._settings.checked_tips:
                    cb.select()

            col = ctk.CTkFrame(row_f, fg_color="transparent")
            col.grid(row=0, column=1, sticky="ew")
            col.grid_columnconfigure(0, weight=1)

            title_row = ctk.CTkFrame(col, fg_color="transparent")
            title_row.grid(row=0, column=0, sticky="ew")
            title_row.grid_columnconfigure(0, weight=1)

            ctk.CTkLabel(
                title_row, text=title, font=("Segoe UI", 12, "bold"), anchor="w"
            ).grid(row=0, column=0, sticky="w")

            if key:
                badge = ctk.CTkLabel(
                    title_row, text="", font=("Segoe UI", 10, "bold"), text_color=C_GRAY
                )
                badge.grid(row=0, column=1, sticky="e", padx=(8, 4))
                self._tip_badges[key] = badge

            ctk.CTkLabel(
                col,
                text=desc,
                font=("Segoe UI", 10),
                text_color=C_GRAY,
                anchor="w",
                wraplength=580,
                justify="left",
            ).grid(row=1, column=0, sticky="w")

            if action:
                btn_label, btn_cmd = action
                ctk.CTkButton(
                    col,
                    text=btn_label,
                    width=195,
                    height=26,
                    font=("Segoe UI", 10),
                    command=btn_cmd,
                ).grid(row=2, column=0, sticky="w", pady=(4, 0))

    def _on_manual_check_toggle(self, title: str) -> None:
        checked = [t for t, cb in self._manual_checks.items() if cb.get() == 1]
        self._settings.checked_tips = checked
        self._settings.save()

    def _reset_checklist(self) -> None:
        for cb in self._manual_checks.values():
            cb.deselect()
        self._settings.checked_tips = []
        self._settings.save()
        self.log("↺  Manuelle Checklisten-Häkchen zurückgesetzt")

    def _set_tip_status(self, key: str, text: str, color: str, checked: bool) -> None:
        badge = self._tip_badges.get(key)
        if badge:
            badge.configure(text=text, text_color=color)
        cb = self._tip_checks.get(key)
        if cb:
            if checked:
                cb.select()
            else:
                cb.deselect()

    # ── Auto-Refresh ───────────────────────────────────────────────────────────

    def _toggle_auto_refresh(self) -> None:
        enabled = bool(self._auto_var.get())
        self._settings.auto_refresh = enabled
        self._settings.save()
        if enabled:
            self.log("🔄 Auto-Check aktiviert (alle 20 Sekunden)")
            self._schedule_auto_refresh()
        else:
            if self._auto_refresh_job:
                self.after_cancel(self._auto_refresh_job)
                self._auto_refresh_job = None
            self.log("⏸  Auto-Check deaktiviert")

    def _schedule_auto_refresh(self) -> None:
        if self._auto_refresh_job:
            self.after_cancel(self._auto_refresh_job)
        self._auto_refresh_job = self.after(AUTO_REFRESH_MS, self._auto_refresh_tick)

    def _auto_refresh_tick(self) -> None:
        self._auto_refresh_job = None
        if self._auto_var.get():
            if not self._checks_running and not self._restart_running:
                self.run_all_checks(silent_header=True)
            self._schedule_auto_refresh()

    # ── Logging ────────────────────────────────────────────────────────────────

    def log(self, msg: str) -> None:
        ts = datetime.now().strftime("%H:%M:%S")
        self._log.configure(state="normal")
        self._log.insert("end", f"[{ts}]  {msg}\n")
        self._log.see("end")
        self._log.configure(state="disabled")

    # ── Checks ─────────────────────────────────────────────────────────────────

    def run_all_checks(self, silent_header: bool = False) -> None:
        if self._checks_running:
            return
        self._checks_running = True
        self._btn_checks.configure(state="disabled", text="⏳  Prüfe …")

        if not silent_header:
            self.log("─" * 58)
            self.log("Starte alle Checks …")
        self._card_net.set("⏳", "Prüfe …", color=C_GRAY)
        self._card_link.set("⏳", "Prüfe …", color=C_GRAY)
        self._card_ping.set("⏳", "Prüfe …", color=C_GRAY)
        self._inet_pill.configure(text="🌐 Prüfe …", text_color=C_GRAY)

        threading.Thread(target=self._run_all_checks_thread, daemon=True).start()

    def _run_all_checks_thread(self) -> None:
        def _net() -> None:
            res = check_network(self._settings.lan_adapter_name)
            self.after(0, lambda: self._apply_net(res))

        def _inet() -> None:
            ok = check_internet()
            self.after(0, lambda: self._apply_inet(ok))

        def _link() -> None:
            res = check_quest_link()
            self.after(0, lambda: self._apply_link(res))

        def _ping() -> None:
            res = ping_quest(self._settings.quest_ip)
            self.after(0, lambda: self._apply_ping(res))

        def _extras() -> None:
            openxr = check_openxr_runtime()
            steamvr = check_steamvr_running()
            power = check_power_plan()
            fw = check_oculus_firewall()
            self.after(0, lambda: self._apply_extras(openxr, steamvr, power, fw))

        threads = [
            threading.Thread(target=fn, daemon=True)
            for fn in (_net, _inet, _link, _ping, _extras)
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        self.after(0, self._finish_checks)

    def _finish_checks(self) -> None:
        self._checks_running = False
        self._btn_checks.configure(state="normal", text="🔄  Alle Checks")

    def _apply_net(self, r: dict[str, Any]) -> None:
        self._last_net = r
        t = r["type"]
        adapter = r["adapter"]
        speed = r.get("link_speed")
        speed_mbps = r.get("link_speed_mbps")
        profile = r.get("profile_category")
        vpn_active = r.get("vpn_active", False)

        # Live-Tipps für Netzwerkprofil & VPN aktualisieren
        if profile == "Public":
            self._set_tip_status("net_profile", "⚠ Öffentlich", C_ERR, False)
            self.log("🔴 Netzwerkprofil ist 'Öffentlich' – Windows Firewall blockiert Air Link!")
        elif profile in ("Private", "DomainAuthenticated"):
            self._set_tip_status("net_profile", f"✅ {profile}", C_OK, True)
        else:
            self._set_tip_status("net_profile", "ℹ Unbekannt", C_GRAY, False)

        if vpn_active:
            vpns = ", ".join(r.get("vpn_adapters", []))
            self._set_tip_status("vpn", "⚠ VPN aktiv", C_WARN, False)
            self.log(f"🟡 Aktiver VPN-Adapter erkannt ({vpns}) – kann Air Link blockieren!")
        else:
            self._set_tip_status("vpn", "✅ Kein VPN", C_OK, True)

        if t == "LAN":
            speed_txt = f" · {speed}" if speed else ""
            prof_txt = f"\nProfil: {profile}" if profile else ""
            vpn_txt = "\n⚠ VPN aktiv" if vpn_active else ""
            slow_lan = speed_mbps is not None and speed_mbps < 1000

            if r["match"] and not slow_lan and profile != "Public" and not vpn_active:
                self._card_net.set("✅", "LAN", f"{adapter}{speed_txt}{prof_txt}", C_OK)
                self.log(f"✅ LAN aktiv: {adapter}{speed_txt} (Profil: {profile or '?'})")
            else:
                warn_parts = []
                if not r["match"]:
                    warn_parts.append(f"erwartet: {self._settings.lan_adapter_name}")
                if slow_lan:
                    warn_parts.append(f"nur {speed} (< 1 Gbps)")
                if profile == "Public":
                    warn_parts.append("Profil: Öffentlich")
                if vpn_active:
                    warn_parts.append("VPN aktiv")
                detail = f"{adapter}{speed_txt}{prof_txt}{vpn_txt}"
                color = C_ERR if (profile == "Public" or slow_lan) else C_WARN
                sym = "🔴" if color == C_ERR else "🟡"
                self._card_net.set(sym, "LAN", detail, color)
                self.log(f"{sym} LAN aktiv: {adapter}{speed_txt} ({', '.join(warn_parts)})")

        elif t == "WLAN":
            ssid = r.get("ssid") or ""
            freq = r.get("frequency") or "?"
            rate = r.get("rate_mbps")
            detail = f"SSID: {ssid} · {freq}"
            if rate:
                detail += f" · {rate:.0f} Mbps"
            if profile == "Public":
                detail += "\n⚠ Profil: Öffentlich"
            if vpn_active:
                detail += "\n⚠ VPN aktiv"

            if freq in ("5 GHz", "6 GHz") and rate and rate >= 866 and profile != "Public":
                self._card_net.set("🟡", "WLAN", detail, C_WARN)
                self.log(
                    f"🟡 WLAN ({freq}, {rate:.0f} Mbps) – Air Link möglich, aber LAN bevorzugt"
                )
            else:
                self._card_net.set("🔴", "WLAN", detail, C_ERR)
                if freq == "2.4 GHz":
                    self.log(
                        "🔴 WLAN 2,4 GHz – zu langsam für Air Link! "
                        "Bitte 5/6-GHz-WLAN oder LAN verwenden."
                    )
                else:
                    rate_str = f"{rate:.0f} Mbps" if rate else "unbekannte Rate"
                    self.log(
                        f"🔴 WLAN: {freq}, {rate_str} – möglicherweise unzureichend für Air Link."
                    )
        else:
            self._card_net.set("❌", "Kein Netz", "", C_ERR)
            self.log("❌ Keine aktive lokale Netzwerkverbindung gefunden")

    def _apply_inet(self, ok: bool) -> None:
        """Zeigt Internet kompakt und unaufdringlich im Header an (lokal ohne Internet ist OK)."""
        self._last_inet = ok
        if ok:
            self._inet_pill.configure(text="🌐 Online", text_color=C_OK)
        else:
            self._inet_pill.configure(text="🌐 Offline (lokal OK)", text_color=C_INFO)

    def _apply_link(self, info: dict[str, Any]) -> None:
        self._last_link = info
        if not info["installed"]:
            self._card_link.set(
                "❌", "Nicht gefunden", "Meta Quest Link nicht installiert?", C_ERR
            )
            self.log("❌ Meta Quest Link nicht gefunden")
            return

        ver = f"v{info['version']}" if info.get("version") else "installiert"
        svc = info.get("service_status", "unknown")
        if info.get("usb_connected"):
            spd = info.get("usb_speed") or "Verbunden"
            usb_txt = f"USB: Quest ({spd})"
            if spd == "USB 2.0":
                self.log("🟡 Quest per USB 2.0 erkannt – für Link-Kabel wird USB 3.0 empfohlen!")
        else:
            usb_txt = "USB: nicht angesteckt"

        if svc == "running":
            color = C_WARN if info.get("usb_speed") == "USB 2.0" else C_OK
            sym = "🟡" if color == C_WARN else "✅"
            self._card_link.set(sym, "Läuft", f"{ver} · OVR aktiv\n{usb_txt}", color)
            self.log(f"{sym} Meta Quest Link ({ver}) – OVRService läuft ({usb_txt})")
        else:
            self._card_link.set("🟡", "Gestoppt", f"{ver} · OVR: {svc}\n{usb_txt}", C_WARN)
            self.log(f"🟡 Meta Quest Link ({ver}) – OVRService: {svc} ({usb_txt})")

    def _apply_ping(self, res: dict[str, Any]) -> None:
        self._last_ping = res
        ip = res.get("ip")
        if not ip:
            self._card_ping.set(
                "ℹ",
                "Nicht im LAN",
                "Keine Quest via ARP erkannt\n(IP optional in ⚙ Einstellungen)",
                C_GRAY,
            )
            return

        if not res.get("reachable"):
            self._card_ping.set("🔴", "Unreachable", f"{ip}\nKeine Ping-Antwort", C_ERR)
            self.log(f"🔴 Quest ({ip}) antwortet nicht auf Ping")
            return

        avg = res["avg_ms"]
        jitter = res["jitter_ms"]
        loss = res["loss_pct"]
        detail = f"{ip}\nØ {avg} ms · Jitter {jitter} ms"
        if loss:
            detail += f" · {loss}% Verlust"

        if avg <= 6.0 and loss == 0:
            self._card_ping.set("✅", f"{avg} ms", detail, C_OK)
            self.log(f"✅ Quest-Ping ({ip}): Ø {avg} ms, Jitter {jitter} ms (top für Air Link)")
        elif avg <= 15.0 and loss == 0:
            self._card_ping.set("🟡", f"{avg} ms", detail, C_WARN)
            self.log(f"🟡 Quest-Ping ({ip}): Ø {avg} ms, Jitter {jitter} ms (leicht erhöht)")
        else:
            self._card_ping.set("🔴", f"{avg} ms", detail, C_ERR)
            self.log(
                f"🔴 Quest-Ping ({ip}): Ø {avg} ms, Jitter {jitter} ms, {loss}% Verlust – "
                "Air Link dürfte ruckeln!"
            )

    def _apply_extras(
        self,
        openxr: dict[str, Any],
        steamvr: list[str],
        power: dict[str, Any],
        fw: dict[str, Any],
    ) -> None:
        # Firewall
        fw_status = fw.get("status")
        if fw_status == "allowed":
            self._set_tip_status("firewall", "✅ Freigegeben", C_OK, True)
        elif fw_status == "blocked":
            self._set_tip_status("firewall", "🔴 Blockiert!", C_ERR, False)
            self.log("🔴 Windows Firewall enthält Blockier-Regeln für Oculus/OVRServer!")
        elif fw_status == "missing":
            self._set_tip_status("firewall", "⚠ Keine Regel", C_WARN, False)
        else:
            self._set_tip_status("firewall", "ℹ Unbekannt", C_GRAY, False)

        # OpenXR
        if openxr.get("is_oculus") is True:
            self._set_tip_status("openxr", "✅ Meta / Oculus", C_OK, True)
        elif openxr.get("is_oculus") is False:
            self._set_tip_status("openxr", f"⚠ {openxr['vendor']}", C_WARN, False)
            self.log(f"🟡 OpenXR-Runtime ist aktuell '{openxr['vendor']}' (nicht Meta/Oculus)")
        else:
            self._set_tip_status("openxr", "ℹ Nicht gesetzt", C_GRAY, False)

        # SteamVR
        if steamvr:
            self._set_tip_status("steamvr", "⚠ Läuft!", C_WARN, False)
            self.log(f"🟡 SteamVR aktiv: {', '.join(steamvr)}")
        else:
            self._set_tip_status("steamvr", "✅ Nicht aktiv", C_OK, True)

        # Energieplan
        if power.get("is_high_performance") is True:
            self._set_tip_status("power_plan", f"✅ {power['name']}", C_OK, True)
        elif power.get("is_high_performance") is False:
            self._set_tip_status("power_plan", f"⚠ {power['name']}", C_WARN, False)
        else:
            self._set_tip_status("power_plan", "ℹ Unbekannt", C_GRAY, False)

    # ── Self-Update Check ──────────────────────────────────────────────────────

    def _check_update_thread(self) -> None:
        info = check_app_update()
        if info.get("update_available"):
            self.after(0, lambda: self._show_update_banner(info))

    def _show_update_banner(self, info: dict[str, Any]) -> None:
        if self._update_banner:
            return
        ver = info["latest_version"]
        url = info["url"]
        ban = ctk.CTkFrame(self, fg_color="#1e3a5f", corner_radius=8)
        ban.grid(row=2, column=0, sticky="ew", padx=16, pady=(0, 5))
        ban.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            ban,
            text=f"✨  Neue Version verfügbar: v{ver} (aktuell: v{APP_VERSION})",
            font=("Segoe UI", 11, "bold"),
            text_color=C_INFO,
        ).grid(row=0, column=0, sticky="w", padx=12, pady=6)
        ctk.CTkButton(
            ban,
            text="Release öffnen",
            width=130,
            height=26,
            command=lambda: webbrowser.open(url),
        ).grid(row=0, column=1, padx=12, pady=6)
        self._update_banner = ban

    # ── Aktionen ───────────────────────────────────────────────────────────────

    def _elevate_ui(self) -> None:
        if not restart_as_admin():
            self.log("ℹ  Admin-Neustart abgebrochen (UAC verweigert)")

    def restart_link_ui(self) -> None:
        if self._restart_running:
            return
        if not _confirm_dialog(
            self,
            "Quest Link neu starten",
            "OVR-Dienst und alle OVR-Prozesse werden beendet,\n"
            "der Dienst neu gestartet und Meta Quest Link geöffnet.",
            ok_text="Neu starten",
        ):
            return
        self._restart_running = True
        self._btn_restart_link.configure(state="disabled", text="⏳  Starte neu …")
        threading.Thread(target=self._restart_link_thread, daemon=True).start()

    def _restart_link_thread(self) -> None:
        self.after(0, lambda: self.log("Beende OVR-Dienst und -Prozesse …"))
        r = kill_ovr_processes()

        for s in r["services_stopped"]:
            self.after(0, lambda x=s: self.log(f"  Dienst gestoppt:   {x}"))
        for p in r["processes_killed"]:
            self.after(0, lambda x=p: self.log(f"  Prozess beendet:   {x}"))
        for e in r["errors"]:
            self.after(0, lambda x=e: self.log(f"  ⚠  {x}"))

        if not r["services_stopped"] and not r["processes_killed"]:
            self.after(
                0,
                lambda: self.log(
                    "ℹ  Keine laufenden OVR-Prozesse gefunden (ggf. Adminrechte erforderlich)"
                ),
            )

        time.sleep(1.5)
        ok_svc, msg_svc = start_ovr_service()
        self.after(0, lambda: self.log(f"  {'✅' if ok_svc else '⚠'}  {msg_svc}"))

        time.sleep(1.0)
        path = find_oculus_client()
        if path:
            subprocess.Popen([path])
            self.after(0, lambda: self.log("✅ Meta Quest Link gestartet"))
        else:
            self.after(
                0,
                lambda: self.log(
                    "❌ Meta Quest Link nicht gefunden – bitte manuell starten"
                ),
            )

        def _done() -> None:
            self._restart_running = False
            self._btn_restart_link.configure(
                state="normal", text="🔄  Quest Link neu starten"
            )
            self.after(1500, self.run_all_checks)

        self.after(0, _done)

    def open_updates_ui(self) -> None:
        self.log("Öffne Meta Quest Link für Update-Check …")
        try:
            os.startfile("oculus://library/updates")
            self.log("ℹ  In der App: Einstellungen → Allgemein → Nach Updates suchen")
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

    def _open_odt_ui(self) -> None:
        ok, info = launch_oculus_debug_tool()
        if ok:
            self.log("✅ Oculus Debug Tool gestartet")
        else:
            self.log(f"❌ Oculus Debug Tool: {info}")

    def _open_oculus_logs_ui(self) -> None:
        ok, info = open_oculus_logs_dir()
        if ok:
            self.log(f"📂 Oculus-Log-Ordner geöffnet: {info}")
            errs = get_recent_oculus_errors(max_lines=5)
            if errs:
                self.log("ℹ  Letzte Fehler aus OVRServer-Log:")
                for line in errs:
                    self.log(f"   {line[:160]}")
            else:
                self.log("✅ Keine aktuellen Fehlerzeilen im letzten OVRServer-Log gefunden")
        else:
            self.log(f"❌ {info}")

    def _set_net_private_ui(self) -> None:
        adapter = self._last_net.get("adapter") if self._last_net else None

        def _worker() -> None:
            ok, msg = set_network_profile_private(adapter)
            self.after(0, lambda: self.log(f"{'✅' if ok else '⚠'}  {msg}"))
            if ok:
                self.after(500, self.run_all_checks)

        threading.Thread(target=_worker, daemon=True).start()

    def _allow_firewall_ui(self) -> None:
        self.log("Prüfe/erstelle Windows-Firewall-Freigaben für Oculus …")

        def _worker() -> None:
            ok, msg = allow_oculus_in_firewall()
            self.after(0, lambda: self.log(f"{'✅' if ok else '⚠'}  {msg}"))
            if ok:
                self.after(400, self.run_all_checks)

        threading.Thread(target=_worker, daemon=True).start()

    def _copy_report_ui(self) -> None:
        self._btn_report.configure(state="disabled", text="⏳  Erstelle …")
        log_snapshot = self._log.get("1.0", "end")

        def _worker() -> None:
            report = build_diagnostic_report(
                self._last_net,
                self._last_inet,
                self._last_link,
                self._last_ping,
                log_snapshot,
            )

            def _apply() -> None:
                self.clipboard_clear()
                self.clipboard_append(report)
                self.update()
                self._btn_report.configure(state="normal", text="📋  Diagnose kopieren")
                self.log("✅ Diagnose-Bericht in die Zwischenablage kopiert")

            self.after(0, _apply)

        threading.Thread(target=_worker, daemon=True).start()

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

        ok, msg = schedule_pc_restart(60)
        if ok:
            self.log(f"⚠  {msg}")
            self._restart_pc_btn.configure(state="disabled")
            self._cancel_btn = ctk.CTkButton(
                self,
                text="Neustart abbrechen  ✕",
                fg_color=C_RED,
                hover_color="#b91c1c",
                command=self._cancel_restart,
            )
            self._cancel_btn.grid(row=10, column=0, padx=16, pady=(0, 10), sticky="ew")
        else:
            self.log(f"❌ Neustart fehlgeschlagen: {msg}  –  Bitte manuell neu starten.")

    def _cancel_restart(self) -> None:
        cancel_pc_restart()
        self.log("✅ Neustart abgebrochen")
        self._restart_pc_btn.configure(state="normal")
        if self._cancel_btn:
            self._cancel_btn.destroy()
            self._cancel_btn = None

    def open_settings(self) -> None:
        def _saved() -> None:
            ip_note = f", Quest-IP: {self._settings.quest_ip}" if self._settings.quest_ip else ""
            self.log(
                f"⚙  Einstellungen gespeichert – "
                f"LAN-Adapter: {self._settings.lan_adapter_name}{ip_note}"
            )
            self.run_all_checks()

        SettingsDialog(self, self._settings, on_save=_saved)

    # ── Tipp-Aktionen ──────────────────────────────────────────────────────────

    def _kill_steamvr_ui(self) -> None:
        killed = kill_steamvr()
        if killed:
            self.log(f"✅ SteamVR-Prozesse beendet: {', '.join(killed)}")
            self._set_tip_status("steamvr", "✅ Nicht aktiv", C_OK, True)
        else:
            self.log("ℹ  Keine SteamVR-Prozesse gefunden")

    def _open_gpu_software_ui(self) -> None:
        self.log("Suche GPU-Treiber-Software …")

        def _worker() -> None:
            ok, msg = open_gpu_software()
            self.after(0, lambda: self.log(f"{'✅' if ok else 'ℹ'}  {msg}"))

        threading.Thread(target=_worker, daemon=True).start()

    def _set_high_performance_ui(self) -> None:
        ok, msg = set_high_performance_power_plan()
        self.log(f"{'✅' if ok else '⚠'}  {msg}")
        if ok:
            self._set_tip_status("power_plan", "✅ Höchstleistung", C_OK, True)
