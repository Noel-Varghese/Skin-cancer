@echo off
chcp 65001 >nul
title DermAI Scanner - Environment Checker
cd /d "%~dp0"

where py >nul 2>nul && goto usepy
where python >nul 2>nul && goto usepython
echo Python 3 not found. Install it with: winget install Python.Python.3.12
goto end

:usepy
py -3 checker.py %*
goto end

:usepython
python checker.py %*

:end
echo.
pause
