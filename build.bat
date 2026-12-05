@echo off
rem Crea dist\GmailPurgeTool.exe (serve app_client.json in questa cartella)
cd /d "%~dp0"
if not exist app_client.json (
  echo app_client.json non trovato: vedi README.md
  pause
  exit /b 1
)
python -m pip install -q -r requirements.txt pyinstaller
python -m PyInstaller --noconfirm --onefile --windowed --name GmailPurgeTool ^
  --icon "%~dp0assets\app_icon.ico" --add-data "%~dp0app_client.json;." ^
  --collect-data customtkinter --workpath build --specpath build gmail_purge_tool.py
echo.
echo Fatto: dist\GmailPurgeTool.exe
pause
