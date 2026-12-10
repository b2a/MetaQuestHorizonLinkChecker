"""Diagnose-Checks für Netzwerk, Internet, Meta Quest Link, USB, OpenXR und System."""

from __future__ import annotations

import json
import os
import re
import socket
import subprocess
import winreg
from typing import Any

import psutil
import requests

from settings import (
    APP_VERSION,
    GITHUB_REPO,
    OCULUS_PATHS,
    OVR_PROCESSES_LOWER,
    STEAMVR_PROCS_LOWER,
)

# Verhindert das Aufblitzen von Konsolenfenstern in der --windowed EXE
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

_VPN_KEYWORDS = (
    "vpn",
    "wireguard",
    "wintun",
    "tailscale",
    "zerotier",
    "tap-windows",
    "openvpn",
    "nordlynx",
    "mullvad",
    "proton",
    "anyconnect",
    "fortinet",
    "globalprotect",
    "hamachi",
)

_VIRTUAL_KEYWORDS = (
    "vethernet",
    "hyper-v",
    "wsl",
    "virtualbox",
    "vmware",
    "loopback",
    "bluetooth",
    "npcap",
    "virtual",
)


def run_cmd(args: list[str], timeout: int = 10) -> subprocess.CompletedProcess[str]:
    """Führt ein Kommando ohne Konsolenfenster aus."""
    return subprocess.run(
        args,
        capture_output=True,
        text=True,
        timeout=timeout,
        encoding="utf-8",
        errors="ignore",
        creationflags=NO_WINDOW,
    )


def run_ps(cmd: str, timeout: int = 12) -> str:
    """Führt einen PowerShell-Befehl ohne Konsolenfenster aus."""
    try:
        r = run_cmd(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", cmd],
            timeout=timeout,
        )
        return r.stdout.strip()
    except Exception:
        return ""


# ── Netzwerk-Checks ────────────────────────────────────────────────────────────

def list_all_network_adapters() -> list[dict[str, Any]]:
    """Listet alle physischen und aktiven Netzwerkadapter (für Dropdown & Diagnose)."""
    out = run_ps(
        "Get-NetAdapter | Select-Object Name, Status, MediaType, LinkSpeed, "
        "InterfaceDescription, HardwareInterface | ConvertTo-Json -Compress"
    )
    if not out:
        return []
    try:
        data = json.loads(out)
        return [data] if isinstance(data, dict) else data
    except Exception:
        return []


def _is_vpn_adapter(adapter: dict[str, Any]) -> bool:
    text = f"{adapter.get('Name', '')} {adapter.get('InterfaceDescription', '')}".lower()
    return any(k in text for k in _VPN_KEYWORDS)


def _is_virtual_adapter(adapter: dict[str, Any]) -> bool:
    if adapter.get("HardwareInterface") is False:
        return True
    text = f"{adapter.get('Name', '')} {adapter.get('InterfaceDescription', '')}".lower()
    return any(k in text for k in _VIRTUAL_KEYWORDS)


def _parse_link_speed_mbps(speed_str: str | None) -> float | None:
    """Parst PowerShell LinkSpeed wie '1 Gbps', '2.5 Gbps', '100 Mbps' in Mbps."""
    if not speed_str:
        return None
    m = re.search(r"([\d.,]+)\s*(Gbps|Mbps|Kbps|bps)", speed_str, re.IGNORECASE)
    if not m:
        return None
    val = float(m.group(1).replace(",", "."))
    unit = m.group(2).lower()
    if unit == "gbps":
        return val * 1000.0
    if unit == "mbps":
        return val
    if unit == "kbps":
        return val / 1000.0
    return val / 1_000_000.0


def _get_wifi_details() -> dict[str, Any]:
    """Liest WLAN-Details (unterstützt deutsches und englisches Windows)."""
    details: dict[str, Any] = {}
    try:
        out = run_cmd(["netsh", "wlan", "show", "interfaces"], timeout=6).stdout

        # SSID (nicht BSSID)
        m = re.search(r"^\s*SSID\s*:\s*(.+)$", out, re.MULTILINE)
        if m:
            details["ssid"] = m.group(1).strip()

        # Kanal / Channel
        m = re.search(r"^\s*(?:Channel|Kanal)\s*:\s*(\d+)", out, re.MULTILINE | re.IGNORECASE)
        if m:
            ch = int(m.group(1))
            details["frequency"] = (
                "2.4 GHz" if ch <= 13 else ("6 GHz" if ch > 177 else "5 GHz")
            )

        # Empfangsrate (MBit/s / Mbps) / Receive rate (Mbps)
        m = re.search(
            r"(?:Receive rate|Empfangsrate)\s*\([^)]+\)\s*:\s*([\d.,]+)",
            out,
            re.IGNORECASE,
        )
        if m:
            details["rate_mbps"] = float(m.group(1).replace(",", "."))
    except Exception:
        pass
    return details


