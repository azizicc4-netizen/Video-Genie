@echo off
title Build Zamelody.exe
cd /d "%~dp0"
rem Makes dist\Zamelody\Zamelody.exe (a folder you can copy to any Windows PC, no Python needed).
rem Run Zamelody.bat once first, so the .venv folder exists.
if not exist ".venv\ready.txt" (
  echo Run Zamelody.bat once first.
  pause
  exit /b
)
".venv\Scripts\python.exe" -m pip install pyinstaller || goto fail
".venv\Scripts\python.exe" -m PyInstaller zamelody.spec --noconfirm --clean || goto fail
echo.
echo  Done: dist\Zamelody\Zamelody.exe
echo  Copy the whole dist\Zamelody folder. Your paintings are saved in "Zamelody Projects" next to the exe.
pause
exit /b
:fail
echo Build failed, see above.
pause
