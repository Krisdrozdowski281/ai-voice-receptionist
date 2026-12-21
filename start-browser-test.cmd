@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" goto installed
echo Setting up Python for this project. This happens once.
where py >nul 2>nul && (py -3 -m venv .venv) || (python -m venv .venv)
if not exist ".venv\Scripts\python.exe" (
  echo Python 3.11 or newer is needed. Install it from python.org, then run this again.
  pause
  exit /b 1
)
:installed
".venv\Scripts\python.exe" -c "import app.browser_test, uvicorn" >nul 2>nul
if errorlevel 1 (
  ".venv\Scripts\python.exe" -m pip install -e ".[dev]"
  if errorlevel 1 (
    echo The installation failed. The messages above say why.
    pause
    exit /b 1
  )
)
if not exist ".env" (
  copy ".env.example" ".env" >nul
  echo Add your OpenAI key after OPENAI_API_KEY= in the file that opens, save it, then close Notepad.
  start /wait notepad ".env"
)
".venv\Scripts\python.exe" -m app.browser_test --env-file .env %*
pause
