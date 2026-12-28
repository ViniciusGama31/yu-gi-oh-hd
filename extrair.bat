@echo off
title extrair
cd /d "%~dp0"
set PY=python
python -c "import sys" >nul 2>&1 || set "PY=py"
"%PY%" "%~dp0extrair.py" %*
pause
