@echo off
setlocal
cd /d "%~dp0"
echo.
echo  Building ShowList.exe - this takes a few minutes the first time.
echo.

python --version || (echo Python was not found. Install it from python.org and tick "Add to PATH". & goto :fail)

if not exist .venv (
    python -m venv .venv || goto :fail
)
call .venv\Scripts\activate.bat || goto :fail

python -m pip install --upgrade pip
python -m pip install -r requirements.txt pyinstaller || goto :fail

python privacy_check.py || goto :fail

pyinstaller --noconfirm --clean --onefile --windowed --name ShowList --icon showlist.ico --add-data "showlist.ico;." --collect-all playwright ShowList.pyw || goto :fail

copy /y dist\ShowList.exe "%~dp0ShowList.exe" >nul
echo.
echo  Done!  ShowList.exe is in this folder:
echo  %~dp0ShowList.exe

call :find_inno
if defined ISCC (
    echo.
    echo  Building the installer...
    "%ISCC%" /Q installer.iss || goto :fail
    echo  Installer created: %~dp0ShowList-Setup.exe
) else (
    echo.
    echo  Inno Setup was not found, so no installer was made.
    echo  To make it, right-click installer.iss and choose Compile,
    echo  or install Inno Setup from https://jrsoftware.org/isdl.php
)
echo.
pause
exit /b 0

:fail
echo.
echo  The build failed - copy the messages above and send them to Claude.
echo.
pause
exit /b 1

:find_inno
rem Look for Inno Setup's compiler: PATH, Windows' record of where it was installed, then the usual folders.
set "ISCC="
for /f "delims=" %%P in ('where ISCC.exe 2^>nul') do if not defined ISCC set "ISCC=%%P"
if defined ISCC exit /b 0
for %%K in (
    "HKCU\Software\Microsoft\Windows\CurrentVersion\Uninstall\Inno Setup 6_is1"
    "HKLM\Software\Microsoft\Windows\CurrentVersion\Uninstall\Inno Setup 6_is1"
    "HKLM\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\Inno Setup 6_is1"
    "HKCU\Software\Microsoft\Windows\CurrentVersion\Uninstall\Inno Setup 5_is1"
    "HKLM\Software\Microsoft\Windows\CurrentVersion\Uninstall\Inno Setup 5_is1"
    "HKLM\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\Inno Setup 5_is1"
) do (
    if not defined ISCC (
        for /f "tokens=2,*" %%A in ('reg query %%K /v InstallLocation 2^>nul ^| find "InstallLocation"') do (
            if exist "%%BISCC.exe" set "ISCC=%%BISCC.exe"
            if exist "%%B\ISCC.exe" set "ISCC=%%B\ISCC.exe"
        )
    )
)
if defined ISCC exit /b 0
for %%D in ("%ProgramFiles(x86)%" "%ProgramFiles%" "%LocalAppData%\Programs") do (
    if not defined ISCC if exist "%%~D\Inno Setup 6\ISCC.exe" set "ISCC=%%~D\Inno Setup 6\ISCC.exe"
    if not defined ISCC if exist "%%~D\Inno Setup 5\ISCC.exe" set "ISCC=%%~D\Inno Setup 5\ISCC.exe"
)
exit /b 0
