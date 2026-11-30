@echo off
REM LogETL - double-click from Windows.
REM Starts the services and the web UI inside Ubuntu (WSL) for the folder this file is in,
REM then open http://localhost:8501 in your browser.  Close this window to stop the UI.
REM Runs in the WSL distro named by LOGETL_DISTRO, else in the first of Ubuntu, Ubuntu-22.04, Ubuntu-24.04, Ubuntu-26.04, e.g. "set LOGETL_DISTRO=Ubuntu-22.04".
setlocal
set "DISTRO=%LOGETL_DISTRO%"
if not defined DISTRO for %%d in (Ubuntu-26.04 Ubuntu-24.04 Ubuntu-22.04 Ubuntu) do wsl.exe -d %%d -e true >nul 2>&1 && set "DISTRO=%%d"
if not defined DISTRO echo No Ubuntu distribution found in WSL. Run: wsl --install -d Ubuntu-22.04 & pause & exit /b 1
for /f "delims=" %%i in ('wsl.exe -d %DISTRO% -e wslpath -a "%~dp0."') do set "WSLDIR=%%i"
echo Project folder in Linux: %WSLDIR%
echo Starting LogETL services (HDFS, YARN, MongoDB; PostgreSQL runs as a service) ...
wsl.exe -d %DISTRO% -e bash -lc "cd '%WSLDIR%' && bash setup/start_services.sh"
if errorlevel 1 echo Some services did not start, see the lines marked [!!] above. The UI can still show stored runs.
start "" http://localhost:8501
echo Starting the web UI on http://localhost:8501 ...
wsl.exe -d %DISTRO% -e bash -lc "cd '%WSLDIR%' && bash ui/run_ui.sh"
endlocal
