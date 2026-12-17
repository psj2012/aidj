@echo off
rem ============================================================
rem  AIDJ local GPU TTS server (audio.cpp + CosyVoice3 GGUF, Vulkan on RTX)
rem  OpenAI-compatible endpoint: http://127.0.0.1:9880/v1/audio/speech
rem  Keep this window open while AIDJ uses the "Local GPU" voice engine.
rem ============================================================
cd /d D:\AIDJ\models\audiocpp
if not exist bin_vulkan\audiocpp_server.exe (
  echo [error] bin_vulkan\audiocpp_server.exe not found.
  pause
  exit /b 1
)
echo Starting audio.cpp TTS server on http://127.0.0.1:9880 ...
bin_vulkan\audiocpp_server.exe --config server.json
pause
