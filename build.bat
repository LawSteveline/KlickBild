@echo off
cd /d "%~dp0"

if not exist .venv\Scripts\python.exe (
    echo Erstelle Python-Umgebung fuer den Build...
    py -3 -m venv .venv || (echo Python 3 wurde nicht gefunden. & pause & exit /b 1)
)

echo Installiere Build-Abhaengigkeiten...
.venv\Scripts\python.exe -m pip install -r requirements-build.txt || (pause & exit /b 1)

echo Erzeuge eigenstaendige KlickBild.exe...
.venv\Scripts\python.exe make_icon.py || (pause & exit /b 1)
.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --onefile --windowed --name KlickBild --icon build\KlickBild.ico --collect-all imageio_ffmpeg klickbild.py || (pause & exit /b 1)
.venv\Scripts\python.exe make_msi.py || (pause & exit /b 1)
echo Installer: %~dp0dist\KlickBild-Setup.msi

echo.
echo Fertig: %~dp0dist\KlickBild.exe
echo Diese Datei kann ohne Python auf einen Windows-Laptop kopiert werden.
pause
