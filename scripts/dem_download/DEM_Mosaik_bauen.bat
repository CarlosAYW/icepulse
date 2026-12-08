@echo off
chcp 65001 >nul
title IcePulse: 1-m-DTM-Mosaik bauen
cd /d "%~dp0"
python --version >nul 2>&1 || (echo Python wurde nicht gefunden. & pause & exit /b 1)
python "%~dp0dem_mosaik.py"
echo.
pause
