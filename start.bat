@echo off
rem Double-click to run everything. The first run installs the libraries into .venv
cd /d "%~dp0"
if not exist .venv goto check
rem a .venv copied from another computer cannot run, so build it again
.venv\Scripts\python.exe -c "" >nul 2>&1
if errorlevel 1 rmdir /s /q .venv
:check
fc /b requirements.txt .venv\requirements.txt >nul 2>&1
if not errorlevel 1 goto run
echo Installing the libraries. This takes a few minutes the first time.
if exist .venv\Scripts\python.exe goto install
python -m venv .venv
if not errorlevel 1 goto install
py -m venv .venv
if errorlevel 1 goto failed
:install
.venv\Scripts\python.exe -m pip install --quiet --only-binary=:all: -r requirements.txt
if errorlevel 1 goto failed
copy /y requirements.txt .venv\requirements.txt >nul
:run
.venv\Scripts\python.exe run.py %*
if errorlevel 1 goto failed
exit /b 0
:failed
echo.
echo Something went wrong. Read the message above.
pause
exit /b 1
