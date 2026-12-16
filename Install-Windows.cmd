@echo off
setlocal
where codex >nul 2>nul
if errorlevel 1 (
  echo Install and sign in to the Codex CLI before installing Token Mods.
  exit /b 1
)
where py >nul 2>nul
if not errorlevel 1 (
  py -3 "%~dp0install.py" %*
  exit /b
)
python "%~dp0install.py" %*
exit /b
