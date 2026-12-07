@echo off
chcp 65001 >nul
title IcePulse: BEV DTM Download (1 m Eisfaelle)
cd /d "%~dp0"
python --version >nul 2>&1 || (echo Python wurde nicht gefunden. & pause & exit /b 1)
python "%~dp0dem_download.py"
echo.
echo Neue Ausschnitte ins Mosaik einfuegen ...
rem Zwischendateien nach gepruefter Uebernahme ins Mosaik loeschen
set DEM_ZWISCHEN_LOESCHEN=1
python "%~dp0dem_mosaik.py"
echo.
pause
