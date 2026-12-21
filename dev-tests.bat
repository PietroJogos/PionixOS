@echo off
rem SPDX-License-Identifier: MIT
rem Pionix OS - development tests in the emulator, run from Windows through WSL.
rem
rem   dev-tests.bat             all tests (verify, boot, gui, mem 1G), about 1h30
rem   dev-tests.bat quick       verify + boot raspi3b/raspi4b, about 25 min
rem   dev-tests.bat verify ^| boot ^| gui ^| mem
rem   dev-tests.bat gui C:\path\PionixOS-0.0.4-Alpha-ARM64.img
rem
rem Needs WSL2 with a Linux that has python3, qemu-system-arm and xz-utils
rem (see README.md, "Compilar a partir do codigo-fonte"). Distribution: Ubuntu,
rem or set PIONIX_WSL_DISTRO. The tests boot a temporary copy of the image
rem file and never write to physical disks. The work is done by
rem scripts/dev-tests.sh.
setlocal
if "%PIONIX_WSL_DISTRO%"=="" set "PIONIX_WSL_DISTRO=Ubuntu"

where wsl >nul 2>nul
if errorlevel 1 (
  echo WSL nao encontrado. Instale com: wsl --install -d Ubuntu
  exit /b 1
)

for /f "usebackq delims=" %%p in (`wsl -d %PIONIX_WSL_DISTRO% -e wslpath -a "%~dp0."`) do set "REPO=%%p"
if "%REPO%"=="" (
  echo Nao foi possivel usar a distribuicao WSL "%PIONIX_WSL_DISTRO%".
  exit /b 1
)

set "TEST=%~1"
if "%TEST%"=="" set "TEST=all"
set "IMG="
if not "%~2"=="" for /f "usebackq delims=" %%i in (`wsl -d %PIONIX_WSL_DISTRO% -e wslpath -a "%~f2"`) do set "IMG=%%i"

echo Pionix OS - testes de desenvolvimento (%TEST%) no WSL "%PIONIX_WSL_DISTRO%"
wsl -d %PIONIX_WSL_DISTRO% --cd "%REPO%" -e bash "%REPO%/scripts/dev-tests.sh" %TEST% %IMG%
set "RC=%ERRORLEVEL%"
if /i "%TEST%"=="help" exit /b %RC%
if "%RC%"=="0" (echo Resultado: todos os testes executados passaram.) else (echo Resultado: ha falhas, veja o resumo acima e os logs.)
endlocal & exit /b %RC%
