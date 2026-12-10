@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo ============================================================
echo   Meta Quest 3 - Link Checker  |  Installation
echo ============================================================
echo.

:: Pruefen, ob Python bereits installiert ist
where python >nul 2>&1
if %errorlevel% neq 0 (
    echo [1/2] Python nicht gefunden. Versuche Installation ueber winget ...
    where winget >nul 2>&1
    if %errorlevel% neq 0 (
        echo.
        echo [FEHLER] winget ist nicht verfuegbar.
        echo Bitte Python 3.12+ manuell installieren: https://www.python.org/downloads/
        echo Wichtig: Haekchen bei "Add Python to PATH" setzen!
        echo.
        pause
        exit /b 1
    )
    winget install --id Python.Python.3.12 -e --source winget --accept-package-agreements --accept-source-agreements
    if %errorlevel% neq 0 (
        echo [FEHLER] Python-Installation fehlgeschlagen.
        pause
        exit /b 1
    )
    echo.
    echo Python wurde installiert. Bitte dieses Fenster schliessen und
    echo "install.bat" einmal erneut ausfuehren, damit PATH aktiv ist.
    echo.
    pause
    exit /b 0
)

echo [1/2] Python gefunden:
python --version
echo.

echo [2/2] Installiere Python-Abhaengigkeiten (requirements.txt) ...
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
if %errorlevel% neq 0 (
    echo.
    echo [FEHLER] Installation der Abhaengigkeiten fehlgeschlagen.
    pause
    exit /b 1
)

echo.
echo ============================================================
echo   Fertig! Du kannst das Tool jetzt mit "start.bat" starten.
echo ============================================================
echo.
pause
