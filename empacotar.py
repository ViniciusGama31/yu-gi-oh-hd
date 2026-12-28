#!/usr/bin/env python3
"""Monta a pasta do mod para mandar a um jogador: so o que o jogo usa, mais o codigo-fonte
para quem quiser compilar. Nada de editor, extrator, imagens originais ou copias do disco.

Gera, ao lado deste arquivo:
  _pacote\\yu-gi-oh-hd\\      a pasta pronta (e so colocar na pasta de mods do jogo)
  _pacote\\yu-gi-oh-hd.zip    a mesma coisa num .zip (serve no Mods > Import mod... do jogo)

Confere tambem se cada arquivo que o manifest.json e o personagens.txt pedem foi copiado
(inclusive os que comecam com ponto, que alguns programas deixam para tras).

Uso: empacotar.bat
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import zipfile

AQUI = os.path.dirname(os.path.abspath(__file__))
SAIDA = os.path.join(AQUI, "_pacote")
PASTA = os.path.join(SAIDA, "yu-gi-oh-hd")
TEX = os.path.join(AQUI, "textures")

# O pacote lê os objetos disponíveis na raiz. compilar.py escreve em build por plataforma,
# então confira as versões aqui antes de montar a distribuição de trabalho.
CODIGO = ["yu-gi-oh-hd.o", "yu-gi-oh-hd.x86_64-windows.o", "yu-gi-oh-hd.aarch64-translated.o"]
FONTE = ["personagens_hd.c", "abertura.c", "pl_mpeg.h", "LICENSE", "LICENSE-Re-Decomp.txt"]
FORA_DE_TEXTURES = {"_editor"}                 # pastas de textures que o jogo nao usa
ARQUIVOS_FORA = {os.path.join("videos", "MOVIE.mp4")}   # o jogo toca os .txt

LEIAME = """Sprites do WA_MRG (autor: PauloH-Gudang)
==========================================

INSTALAR
  Coloque a pasta "yu-gi-oh-hd" na pasta de mods do jogo e ative em Game > Mods.
  (Ou use Game > Mods > Import mod... com o yu-gi-oh-hd.zip.)
  Feito para o disco americano: Yu-Gi-Oh! Forbidden Memories (USA), SLUS-01411.

O QUE TEM
  mod.json                     a configuracao do mod
  textures\\                    as imagens (pacote de texturas)
  textures\\personagens_inteiros os personagens das conversas, desenhados inteiros pelo codigo
  textures\\videos              a abertura (lida pelo codigo)
  yu-gi-oh-hd*.o                o codigo ja compilado (personagens inteiros e abertura)
  fonte\\                       o codigo-fonte desse .o

COMPILAR (opcional)
  Consulte o projeto https://github.com/ViniciusGama31/yu-gi-oh-hd
  Use compilar.py com a pasta sdk do jogo. Consulte o README do repositorio.
  pl_mpeg.h e de Dominic Szablewski (licenca MIT, no proprio arquivo).