_NET_CATEGORY_MAP = {
    0: "Public",
    1: "Private",
    2: "DomainAuthenticated",
    "0": "Public",
    "1": "Private",
    "2": "DomainAuthenticated",
}


def _normalize_category(val: Any) -> str | None:
    if val is None:
        return None
    if val in _NET_CATEGORY_MAP:
        return _NET_CATEGORY_MAP[val]
    return str(val)


def get_network_profile(adapter_name: str | None = None) -> dict[str, Any]:
    """Prüft, ob das aktive Windows-Netzwerkprofil 'Private', 'Public' oder 'DomainAuthenticated' ist."""
    out = run_ps(
        "Get-NetConnectionProfile | "
        "Select-Object InterfaceAlias, NetworkCategory, Name | ConvertTo-Json -Compress"
    )
    if not out:
        return {"category": None, "interface": adapter_name, "network_name": None}
    try:
        data = json.loads(out)
        profiles = [data] if isinstance(data, dict) else data
        if adapter_name:
            for p in profiles:
                if (p.get("InterfaceAlias") or "").lower() == adapter_name.lower():
                    return {
                        "category": _normalize_category(p.get("NetworkCategory")),
                        "interface": p.get("InterfaceAlias"),
                        "network_name": p.get("Name"),
                    }
        if profiles:
            p = profiles[0]
            return {
                "category": _normalize_category(p.get("NetworkCategory")),
                "interface": p.get("InterfaceAlias"),
                "network_name": p.get("Name"),
            }
    except Exception:
        pass
    return {"category": None, "interface": adapter_name, "network_name": None}


def check_network(lan_name: str) -> dict[str, Any]:
    """Prüft LAN/WLAN, physische Adapter, Link-Speed, Netzwerkprofil und aktive VPNs."""
    r: dict[str, Any] = dict(
        type="keine",
        adapter="",
        match=False,
        ssid=None,
        frequency=None,
        rate_mbps=None,
        link_speed=None,
        link_speed_mbps=None,
        profile_category=None,
        vpn_active=False,
        vpn_adapters=[],
    )

    all_adapters = list_all_network_adapters()
    up_adapters = [a for a in all_adapters if str(a.get("Status", "")).lower() == "up"]

    if not up_adapters:
        _netsh_fallback(r, lan_name)
        if r["adapter"]:
            prof = get_network_profile(r["adapter"])
            r["profile_category"] = prof["category"]
        return r

    # Aktive VPN-Adapter erkennen
    vpn_list = [a["Name"] for a in up_adapters if _is_vpn_adapter(a) and a.get("Name")]
    if vpn_list:
        r["vpn_active"] = True
        r["vpn_adapters"] = vpn_list

    # Physische Adapter bevorzugen (keine VPNs / WSL / Hyper-V)
    physical_up = [
        a for a in up_adapters if not _is_vpn_adapter(a) and not _is_virtual_adapter(a)
    ]
    candidates = physical_up or up_adapters

    lan = [a for a in candidates if a.get("MediaType") == "802.3"]
    wifi = [a for a in candidates if a.get("MediaType") == "Native 802.11"]

    if lan:
        # Konfigurierten LAN-Adapter bevorzugen, falls mehrere aktiv sind
        chosen = next(
            (a for a in lan if (a.get("Name") or "").lower() == lan_name.lower()),
            lan[0],
        )
        r["type"] = "LAN"
        r["adapter"] = chosen.get("Name", "")
        r["match"] = r["adapter"].lower() == lan_name.lower()
        r["link_speed"] = chosen.get("LinkSpeed")
        r["link_speed_mbps"] = _parse_link_speed_mbps(r["link_speed"])
    elif wifi:
        chosen = wifi[0]
        r["type"] = "WLAN"
        r["adapter"] = chosen.get("Name", "")
        r["link_speed"] = chosen.get("LinkSpeed")
        r["link_speed_mbps"] = _parse_link_speed_mbps(r["link_speed"])
        r.update(_get_wifi_details())

    if r["adapter"]:
        prof = get_network_profile(r["adapter"])
        r["profile_category"] = prof["category"]

    return r


