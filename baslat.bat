@echo off
chcp 65001 >nul
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (
  echo Python bulunamadı. python.org adresinden kurup yeniden deneyin.
  pause
  exit /b 1
)
py -3 -c "import tkinter" >nul 2>nul
if errorlevel 1 (
  py -3 -m izleme --penceresiz %*
  pause
  exit /b
)
start "" pyw -3 -m izleme %*
