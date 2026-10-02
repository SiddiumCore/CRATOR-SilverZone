@echo off
setlocal
REM Build script that includes the UI with the Agent EXE
REM This creates a self-contained package that works offline

set "SCRIPT_DIR=%~dp0"
pushd "%SCRIPT_DIR%.." || exit /b 1

echo ========================================
echo Building CRATOR with Embedded UI
echo ========================================

REM Safe pre-build cleanup: generated caches/intermediates only.
echo.
echo [0/5] Running safe workspace cleanup...
powershell -NoProfile -ExecutionPolicy Bypass -File "agent\safe_cleanup.ps1"
if errorlevel 1 (
    echo ERROR: Safe pre-build cleanup failed
    exit /b 1
)

REM Step 1: Build the UI
echo.
echo [1/5] Building Web UI...
cd web
call npm.cmd run build
if errorlevel 1 (
    echo ERROR: UI build failed
    exit /b 1
)
cd ..
REM We're now in project root

REM Step 2: Create ui folder in dist and copy UI files
echo.
echo [2/5] Copying UI files to dist/ui...
if exist "dist\CRATOR" rmdir /s /q "dist\CRATOR"
if exist "dist\ui" rmdir /s /q "dist\ui"
xcopy /E /I /Y "web\dist\*" "dist\ui\"
if errorlevel 1 (
    echo ERROR: Failed to copy UI files
    exit /b 1
)
if exist "dist\agent_work" rmdir /s /q "dist\agent_work"

REM Step 3: Build CRATOR EXE
echo.
echo [3/5] Building CRATOR.exe...
REM We're in project root, so use agent/run_server.py
call conda run -n omr pyinstaller --clean --noconfirm CRATOR.spec
if errorlevel 1 (
    echo ERROR: CRATOR build failed
    exit /b 1
)

REM Step 4: Build CRATORRunner EXE
echo.
echo [4/5] Building CRATORRunner.exe...
REM Locate pyzbar package inside the conda env so DLLs can be bundled
set "PYZBAR_PATH="
call conda run -n omr python -c "import pyzbar, pathlib; print(pathlib.Path(pyzbar.__file__).resolve().parent)" > "%TEMP%\pyzbar_path.txt"
if errorlevel 1 (
    echo ERROR: Unable to locate pyzbar package inside omr environment.
    echo Verify the conda environment exists and pyzbar is installed: conda run -n omr pip install pyzbar
    exit /b 1
)
set /p PYZBAR_PATH=<"%TEMP%\pyzbar_path.txt"
del "%TEMP%\pyzbar_path.txt" 2>nul
if "%PYZBAR_PATH%"=="" (
    echo ERROR: pyzbar path lookup returned empty result.
    exit /b 1
)
call conda run -n omr pyinstaller --clean --noconfirm CRATORRunner.spec
if errorlevel 1 (
    echo ERROR: CRATORRunner build failed
    exit /b 1
)

REM Step 5: Create the simple user package layout
echo.
echo [5/5] Creating package layout...
REM We're in project root
if exist "dist\CRATOR_Files" rmdir /s /q "dist\CRATOR_Files"
mkdir "dist\CRATOR_Files"
move /Y "dist\CRATORRunner.exe" "dist\CRATOR_Files\CRATORRunner.exe"
if exist "dist\CRATOR_Files\ui" rmdir /s /q "dist\CRATOR_Files\ui"
if exist "dist\ui" move /Y "dist\ui" "dist\CRATOR_Files\ui"
if exist "templates" (
    if exist "dist\CRATOR_Files\templates" rmdir /s /q "dist\CRATOR_Files\templates"
    xcopy /E /I /Y "templates" "dist\CRATOR_Files\templates\"
)
if exist "gemini_config.json" (
    copy /Y "gemini_config.json" "dist\CRATOR_Files\gemini_config.json" >nul
) else if exist "gemini_config.example.json" (
    copy /Y "gemini_config.example.json" "dist\CRATOR_Files\gemini_config.json" >nul
)

echo Creating updater release manifest...
call conda run -n omr python -c "from agent.updater import build_release_manifest; build_release_manifest(r'dist\update-manifest.json')"
if errorlevel 1 (
    echo ERROR: Failed to create update-manifest.json
    exit /b 1
)

echo.
echo Creating dist\CRATOR.zip...
if exist "dist\CRATOR.zip" del /q "dist\CRATOR.zip"
powershell -NoProfile -ExecutionPolicy Bypass -Command "Compress-Archive -Path 'dist\CRATOR.exe','dist\CRATOR_Files','dist\update-manifest.json' -DestinationPath 'dist\CRATOR.zip' -CompressionLevel Optimal"
if errorlevel 1 (
    echo ERROR: Failed to create CRATOR.zip
    exit /b 1
)

echo Cleaning dist so only CRATOR.zip remains...
del /q "dist\CRATOR.exe"
del /q "dist\update-manifest.json"
if exist "dist\CRATOR_Files" rmdir /s /q "dist\CRATOR_Files"
if exist "dist\CRATOR" rmdir /s /q "dist\CRATOR"

echo.
echo ========================================
echo Build complete!
echo ========================================
echo.
echo Files in dist/:
echo   - CRATOR.zip
echo.
echo To distribute:
echo   1. Upload dist\CRATOR.zip
echo   2. Users extract and run CRATOR.exe
echo   3. Browser opens automatically to http://127.0.0.1:5757
echo   4. Works completely offline - no internet needed!
echo.

popd