def _netsh_fallback(r: dict[str, Any], lan_name: str) -> None:
    try:
        out = run_cmd(["netsh", "interface", "show", "interface"], timeout=6).stdout
        for line in out.splitlines():
            if "Connected" not in line and "Verbunden" not in line:
                continue
            parts = line.split()
            if len(parts) < 4:
                continue
            name = " ".join(parts[3:])
            lower = name.lower()
            if any(k in lower for k in _VPN_KEYWORDS) or any(
                k in lower for k in _VIRTUAL_KEYWORDS
            ):
                continue
            if any(k in lower for k in ("ethernet", "lan", "wired")):
                r.update(
                    type="LAN",
                    adapter=name,
                    match=name.lower() == lan_name.lower(),
                )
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
        with socket.create_connection(("1.1.1.1", 53), timeout=3):
            return True
    except Exception:
        return False


# ── OVR / Quest Link Checks ────────────────────────────────────────────────────

def _reg_open(hive: int, path: str):
    """Probiert 64-Bit- und 32-Bit-Registry-Ansichten."""
    for flag in (
        winreg.KEY_READ | winreg.KEY_WOW64_64KEY,
        winreg.KEY_READ | winreg.KEY_WOW64_32KEY,
        winreg.KEY_READ,
    ):
        try:
            return winreg.OpenKey(hive, path, 0, flag)
        except OSError:
            pass
    return None


def find_oculus_install_dir() -> str | None:
    for reg_path in (
        r"SOFTWARE\WOW6432Node\Oculus VR, LLC\Oculus",
        r"SOFTWARE\Oculus VR, LLC\Oculus",
    ):
        key = _reg_open(winreg.HKEY_LOCAL_MACHINE, reg_path)
        if key:
            try:
                install_dir, _ = winreg.QueryValueEx(key, "InstallDir")
                winreg.CloseKey(key)
                if install_dir and os.path.isdir(install_dir):
                    return install_dir
            except Exception:
                winreg.CloseKey(key)
    for p in OCULUS_PATHS:
        if os.path.exists(p):
            return str(os.path.dirname(os.path.dirname(os.path.dirname(p))))
    return None


def find_oculus_client() -> str | None:
    install_dir = find_oculus_install_dir()
    if install_dir:
        base = os.path.join(install_dir, "Support", "oculus-client")
        for exe in ("Client.exe", "OculusClient.exe"):
            path = os.path.join(base, exe)
            if os.path.exists(path):
                return path
    for p in OCULUS_PATHS:
        if os.path.exists(p):
            return p
    return None


def find_oculus_debug_tool() -> str | None:
    install_dir = find_oculus_install_dir()
    candidates = []
    if install_dir:
        candidates.append(
            os.path.join(
                install_dir, "Support", "oculus-diagnostics", "OculusDebugTool.exe"
            )
        )
    candidates.extend(
        [
            r"C:\Program Files\Oculus\Support\oculus-diagnostics\OculusDebugTool.exe",
            r"C:\Program Files (x86)\Oculus\Support\oculus-diagnostics\OculusDebugTool.exe",
        ]
    )
    for p in candidates:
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


def get_ovr_service_status() -> str:
    """Gibt den Status von OVRService zurück: 'running', 'stopped', 'not_found' oder 'unknown'."""
    try:
        svc = psutil.win_service_get("OVRService")
        return svc.status().lower()
    except psutil.NoSuchProcess:
        return "not_found"
    except Exception:
        return "unknown"


def get_running_ovr_processes() -> list[str]:
    found: set[str] = set()
    for proc in psutil.process_iter(["name"]):
        name = proc.info.get("name") or ""
        if name.lower() in OVR_PROCESSES_LOWER:
            found.add(name)
    return sorted(found)


