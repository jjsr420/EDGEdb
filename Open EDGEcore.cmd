@echo off
setlocal
cd /d "%~dp0" || exit /b 1
if not exist ".local\demo.json" (
  python.exe -m edgedb demo
  if errorlevel 1 (
    pause
    exit /b 1
  )
)
python.exe -m edgedb serve --port 8765 --open
if errorlevel 1 pause
