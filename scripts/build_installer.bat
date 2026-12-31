@echo off
setlocal
cd /d "%~dp0\.."

echo [Step 1] Building standalone Windows executable...
call scripts\build_exe.bat
if errorlevel 1 (
    echo [Error] Standalone executable build failed. Aborting installer build.
    exit /b 1
)

echo [Step 2] Locating Inno Setup 6 Compiler ^(ISCC.exe^)...
set "ISCC_EXE="

if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC_EXE=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not defined ISCC_EXE if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set "ISCC_EXE=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if not defined ISCC_EXE if exist "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" set "ISCC_EXE=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"

if not defined ISCC_EXE (
    for /f "delims=" %%I in ('where iscc.exe 2^>nul') do (
        if not defined ISCC_EXE set "ISCC_EXE=%%I"
    )
)

if not defined ISCC_EXE goto :no_iscc

echo [Step 3] Compiling Windows installer via "%ISCC_EXE%"...
"%ISCC_EXE%" installer\setup.iss
if errorlevel 1 (
    echo [Error] Inno Setup compilation failed.
    exit /b 1
)
echo [Success] Windows Installer created at: dist_installer\ReceiptExpenseCategorizer_Setup.exe
endlocal
exit /b 0

:no_iscc
echo.
echo [Notice] Inno Setup 6 (ISCC.exe) was not found on this machine.
echo [Notice] Your standalone executable is ready at: dist\ReceiptExpenseCategorizer.exe
echo [Notice] To compile the Windows Setup Installer, install Inno Setup 6 from:
echo          https://jrsoftware.org/isdl.php
echo          and re-run scripts\build_installer.bat.
echo.
endlocal
exit /b 0
