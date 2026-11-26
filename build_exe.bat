@echo off
setlocal
cd /d "%~dp0"
echo === PoE2 Trade Search EXE build (Python 3.15.2) ===
py -3.15 --version >nul 2>nul
if errorlevel 1 (
  echo Python 3.15 was not found. Install Python 3.15.2 first.
  echo Download it from https://www.python.org/downloads/
  pause
  exit /b 1
)
for /f "tokens=2" %%V in ('py -3.15 --version') do set PYVER=%%V
if not "%PYVER%"=="3.15.2" (
  echo Required Python version: 3.15.2. Detected: %PYVER%
  pause
  exit /b 1
)
py -3.15 -m pip install --upgrade pip
if errorlevel 1 goto fail
py -3.15 -m pip install -r requirements.txt
if errorlevel 1 goto fail
py -3.15 -m pip install pyinstaller
if errorlevel 1 goto fail
if exist build rmdir /s /q build
if exist dist rmdir /s /q dist
py -3.15 -m PyInstaller --noconfirm --clean PoE2TradeSearch.spec
if errorlevel 1 goto fail
copy /y "requirements.txt" "dist\PoE2TradeSearch\requirements.txt" >nul
copy /y "debug_start.bat" "dist\PoE2TradeSearch\debug_start.bat" >nul
if exist "dist\PoE2TradeSearch\PoE2TradeSearch.exe" (
  echo.
  echo Build successful: dist\PoE2TradeSearch\PoE2TradeSearch.exe
  echo Distribute the entire dist\PoE2TradeSearch folder.
  pause
  exit /b 0
)
:fail
echo Build failed. See messages above.
pause
exit /b 1
