@echo off
title Rob Run Overlay
cd /d "%~dp0"
if not exist overlay.py goto notextracted
if not exist data\catalog.json goto notextracted
if exist python\pythonw.exe (
  start "" python\pythonw.exe overlay.py
  exit /b
)
python -c "import sys; sys.exit(sys.version_info < (3, 11))" >nul 2>nul
if errorlevel 1 goto nopython
python -c "import numpy, cv2, PIL"
if errorlevel 1 goto nolibraries
start "" pythonw overlay.py
exit /b

:notextracted
echo Some files are missing. If this is a ZIP file, extract all of it to a folder first, then start it from there.
goto end
:nopython
echo Python 3.11 or newer was not found. Install 64-bit Python 3.12 from https://www.python.org/downloads/
echo and tick "Add python.exe to PATH" in the installer. Then start this file again.
goto end
:nolibraries
echo.
echo The libraries are missing or do not load (see above). Run this in the folder "%~dp0":
echo   python -m pip install -r requirements.txt
:end
echo.
pause
exit /b 1
