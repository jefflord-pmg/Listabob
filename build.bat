@echo off
setlocal enabledelayedexpansion
REM Build script for Listabob standalone executable
REM
REM   build.bat          Show the menu
REM   build.bat deploy   Build and deploy locally, no prompts
REM   build.bat build    Build only, no prompts
REM   build.bat copy     Deploy the existing build, no prompts

echo ============================================
echo   Listabob Build Script
echo ============================================
echo.

REM Check if we're in the right directory
if not exist "backend" (
    echo ERROR: Run this script from the Listabob root directory
    exit /b 1
)

REM An argument picks the action and turns off all prompts
set INTERACTIVE=1
set BUILD_CHOICE=
if not "%~1"=="" set INTERACTIVE=0
if /i "%~1"=="deploy" set BUILD_CHOICE=1
if /i "%~1"=="build" set BUILD_CHOICE=2
if /i "%~1"=="copy" set BUILD_CHOICE=3
if defined BUILD_CHOICE goto :choice_made
if "!INTERACTIVE!"=="0" (
    echo ERROR: Unknown option "%~1". Use deploy, build or copy.
    exit /b 2
)

REM Ask user what they want to do
echo What would you like to do?
echo   [1] Build and deploy locally
echo   [2] Full build and create executable (publish to GitHub or run locally)
echo   [3] Just copy existing build to AppData\Local
echo.
set /p BUILD_CHOICE="Enter your choice (1-3): "

:choice_made
if /i "!BUILD_CHOICE!"=="3" (
    call :copy_to_appdata
    set RESULT=!ERRORLEVEL!
    if "!INTERACTIVE!"=="1" pause
    exit /b !RESULT!
)

REM ============================================
REM FULL BUILD STARTS HERE
REM ============================================

REM Step 0: Generate version number
echo [0/4] Generating version number...
for /f %%i in ('git rev-parse --short HEAD') do set GIT_HASH=%%i
for /f %%i in ('powershell -command "Get-Date -Format yyyy.MMdd.HHmm"') do set CAL_VER=%%i
set BUILD_VERSION=!CAL_VER!-!GIT_HASH!
echo !BUILD_VERSION!> VERSION
echo Version: !BUILD_VERSION!
echo.

REM Step 1: Build frontend
echo [1/4] Building frontend...
cd frontend
call npm install
call npm run build
if errorlevel 1 (
    echo ERROR: Frontend build failed
    cd ..
    exit /b 1
)
cd ..
echo Frontend built successfully!
echo.

REM Step 2: Install PyInstaller if needed
echo [2/4] Checking PyInstaller...
cd backend
call venv\Scripts\activate
pip install pyinstaller
cd ..
echo.

REM Step 3: Build executable
echo [3/4] Building executable...
call backend\venv\Scripts\activate
pyinstaller --clean --noconfirm listabob.spec
if errorlevel 1 (
    echo ERROR: PyInstaller build failed
    exit /b 1
)
echo.

REM Create data directory in output
mkdir dist\Listabob\data 2>nul

REM Step 4: Create compressed archive
echo [4/4] Creating compressed archive...
if exist dist\Listabob.7z del dist\Listabob.7z
"C:\Program Files\7-Zip\7z.exe" a -t7z -mx=9 -m0=lzma2 -md=64m -mfb=64 -ms=on dist\Listabob.7z dist\Listabob
if errorlevel 1 (
    echo WARNING: 7-Zip compression failed. Archive not created.
) else (
    echo Archive created: dist\Listabob.7z
)
echo.

echo ============================================
echo   Build Complete!
echo ============================================
echo.
echo Output: dist\Listabob\
echo Archive: dist\Listabob.7z
echo.
echo To run: dist\Listabob\Listabob.exe
echo.

if /i "!BUILD_CHOICE!"=="1" (
    call :copy_to_appdata
    set RESULT=!ERRORLEVEL!
    if "!INTERACTIVE!"=="1" pause
    exit /b !RESULT!
)

REM Build only: nothing left to ask
if "!INTERACTIVE!"=="0" exit /b 0

REM Offer to publish to GitHub
echo.
for /f %%i in ('git rev-parse --short HEAD') do set COMMIT_ID=%%i
for /f %%i in ('powershell -command "Get-Date -Format yyyyMMdd"') do set TODAY=%%i
set RELEASE_TAG=preview-!TODAY!-!COMMIT_ID!
echo.
echo Command to run:
echo   gh release create "!RELEASE_TAG!" dist\Listabob.7z
echo.

REM Ask user what to do
echo.
echo Options:
echo   [1] Publish to GitHub
echo   [2] Copy to AppData\Local\Listabob
echo   [3] Both
echo   [4] Skip
echo.
set /p CHOICE="Enter your choice (1-4): "