def check_quest_usb() -> dict[str, Any]:
    """Prüft, ob eine Meta Quest (VID_2833) per USB erkannt wird und ob USB 3.0 oder 2.0 aktiv ist."""
    ps = (
        "$devs = Get-PnpDevice -PresentOnly -ErrorAction SilentlyContinue | "
        "Where-Object { $_.InstanceId -match 'VID_2833' }; "
        "$out = @(); "
        "foreach ($d in $devs) { "
        "  $parent = (Get-PnpDeviceProperty -InstanceId $d.InstanceId "
        "    -KeyName 'DEVPKEY_Device_Parent' -ErrorAction SilentlyContinue).Data; "
        "  $speed = 'unknown'; "
        "  if ($parent -match 'ROOT_HUB30|USB3|XHCI|SS') { $speed = 'USB 3.0' } "
        "  elseif ($parent -match 'ROOT_HUB20|USB2|EHCI') { $speed = 'USB 2.0' }; "
        "  if ($d.FriendlyName -match 'XRSP|SuperSpeed|USB 3') { $speed = 'USB 3.0' }; "
        "  $out += [PSCustomObject]@{ FriendlyName=$d.FriendlyName; Status=$d.Status; "
        "    InstanceId=$d.InstanceId; Parent=$parent; Speed=$speed } "
        "}; "
        "$out | ConvertTo-Json -Compress"
    )
    out = run_ps(ps)
    if not out:
        return {"connected": False, "devices": [], "usb_speed": None}
    try:
        data = json.loads(out)
        devices = [data] if isinstance(data, dict) else data
        names = [d.get("FriendlyName") or "Meta Quest USB" for d in devices]
        speeds = [d.get("Speed") for d in devices if d.get("Speed") and d.get("Speed") != "unknown"]
        if "USB 3.0" in speeds:
            usb_speed = "USB 3.0"
        elif "USB 2.0" in speeds:
            usb_speed = "USB 2.0"
        else:
            usb_speed = "Verbunden"
        return {"connected": len(devices) > 0, "devices": names, "usb_speed": usb_speed}
    except Exception:
        return {"connected": False, "devices": [], "usb_speed": None}


def check_quest_link() -> dict[str, Any]:
    """Kombinierter Live-Check für Meta Quest Link (Installation, Dienst, Prozesse, USB)."""
    client_path = find_oculus_client()
    version = get_oculus_version()
    service_status = get_ovr_service_status()
    running_procs = get_running_ovr_processes()
    usb = check_quest_usb()
    return {
        "installed": bool(client_path),
        "client_path": client_path,
        "version": version,
        "service_status": service_status,
        "running_procs": running_procs,
        "usb_connected": usb["connected"],
        "usb_devices": usb["devices"],
        "usb_speed": usb["usb_speed"],
    }


# ── Quest-3-Ping (Air Link), Firewall & Oculus-Logs ────────────────────────────

# Bekannte Meta / Oculus MAC-OUI-Präfixe (für ARP-Erkennung im lokalen Netzwerk)
_META_MAC_PREFIXES = (
    "2c-26-17",
    "78-c4-ab",
    "80-f3-ef",
    "a8-5b-f7",
    "c0-dd-8a",
    "cc-a1-74",
    "d4-d6-59",
    "48-05-e2",
    "68-b6-91",
    "b4-17-a8",
)


def parse_arp_for_quest(arp_output: str) -> str | None:
    """Sucht in der Ausgabe von `arp -a` nach einer Meta/Oculus-MAC-Adresse."""
    for line in arp_output.splitlines():
        m = re.search(
            r"(\d{1,3}(?:\.\d{1,3}){3})\s+([0-9a-fA-F]{2}(?:-[0-9a-fA-F]{2}){5})",
            line,
        )
        if not m:
            continue
        ip, mac = m.group(1), m.group(2).lower()
        if any(mac.startswith(pref) for pref in _META_MAC_PREFIXES):
            return ip
    return None


def find_quest_ip_in_lan() -> str | None:
    """Versucht die IP-Adresse einer Meta Quest im lokalen Netzwerk über ARP zu finden."""
    try:
        out = run_cmd(["arp", "-a"], timeout=5).stdout
        return parse_arp_for_quest(out)
    except Exception:
        return None


def parse_ping_output(ping_output: str) -> dict[str, Any]:
    """Parst Windows `ping -n 4` Ausgabe (deutsch & englisch) nach Latenz, Jitter & Paketverlust."""
    times = [
        float(m.replace(",", "."))
        for m in re.findall(r"(?:Zeit|time)\s*[=<]\s*([\d.,]+)\s*ms", ping_output, re.IGNORECASE)
    ]
    # Verlust-Prozent (DE: "(0% Verlust)", EN: "(0% loss)")
    loss_m = re.search(r"\((\d+)%\s*(?:Verlust|loss)\)", ping_output, re.IGNORECASE)
    loss_pct = int(loss_m.group(1)) if loss_m else (0 if times else 100)

    if not times:
        return {
            "reachable": False,
            "avg_ms": None,
            "max_ms": None,
            "jitter_ms": None,
            "loss_pct": loss_pct,
        }

    avg_ms = round(sum(times) / len(times), 1)
    max_ms = round(max(times), 1)
    jitter_ms = round(max(times) - min(times), 1)
    return {
        "reachable": True,
        "avg_ms": avg_ms,
        "max_ms": max_ms,
        "jitter_ms": jitter_ms,
        "loss_pct": loss_pct,
    }


