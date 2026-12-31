@echo off
rem Liga o clone de voz. Deixe a janela aberta: fechou, o programa para.
chcp 65001 >nul
cd /d "%~dp0"
rem Tudo entre parenteses: o git pull pode trocar este arquivo enquanto ele roda.
(
  where git >nul 2>nul && git pull --ff-only
  powershell -NoProfile -ExecutionPolicy Bypass -File ferramentas.ps1
  if errorlevel 1 (
    pause
    exit /b 1
  )
  ferramentas\uv.exe run --locked python -m app %*
  pause
  exit /b
)
