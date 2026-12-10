"""Systemaktionen (Admin-Elevation, OVR-Neustart, Netzwerkprofil, GPU, Energieplan, Diagnose-Bericht)."""

from __future__ import annotations

import ctypes
import os
import platform
import subprocess
import sys
import time
from datetime import datetime
from typing import Any

import psutil

from checks import (
    NO_WINDOW,
    check_oculus_firewall,
    check_openxr_runtime,
    check_power_plan,
    check_steamvr_running,
    detect_gpu_vendor,
    detect_gpus,
    find_oculus_client,
    find_oculus_debug_tool,
    find_oculus_install_dir,
    get_oculus_logs_dir,
    get_ovr_service_status,
    get_recent_oculus_errors,
    run_cmd,
    run_ps,
)
from settings import (
    AMD_RS_PATHS,
    APP_NAME,
    APP_VERSION,
    NVIDIA_APP_PATHS,
    OVR_PROCESSES_LOWER,
    OVR_SERVICES,
    STEAMVR_PROCS_LOWER,
)


# ── Admin / UAC ────────────────────────────────────────────────────────────────

def is_admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def restart_as_admin() -> bool:
    """Startet die Anwendung als Administrator neu (PyInstaller- & Python-kompatibel).

    Gibt True zurück, wenn UAC akzeptiert wurde (und beendet die aktuelle Instanz).
    Gibt False zurück, wenn der Benutzer den UAC-Dialog abgebrochen hat.
    """
    if getattr(sys, "frozen", False):
        # Als PyInstaller-EXE: sys.executable ist bereits die EXE, nur echte CLI-Args übergeben
        params = " ".join(f'"{a}"' for a in sys.argv[1:])
    else:
        params = " ".join(f'"{a}"' for a in sys.argv)

    ret = ctypes.windll.shell32.ShellExecuteW(
        None, "runas", sys.executable, params, None, 1
    )
    if ret > 32:
        sys.exit(0)
    return False


# ── OVR / Quest Link Aktionen ──────────────────────────────────────────────────

def kill_ovr_processes() -> dict[str, list[str]]:
    """Stoppt OVRService, wartet bis der Dienst gestoppt ist und beendet alle OVR-Prozesse."""
    r: dict[str, list[str]] = dict(
        services_stopped=[],
        processes_killed=[],
        errors=[],
    )

    # Schritt 1: Windows-Dienst stoppen
    for svc in OVR_SERVICES:
        try:
            ret = run_cmd(["sc", "stop", svc], timeout=15)
            if ret.returncode == 0:
                r["services_stopped"].append(svc)
            else:
                msg = (ret.stderr or ret.stdout).strip()
                # 1062 = Dienst wurde nicht gestartet (kein echter Fehler)
                if msg and "1062" not in msg:
                    r["errors"].append(f"{svc}: {msg}")
        except Exception as e:
            r["errors"].append(f"{svc}: {e}")

    # Kurz warten, bis OVRService wirklich 'stopped' meldet (max. 6 s)
    for _ in range(12):
        if get_ovr_service_status() in ("stopped", "not_found"):
            break
        time.sleep(0.5)

    # Schritt 2: Verbleibende OVR-Prozesse case-insensitive beenden
    for proc in psutil.process_iter(["name", "pid"]):
        name = proc.info.get("name") or ""
        if name.lower() in OVR_PROCESSES_LOWER:
            try:
                proc.kill()
                r["processes_killed"].append(name)
            except (psutil.NoSuchProcess, psutil.AccessDenied) as e:
                r["errors"].append(f"{name}: {e}")

    return r


def start_ovr_service() -> tuple[bool, str]:
    """Startet OVRService explizit wieder."""
    try:
        ret = run_cmd(["sc", "start", "OVRService"], timeout=15)
        if ret.returncode == 0:
            return True, "OVRService gestartet"
        msg = (ret.stderr or ret.stdout).strip()
        if "1056" in msg:  # Dienst läuft bereits
            return True, "OVRService läuft bereits"
        return False, msg or f"Exit-Code {ret.returncode}"
    except Exception as e:
        return False, str(e)


def launch_oculus_debug_tool() -> tuple[bool, str]:
    """Startet das Oculus Debug Tool (ODT), falls installiert."""
    path = find_oculus_debug_tool()
    if not path:
        return False, "OculusDebugTool.exe nicht gefunden"
    try:
        subprocess.Popen([path])
        return True, path
    except Exception as e:
        return False, str(e)


# ── Netzwerk- & System-Aktionen ────────────────────────────────────────────────

