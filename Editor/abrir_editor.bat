@echo off
rem Inicie pelo diretorio do editor para localizar servidor.py e as ferramentas Python disponiveis.
title Editor de Texturas
cd /d "%~dp0"
set PY=python
python -c "import sys" >nul 2>&1 || set "PY=py"
%PY% -c "import sys" >nul 2>&1 || set "PY=%~dp0..\..\..\tmp\pc\tools\python\python.exe"
if not exist "%PY%" if not "%PY%"=="python" if not "%PY%"=="py" set "PY=%~dp0..\..\..\..\tools\python\python.exe"
"%PY%" "%~dp0servidor.py"
if errorlevel 1 echo.
if errorlevel 1 echo Precisa do Python 3 instalado (python.org).
pause
