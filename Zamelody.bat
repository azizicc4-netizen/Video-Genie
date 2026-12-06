@echo off
title Zamelody Art-to-Music
cd /d "%~dp0"

rem ---- the zip must be unzipped first ----
if not exist "src\app.py" goto notunzipped

rem ---- find Python 3.10+ ----
set PY=
where py >nul 2>nul && set PY=py -3
if not defined PY ( where python >nul 2>nul && set PY=python )
if not defined PY goto nopython
rem the Microsoft Store "python" shortcut is not a real Python: check that it really runs
%PY% -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul || goto nopython

rem ---- first start: install what the app needs (one time, needs internet) ----
if not exist ".venv\ready.txt" (
  echo.
  echo  First start: setting things up. This takes a few minutes and needs internet.
  echo.
  %PY% -m venv .venv || goto fail
  ".venv\Scripts\python.exe" -m pip install --upgrade pip || goto fail
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt || goto fail
  ".venv\Scripts\python.exe" -m pip install --no-deps -r requirements-nodeps.txt || goto fail
  echo ok> ".venv\ready.txt"
)

".venv\Scripts\python.exe" src\app.py
if errorlevel 1 pause
exit /b

:notunzipped
echo.
echo  Please unzip first: right-click Zamelody-app.zip, choose "Extract All...",
echo  then open the new Zamelody folder and double-click Zamelody.bat there.
echo.
pause
exit /b

:nopython
echo.
echo  Python is not installed.
echo  1. Go to https://www.python.org/downloads/ and install Python 3.12.
echo  2. In the installer, tick "Add python.exe to PATH".
echo  3. Double-click Zamelody.bat again.
echo.
pause
exit /b

:fail
echo.
echo  Setup failed (see the messages above). Check your internet connection and try again.
echo  If it keeps failing, delete the .venv folder and double-click Zamelody.bat again.
rmdir /s /q .venv 2>nul
pause
