@echo off
setlocal
pushd "%~dp0" || exit /b 2
set "PYC=%USERPROFILE%\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"
if not exist "%PYC%" set "PYC=python.exe"
set "TARGET=runs\demo_%RANDOM%_%RANDOM%.csv"
"%PYC%" -B -X utf8 batch.py --profile demo32 --out "%TARGET%"
set "CODE=%ERRORLEVEL%"
if "%CODE%"=="0" echo Saved: %TARGET%
popd
exit /b %CODE%
