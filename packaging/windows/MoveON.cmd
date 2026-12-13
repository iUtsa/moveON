@echo off
rem Double-click to open MoveON. Python comes with it; nothing to install.
if not exist "%~dp0files\python\pythonw.exe" goto unzip
start "" "%~dp0files\python\pythonw.exe" -m moveon %*
exit /b 0

:unzip
rem Opened from inside the zip: Explorer copied only this file to a temp folder. Find the zip
rem (Downloads, Desktop, Documents), unzip it next to itself, and open MoveON from there.
echo.
echo   Getting MoveON ready. The first time takes a few seconds...
powershell -NoProfile -NonInteractive -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; $h=$env:USERPROFILE; $dl=(Get-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\Shell Folders' -ErrorAction SilentlyContinue).'{374DE290-123F-4565-9164-39C4925E467B}'; $dirs=@($dl,(Join-Path $h 'Downloads'),[Environment]::GetFolderPath('Desktop'),[Environment]::GetFolderPath('MyDocuments'),$h) | Where-Object { $_ -and (Test-Path -LiteralPath $_) } | Select-Object -Unique; $z=Get-ChildItem -LiteralPath $dirs -Filter 'MoveON-windows*.zip' -File -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending | Select-Object -First 1; if (-not $z) { exit 2 }; $app=Join-Path $z.DirectoryName 'MoveON'; $py=Join-Path $app 'files\python\pythonw.exe'; try { Expand-Archive -LiteralPath $z.FullName -DestinationPath $z.DirectoryName -Force } catch { if (-not (Test-Path -LiteralPath $py)) { throw } }; if (-not (Test-Path -LiteralPath $py)) { exit 3 }; Start-Process -FilePath $py -ArgumentList '-m','moveon' -WorkingDirectory $app; Write-Host ('  MoveON is in ' + $app); exit 0"
if errorlevel 1 goto manual
timeout /t 3 /nobreak >nul 2>&1
exit /b 0

:manual
echo.
echo   MoveON has to be unzipped before it can open.
echo.
echo   1. Close this window.
echo   2. Right-click MoveON-windows.zip, choose "Extract All...", then "Extract".
echo   3. In the new MoveON folder, double-click MoveON.
echo.
pause
exit /b 1
