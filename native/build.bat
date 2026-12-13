@echo off
rem Build the native fingerprint tool with MinGW g++.
rem
rem Why this copies sources to %TEMP% first:
rem   cmd.exe passes the working paths in the OEM code page (GBK here), but g++ expects
rem   UTF-8. Building directly from a Chinese repo path fails with "cannot open output
rem   file ...". Building in an ASCII temp dir and copying the binary back avoids that.
rem Keep this file ASCII-only: cmd misparses UTF-8 Chinese in .bat files.
setlocal
set "SRC=%~dp0fingerprint\fp.cpp"
set "OUTDIR=%~dp0bin"
set "BUILD=%TEMP%\manju-native-build"
if not exist "%OUTDIR%" mkdir "%OUTDIR%"
if exist "%BUILD%" rmdir /s /q "%BUILD%"
mkdir "%BUILD%"
copy /y "%SRC%" "%BUILD%\fp.cpp" >nul
pushd "%BUILD%"
g++ -std=c++17 -O2 -Wall -Wextra -static -o fingerprint.exe fp.cpp
set RC=%ERRORLEVEL%
popd
if not "%RC%"=="0" (
  echo [build] failed
  exit /b 1
)
copy /y "%BUILD%\fingerprint.exe" "%OUTDIR%\fingerprint.exe" >nul
echo [build] ok: %OUTDIR%\fingerprint.exe
exit /b 0