def ping_quest(configured_ip: str = "") -> dict[str, Any]:
    """Findet die Quest 3 (konfigurierte IP oder ARP) und misst Air-Link-Latenz & Jitter."""
    ip = configured_ip.strip() or find_quest_ip_in_lan()
    if not ip:
        return {
            "ip": None,
            "source": None,
            "reachable": False,
            "avg_ms": None,
            "max_ms": None,
            "jitter_ms": None,
            "loss_pct": 100,
        }
    source = "Konfiguriert" if configured_ip.strip() else "ARP"
    try:
        out = run_cmd(["ping", "-n", "4", "-w", "800", ip], timeout=8).stdout
        res = parse_ping_output(out)
    except Exception:
        res = {
            "reachable": False,
            "avg_ms": None,
            "max_ms": None,
            "jitter_ms": None,
            "loss_pct": 100,
        }
    res["ip"] = ip
    res["source"] = source
    return res


def check_oculus_firewall() -> dict[str, Any]:
    """Prüft, ob Windows-Firewall-Regeln für OVRServer_x64.exe oder OculusClient existieren/blockieren."""
    ps = (
        "$rules = Get-NetFirewallApplicationFilter -ErrorAction SilentlyContinue | "
        "Where-Object { $_.Program -match 'OVRServer_x64|OculusClient|oculus-client\\\\Client\\.exe' } | "
        "ForEach-Object { "
        "  $r = $_ | Get-NetFirewallRule -ErrorAction SilentlyContinue; "
        "  if ($r) { [PSCustomObject]@{ DisplayName=$r.DisplayName; Enabled=$r.Enabled.ToString(); "
        "    Action=$r.Action.ToString(); Direction=$r.Direction.ToString() } } "
        "}; "
        "$rules | ConvertTo-Json -Compress"
    )
    out = run_ps(ps, timeout=14)
    if not out:
        return {"status": "missing", "allowed_count": 0, "blocked_count": 0}
    try:
        data = json.loads(out)
        rules = [data] if isinstance(data, dict) else data
        allowed = [
            r for r in rules
            if str(r.get("Enabled", "")).lower() == "true"
            and str(r.get("Action", "")).lower() == "allow"
        ]
        blocked = [
            r for r in rules
            if str(r.get("Enabled", "")).lower() == "true"
            and str(r.get("Action", "")).lower() == "block"
        ]
        if blocked:
            status = "blocked"
        elif allowed:
            status = "allowed"
        else:
            status = "missing"
        return {
            "status": status,
            "allowed_count": len(allowed),
            "blocked_count": len(blocked),
        }
    except Exception:
        return {"status": "unknown", "allowed_count": 0, "blocked_count": 0}


def get_oculus_logs_dir() -> str | None:
    """Gibt den Oculus-Log-Ordner unter %LOCALAPPDATA%\\Oculus zurück."""
    local = os.environ.get("LOCALAPPDATA")
    if not local:
        return None
    path = os.path.join(local, "Oculus")
    return path if os.path.isdir(path) else None


def get_recent_oculus_errors(max_lines: int = 8) -> list[str]:
    """Liest die letzten Fehlerzeilen aus der neuesten OVRServer-Logdatei."""
    log_dir = get_oculus_logs_dir()
    if not log_dir:
        return []
    try:
        candidates = [
            os.path.join(log_dir, f)
            for f in os.listdir(log_dir)
            if f.lower().startswith("ovrserver") and f.lower().endswith(".txt")
        ]
        if not candidates:
            return []
        latest = max(candidates, key=os.path.getmtime)
        # Nur die letzten 64 KB lesen, um sehr große Logdateien schnell zu verarbeiten
        size = os.path.getsize(latest)
        with open(latest, "rb") as fh:
            if size > 65536:
                fh.seek(size - 65536)
            tail = fh.read().decode("utf-8", errors="ignore")
        err_lines = [
            line.strip()
            for line in tail.splitlines()
            if any(tag in line for tag in ("{!ERROR!}", "ERROR", "FATAL", "XR_ERROR"))
        ]
        return err_lines[-max_lines:]
    except Exception:
        return []


# ── System- & Zusatz-Checks ────────────────────────────────────────────────────

