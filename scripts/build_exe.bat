@echo off
setlocal
cd /d "%~dp0\.."

if not exist ".venv\Scripts\python.exe" (
    echo [Error] .venv not found. Run run_local.bat or create .venv first.
    exit /b 1
)

call ".venv\Scripts\activate.bat"

echo [1/3] Running automated pytest unit test suite...
python -m pytest -q
if errorlevel 1 (
    echo [Error] Unit tests failed. Aborting build.
    exit /b 1
)

echo [2/3] Generating multi-resolution light-theme icon...
python scripts\generate_icon.py
if errorlevel 1 (
    echo [Error] Icon generation failed.
    exit /b 1
)

echo [3/3] Building standalone Windows executable with PyInstaller...
pyinstaller --clean --noconfirm build_windows.spec
if errorlevel 1 (
    echo [Error] PyInstaller build failed.
    exit /b 1
)

if not exist "dist\ReceiptExpenseCategorizer.exe" (
    echo [Error] Expected dist\ReceiptExpenseCategorizer.exe was not created.
    exit /b 1
)

echo [Success] Built dist\ReceiptExpenseCategorizer.exe
endlocal
exit /b 0
