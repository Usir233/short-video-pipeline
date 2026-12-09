@echo off
setlocal
set "_ROOT=%~dp0..\..\..\.."
"%_ROOT%\rea-video\.venv\Scripts\python.exe" -m rea_video %*
exit /b %ERRORLEVEL%
