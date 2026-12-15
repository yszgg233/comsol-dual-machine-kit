@echo off
chcp 65001 >nul
title Simulation duty watcher
echo ==================================================
echo   Simulation duty watcher - starting...
echo   (paths are configured inside sim_watch.ps1)
echo   !! Do NOT close this window while a job runs !!
echo ==================================================
powershell -ExecutionPolicy Bypass -File "%~dp0sim_watch.ps1"
pause