if /i "!CHOICE!"=="1" (
    echo Publishing to GitHub...
    gh release create "!RELEASE_TAG!" dist\Listabob.7z --title "!RELEASE_TAG! Title" --notes "Here are my release notes."
    if errorlevel 1 (
        echo ERROR: GitHub release failed.
    ) else (
        echo Release created: !RELEASE_TAG!
    )
) else if /i "!CHOICE!"=="2" (
    call :copy_to_appdata
) else if /i "!CHOICE!"=="3" (
    echo Publishing to GitHub...
    gh release create "!RELEASE_TAG!" dist\Listabob.7z --title "!RELEASE_TAG! Title" --notes "Here are my release notes."
    if errorlevel 1 (
        echo ERROR: GitHub release failed.
    ) else (
        echo Release created: !RELEASE_TAG!
    )
    call :copy_to_appdata
) else (
    echo Skipped.
)
echo.
pause
exit /b 0

REM ============================================
REM SUBROUTINE: Copy to AppData
REM ============================================
:copy_to_appdata
echo.
echo ============================================
echo   Copying Listabob to AppData\Local
echo ============================================
echo.
set APPDATA_DIR=%UserProfile%\AppData\Local\Listabob

echo [*] Destination: !APPDATA_DIR!
echo.

REM Check if source exists
if not exist "dist\Listabob" (
    echo ERROR: dist\Listabob folder not found. Please do a full build first.
    exit /b 1
)

REM Check if Listabob is running before we stop it
set WAS_RUNNING=0
tasklist /FI "IMAGENAME eq Listabob.exe" 2>nul | "%SystemRoot%\System32\find.exe" /I "Listabob.exe" >nul
if not errorlevel 1 set WAS_RUNNING=1

if "!WAS_RUNNING!"=="1" (
    echo [1/3] Stopping running Listabob.exe...
    taskkill /IM Listabob.exe /F >nul 2>&1
    REM ping is used as a delay because timeout fails without a keyboard
    ping -n 4 127.0.0.1 >nul
) else (
    echo [1/3] Listabob.exe not running
)
tasklist /FI "IMAGENAME eq Listabob.exe" 2>nul | "%SystemRoot%\System32\find.exe" /I "Listabob.exe" >nul
if not errorlevel 1 (
    echo ERROR: Could not stop Listabob.exe. Nothing was changed.
    exit /b 1
)
echo.

REM Keep a copy of the data and config. The live ones are never moved or deleted.
for /f %%i in ('powershell -NoProfile -command "Get-Date -Format yyyyMMdd_HHmmss"') do set STAMP=%%i
set DEPLOY_BACKUP=!APPDATA_DIR!\deploy_backups\!STAMP!
if exist "!APPDATA_DIR!\data" (
    echo [2/3] Backing up data and config to !DEPLOY_BACKUP!
    robocopy "!APPDATA_DIR!\data" "!DEPLOY_BACKUP!\data" /E /R:3 /W:2 >nul
    if errorlevel 8 (
        echo ERROR: Data backup failed. The new version was not installed.
        call :restart_if_needed
        exit /b 1
    )
    if exist "!APPDATA_DIR!\config.json" (
        copy /Y "!APPDATA_DIR!\config.json" "!DEPLOY_BACKUP!\config.json" >nul
        if errorlevel 1 (
            echo ERROR: Config backup failed. The new version was not installed.
            call :restart_if_needed
            exit /b 1
        )
    )
) else (
    echo [2/3] No existing data to back up
)
echo.

REM Copy the new build, leaving live data and config alone
echo [3/3] Copying files from dist\Listabob...
robocopy "dist\Listabob" "!APPDATA_DIR!" /E /R:3 /W:2 /XD "%CD%\dist\Listabob\data" /XF config.json /NFL /NDL /NJH /NP
if errorlevel 8 (
    echo ERROR: Some files could not be copied. Run this again before using the app.
    exit /b 1
)
echo.

echo ============================================
echo   Copy Complete!
echo ============================================
echo.
echo Installation location: !APPDATA_DIR!
echo Run with: !APPDATA_DIR!\Listabob.exe
echo.

call :restart_if_needed
echo.
exit /b 0

REM ============================================
REM SUBROUTINE: Start the app again if it was running before
REM ============================================
:restart_if_needed
if not "!WAS_RUNNING!"=="1" exit /b 0
echo Restarting Listabob.exe...
start "" /D "!APPDATA_DIR!" "!APPDATA_DIR!\Listabob.exe"
exit /b 0
