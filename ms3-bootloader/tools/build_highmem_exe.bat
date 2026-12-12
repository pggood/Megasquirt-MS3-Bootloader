@echo off
REM Build a standalone Windows ms3highmem.exe (no Python needed to run it).
REM Requires: Python 3.8+, pyserial, PyInstaller  (pip install pyserial pyinstaller)
REM The helper .s19 is embedded in ms3highmem.py (see tools\embed_dumper.py),
REM so no data files are bundled - the .exe is truly self-contained.

cd /d "%~dp0"
python -m PyInstaller --onefile --console --name ms3highmem ^
  --hidden-import serial.tools.list_ports ^
  --distpath dist --workpath build --specpath . ms3highmem.py
echo.
echo Built: %~dp0dist\ms3highmem.exe
