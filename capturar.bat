@echo off
rem Encaminhe os filtros de telas e oponentes para a sessao de captura isolada do inspetor.
title capturar
cd /d "%~dp0"
set PY=python
python -c "import sys" >nul 2>&1 || set "PY=py"
"%PY%" "%~dp0capturar.py" %*
pause
