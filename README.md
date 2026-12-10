# 🔷 Meta Quest 3 – Link Checker

Ein Windows-Troubleshooting-Tool mit moderner GUI zur Diagnose und Behebung von Verbindungsproblemen zwischen einem Windows-PC und der **Meta Quest 3** (via Meta Quest Link / Air Link).

![Python](https://img.shields.io/badge/Python-3.10%2B-blue)
![Platform](https://img.shields.io/badge/Platform-Windows-blue)
![License](https://img.shields.io/badge/License-MIT-green)
![Build](https://github.com/b2a/MetaQuestHorizonLinkChecker/actions/workflows/build.yml/badge.svg)

> **Kein Python installiert?** → Fertige EXE direkt unter [Releases](../../releases) herunterladen (läuft auch komplett **offline / ohne Internet**).  
> **Hinweis zu Windows SmartScreen:** Da die EXE nicht kostenpflichtig code-signiert ist, zeigt Windows beim ersten Start ggf. *"Der Computer wurde durch Windows geschützt"* → dort einfach auf **"Weitere Informationen" → "Trotzdem ausführen"** klicken. Die zugehörige `SHA256SUMS.txt` liegt jedem Release bei.

---

## Features

- **Netzwerk-Tiefencheck** – Erkennt automatisch physische LAN- (Ethernet) oder WLAN-Adapter (filtert virtuelle Adapter wie WSL/Hyper-V)
  - Zeigt **LAN-Link-Speed** (Warnung bei < 1 Gbps) und **Windows-Netzwerkprofil** (Privat vs. Öffentlich, inkl. 1-Klick-Umschaltung auf *Privat*)
  - **VPN-Erkennung** – Warnt bei aktiven VPN-Adaptern (WireGuard, Tailscale, OpenVPN etc.), die Air Link blockieren
  - Bei WLAN: Frequenzband (2,4 / 5 / 6 GHz) und Empfangsrate (unterstützt deutsches & englisches Windows)
  - **Adapter-Dropdown** in den Einstellungen statt manuellem Abtippen
- **Kompakter Internet-Indikator** – Dezent im Header (`Online` / `Offline (lokal OK)`), da Meta Quest Link / Air Link auch rein lokal ohne Internet funktioniert
- **Air Link / Quest 3 Ping & Latenz** – Findet die Quest 3 automatisch im lokalen Netz (ARP) oder über eine optionale IP in den Einstellungen und misst Ø Latenz, Jitter und Paketverlust
- **Quest Link Live-Status & USB 2.0/3.0 Erkennung** – Zeigt Installation, Version, ob **`OVRService` läuft** und ob eine **Quest 3 per USB (`VID_2833`)** mit USB 3.0 oder nur USB 2.0 verbunden ist
- **Windows-Firewall 1-Klick-Freigabe** – Prüft, ob `OVRServer_x64.exe` / `Client.exe` blockiert werden und legt per Klick Allow-Regeln an
- **Oculus-Logs Schnellzugriff** – Öffnet `%LOCALAPPDATA%\Oculus` und zeigt die letzten Fehlerzeilen aus dem neuesten `OVRServer`-Log direkt im Log-Fenster
- **Auto-Check (20 s) & persistente Checkliste** – Optionaler automatischer Hintergrund-Check plus „Checkliste zurücksetzen“
- **Komfort-Skripte** – `start.bat`, `install.bat` (inkl. `winget` Python-Setup) und `build_exe.bat`
- **OVR-Prozesse sauber neu starten** – Stoppt `OVRService` (wartet auf vollständigen Stopp), beendet alle OVR-Prozesse, startet `OVRService` explizit wieder und öffnet Meta Quest Link
- **Oculus Debug Tool (ODT)** – Direkt aus der App startbar
- **Diagnose-Bericht kopieren** – Kopiert eine kompakte System- & VR-Zusammenfassung (Windows, GPU, Netzwerk, OVR, OpenXR, Log) für Support-Anfragen in die Zwischenablage
- **Live-Checks in der Checkliste** – Prüft automatisch Netzwerkprofil, VPN, **OpenXR-Runtime**, **SteamVR** und **Energieplan** und markiert Probleme direkt in der Checkliste
- **Direkte Deep-Links** – Gerätemanager, Firewall, Anzeige/HDR (`ms-settings:display`), Windows-Sicherheit, NVIDIA App / AMD Radeon Software, Energieplan
- **Self-Update-Check** – Prüft beim Start gegen GitHub Releases auf neue Versionen
- **UAC-Elevation** – Erkennt fehlende Adminrechte und bietet Neustart als Administrator an (auch in der PyInstaller-EXE)
- **PC-Neustart** – Geplanter Neustart mit Abbrechen-Option
- **Dark Mode & eigenes App-Icon** – Modernes Windows-10/11-Design via customtkinter ohne aufblitzende Konsolenfenster

---

## Voraussetzungen

- **Windows 10 / 11**
- **Python 3.10 oder neuer** → [python.org/downloads](https://www.python.org/downloads/)
  - Beim Installieren: Häkchen bei **"Add Python to PATH"** setzen

---

## Installation

### 1. Repository klonen oder ZIP herunterladen

```bash
git clone https://github.com/b2a/MetaQuestHorizonLinkChecker.git
cd MetaQuestHorizonLinkChecker
```

Oder als ZIP herunterladen und entpacken.

### 2. Abhängigkeiten installieren (optional – oder direkt `install.bat` ausführen)

Einfach **`install.bat`** per Doppelklick starten (installiert bei Bedarf Python 3.12 über `winget` sowie alle Pakete) – oder manuell in PowerShell:

```bash
pip install -r requirements.txt
```

Das installiert:
| Paket | Zweck |
|---|---|
| `customtkinter` | Moderne GUI (Dark Mode, Windows-Look) |
| `psutil` | Prozess- & Dienst-Management (`OVRService`, OVR-/SteamVR-Prozesse) |
| `requests` | Optionaler Internet- & GitHub-Update-Check |

### 3. Programm starten

Einfach **`start.bat`** per Doppelklick starten (nutzt automatisch `dist\MetaQuestLinkChecker.exe` falls vorhanden, sonst `pythonw main.py`), oder manuell:

```bash
python main.py
```

> **Empfehlung:** Für volle Funktionalität (Dienste stoppen, Firewall-Regeln, Netzwerkprofil, PC-Neustart) das Programm als Administrator starten.  
> Das Programm erkennt fehlende Adminrechte automatisch und zeigt einen entsprechenden Button an.

---

## Als Administrator starten (empfohlen)

**Option A – Einmalig:**  
Rechtsklick auf `main.py` → *"Öffnen mit"* → Python → als Administrator ausführen

**Option B – Über das Programm:**  
Beim Start ohne Adminrechte erscheint oben ein Banner mit dem Button **"Als Administrator neu starten"** – einfach darauf klicken.

**Option C – Verknüpfung erstellen:**  
1. Rechtsklick auf den Desktop → Neu → Verknüpfung
2. Ziel: `pythonw.exe "C:\Pfad\zum\Ordner\main.py"`
3. Rechtsklick auf die Verknüpfung → Eigenschaften → Erweitert → **"Als Administrator ausführen"**

---

## Verwendung

1. Programm starten (`start.bat` oder `MetaQuestLinkChecker.exe`) – alle Checks laufen automatisch an
2. **Header** zeigt den Internet-Status dezent als Info-Pill (`Online` / `Offline (lokal OK)`) – lokaler Betrieb ohne Internet wird voll unterstützt
3. **3 Status-Karten oben** zeigen auf einen Blick: **Lokales Netzwerk** (LAN/WLAN, Speed, Profil, VPN), **Quest Link & USB** (`OVRService` + USB 2.0/3.0) und **Air Link / Quest Ping** (Latenz & Jitter)
4. **Aktions-Buttons**:
   - **Alle Checks** – Alle Diagnosen manuell neu ausführen (oder **Auto-Check (20 s)** aktivieren)
   - **Quest Link neu starten** – `OVRService` sauber stoppen, OVR-Prozesse beenden, Dienst wieder starten und App öffnen
   - **App-Updates** – Öffnet den Update-Bereich in Meta Quest Link
   - **Diagnose kopieren** – Kopiert einen kompakten Support-Bericht (inkl. GPU, Netzwerk, OVR, OpenXR, Firewall & Logs) in die Zwischenablage
   - **Oculus Debug Tool** / **Oculus-Logs** / **Netzwerk auf Privat** / **Firewall freigeben**
5. **Troubleshooting-Tipps & Live-Checks** – Automatische Status-Badges (Netzwerkprofil, Firewall, VPN, OpenXR, SteamVR, Energieplan) plus abhakbare manuelle Checkliste (wird gespeichert)
6. **PC neu starten** als letzten Ausweg (60 Sekunden Countdown, abbrechbar)

### Einstellungen

Über den **⚙ Einstellungen**-Button:
- **LAN-Adapter**: Direkt aus dem **Dropdown** aller erkannten Windows-Netzwerkadapter wählen (oder manuell eingeben)
- **Quest 3 IP-Adresse (optional)**: Leer lassen für automatische Erkennung im lokalen Netz (ARP) oder feste IP für den Air-Link-Ping hinterlegen

---

## Bekannte Troubleshooting-Tipps (im Programm enthalten)

| # | Problem / Lösung |
|---|---|
| 1 | Brille neu starten (Power 10 s) |
| 2 | Meta Quest Link neu starten (OVR-Prozesse beenden) |
| 3 | OVR-Prozesse auf **anderen PCs** im Netzwerk beenden |
| 4 | USB 3.0-Kabel verwenden (blaue Buchse, kein Hub) |
| 5 | USB-Energieverwaltung deaktivieren |
| 6 | SteamVR schließen |
| 7 | Windows Firewall – Oculus freigeben |
| 8 | WLAN: 5 GHz / 6 GHz (WiFi 6/6E) für Air Link |
| 9 | Grafiktreiber aktualisieren (NVIDIA / AMD) |
| 10 | Energieplan auf "Höchstleistung" setzen |
| 11 | Quest Link in der Brille aktivieren |
| 12 | Anderen USB-Port / Controller probieren |
| 13 | Windows HDR deaktivieren |
| 14 | Virenschutz temporär deaktivieren |
| 15 | PC neu starten |

---

## EXE erstellen (kein Python beim Endnutzer nötig)

### Option A – GitHub Actions (automatisch bei jedem Release)

```bash
# Einmalig: Repository auf GitHub anlegen und pushen
git init
git add .
git commit -m "Initial commit"
git remote add origin https://github.com/b2a/MetaQuestHorizonLinkChecker.git
git push -u origin main

# Neues Release bauen: Tag setzen und pushen
git tag v1.0.0
git push --tags
```

GitHub baut die EXE automatisch und legt sie unter **Releases → Assets** ab.  
Nutzer laden dort `MetaQuestLinkChecker.exe` herunter – fertig, kein Python nötig.

> Der Workflow kann auch manuell unter *Actions → Build Windows EXE → Run workflow* gestartet werden.

---

### Option B – Lokal mit `build_exe.bat` oder PyInstaller

Einfach **`build_exe.bat`** per Doppelklick starten – oder manuell:

```bash
pip install pyinstaller
pyinstaller --onefile --windowed --icon assets/icon.ico --add-data "assets/icon.ico;assets" --collect-all customtkinter --name MetaQuestLinkChecker main.py
```

Die fertige EXE liegt danach unter `dist\MetaQuestLinkChecker.exe`.

> `--onefile` → alles in einer einzigen .exe  
> `--windowed` → kein schwarzes Konsolenfenster  
> `--collect-all customtkinter` → Theme-Dateien werden mitgepackt

---

## Tests ausführen

```bash
python -m unittest discover -s tests -v
```

---

## Projektstruktur

```
MetaQuestHorizonLinkChecker/
├── .github/
│   └── workflows/
│       └── build.yml      # GitHub Actions: Unit-Tests, EXE bauen, SHA256 & Release
├── assets/
│   └── icon.ico           # Windows App-Icon
├── tests/
│   └── test_checks.py     # Unit-Tests für Parser (netsh DE/EN, Ping, ARP, LinkSpeed)
├── main.py                # Einstiegspunkt & Dependency-Check
├── ui.py                  # CustomTkinter GUI & Dialoge
├── checks.py              # Netzwerk-, OVR-, USB-, Ping-, Firewall-, OpenXR- & System-Checks
├── actions.py             # Admin-Elevation, OVR-Neustart, Systemaktionen & Diagnose-Bericht
├── settings.py            # Konstanten & persistente Einstellungen
├── start.bat              # Schnellstart (bevorzugt dist\MetaQuestLinkChecker.exe)
├── install.bat            # Ein-Klick-Setup für frische PCs (Python via winget + pip)
├── build_exe.bat          # Lokaler Standalone-EXE-Build
├── requirements.txt       # Python-Abhängigkeiten
├── .gitignore
└── README.md
```

Einstellungen werden automatisch gespeichert unter:  
`%APPDATA%\MetaQuestChecker\settings.json`

---

## Technologie

- **Python 3.10+**
- **customtkinter 5.2** – Moderne GUI, Dark Mode
- **psutil** – Windows-Prozesse und -Dienste verwalten
- **requests** – HTTP-Verbindungscheck
- **winreg** – Oculus-Installationspfad aus der Windows-Registry lesen
- **ctypes / ShellExecuteW** – UAC-Elevation (Als Admin neu starten)
- **subprocess / PowerShell** – Netzwerkadapter-Erkennung (`Get-NetAdapter`), WLAN-Frequenzband (`netsh`)

---

## Lizenz

MIT License – frei verwendbar und anpassbar.
