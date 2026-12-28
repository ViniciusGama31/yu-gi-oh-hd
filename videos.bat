@echo off
rem O script preserva o MP4 de trabalho por padrao. Use --refazer apenas para renovar a copia.
title videos
cd /d "%~dp0"
set PY=python
python -c "import sys" >nul 2>&1 || set "PY=py"
"%PY%" "%~dp0videos.py" %*
pause
