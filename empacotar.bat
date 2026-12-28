@echo off
rem A montagem le os objetos e texturas locais. Verifique os avisos antes de usar o ZIP.
title Empacotar
cd /d "%~dp0"
set PY=python
python -c "import sys" >nul 2>&1 || set "PY=py"
%PY% "%~dp0empacotar.py"
pause