def set_network_profile_private(interface_alias: str | None = None) -> tuple[bool, str]:
    """Setzt das Windows-Netzwerkprofil auf 'Private' (erfordert Adminrechte)."""
    if interface_alias:
        safe_alias = interface_alias.replace("'", "''")
        cmd = (
            f"Set-NetConnectionProfile -InterfaceAlias '{safe_alias}' "
            f"-NetworkCategory Private"
        )
    else:
        cmd = (
            "Get-NetConnectionProfile | "
            "Set-NetConnectionProfile -NetworkCategory Private"
        )
    try:
        r = run_cmd(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", cmd],
            timeout=10,
        )
        if r.returncode == 0:
            return True, "Netzwerkprofil auf 'Privat' umgestellt"
        msg = (r.stderr or r.stdout).strip()
        return False, msg or "Fehlgeschlagen (Adminrechte erforderlich?)"
    except Exception as e:
        return False, str(e)


def kill_steamvr() -> list[str]:
    killed: list[str] = []
    for proc in psutil.process_iter(["name"]):
        name = proc.info.get("name") or ""
        if name.lower() in STEAMVR_PROCS_LOWER:
            try:
                proc.kill()
                killed.append(name)
            except Exception:
                pass
    return killed


def open_gpu_software() -> tuple[bool, str]:
    """Startet NVIDIA App / GeForce Experience oder AMD Radeon Software."""
    vendor = detect_gpu_vendor()
    if vendor == "nvidia":
        for path in NVIDIA_APP_PATHS:
            if os.path.exists(path):
                subprocess.Popen([path])
                app_label = "NVIDIA App" if "NVIDIA App" in path else "NVIDIA GeForce Experience"
                return True, f"{app_label} geöffnet – Treiber aktualisieren"
    elif vendor == "amd":
        for path in AMD_RS_PATHS:
            if os.path.exists(path):
                subprocess.Popen([path])
                return True, "AMD Radeon Software geöffnet – Treiber aktualisieren"
    return (
        False,
        "GPU-Software nicht gefunden. Bitte NVIDIA App / GeForce Experience oder AMD Radeon Software manuell öffnen.",
    )


def set_high_performance_power_plan() -> tuple[bool, str]:
    try:
        r = run_cmd(["powercfg", "/setactive", "SCHEME_MIN"], timeout=8)
        if r.returncode == 0:
            return True, "Energieplan auf 'Höchstleistung' gesetzt"
        return False, (r.stderr or r.stdout).strip() or "Unbekannter Fehler"
    except Exception as e:
        return False, str(e)


def schedule_pc_restart(seconds: int = 60) -> tuple[bool, str]:
    try:
        r = run_cmd(
            [
                "shutdown",
                "/r",
                "/t",
                str(seconds),
                "/c",
                "Meta Quest Link Checker: Neustart zur Fehlerbehebung",
            ],
            timeout=8,
        )
        if r.returncode == 0:
            return True, f"PC startet in {seconds} Sekunden neu …"
        return False, (r.stderr or r.stdout).strip() or "Neustart fehlgeschlagen"
    except Exception as e:
        return False, str(e)


def cancel_pc_restart() -> None:
    run_cmd(["shutdown", "/a"], timeout=5)


def open_windows_uri(uri: str) -> None:
    """Öffnet Windows-Einstellungen-URIs wie ms-settings:display oder windowsdefender:."""
    os.startfile(uri)


def open_oculus_logs_dir() -> tuple[bool, str]:
    """Öffnet den Oculus-Log-Ordner (%LOCALAPPDATA%\\Oculus) im Explorer."""
    log_dir = get_oculus_logs_dir()
    if not log_dir:
        return False, r"Oculus-Log-Ordner (%LOCALAPPDATA%\Oculus) nicht gefunden"
    try:
        os.startfile(log_dir)
        return True, log_dir
    except Exception as e:
        return False, str(e)


def allow_oculus_in_firewall() -> tuple[bool, str]:
    """Erstellt Windows-Firewall-Freigaben für OVRServer_x64.exe und Client.exe (Admin erforderlich)."""
    install_dir = find_oculus_install_dir()
    if not install_dir:
        return False, "Oculus-Installationsordner nicht gefunden"

    targets = [
        ("Meta Quest Link - OVRServer", os.path.join(install_dir, "Support", "oculus-runtime", "OVRServer_x64.exe")),
        ("Meta Quest Link - Client", os.path.join(install_dir, "Support", "oculus-client", "Client.exe")),
        ("Meta Quest Link - OculusClient", os.path.join(install_dir, "Support", "oculus-client", "OculusClient.exe")),
    ]
    existing = [(name, path) for name, path in targets if os.path.exists(path)]
    if not existing:
        return False, "Keine OVR/Client-Binaries zum Freigeben gefunden"

    added = []
    errors = []
    for name, path in existing:
        safe_name = name.replace("'", "''")
        safe_path = path.replace("'", "''")
        ps = (
            f"Remove-NetFirewallRule -DisplayName '{safe_name}' -ErrorAction SilentlyContinue; "
            f"New-NetFirewallRule -DisplayName '{safe_name}' -Direction Inbound "
            f"-Program '{safe_path}' -Action Allow -Profile Private,Domain -Enabled True | Out-Null"
        )
        r = run_cmd(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], timeout=12)
        if r.returncode == 0:
            added.append(os.path.basename(path))
        else:
            errors.append((r.stderr or r.stdout).strip() or "Fehler (Adminrechte?)")

    if added:
        return True, f"Firewall-Freigabe angelegt für: {', '.join(added)}"
    return False, errors[0] if errors else "Firewall-Freigabe fehlgeschlagen (Adminrechte erforderlich)"


