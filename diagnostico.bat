@echo off
rem As amostras geradas pelo script sao dados locais do disco e devem ficar fora da distribuicao.
cd /d "%~dp0"
set PY=python
python -c "import sys" >nul 2>&1 || set "PY=py"
"%PY%" "%~dp0diagnostico.py"
pause
