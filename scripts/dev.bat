@echo off
(
  cd /d "%~dp0.."
  git pull --ff-only || echo Could not update from GitHub, starting with what you have.
  py scripts\dev.py
  if errorlevel 1 pause
  exit /b
)
