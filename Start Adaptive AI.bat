@echo off
rem Adaptive AI - double-click this to open the settings window (no typing needed).
rem It needs Python 3 (free, python.org). If Python is missing, this opens the download page.
cd /d "%~dp0"
set GUI=tools\adaptive_ai_gui.py
where pyw >nul 2>nul && (start "" pyw -3 "%GUI%" & exit /b)
where pythonw >nul 2>nul && (start "" pythonw "%GUI%" & exit /b)
where python >nul 2>nul && (start "" python "%GUI%" & exit /b)
echo Python 3 is not installed on this computer.
echo The download page opens now. Install it (tick "Add python.exe to PATH"), then double-click this file again.
start "" https://www.python.org/downloads/
pause
