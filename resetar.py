#!/usr/bin/env python3
"""Zera as capturas automaticas: as pastas auto_* do inspetor, a lista
auto_vistas.txt (para ele gravar tudo de novo) e as copias em telas\\.
Nada e apagado de vez: vai tudo para _antigo\\reset_<data>\\ (apague de la
quando quiser). As suas capturas manuais (tela_*, TRIANGULO) nao sao tocadas.
Feche o jogo e o montar.bat antes."""
import os
import shutil
import sys
import time

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
from montar_telas import dados_do_jogo  # noqa: E402

# A operação começa no carregamento do módulo. Feche o vigia e o jogo para que nenhum arquivo
# mude enquanto os dados do inspetor e as cópias editáveis são movidos para o mesmo backup.
guarda = os.path.join(AQUI, "_antigo", time.strftime("reset_%Y%m%d_%H%M%S"))
os.makedirs(guarda, exist_ok=True)
jogo = dados_do_jogo()
n = 0
# Aplique o filtro somente aos dados do inspetor. A pasta local telas é movida por inteiro
# abaixo para que o vigia possa reconstituí-la a partir das novas capturas.
for nome in sorted(os.listdir(jogo)):
    if nome.startswith("auto_"):
        shutil.move(os.path.join(jogo, nome), os.path.join(guarda, nome))
        n += 1
telas = os.path.join(AQUI, "telas")
if os.path.isdir(telas):
    shutil.move(telas, os.path.join(guarda, "telas"))
print(f"{n} captura(s) automatica(s) e a pasta telas movidas para:\n  {guarda}")
print("Na proxima vez que voce jogar, ele grava todas as telas de novo.")
