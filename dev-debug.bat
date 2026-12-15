@echo off
cd /d "%~dp0apps\desktop"
echo Starting tauri dev (log -> %~dp0dev.log) ...
call npm run tauri dev > "%~dp0dev.log" 2>&1
echo.
echo Exited. Log: %~dp0dev.log
pause
