#!/usr/bin/env python3
"""Copia para diagnostico\\ os setores do WA_MRG onde o jogo guarda os bancos de exibicao
(resultados, historia, Free Duel, opcoes, game over e os 3 primeiros efeitos), para analise."""
import os
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
sys.argv = [sys.argv[0]]
import extrair  # noqa: E402

class A:
    bin = None
    wa = None

# As amostras são trechos locais para comparar com o leitor de bancos. Execute este arquivo
# como comando, pois a leitura e a gravação acontecem assim que o módulo é carregado.
wa = extrair.ler_wa(A())
saida = os.path.join(AQUI, "diagnostico")
os.makedirs(saida, exist_ok=True)
setores = {"resultados": 0xEE6000, "historia": 0xFEC000, "freeduel": 0xF54800, "opcoes": 0x109B000,
           "gameover": 0x10C4000}
# A tabela dos efeitos usa setores. Multiplique pelo tamanho útil do setor antes de aplicar
# o deslocamento ao conteúdo de WA_MRG já extraído por ler_wa().
for i in range(3):
    setores[f"efeito{i}"] = (15182 + i * 50 + 49) * 2048
for nome, o in setores.items():
    with open(os.path.join(saida, f"{nome}_{o:x}.bin"), "wb") as f:
        f.write(wa[o:o + 0x800])
pacotes = {"pac_freeduel": (0xF44000, 0xF55000), "pac_gameover": (0x10AB800, 0x10C4800),
           "pac_opcoes": (0x108A800, 0x109B800), "pac_historia": (0xFD3800, 0xFEC800)}
for nome, (a, b) in pacotes.items():
    with open(os.path.join(saida, f"{nome}_{a:x}.bin"), "wb") as f:
        f.write(wa[a:b])
for modo, (stride, primeiro) in enumerate(((0x21, 0), (0x51, 0x672), (0x71, 0x13BC))):
    o = (0x21D5 + primeiro + 5 * stride) * 2048
    with open(os.path.join(saida, f"cena_m{modo}-05_{o:x}.bin"), "wb") as f:
        f.write(wa[o:o + stride * 2048])
slus = extrair.ler_slus(A())
if slus:
    with open(os.path.join(saida, "slus_cauda_19c800.bin"), "wb") as f:
        f.write(slus[0x19C800:0x19C800 + 0x4000])
    # O endereço das tabelas é um endereço em memória. Para ler no arquivo, desconte a base de
    # carga e recoloque o cabeçalho do executável.
    a = 0x80090800 - 0x80010000 + 0x800
    with open(os.path.join(saida, "slus_tabelas_80090800.bin"), "wb") as f:
        f.write(slus[a:a + 0x1000])
    print("executavel: ok")
else:
    print("executavel: NAO achei")
print(f"Pronto: {len(setores)} setores em {saida}")
