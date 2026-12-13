@echo off
chcp 65001 >nul
set PYTHONUTF8=1
rem One-click build (python). See README.md for details.
rem Clear PSModulePath inherited from PowerShell 7 so Windows PowerShell can load its standard commands.
set "PSModulePath="
pushd "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\build_python.ps1"
set RESULT=%ERRORLEVEL%
popd
echo.
echo 終了値: %RESULT%  (0=成功 / 0以外=失敗)
pause
exit /b %RESULT%
