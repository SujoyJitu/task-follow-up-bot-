@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\activate.bat" call ".venv\Scripts\activate.bat"
if exist "venv\Scripts\activate.bat" call "venv\Scripts\activate.bat"
:run
python main.py
if errorlevel 1 (
  timeout /t 10 /nobreak >nul
  goto run
)
endlocal
