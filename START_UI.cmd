@echo off
REM LogETL - double-click from Windows.
REM Starts the services and the web UI inside Ubuntu (WSL) for the folder this file is in,
REM then open http://localhost:8501 in your browser.  Close this window to stop the UI.
REM Set LOGETL_DISTRO to choose a distro. Otherwise prefer Ubuntu-22.04, where the stack was tested.
setlocal
set "DISTRO=%LOGETL_DISTRO%"
for %%d in (Ubuntu-22.04 Ubuntu-24.04 Ubuntu-26.04 Ubuntu) do (
    if not defined DISTRO (
        wsl.exe -d %%d -e true >nul 2>&1 && set "DISTRO=%%d"
    )
)
if not defined DISTRO (
    echo Install Ubuntu in WSL with wsl --install -d Ubuntu-22.04
    pause
    exit /b 1
)
set "WSLDIR="
for /f "delims=" %%i in ('wsl.exe -d %DISTRO% -e wslpath -a "%~dp0."') do set "WSLDIR=%%i"
if not defined WSLDIR (
    echo Cannot open the project folder in WSL distribution %DISTRO%.
    pause
    exit /b 1
)
echo Project folder in Linux: %WSLDIR%
echo Starting LogETL services (HDFS, YARN, MongoDB; PostgreSQL runs as a service) ...
wsl.exe -d %DISTRO% -e bash -lc "cd '%WSLDIR%' && bash setup/start_services.sh"
if errorlevel 1 echo Some services did not start, see the lines marked [!!] above. The UI can still show stored runs.
start "" http://localhost:8501
echo Starting the web UI on http://localhost:8501 ...
wsl.exe -d %DISTRO% -e bash -lc "cd '%WSLDIR%' && bash ui/run_ui.sh"
endlocal
