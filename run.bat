@echo off
cd /d "%~dp0"
python -m pip install -q -r requirements.txt
python gmail_purge_tool.py
if errorlevel 1 pause