"""


def copiar(de: str, para: str) -> None:
    os.makedirs(os.path.dirname(para), exist_ok=True)
    shutil.copy2(de, para)


# A saída é recriada a cada execução. Mantenha novas edições na árvore de trabalho e guarde
# pacotes anteriores que precisem sobreviver à próxima montagem em outro diretório.
def main() -> int:
    if not os.path.isfile(os.path.join(TEX, "manifest.json")):
        sys.exit("Nao achei textures\\manifest.json: rode o montar.bat primeiro.")
    if os.path.isdir(PASTA):
        shutil.rmtree(PASTA)
    os.makedirs(PASTA)

    # mod.json, codigo compilado e fonte
    copiar(os.path.join(AQUI, "mod.json"), os.path.join(PASTA, "mod.json"))
    for a in CODIGO:
        if os.path.isfile(os.path.join(AQUI, a)):
            copiar(os.path.join(AQUI, a), os.path.join(PASTA, a))
    for a in FONTE:
        if os.path.isfile(os.path.join(AQUI, a)):
            copiar(os.path.join(AQUI, a), os.path.join(PASTA, "fonte", a))
    with open(os.path.join(PASTA, "LEIA-ME.txt"), "w", encoding="utf-8") as f:
        f.write(LEIAME)

    # textures, sem o que o jogo nao usa
    n = 0
    for raiz, dirs, arqs in os.walk(TEX):
        rel_raiz = os.path.relpath(raiz, TEX)
        if rel_raiz.split(os.sep)[0] in FORA_DE_TEXTURES:
            continue
        for a in arqs:
            rel = os.path.normpath(os.path.join(rel_raiz, a))
            if rel in ARQUIVOS_FORA or a.endswith((".tmp", ".tmp.png")):
                continue
            copiar(os.path.join(raiz, a), os.path.join(PASTA, "textures", rel))
            n += 1

    # O port resolve os caminhos do manifesto a partir de textures. O hook de personagens lê
    # outro índice e resolve seus caminhos a partir da raiz do mod.
    # conferencia: tudo o que o jogo vai pedir esta na pasta?
    faltando = []
    with open(os.path.join(TEX, "manifest.json"), encoding="utf-8") as f:
        manifest = json.load(f)
    pedidos = {e["file"] for e in manifest if "file" in e}
    for p in sorted(pedidos):
        if not os.path.isfile(os.path.join(PASTA, "textures", *p.split("/"))):
            faltando.append(p)
    txt = os.path.join(PASTA, "textures", "personagens_inteiros", "personagens.txt")
    if os.path.isfile(txt):
        for linha in open(txt, encoding="utf-8"):
            c = linha.split(None, 9)
            if linha.startswith("#") or len(c) < 10:
                continue
            if not os.path.isfile(os.path.join(PASTA, *c[9].strip().split("/"))):
                faltando.append(c[9].strip())
    if os.path.isfile(os.path.join(TEX, "videos", "MOVIE.video.txt")):
        for a in ("MOVIE.video.txt", "MOVIE.audio.txt"):
            if not os.path.isfile(os.path.join(PASTA, "textures", "videos", a)):
                faltando.append("videos/" + a)

    # nomes com ponto no comeco: o jogo novo nao le (rode o montar.bat, que renomeia)
    com_ponto = [os.path.relpath(os.path.join(r, a), PASTA) for r, _, aa in os.walk(PASTA) for a in aa if a.startswith(".")]
    if com_ponto:
        faltando += [f"{p}  (nome comeca com ponto: rode o montar.bat de novo)" for p in com_ponto]

    # proibidos: nada do disco nem originais
    proibidos = [os.path.relpath(os.path.join(r, a), PASTA) for r, _, aa in os.walk(PASTA) for a in aa
                 if a.upper().endswith((".MRG", ".STR", ".BIN", ".MP4")) or "originais" in r]

    # O diretório superior do ZIP determina onde o importador encontra mod.json. Conserve esse
    # prefixo mesmo ao produzir o pacote em uma pasta de trabalho diferente.
    # o .zip (zipfile leva tambem os arquivos que comecam com ponto)
    zip_caminho = os.path.join(SAIDA, "yu-gi-oh-hd.zip")
    if os.path.isfile(zip_caminho):
        os.remove(zip_caminho)
    with zipfile.ZipFile(zip_caminho, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for raiz, _, arqs in os.walk(PASTA):
            for a in arqs:
                c = os.path.join(raiz, a)
                z.write(c, os.path.relpath(c, SAIDA))

    tam = sum(os.path.getsize(os.path.join(r, a)) for r, _, aa in os.walk(PASTA) for a in aa)
    print()
    print(f"Pasta pronta: {PASTA}")
    print(f"  {n} arquivo(s) de textura, {len(pedidos)} pedidos pelo manifest, {tam / 1e6:.1f} MB")
    print(f"Zip pronto:   {zip_caminho}  ({os.path.getsize(zip_caminho) / 1e6:.1f} MB)")
    # O ZIP já foi escrito quando estas verificações são relatadas. Confira as mensagens e o
    # código de saída antes de considerá-lo utilizável.
    if not any(os.path.isfile(os.path.join(PASTA, a)) for a in CODIGO):
        print("ATENCAO: nenhum .o de codigo: os personagens inteiros e a abertura nao vao funcionar.")
    if faltando:
        print(f"ATENCAO: {len(faltando)} arquivo(s) pedido(s) nao estao no pacote:")
        for p in faltando[:20]:
            print("   ", p)
        return 1
    if proibidos:
        print("ATENCAO: arquivos do disco no pacote (tire antes de mandar):")
        for p in proibidos:
            print("   ", p)
        return 1
    print("Conferido: tudo o que o jogo pede esta no pacote, e nada do disco foi junto.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
