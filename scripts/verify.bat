@echo off
rem One click: lint + backend tests + frontend build. Run before every commit.
cd /d "%~dp0.."
echo === Python: lint ===
py -m ruff check . || goto :fail
echo.
echo === Python: tests ===
py -m pytest || goto :fail
echo.
echo === Frontend: build ===
pushd frontend
call npm run build || (popd & goto :fail)
popd
echo.
echo ALL GOOD
pause
exit /b 0
:fail
echo.
echo SOMETHING FAILED - read the messages above.
pause
exit /b 1
