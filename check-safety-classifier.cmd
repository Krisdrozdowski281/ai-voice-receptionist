@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Run start-browser-test.cmd once first. It sets up Python for this project.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -m app.classifier_check --env-file .env
pause
