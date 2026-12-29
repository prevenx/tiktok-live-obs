@echo off
rem Installer Windows. Terima kasih besar untuk jiwandev, pembuat TikTok Studio Rust.
setlocal
cd /d "%~dp0"
set "PYDIR=%LocalAppData%\Programs\Python\Python312"
call :cari
if defined PY goto pasang
echo Python 3.12 belum ada. Memasang lewat winget...
winget install -e --id Python.Python.3.12 --scope user
call :cari
if defined PY goto pasang
echo Python 3.12 64-bit belum terpasang. Unduh dari https://www.python.org/downloads/ lalu jalankan lagi.
pause
exit /b 1

:pasang
%PY% pasang.py
pause
exit /b

:cari
set "PY="
if exist "%PYDIR%\python.exe" set PY="%PYDIR%\python.exe"
if not defined PY py -3.12-64 -c "" >nul 2>&1 && set "PY=py -3.12-64"
exit /b
