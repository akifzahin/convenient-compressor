@echo off
setlocal
cd /d "%~dp0"
title Convenient Compressor

rem --- 1. find a Python that really runs (the Microsoft Store "python" stub does not) ---
set "PY="
for %%C in (py python python3) do (
  if not defined PY (
    %%C -c "import sys" >nul 2>nul && set "PY=%%C"
  )
)
if not defined PY goto nopy

rem --- 2. get the exact python.exe so no launcher can swap it for another one ---
set "PYEXE="
for /f "delims=" %%P in ('%PY% -c "import sys;print(sys.executable)"') do set "PYEXE=%%P"
if not defined PYEXE set "PYEXE=%PY%"

rem --- 3. version check (needs 3.8 or newer) ---
"%PYEXE%" -c "import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)" >nul 2>nul
if errorlevel 1 goto oldpy
echo Using: %PYEXE%
"%PYEXE%" --version

rem --- 4. Pillow with WebP support (images) ---
"%PYEXE%" -c "import PIL.features, sys; sys.exit(0 if PIL.features.check('webp') else 1)" >nul 2>nul
if not errorlevel 1 goto hb
echo.
echo Installing Pillow (one time, needs internet)...
"%PYEXE%" -m pip --version >nul 2>nul
if errorlevel 1 "%PYEXE%" -m ensurepip --upgrade
"%PYEXE%" -m pip install --upgrade pillow
if errorlevel 1 "%PYEXE%" -m pip install --user --upgrade pillow
"%PYEXE%" -c "import PIL.features, sys; sys.exit(0 if PIL.features.check('webp') else 1)" >nul 2>nul
if errorlevel 1 goto pipfail

rem --- 5. HandBrakeCLI (videos): downloaded once from HandBrake's official GitHub releases ---
:hb
"%PYEXE%" -c "import pillow_heif" >nul 2>nul
if not errorlevel 1 goto hb2
if exist ".heic_tried" goto hb2
echo.
echo Installing optional HEIC photo support (one time, safe to ignore if it fails)...
"%PYEXE%" -m pip install pillow-heif >nul 2>nul
echo tried> ".heic_tried"
:hb2

:run
echo.
"%PYEXE%" convenient_compressor.py
goto end

:nopy
echo.
echo Python was not found (or only the Microsoft Store placeholder is present).
echo 1. Download Python from https://www.python.org/downloads/
echo 2. In the installer, tick "Add python.exe to PATH"
echo 3. Run this file again.
goto end

:oldpy
echo.
echo Your Python is too old. Convenient Compressor needs Python 3.8 or newer.
echo Your version:
"%PYEXE%" --version
echo Get a newer one from https://www.python.org/downloads/
goto end

:pipfail
echo.
echo Could not install Pillow automatically.
echo Check your internet connection, then run this in a terminal and try again:
echo     "%PYEXE%" -m pip install pillow
goto end

:end
echo.
pause
