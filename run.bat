@echo off
rem Starts Game Advisor and opens it in your browser.
cd /d "%~dp0"
where py >nul 2>nul && (py -3 -m advisor %*) || (python -m advisor %*)
if errorlevel 1 pause
