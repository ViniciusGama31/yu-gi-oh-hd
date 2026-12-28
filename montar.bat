@echo off
title montar
cd /d "%~dp0"
set PY=python
python -c "import sys" >nul 2>&1 || set "PY=py"
start "montar telas" "%PY%" "%~dp0montar_telas.py"
"%PY%" "%~dp0montar.py" %*
pause
