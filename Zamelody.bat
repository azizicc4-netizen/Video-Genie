@echo off
title Zamelody Art-to-Music
cd /d "%~dp0"

rem ---- the zip must be unzipped first ----
if not exist "src\app.py" goto notunzipped

rem ---- find Python 3.12, 3.11 or 3.10 (the sound library has no Windows build for newer ones) ----
call :findpy
if not defined PY (
  echo.
  echo  This app needs Python 3.12. Installing it now ^(one time^)...
  echo.
  winget install -e --id Python.Python.3.12 --scope user --accept-package-agreements --accept-source-agreements
  call :findpy
)
if not defined PY goto nopython

rem ---- first start: install what the app needs (one time, needs internet) ----
if not exist ".venv\ready.txt" (
  echo.
  echo  First start: setting things up. This takes a few minutes and needs internet.
  echo.
  if exist .venv rmdir /s /q .venv
  %PY% -m venv .venv || goto fail
  ".venv\Scripts\python.exe" -m pip install --upgrade pip || goto fail
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt || goto fail
  ".venv\Scripts\python.exe" -m pip install --no-deps --only-binary=:all: -r requirements-nodeps.txt || goto fail
  echo ok> ".venv\ready.txt"
)

".venv\Scripts\python.exe" src\app.py
if errorlevel 1 pause
exit /b

:findpy
set PY=
for %%V in (3.12 3.11 3.10) do (
  if not defined PY (
    py -%%V -c "import sys" >nul 2>nul && set PY=py -%%V
  )
)
if not defined PY (
  for %%P in ("%LOCALAPPDATA%\Programs\Python\Python312\python.exe" "%ProgramFiles%\Python312\python.exe") do (
    if not defined PY if exist %%P set PY=%%P
  )
)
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
echo  Python 3.12 is needed (newer versions do not work with the sound library yet).
echo  1. Download it here:  https://www.python.org/downloads/release/python-31210/
echo     (scroll down, choose "Windows installer (64-bit)").
echo  2. In the installer, tick "Add python.exe to PATH".
echo  3. Double-click Zamelody.bat again.
echo  You can keep your other Python too; this app picks 3.12 by itself.
echo.
pause
exit /b

:fail
echo.
echo  Setup failed (see the messages above). Check your internet connection and try again.
rmdir /s /q .venv 2>nul
pause
