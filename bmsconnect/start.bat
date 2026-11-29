@echo off
title BMSConnect – Local Server
echo.
echo  ╔══════════════════════════════════════════╗
echo  ║   BMSConnect – B.M.S. College of Engg.  ║
echo  ║   CSE 3rd Semester Academic Portal       ║
echo  ╚══════════════════════════════════════════╝
echo.
cd /d "%~dp0"
echo  Starting server at http://127.0.0.1:5000
echo  Press Ctrl+C to stop.
echo.
..\.venv\Scripts\python.exe app.py
pause
