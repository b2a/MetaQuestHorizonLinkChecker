@echo off
chcp 65001 >nul
cd /d "%~dp0"

:: 1. Falls bereits eine fertige EXE gebaut wurde, direkt diese starten (kein Python noetig)
if exist "dist\MetaQuestLinkChecker.exe" (
    start "" "dist\MetaQuestLinkChecker.exe"
    exit /b 0
)

:: 2. Sonst pruefen, ob Python verfuegbar ist
where pythonw >nul 2>&1
if %errorlevel%==0 (
    start "" pythonw main.py
    exit /b 0
)

where python >nul 2>&1
if %errorlevel%==0 (
    start "" python main.py
    exit /b 0
)

echo.
echo [FEHLER] Weder dist\MetaQuestLinkChecker.exe noch Python gefunden!
echo Bitte zuerst "install.bat" ausfuehren oder die fertige EXE nutzen.
echo.
pause
exit /b 1
