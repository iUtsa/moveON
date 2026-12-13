@echo off
rem Double-click to open MoveON. Python comes with it; nothing to install.
if not exist "%~dp0files\python\pythonw.exe" goto unzip
start "" "%~dp0files\python\pythonw.exe" -m moveon %*
exit /b 0

:unzip
echo.
echo   MoveON has to be unzipped before it can open.
echo.
echo   1. Close this window.
echo   2. Right-click MoveON-windows.zip, choose "Extract All...", then "Extract".
echo   3. In the new MoveON folder, double-click MoveON.
echo.
pause
exit /b 1