def check_openxr_runtime() -> dict[str, Any]:
    """Prüft die aktive OpenXR-Runtime in der Windows-Registry."""
    key = _reg_open(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Khronos\OpenXR\1")
    if not key:
        return {"runtime_path": None, "is_oculus": None, "vendor": "Unbekannt"}
    try:
        val, _ = winreg.QueryValueEx(key, "ActiveRuntime")
        winreg.CloseKey(key)
        low = (val or "").lower()
        if "oculus" in low or "meta" in low:
            vendor = "Meta / Oculus"
            is_oculus = True
        elif "steamvr" in low:
            vendor = "SteamVR"
            is_oculus = False
        elif "virtualdesktop" in low or "vdxr" in low:
            vendor = "Virtual Desktop (VDXR)"
            is_oculus = False
        else:
            vendor = os.path.basename(val) if val else "Unbekannt"
            is_oculus = False
        return {"runtime_path": val, "is_oculus": is_oculus, "vendor": vendor}
    except Exception:
        winreg.CloseKey(key)
        return {"runtime_path": None, "is_oculus": None, "vendor": "Unbekannt"}


def check_steamvr_running() -> list[str]:
    found: set[str] = set()
    for proc in psutil.process_iter(["name"]):
        name = proc.info.get("name") or ""
        if name.lower() in STEAMVR_PROCS_LOWER:
            found.add(name)
    return sorted(found)


def check_power_plan() -> dict[str, Any]:
    """Prüft den aktiven Windows-Energieplan."""
    try:
        out = run_cmd(["powercfg", "/getactivescheme"], timeout=5).stdout
        guid_m = re.search(r"([0-9a-fA-F-]{36})", out)
        name_m = re.search(r"\(([^)]+)\)", out)
        guid = guid_m.group(1).lower() if guid_m else ""
        name = name_m.group(1).strip() if name_m else "Unbekannt"
        # SCHEME_MIN (Höchstleistung) = 8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c
        # Ultimative Leistung = e9a42b02-d5df-448d-aa00-03f14749eb61
        is_high = guid in (
            "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c",
            "e9a42b02-d5df-448d-aa00-03f14749eb61",
        ) or any(k in name.lower() for k in ("höchstleistung", "high performance", "ultimate", "ultimativ"))
        return {"guid": guid, "name": name, "is_high_performance": is_high}
    except Exception:
        return {"guid": "", "name": "Unbekannt", "is_high_performance": None}


def detect_gpus() -> list[dict[str, str]]:
    """Liest alle installierten GPUs per Get-CimInstance (Dual-GPU-sicher)."""
    out = run_ps(
        "Get-CimInstance Win32_VideoController | "
        "Select-Object Name, DriverVersion | ConvertTo-Json -Compress"
    )
    if not out:
        return []
    try:
        data = json.loads(out)
        items = [data] if isinstance(data, dict) else data
        return [
            {
                "name": str(g.get("Name") or ""),
                "driver": str(g.get("DriverVersion") or ""),
            }
            for g in items
            if g.get("Name")
        ]
    except Exception:
        return []


def detect_gpu_vendor() -> str:
    """Bevorzugt dedizierte NVIDIA/AMD-GPUs gegenüber iGPUs."""
    gpus = detect_gpus()
    names = [g["name"].lower() for g in gpus]
    for n in names:
        if "nvidia" in n or "geforce" in n or "rtx" in n or "gtx" in n:
            return "nvidia"
    for n in names:
        if "amd" in n or "radeon" in n:
            return "amd"
    return ""


def check_app_update() -> dict[str, Any]:
    """Prüft über die GitHub Releases API, ob eine neuere Version dieses Tools existiert."""
    url = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
    try:
        resp = requests.get(
            url,
            timeout=5,
            headers={"Accept": "application/vnd.github+json"},
        )
        if resp.status_code != 200:
            return {"update_available": False}
        data = resp.json()
        tag = str(data.get("tag_name") or "").lstrip("vV").strip()
        html_url = data.get("html_url") or f"https://github.com/{GITHUB_REPO}/releases"
        if not tag:
            return {"update_available": False}

        def _ver_tuple(v: str) -> tuple[int, ...]:
            return tuple(int(x) for x in re.findall(r"\d+", v))

        if _ver_tuple(tag) > _ver_tuple(APP_VERSION):
            return {
                "update_available": True,
                "latest_version": tag,
                "url": html_url,
            }
    except Exception:
        pass
    return {"update_available": False}
