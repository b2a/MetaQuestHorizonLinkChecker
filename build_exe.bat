@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo ============================================================
echo   Meta Quest 3 - Link Checker  |  Standalone EXE bauen
echo ============================================================
echo.

where python >nul 2>&1
if %errorlevel% neq 0 (
    echo [FEHLER] Python nicht gefunden. Bitte zuerst "install.bat" ausfuehren.
    pause
    exit /b 1
)

echo [1/2] Pruefe/installiere Abhaengigkeiten und PyInstaller ...
python -m pip install -r requirements.txt pyinstaller
if %errorlevel% neq 0 (
    echo [FEHLER] pip install fehlgeschlagen.
    pause
    exit /b 1
)

echo.
echo [2/2] Baue dist\MetaQuestLinkChecker.exe ...
python -m PyInstaller --onefile --windowed --icon assets/icon.ico --add-data "assets/icon.ico;assets" --collect-all customtkinter --name MetaQuestLinkChecker main.py
if %errorlevel% neq 0 (
    echo [FEHLER] Build fehlgeschlagen.
    pause
    exit /b 1
)

echo.
echo ============================================================
echo   Build erfolgreich!
echo   Die fertige EXE liegt unter: dist\MetaQuestLinkChecker.exe
echo   Sie laeuft auf jedem Windows-PC ganz ohne Python!
echo ============================================================
echo.
pause
