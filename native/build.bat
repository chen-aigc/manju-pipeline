@echo off
rem Build the native tools (fingerprint + vectordb) with MinGW g++.
rem
rem Why this copies sources to %TEMP% first:
rem   cmd.exe passes the working paths in the OEM code page (GBK here), but g++ expects
rem   UTF-8. Building directly from a Chinese repo path fails with "cannot open output
rem   file ...". Building in an ASCII temp dir and copying the binaries back avoids that.
rem Keep this file ASCII-only: cmd misparses UTF-8 Chinese in .bat files.
setlocal
set "SRCDIR=%~dp0"
set "OUTDIR=%~dp0bin"
set "BUILD=%TEMP%\manju-native-build"
if not exist "%OUTDIR%" mkdir "%OUTDIR%"
if exist "%BUILD%" rmdir /s /q "%BUILD%"
mkdir "%BUILD%\fingerprint" "%BUILD%\vectordb"
copy /y "%SRCDIR%fingerprint\fp.cpp" "%BUILD%\fingerprint\fp.cpp" >nul
copy /y "%SRCDIR%vectordb\vdb.cpp" "%BUILD%\vectordb\vdb.cpp" >nul
pushd "%BUILD%"
g++ -std=c++17 -O2 -Wall -Wextra -static -o fingerprint.exe fingerprint\fp.cpp
if errorlevel 1 (
  popd
  echo [build] fingerprint failed
  exit /b 1
)
g++ -std=c++17 -O2 -Wall -Wextra -static -o vdb.exe vectordb\vdb.cpp
if errorlevel 1 (
  popd
  echo [build] vectordb failed
  exit /b 1
)
popd
copy /y "%BUILD%\fingerprint.exe" "%OUTDIR%\fingerprint.exe" >nul
copy /y "%BUILD%\vdb.exe" "%OUTDIR%\vdb.exe" >nul
echo [build] ok: %OUTDIR%\fingerprint.exe, %OUTDIR%\vdb.exe
exit /b 0
