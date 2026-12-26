@echo off
title Rob Run Overlay
cd /d "%~dp0"
if not exist overlay.py goto notextracted
if not exist data\catalog.json goto notextracted

set "RR_DIR=%~dp0"
set "RR_PYTHON="
if exist python\pythonw.exe set "RR_PYTHON=%~dp0python\pythonw.exe"
if defined RR_PYTHON goto start

python -c "import sys; sys.exit(sys.version_info < (3, 11))" >nul 2>nul
if errorlevel 1 goto nopython
python -c "import numpy, cv2, PIL" >nul 2>nul
if not errorlevel 1 goto found
echo First start: installing the libraries this program needs. This can take a minute.
echo.
python -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto nolibraries
python -c "import numpy, cv2, PIL"
if errorlevel 1 goto nolibraries
:found
for /f "delims=" %%p in ('python -c "import sys, pathlib; print(pathlib.Path(sys.executable).with_name('pythonw.exe'))"') do set "RR_PYTHON=%%p"

:start
rem A shortcut with the icon, for the next time. It works on this computer only.
if not exist "Rob Run Overlay.lnk" powershell -NoProfile -ExecutionPolicy Bypass -Command "$s = (New-Object -ComObject WScript.Shell).CreateShortcut($env:RR_DIR + 'Rob Run Overlay.lnk'); $s.TargetPath = $env:RR_PYTHON; $s.Arguments = 'overlay.py'; $s.WorkingDirectory = $env:RR_DIR; $s.IconLocation = $env:RR_DIR + 'data\app.ico'; $s.Save()" >nul 2>nul
start "" "%RR_PYTHON%" overlay.py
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
echo The libraries could not be installed or do not load (see above).
:end
echo.
pause
exit /b 1
