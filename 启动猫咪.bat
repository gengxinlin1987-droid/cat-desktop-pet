@echo off
chcp 65001 >nul
rem 桌面猫咪启动器：优先用带 tkinter 的 pythonw（不弹黑框），找不到就用 pyw
setlocal enabledelayedexpansion
cd /d "%~dp0"

set "PYW="
for %%P in ("%LOCALAPPDATA%\Programs\Python\Python313\pythonw.exe"
            "%LOCALAPPDATA%\Programs\Python\Python312\pythonw.exe"
            "%LOCALAPPDATA%\Programs\Python\Python311\pythonw.exe"
            "%LOCALAPPDATA%\Programs\Python\Python310\pythonw.exe") do (
    if exist %%P if not defined PYW set "PYW=%%~P"
)

if not defined PYW (
    where pyw >nul 2>nul && set "PYW=pyw"
)
if not defined PYW (
    echo 没找到带 tkinter 的 Python，请先安装 https://www.python.org/downloads/
    pause
    exit /b 1
)

start "" "%PYW%" "%~dp0main.pyw"
exit /b 0
