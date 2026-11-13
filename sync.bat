@echo off
rem Reads the library from GOG Galaxy again, then exits.
cd /d "%~dp0"
where py >nul 2>nul && (py -3 -m advisor sync %*) || (python -m advisor sync %*)
pause
