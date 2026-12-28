#!/usr/bin/env python3
"""Abre o jogo sozinho (sem janela), passa por todas as telas e grava cada uma
montada do jeito que o jogo monta: tela completa, camadas, cada sprite e o
mapa de qual pixel veio de qual sprite. E o mesmo que apertar TRIANGULO no
inspetor em cada tela, so que automatico.

  - usa o controle do proprio projeto (tools/pc/yfm_control.py) para pular
    para cada tela pelo menu de debug do jogo e mexer nos menus;
  - roda o jogo com uma pasta de mods so com o inspetor-texturas, com a
    opcao "captura automatica" ligada: cada montagem de tela nova e gravada
    quando fica parada meio segundo;
  - nada do seu jogo muda: saves, opcoes e mods ficam numa pasta propria.

As capturas vao para capturas\\tela_<tela>_NN\\. Depois rode o montar.bat:
ele prepara cada uma em telas\\ (TELA_COMPLETA e CAMADA_NN) e, quando voce
edita e salva, separa de volta em sprites e instala.

Uso: capturar.py [--so duel,library,...] [--oponentes 39] [--janela]
"""
from __future__ import annotations

import argparse
import os
import shutil
import sys
import time

AQUI = os.path.dirname(os.path.abspath(__file__))
import comum
REPO = comum.REPO
CAPTURAS = os.path.join(AQUI, "capturas")
# As ferramentas do port são dependências de leitura. Evite criar arquivos de bytecode na
# árvore do jogo ao importar o controle usado nas capturas.
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(REPO, "tools", "pc"))

# As telas que o menu de debug alcanca (Game.goto) e o que fazer em cada uma.
PASSEIO = ["down", "down", "right", "cross", "down", "cross", "circle", "up", "right", "cross", "circle",
           "circle", "left", "triangle", "circle", "start", "circle"]
TELAS = ["title", "debug", "free_duel", "build_deck", "library", "password", "map", "options", "credits"]


def novas(pasta: str, antes: set[str]) -> list[str]:
    if not os.path.isdir(pasta):
        return []
    return sorted(n for n in os.listdir(pasta) if n.startswith("tela_") and n not in antes
                  and os.path.exists(os.path.join(pasta, n, "lista.txt")))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--so", help="so estas telas (virgulas): " + ",".join(TELAS + ["duel"]))
    ap.add_argument("--oponentes", type=int, default=39, help="duelos contra os oponentes 1..N (cada um tem seu campo)")
    ap.add_argument("--janela", action="store_true", help="mostrar a janela do jogo enquanto captura")
    args = ap.parse_args()
    try:
        from yfm_control import Game, ControlError
    except ImportError as e:
        sys.exit(f"Nao achei tools/pc/yfm_control.py do projeto ({e}). Confira a variavel YFM_SOURCE.")

    exe = os.path.join(REPO, "tmp", "pc", "game32", "memories-pc.exe" if os.name == "nt" else "memories-pc")
    if not os.path.isfile(exe):
        sys.exit("O jogo ainda nao foi compilado: rode o play.bat uma vez.")
    insp = os.path.join(REPO, "mods", "inspetor-texturas")
    if not os.path.isfile(os.path.join(insp, "mod.json")):
        sys.exit("Falta o mod inspetor-texturas em mods\\.")

    # Apenas _jogo é descartável. Copie o inspetor para uma sessão isolada e mantenha o destino
    # das capturas que já foram aprovadas fora dessa árvore temporária.
    trabalho = os.path.join(CAPTURAS, "_jogo")
    if os.path.isdir(trabalho):
        shutil.rmtree(trabalho, ignore_errors=True)
    mods = os.path.join(trabalho, "mods")
    shutil.copytree(insp, os.path.join(mods, "inspetor-texturas"))
    dados = os.path.join(trabalho, "run", "user", "mod-data", "inspetor-texturas")
    os.makedirs(CAPTURAS, exist_ok=True)

    so = set(args.so.split(",")) if args.so else None
    alvos = [t for t in TELAS if not so or t in so]
    duelos = [] if so and "duel" not in so else list(range(1, args.oponentes + 1))
    settings = {"mod.inspetor-texturas": 1, "mod.inspetor-texturas.auto_tela": 1,
                "mod.inspetor-texturas.ativo": 0}
    total = 0
    t0 = time.time()

    # Só mova as telas concluídas durante esta visita. Uma pasta sem lista.txt ainda pode estar
    # sendo gravada pelo inspetor.
    def guardar(rotulo: str, antes: set[str]) -> int:
        nonlocal total
        feitas = novas(dados, antes)
        for k, n in enumerate(feitas, 1):
            destino = os.path.join(CAPTURAS, f"tela_{rotulo}_{k:02d}")
            if os.path.exists(destino):
                destino += time.strftime("_%H%M%S")
            shutil.move(os.path.join(dados, n), destino)
        total += len(feitas)
        return len(feitas)

    print("Abrindo o jogo (sem janela)..." if not args.janela else "Abrindo o jogo...")
    with Game(out=os.path.join(trabalho, "run"), settings=settings, mods_dir=mods, headless=not args.janela,
              timeout=120) as jogo:
        jogo.step(240)

        # Deixe o jogo avançar depois de cada transição. O inspetor precisa observar a tela estável
        # antes de concluir a captura, mesmo que a navegação já tenha terminado.
        def visitar(rotulo, entrar, mexer=True):
            antes = set(os.listdir(dados)) if os.path.isdir(dados) else set()
            try:
                entrar()
                jogo.step(120)
                if mexer:
                    for tecla in PASSEIO:
                        jogo.press(tecla, hold=6, after=40)
                jogo.step(60)
            except (TimeoutError, ControlError, OSError) as e:
                print(f"  {rotulo}: parou ({e})")
            n = guardar(rotulo, antes)
            print(f"  {rotulo}: {n} tela(s) gravada(s)   [{time.time() - t0:.0f}s]")

        for alvo in alvos:
            visitar(alvo, lambda alvo=alvo: jogo.goto(alvo))
        for op in duelos:
            # Os duelos usam a sequência própria de entrada em campo. O passeio pelos menus interferiria
            # nas ações de cartas, por isso esta visita desativa o envio das teclas genéricas.
            def duelo(op=op):
                jogo.goto("duel", opponent=op)
                jogo.step(60)
                jogo.duel_ready()   # passa a tela do deck e espera a mao
                jogo.step(60)
                try:
                    jogo.play_card(0, face_up=True)
                    jogo.step(120)
                    jogo.end_turn()
                except (TimeoutError, ControlError) as e:
                    print(f"    (o duelo nao andou: {e})")
            visitar(f"duelo{op:02d}", duelo, mexer=False)

    print()
    print(f"Pronto em {time.time() - t0:.0f}s: {total} tela(s) em {CAPTURAS}")
    print("Agora rode o montar.bat: as telas aparecem em telas\\ com TELA_COMPLETA e CAMADA_NN.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
