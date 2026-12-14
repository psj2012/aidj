@echo off
chcp 65001 >nul
title AIDJ - 本地 AI 电台
cd /d %~dp0
echo.
echo   AIDJ 本地 AI 电台   在听歌的时候有人说话
echo   ------------------------------------------------
echo   曲库目录在 config.toml 的 radio.music_dir
echo   Ctrl+C 停止
echo.
python -m aidj play
echo.
pause
