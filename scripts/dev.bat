@echo off
(
  cd /d "%~dp0.."
  git pull --ff-only || echo Could not update from GitHub, starting with what you have.
  start "Compressor backend (Python)" cmd /k "set CC_DEV=1&& py convenient_compressor.py"
  cd frontend
  start "Compressor frontend (React)" cmd /k "npm run dev"
  timeout /t 5 >nul
  start http://localhost:5173
  exit /b
)