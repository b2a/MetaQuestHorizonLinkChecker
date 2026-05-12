# 🔷 Meta Quest 3 – Link Checker

Ein Windows-Troubleshooting-Tool mit moderner GUI zur Diagnose und Behebung von Verbindungsproblemen zwischen einem Windows-PC und der **Meta Quest 3** (via Meta Quest Link / Air Link).

![Python](https://img.shields.io/badge/Python-3.10%2B-blue)
![Platform](https://img.shields.io/badge/Platform-Windows-blue)
![License](https://img.shields.io/badge/License-MIT-green)
![Build](https://github.com/DEIN-USERNAME/MetaQuestHorizonLinkChecker/actions/workflows/build.yml/badge.svg)

> **Kein Python installiert?** → Fertige EXE direkt unter [Releases](../../releases) herunterladen.

---

## Features

- **Netzwerk-Check** – Erkennt automatisch ob LAN (Ethernet) oder WLAN aktiv ist
  - Bei WLAN: Frequenzband (2,4 / 5 / 6 GHz) und Empfangsrate werden angezeigt
  - Warnung bei 2,4-GHz-WLAN (zu langsam für Air Link)
  - Konfigurierbarer LAN-Adaptername zum Abgleich
- **Internet-Check** – Prüft ob eine Internetverbindung besteht
- **Quest Link Status** – Zeigt ob Meta Quest Link installiert ist und welche Version
- **OVR-Prozesse neu starten** – Stoppt den OVR-Windows-Dienst und alle zugehörigen Prozesse, startet Meta Quest Link danach neu
- **Update-Check** – Öffnet den Update-Bereich von Meta Quest Link, zeigt installierte Version
- **UAC-Elevation** – Erkennt fehlende Adminrechte und bietet Neustart als Administrator an
- **PC-Neustart** – Geplanter Neustart mit Abbrechen-Option
- **15 Troubleshooting-Tipps** – Scrollbare Checkliste mit direkten Aktionsbuttons (Gerätemanager, Firewall, SteamVR beenden, GPU-Treiber, Energieplan uvm.)
- **Dark Mode** – Modernes Windows-10/11-Design via customtkinter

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

### 2. Abhängigkeiten installieren

Eingabeaufforderung oder PowerShell im Projektordner öffnen:

```bash
pip install -r requirements.txt
```

Das installiert:
| Paket | Zweck |
|---|---|
| `customtkinter` | Moderne GUI (Dark Mode, Windows-Look) |
| `psutil` | Prozess-Management (OVR-Prozesse beenden) |
| `requests` | Internet-Verbindungscheck |

### 3. Programm starten

```bash
python main.py
```

> **Empfehlung:** Für volle Funktionalität (Dienste stoppen, PC-Neustart) das Programm als Administrator starten.  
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

1. Programm starten – alle Checks werden automatisch ausgeführt
2. Status-Karten oben zeigen auf einen Blick: Netzwerk, Internet, Quest Link
3. **"Alle Checks"** – Netzwerk und Internet manuell neu prüfen
4. **"Quest Link neu starten"** – OVR-Dienst stoppen, Prozesse beenden, App neu starten
5. **"Nach Updates suchen"** – Öffnet den Update-Bereich in Meta Quest Link
6. Troubleshooting-Tipps durcharbeiten und abhaken
7. **"PC neu starten"** als letzten Ausweg nutzen (60 Sekunden Countdown, abbrechbar)

### Einstellungen

Über den **⚙ Einstellungen**-Button den Namen des LAN-Adapters eintragen (z. B. `Ethernet`).  
Der eingegebene Name wird mit dem aktiven Netzwerkadapter verglichen und gespeichert.  
Den genauen Namen findet man unter: *Systemsteuerung → Netzwerk- und Freigabecenter → Adaptereinstellungen*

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

### Option B – Lokal mit PyInstaller

```bash
pip install pyinstaller
pyinstaller --onefile --windowed --collect-all customtkinter --name MetaQuestLinkChecker main.py
```

Die fertige EXE liegt danach unter `dist\MetaQuestLinkChecker.exe`.

> `--onefile` → alles in einer einzigen .exe  
> `--windowed` → kein schwarzes Konsolenfenster  
> `--collect-all customtkinter` → Theme-Dateien werden mitgepackt

---

## Projektstruktur

```
MetaQuestHorizonLinkChecker/
├── .github/
│   └── workflows/
│       └── build.yml      # GitHub Actions: EXE automatisch bauen & als Release hochladen
├── main.py                # Komplette Anwendung (GUI + Logik)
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
