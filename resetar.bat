@echo off
rem Feche o jogo e os vigias antes de arquivar as capturas automaticas e a pasta de telas.
title resetar
cd /d "%~dp0"
set PY=python
python -c "import sys" >nul 2>&1 || set "PY=py"
"%PY%" "%~dp0resetar.py"
pause
