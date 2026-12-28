@echo off
rem Passe os argumentos ao extrator. A opcao --refazer pode substituir edicoes existentes.
title extrair
cd /d "%~dp0"
set PY=python
python -c "import sys" >nul 2>&1 || set "PY=py"
"%PY%" "%~dp0extrair.py" %*
pause
