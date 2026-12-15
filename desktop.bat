@echo off
chcp 65001 >nul
cd /d "%~dp0apps\desktop"
call npm run tauri dev
pause
