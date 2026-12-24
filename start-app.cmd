@echo off
rem Double-click this file to start the hire-loop app. Keep this window open while you use it.
setlocal
cd /d "%~dp0"
title hire-loop

echo hire-loop: checking what is needed...
echo.

rem 1. Python 3.12
set PY=
py -3.12 -c "import sys" >nul 2>&1 && set PY=py -3.12
if not defined PY (
  python -c "import sys; sys.exit(0 if sys.version_info[:2] == (3, 12) else 1)" >nul 2>&1 && set PY=python
)
if not defined PY goto no_python

rem 2. a private set of parts for this folder
if not exist ".venv\Scripts\python.exe" (
  echo Setting up for the first time. This takes a few minutes.
  %PY% -m venv .venv || goto failed
)
set VPY=.venv\Scripts\python.exe

rem 3. the parts the app uses
%VPY% -c "import hireloop, playwright, pypdf" >nul 2>&1
if errorlevel 1 (
  echo Installing the parts the app needs. This needs the internet, once.
  %VPY% -m pip install -q -e . || goto failed
)

rem 4. the browser the app uses (fast when it is already there)
%VPY% -m playwright install chromium || goto failed

rem 5. start
set EXTRA=
if defined HIRELOOP_NO_BROWSER set EXTRA=--no-browser
echo.
echo Starting the app. Your web browser should open. Close this window to stop the app.
echo.
:run
%VPY% -m hireloop app %EXTRA%
rem the app asks to be started again when the person is switched
if %errorlevel% equ 75 goto run
echo.
echo The app has stopped.
pause
exit /b 0

:no_python
echo.
echo Python 3.12 is not on this computer.
echo Install "Python 3.12" from python.org, tick "Add python.exe to PATH", then double-click this file again.
pause
exit /b 1

:failed
echo.
echo Something did not finish. Check the internet connection and double-click this file again.
echo If it still fails, send the text in this window to the person who gave you the app.
pause
exit /b 1