# ── Diagnose-Bericht ───────────────────────────────────────────────────────────

def build_diagnostic_report(
    net_info: dict[str, Any] | None,
    inet_ok: bool | None,
    link_info: dict[str, Any] | None,
    ping_info: dict[str, Any] | None = None,
    log_text: str = "",
) -> str:
    """Erstellt einen kompakten Text-Bericht für Support-Anfragen (Zwischenablage)."""
    gpus = detect_gpus()
    openxr = check_openxr_runtime()
    power = check_power_plan()
    steamvr = check_steamvr_running()
    fw = check_oculus_firewall()
    ovr_errors = get_recent_oculus_errors(max_lines=6)

    lines = [
        f"=== {APP_NAME} v{APP_VERSION} – Diagnose-Bericht ===",
        f"Zeitpunkt:     {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"Windows:       {platform.platform()} ({platform.version()})",
        f"Adminrechte:   {'Ja' if is_admin() else 'Nein'}",
        "",
        "--- Grafik (GPU) ---",
    ]
    if gpus:
        for g in gpus:
            lines.append(f"  • {g['name']} (Treiber: {g['driver']})")
    else:
        lines.append("  • Keine GPU-Informationen auslesbar")

    lines.append("")
    lines.append("--- Netzwerk ---")
    if net_info:
        lines.append(f"  Typ:         {net_info.get('type')}")
        lines.append(f"  Adapter:     {net_info.get('adapter') or '-'}")
        if net_info.get("link_speed"):
            lines.append(f"  Link-Speed:  {net_info.get('link_speed')}")
        if net_info.get("ssid"):
            lines.append(
                f"  WLAN:        SSID={net_info.get('ssid')}, "
                f"Band={net_info.get('frequency')}, Rate={net_info.get('rate_mbps')} Mbps"
            )
        lines.append(f"  Profil:      {net_info.get('profile_category') or 'Unbekannt'}")
        if net_info.get("vpn_active"):
            lines.append(f"  Aktives VPN: {', '.join(net_info.get('vpn_adapters', []))}")
    lines.append(
        f"  Internet:    {'Online' if inet_ok else ('Offline (lokal)' if inet_ok is False else 'Ungeprüft')}"
    )
    if ping_info and ping_info.get("ip"):
        if ping_info.get("reachable"):
            lines.append(
                f"  Quest Ping:  {ping_info['ip']} ({ping_info.get('source')}) · "
                f"Ø {ping_info['avg_ms']} ms · Jitter {ping_info['jitter_ms']} ms · "
                f"Verlust {ping_info['loss_pct']}%"
            )
        else:
            lines.append(f"  Quest Ping:  {ping_info['ip']} nicht erreichbar")

    lines.append("")
    lines.append("--- Meta Quest Link / VR ---")
    if link_info:
        lines.append(f"  Installiert: {'Ja' if link_info.get('installed') else 'Nein'}")
        lines.append(f"  Version:     {link_info.get('version') or 'Unbekannt'}")
        lines.append(f"  OVRService:  {link_info.get('service_status')}")
        procs = link_info.get("running_procs") or []
        lines.append(f"  OVR-Prozesse:{' ' + ', '.join(procs) if procs else ' keine'}")
        usb_devs = link_info.get("usb_devices") or []
        usb_spd = link_info.get("usb_speed") or ""
        lines.append(
            f"  Quest USB:   {usb_spd + ' (' + ', '.join(usb_devs) + ')' if usb_devs else 'Nicht erkannt'}"
        )
    lines.append(
        f"  Firewall:    {fw.get('status')} (Allow={fw.get('allowed_count')}, Block={fw.get('blocked_count')})"
    )
    lines.append(
        f"  OpenXR:      {openxr.get('vendor')} ({openxr.get('runtime_path') or '-'})"
    )
    lines.append(
        f"  SteamVR:     {'Läuft (' + ', '.join(steamvr) + ')' if steamvr else 'Nicht aktiv'}"
    )
    lines.append(f"  Energieplan: {power.get('name')}")

    if ovr_errors:
        lines.append("")
        lines.append("--- Letzte OVRServer-Fehler ---")
        lines.extend(f"  {e}" for e in ovr_errors)

    if log_text.strip():
        lines.append("")
        lines.append("--- Letztes App-Log ---")
        lines.append(log_text.strip())

    return "\n".join(lines)
