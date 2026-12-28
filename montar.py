#!/usr/bin/env python3
"""Monta a textura a cada edicao.

Fica vigiando inteiras\\ e recortadas\\. Quando voce salva uma imagem (inteira
ou um sprite recortado), ele:
  - descobre de qual imagem inteira ela faz parte;
  - monta essa imagem: a inteira (a sua, se voce editou; se nao, a original)
    e por cima cada sprite que voce editou, no lugar de onde ele saiu;
  - grava em textures\\ com a entrada no manifest.json, que o jogo le.

Pode editar em alta resolucao (2x, 4x...): o tamanho da sua imagem dividido
pelo original da a escala, e as partes que voce nao mexeu sao so ampliadas
(pixel por pixel, sem mudar cor nenhuma). Nada que voce nao editou muda.
Voltou a imagem ao original? Ela sai do pacote.

Uso: montar.py            vigia (Ctrl+C para sair)
     montar.py --uma-vez  monta tudo uma vez e sai
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comum  # noqa: E402

comum.precisa("numpy", "PIL")
from PIL import Image  # noqa: E402

MANIFEST = os.path.join(comum.TEXTURAS, "manifest.json")
ORIGINAIS = comum.ORIGINAIS


# O índice guarda o hash da imagem original. Listar apenas as fontes alteradas também
# permite retirar uma substituição quando o usuário restaura todos os arquivos de origem.
def editados(reg: dict, rel: str) -> tuple[str | None, list[dict]]:
    inteira = comum.editavel(rel)
    mexeu = None
    if os.path.isfile(inteira) and comum.hash_rapido(inteira) != reg["hash"]:
        mexeu = inteira
    sprites = []
    for s in reg["sprites"]:
        c = os.path.join(comum.RECORTADAS, s["arquivo"])
        if os.path.isfile(c) and comum.hash_rapido(c) != s["hash"]:
            sprites.append(s)
    return mexeu, sprites


def montagens_editadas(lista: list) -> list:
    """Das imagens montadas que usam esta camada, as que voce editou: (imagem, registro, pedaco)."""
    out = []
    for nome, mreg, parte in lista:
        c = os.path.join(comum.INTEIRAS, nome)
        if os.path.isfile(c) and comum.hash_rapido(c) != mreg["hash"]:
            out.append((c, mreg, parte))
    return out


def renomear_pontos(texturas: str) -> int:
    """Todo arquivo ou pasta dentro de textures com nome comecando com ponto perde o ponto (o jogo novo pula os com
    ponto). So renomeia: o conteudo, editado ou nao, fica igual. 
    Acerta o manifest.json, o mapa do editor e a copia guardada pelo editor."""
    import json as _json
    import shutil as _sh

    def novo(rel: str) -> str:
        return "/".join(tirar(p) for p in rel.replace("\\", "/").split("/"))

    def tirar(p: str) -> str:     # ".leitura_x" -> "leitura_x" (e o "_leitura_x" de uma versao anterior tambem)
        p = p.lstrip(".")
        return p[1:] if p.startswith("_leitura") else p

    n = 0
    for raiz, dirs, arqs in os.walk(texturas, topdown=False):
        for a in arqs:
            if tirar(a) != a and tirar(a):
                de, para = os.path.join(raiz, a), os.path.join(raiz, tirar(a))
                try:
                    if a.startswith("_") and os.path.exists(para):
                        os.remove(de)          # copia antiga com "_": a sem ponto ja esta la
                    elif a.startswith("_") and os.path.exists(os.path.join(raiz, "." + a[1:])):
                        os.remove(de)          # o com ponto (o editado) vai ocupar o lugar
                    else:
                        os.replace(de, para)
                    n += 1
                except OSError as e:
                    print(f"  nao consegui renomear {de}: {e}")
        for d in dirs:
            if d.startswith(".") and tirar(d):
                de, para = os.path.join(raiz, d), os.path.join(raiz, tirar(d))
                try:
                    if os.path.isdir(para):      # junta com a que ja existe
                        for r2, _, aa in os.walk(de):
                            for a in aa:
                                alvo = os.path.join(para, os.path.relpath(os.path.join(r2, a), de))
                                os.makedirs(os.path.dirname(alvo), exist_ok=True)
                                os.replace(os.path.join(r2, a), alvo)
                        _sh.rmtree(de, ignore_errors=True)
                    else:
                        os.replace(de, para)
                    n += 1
                except OSError as e:
                    print(f"  nao consegui renomear {de}: {e}")

    man = os.path.join(texturas, "manifest.json")
    try:
        with open(man, encoding="utf-8-sig") as f:
            lista = _json.load(f)
        mudou = False
        for e in lista:
            f_ = e.get("file", "")
            if f_ and novo(f_) != f_:
                e["file"] = novo(f_)
                mudou = True
        if mudou:
            with open(man + ".tmp", "w", encoding="utf-8") as f:
                _json.dump(lista, f, ensure_ascii=False, indent=1)
            os.replace(man + ".tmp", man)
            n += 1
    except (OSError, ValueError):
        pass
    mapa = os.path.join(texturas, "_editor", "mapa.json")   # o editor do jogador
    try:
        with open(mapa, encoding="utf-8") as f:
            m = _json.load(f)
        for c in m.get("camadas", {}).values():
            for col in c.get("colunas", []):
                col["arquivo"] = novo(col["arquivo"])
        for s in m.get("soltas", []):
            s["arquivo"] = novo(s["arquivo"])
        with open(mapa, "w", encoding="utf-8") as f:
            _json.dump(m, f, ensure_ascii=False, separators=(",", ":"))
    except (OSError, ValueError):
        pass
    if n:
        print(f"  {n} nome(s) com ponto no comeco acertados (sem ponto no comeco) (manifest acertado)")
    return n


def arquivo_no_pacote(rel: str, k: int | None) -> str:
    """O nome do PNG no pacote. Nenhuma parte do caminho pode comecar com ponto: o jogo novo (e muitos
    programas de copiar e zipar) pula esses arquivos ("images could not be read")."""
    partes = rel.split("/")
    partes = [p.lstrip(".") for p in partes]
    nome = "/".join(partes)
    return nome if k is None else f"{nome[:-4]}-c{k}.png"


# A geometria do índice é expressa em pixels originais. Normalize a imagem antes de calcular
# a escala comum dos vários recortes que podem contribuir para uma única textura.
def normalizar(im, w: int, h: int):
    """Uma edicao em escala quebrada (ex.: 1259x658 sobre 320x168, ou proporcao um pouco diferente): vira o
    multiplo inteiro mais proximo do original (3x, 4x...), para os pedacos caberem certinho."""
    e = max(1, round(im.width / w))
    if im.size != (w * e, h * e):
        im = im.resize((w * e, h * e), Image.LANCZOS)
    return im


# O jogo desenha estes glifos com tinta subtrativa e Texto HD. A troca
# adicional mistura as bordas originais com as letras. Edições pessoais
# continuam tendo prioridade sobre esta lista de versões automáticas.
_GLIFOS_NATIVOS = {
    "digit_0.png": "bfb0e16c5436e46ca027538234c4397004e8bbfc",
    "digit_1.png": "99d8dce8fb0a29ad976852456367d370e4030570",
    "digit_2.png": "c75717ac8c8c2f89ab9b8100c16738d88abc8213",
    "digit_3.png": "bb39eb522067df337ad0a16dda1ec78e827fd9a6",
    "digit_4.png": "c34ce39ee29ad242e2c0d1405a8fde1a75238ab6",
    "digit_5.png": "29fb3ce2fee1cabc497da53bc17be3ded861acc8",
    "digit_6.png": "2fcedcd308238036ec8755b462cab0ff7e9328bf",
    "digit_7.png": "247cf94a9d2550138e0d1b7f9608e190fc10f2ce",
    "digit_8.png": "3bf7a827b47ffc0734f2a9e1ce899443860aebfd",
    "digit_9.png": "6c37e4d48629a9c743fd9c651862758c4ca59442",
    "label_atk.png": "4a3a56893e268aadf91ce7fa02ecc87e97bc415f",
    "label_def.png": "de8f636f376781c1a043c7de6f3bc162e0edc3ae"
}


def tinta_atributo(im, simples=False):
    """O anel dos atributos usa subtração (índices 8 e 9 da paleta do disco).
    Codificar só essa borda como sombra. Manter a cobertura e o interior HD.
    """
    import numpy as np
    linhas = [0x3c0, 0xc30, 0x1008, 0x2004, 0x4002, 0x4002, 0x8001, 0x8001]
    if simples:  # magia e armadilha
        linhas[0], linhas[6] = 0x180, 0
    y = np.arange(im.height) * 16 // im.height
    x = np.arange(im.width) * 16 // im.width
    borda = ((np.array(linhas + linhas[::-1])[y, None] >> x) & 1).astype(bool)
    rgba = np.array(im.convert("RGBA"))
    # Sobre molduras de cores diferentes, a sombra externa deve ser escura.
    # Transição entre o interior opaco e o anel subtrativo.
    dy = (np.arange(im.height) + .5) * 16 / im.height - 8
    dx = (np.arange(im.width) + .5) * 16 / im.width - 8
    raio = np.hypot(dy[:, None], dx)
    rgba[:, :, :3] = np.rint(rgba[:, :, :3] * np.clip((6.9 - raio) / .8, 0, 1)[:, :, None])
    rgba[borda, :3] = 255
    return Image.fromarray(rgba)


def faixas_hd(arq, e):
    """Retângulos com paletas independentes devem ter os mesmos limites na VRAM."""
    if arq.startswith("sheets/complementos/alfabeto/grade-controle-"):
        return [("", 0, 0, e["width"], 16)]
    if arq.startswith("sheets/complementos/alfabeto/grade-8-") and e["width"] > 8:
        return [(f"-letra-{x}", x, 0, 8, 12) for x in range(0, e["width"], 8)]
    if arq.startswith("sheets/complementos/attributes/"):
        return [("", 0, 0, 16, 16)]
    if e["rows"] != 256 or e.get("stride") != 64 or e["words"] != 64:
        return []
    delta = e.get("clut_offset", 0) - e["offset"] if e.get("clut_offset") else 0
    if e["offset"] == 0xb48000 and e.get("clut_offset") == 0xb61080 and arq.startswith("sheets/boot/"):
        letras = [(8,24), (24,60), (32,60), (40,48), (40,60), (48,36),
                  (64,48), (72,48), (72,60), (96,0), (96,48)]
        return [(f"-letra-{x}-{y}", x, y, 8, 12) for x,y in letras]
    if arq.startswith("sheets/duel/") and "-p0/" in arq and arq.endswith("-c2.png") and e["bpp"] == 8:
        # O verso grande usa as primeiras 64 linhas. As seis paletas
        # das miniaturas compartilham apenas a faixa a partir da 128.
        partes = [("", 0, 128, 128, 60)]
        if delta == 0x10200:
            partes += [("-numeros", 0, 80, 128, 16), ("-icones", 0, 112, 128, 16)]
            partes += [(f"-tipo-{j}", 32*j, 96, 32, 16) for j in range(4)]
        return partes
    if arq.startswith("sheets/duel/") and "-p12/" in arq and arq.endswith("-c0.png") and delta in (0x7f20, 0x7f40, 0x7f60, 0x7f80):
        y = 52 * ((delta - 0x7f00) // 32)
        return [("", 0, y, 256, min(52, 256-y))]
    if arq.startswith("sheets/deck/a/") and e["offset"] == 0x10dc800 and e["clut_offset"] in (0x10ea620, 0x10ea640):
        return [("", (delta - 0xde00) // 2, 128, 16, 16)]
    if arq.startswith("sheets/results/a/") and e["offset"] == 0xedd800 and e["clut_offset"] in (0xee5a00, 0xee5a20):
        # Mesmos limites dos caracteres de vitória no banco de efeitos.
        letras = [(0,0,40), (40,0,40), (80,0,40), (192,0,40)]
        if e["clut_offset"] == 0xee5a00:
            letras += [(128,0,24), (0,48,48), (48,48,16), (64,48,40), (104,48,16)]
        else:
            letras += [(152,0,40), (128,48,40), (168,48,40), (208,48,40)]
        return [(f"-{x}-{y}", x, y, w, 48) for x,y,w in letras]
    return []


def salvar_faixas(arq, rel, entrada, coluna, escala, gravar=True):
    saida = []
    for nome, x, y, w, h in faixas_hd(arq, entrada):
        arquivo = arq[:-4] + nome + ".png"
        por_palavra = 16 // entrada["bpp"]
        assert x % por_palavra == w % por_palavra == 0
        inicio = entrada["offset"] + 2 * (y * entrada["stride"] + x // por_palavra)
        if gravar:
            corte = coluna.crop(tuple(round(p * escala) for p in (x, y, x+w, y+h)))
            if arq.startswith("sheets/complementos/attributes/") or entrada["offset"] == 0x10dc800:
                corte = tinta_atributo(corte, arq.endswith(("/magic.png", "/trap.png")))
            if arq.startswith("sheets/duel/") and "-p12/" in arq:
                corte = completar_piso(arquivo, corte)
            corte.save(os.path.join(comum.TEXTURAS, arquivo), compress_level=2)
        saida.append(dict(entrada, offset=inicio, width=w, rows=h, words=w // por_palavra, file=arquivo, fonte=rel))
    return saida


def completar_piso(arq, coluna):
    """As máscaras estreitas cortam casas de 51 texels e emendas centrais.
    Recuperar o encaixe integral apenas na composição aprovada, sem
    sobrepor alterações manuais, versões restauradas ou outras escalas.
    """
    import hashlib
    from pathlib import Path
    pasta = Path(comum.AQUI) / "Remasterizacao" / "pisos-499"
    indice = pasta / "mascaras.json"
    if coluna.size not in ((1024, 208), (1024, 192)) or not indice.is_file():
        return coluna
    esperado = json.loads(indice.read_text(encoding="utf8")).get(arq)
    if esperado and hashlib.sha256(coluna.convert("RGBA").tobytes()).hexdigest() == esperado:
        with Image.open(pasta / Path(arq).name) as inteira:
            return inteira.convert("RGBA")
    return coluna


# Componha em ordem de prioridade crescente. A imagem inteira recebe primeiro os recortes
# individuais e depois as partes das montagens, respeitando seus mapas de propriedade.
def montar(rel: str, reg: dict, inteira_editada: str | None, sprites: list[dict],
           pecas: list | None = None) -> tuple[str, list[dict]]:
    """A imagem com as edicoes, cortada nos pedacos que o jogo carrega. Devolve o tamanho e as entradas."""
    import numpy as np
    if rel.startswith("sheets/complementos/cartas/") and not inteira_editada and not sprites and len(pecas or []) == 1:
        aprovado = _GLIFOS_NATIVOS.get(os.path.basename(rel))
        if aprovado and aprovado == comum.hash_rapido(pecas[0][0]):
            return "Texto HD", []
    w0, h0 = reg["w"], reg["h"]
    # A arte inteira de uma carta já ocupa exatamente a entrada no pacote.
    if rel.startswith("cards/") and inteira_editada and not sprites and not pecas and not reg.get("mascara") and len(reg["partes"]) == 1:
        parte = reg["partes"][0]
        with Image.open(inteira_editada) as im:
            w, h = im.size
            direto = im.format == "PNG" and w >= w0 and w % w0 == 0 and w * h0 == h * w0
        if direto and parte["x"] == 0 and parte["w"] == w0 and max((e["rows"] for e in parte["entradas"]), default=0) == h0:
            arq = arquivo_no_pacote(rel, None)
            destino = os.path.join(comum.TEXTURAS, arq)
            os.makedirs(os.path.dirname(destino), exist_ok=True)
            shutil.copyfile(inteira_editada, destino)
            return f"{w}x{h} ({w // w0}x)", [dict(e, file=arq, fonte=rel) for e in parte["entradas"]]
    # A maior escala encontrada orienta o tamanho da tela de trabalho. Preserve as coordenadas
    # originais do índice até converter as duas bordas de cada recorte.
    escala = 1.0
    figuras = {}
    if inteira_editada:
        im = normalizar(Image.open(inteira_editada).convert("RGBA"), w0, h0)
        figuras[None] = im
        escala = max(escala, im.width / w0)
    for s in sprites:
        im = normalizar(Image.open(os.path.join(comum.RECORTADAS, s["arquivo"])).convert("RGBA"), s["w"], s["h"])
        figuras[s["arquivo"]] = im
        escala = max(escala, im.width / s["w"])
    pecas = pecas or []
    for c, mreg, _ in pecas:
        if c not in figuras:
            figuras[c] = normalizar(Image.open(c).convert("RGBA"), mreg["w"], mreg["h"])
        escala = max(escala, figuras[c].width / mreg["w"])
    W, H = round(w0 * escala), round(h0 * escala)
    orig = Image.open(os.path.join(ORIGINAIS, rel)).convert("RGBA").resize((W, H), Image.NEAREST)
    base = orig.copy()
    if inteira_editada:
        ed = figuras[None]
        if ed.size != (W, H):
            ed = ed.resize((W, H), Image.NEAREST)
        m = reg.get("mascara")
        if m:  # a camada so vale nos blocos dela: o resto da folha e de outra camada
            bw, bh = m["bloco_w"], m["bloco_h"]
            mk = Image.new("L", (W, H), 0)
            for sy, linha in enumerate(m["linhas"]):
                for gx, ch in enumerate(linha):
                    if ch == "1":
                        mk.paste(255, (round(gx * bw * escala), round(sy * bh * escala),
                                       round((gx + 1) * bw * escala), round((sy + 1) * bh * escala)))
            base = Image.composite(ed, base, mk)
        else:
            base = ed.copy()
    for s in sprites:
        im = figuras[s["arquivo"]]
        x0, y0 = round(s["x"] * escala), round(s["y"] * escala)
        x1, y1 = round((s["x"] + s["w"]) * escala), round((s["y"] + s["h"]) * escala)
        if im.size != (x1 - x0, y1 - y0):
            im = im.resize((x1 - x0, y1 - y0), Image.NEAREST)
        base.paste(im, (x0, y0))  # troca o retangulo inteiro, transparencia incluida
    # fx e fy localizam o pedaço na montagem editada. x e y localizam a mesma região na folha.
    # Converta as duas regiões com suas respectivas escalas antes de desfazer o espelhamento.
    donos: dict = {}
    for c, mreg, pt in pecas:  # cada pedaco da imagem montada volta para o lugar dele na folha
        im = figuras[c]
        em = im.width / mreg["w"]
        caixa = (round(pt["fx"] * em), round(pt["fy"] * em),
                 round((pt["fx"] + pt["w"]) * em), round((pt["fy"] + pt["h"]) * em))
        corte = im.crop(caixa)
        rel_m = os.path.relpath(c, comum.INTEIRAS)
        meu = None  # os pixels que este pedaco mostra na imagem montada (o mapa .dono.png do extrator)
        # Nos glifos isolados do resultado, o retangulo inteiro pertence
        # a letra. Recortar pelo alfa de PS1 reintroduz degraus na borda HD.
        nome_m = rel_m.replace("\\", "/")
        isolada = len(mreg["partes"]) == 1 and (
            nome_m.startswith(("montadas/resultados/", "montadas/duelo_premio/", "montadas/guardian_stars/",
                               "montadas/pecas_do_codigo/build_deck/", "montadas/pecas_do_codigo/duelo/life_"))
            or nome_m.startswith("montadas/duelo_") and nome_m.endswith(("/mao_estatisticas.png", "/mao_magia.png", "/mao_ritual.png")))
        if pt.get("id") is not None and not isolada:
            if c not in donos:
                cam = os.path.join(ORIGINAIS, rel_m[:-4] + ".dono.png")
                donos[c] = Image.open(cam).resize(im.size, Image.NEAREST) if os.path.isfile(cam) else None
            if donos[c] is not None:
                # Recortes na borda de uma peça podem exceder o quadro. O mesmo
                # crop da imagem preenche a sobra com índice 0, sem dono.
                meu = np.asarray(donos[c].crop(caixa)) == pt["id"] + 1
                if not meu.any():
                    continue
        orig_m = os.path.join(ORIGINAIS, rel_m)
        if os.path.isfile(orig_m):  # pedaco que voce nao mexeu nao volta (nao apaga outro que usa o mesmo lugar)
            om = np.asarray(Image.open(orig_m).convert("RGBA").resize(im.size, Image.NEAREST).crop(caixa))
            cc = np.asarray(corte)
            if (np.array_equal(om[meu], cc[meu]) if meu is not None else np.array_equal(om, cc)):
                continue
        x0, y0 = round(pt["x"] * escala), round(pt["y"] * escala)
        x1, y1 = round((pt["x"] + pt["w"]) * escala), round((pt["y"] + pt["h"]) * escala)
        if meu is not None:
            mk = Image.fromarray((meu * 255).astype(np.uint8))
            if pt["espelho"]:
                corte, mk = corte.transpose(Image.FLIP_LEFT_RIGHT), mk.transpose(Image.FLIP_LEFT_RIGHT)
            if corte.size != (x1 - x0, y1 - y0):
                corte, mk = corte.resize((x1 - x0, y1 - y0), Image.NEAREST), mk.resize((x1 - x0, y1 - y0), Image.NEAREST)
            base.paste(corte, (x0, y0), mk)  # so os pixels que este pedaco mostra
            continue
        if pt["espelho"]:
            corte = corte.transpose(Image.FLIP_LEFT_RIGHT)
        if corte.size != (x1 - x0, y1 - y0):
            corte = corte.resize((x1 - x0, y1 - y0), Image.NEAREST)
        if pt.get("so_opacos"):
            # imagem completa (varias camadas uma por cima da outra): o pedaco so recebe os pixels que ja
            # eram dele, para o rosto nao entrar no buraco do corpo
            mk = orig.crop((x0, y0, x1, y1)).getchannel("A").point(lambda a: 255 if a else 0)
            base.paste(corte, (x0, y0), mk)
        else:
            base.paste(corte, (x0, y0))
    # A faixa FIELD sobrepõe a caixa dos sete terrenos. A máscara da fonte
    # original corta o D e deixa pontos na caixa de fundo compartilhada.
    if rel == "sheets/boot/a/.leitura_4b_pb609a0.png" and not inteira_editada and not sprites:
        k = int(escala)
        for c, mreg, pt in pecas:
            if (pt["x"], pt["y"], pt["w"], pt["h"]) != (280, 88, 40, 8):
                continue
            im = figuras[c]
            if im.width != mreg["w"] * k:
                im = im.resize((mreg["w"] * k, mreg["h"] * k), Image.LANCZOS)
            bloco = im.crop((pt["fx"]*k, pt["fy"]*k, (pt["fx"]+40)*k, (pt["fy"]+8)*k))
            base.paste(bloco, (280*k, 88*k))
            fundo = base.crop((296*k, 106*k, 320*k, 107*k))
            base.paste(fundo.resize((24*k, 7*k)), (296*k, 97*k))
            break
    nb, no = np.asarray(base), np.asarray(orig)
    entradas = []
    stem = rel[:-4]
    # A unidade de publicação é a parte que o jogo lê. Uma coluna inalterada continua vindo
    # do disco e uma coluna alterada pode atender várias entradas do manifesto.
    for k, parte in enumerate(reg["partes"]):
        if not parte["entradas"]:
            continue
        x0, x1 = round(parte["x"] * escala), round((parte["x"] + parte["w"]) * escala)
        hh = round(max(e["rows"] for e in parte["entradas"]) * escala)
        if np.array_equal(nb[:hh, x0:x1], no[:hh, x0:x1]):
            continue  # esta coluna ficou igual: o jogo usa a original
        arq = arquivo_no_pacote(rel, None if len(reg["partes"]) == 1 else k)
        destino = os.path.join(comum.TEXTURAS, arq)
        os.makedirs(os.path.dirname(destino), exist_ok=True)
        coluna = base.crop((x0, 0, x1, hh))
        modelos = [faixas_hd(arq, e) for e in parte["entradas"]]
        if modelos[0] and all(f == modelos[0] for f in modelos):
            for j, entrada in enumerate(parte["entradas"]):
                entradas.extend(salvar_faixas(arq, rel, entrada, coluna, escala, gravar=j == 0))
            continue
        coluna.save(destino, compress_level=2)
        entradas += [dict(e, file=arq, fonte=rel) for e in parte["entradas"]]
    return f"{W}x{H}" + (f" ({escala:g}x)" if escala != 1 else ""), entradas


ORIGINAIS = comum.ORIGINAIS


def guardar_originais(indice: dict) -> None:
    """Uma copia intocada de cada inteira, para montar quando so os recortes mudaram."""
    for rel, reg in indice["imagens"].items():
        o = os.path.join(ORIGINAIS, rel)
        if os.path.isfile(o):
            continue
        i = comum.editavel(rel)
        if os.path.isfile(i) and comum.hash_rapido(i) == reg["hash"]:
            os.makedirs(os.path.dirname(o), exist_ok=True)
            shutil.copyfile(i, o)


PASTA_PERS = "personagens_inteiros"  # dentro de textures\\
PERSONAGENS_TXT = os.path.join(comum.TEXTURAS, PASTA_PERS, "personagens.txt")
CODIGO = ("sprites-wa.o", "sprites-wa.x86_64-windows.o")


PASTA_PECAS = "pecas_inteiras"  # dentro de textures\\
PECAS_TXT = os.path.join(comum.TEXTURAS, PASTA_PECAS, "pecas.txt")


def _editada(indice: dict, img: str) -> bool:
    c = os.path.join(comum.INTEIRAS, img)
    reg = indice.get("montagens", {}).get(img)
    return bool(reg) and os.path.isfile(c) and comum.hash_rapido(c) != reg["hash"]


def pecas_por_codigo(indice: dict) -> set[str]:
    """As pecas inteiras (os botoes do menu) que voce editou: o codigo do mod desenha a imagem inteira, entao os
    pedacos da folha que vem delas nao vao para o pacote."""
    return {p["imagem"] for p in indice.get("pecas_inteiras", []) if _editada(indice, p["imagem"])}


def assinatura_peca(p: dict) -> str:
    """Os primeiros 16 bytes do quadro no disco (o codigo do mod so troca o objeto se o quadro na memoria for esse:
    o banco do menu, 0x801AF800, tambem guarda as conversas, com outros quadros nos mesmos lugares)."""
    arquivo, base = p.get("disco") or (("SU.MRG", 0x39000) if p["banco"] == 0x801AF800 else (None, 0))
    if not arquivo:
        return ""
    c = os.path.join(comum.AQUI, ".originais", "_disco", arquivo)
    try:
        with open(c, "rb") as f:
            f.seek(base + p["quadro"])
            return f.read(16).hex().upper()
    except OSError:
        return ""


def vram_peca(indice: dict, p: dict) -> str:
    """Onde o maior pedaco da peca fica na VRAM e 8 palavras dele como estao no disco: "x,y,HEX". O codigo do mod
    so troca o objeto se a VRAM ainda tiver isso (a folha do menu carregada). Num quadro de transicao, com a folha
    ja trocada por outra (uma conversa), o jogo desenharia lixo invisivel ali, e o mod nao poe o botao por cima."""
    import re
    mreg = indice.get("montagens", {}).get(p["imagem"])
    if not mreg or not mreg.get("partes"):
        return ""
    pt = max(mreg["partes"], key=lambda q: q["w"] * q["h"])
    creg = indice.get("imagens", {}).get(pt["camada"])
    if not creg:
        return ""
    col = next((c for c in creg["partes"] if c["x"] <= pt["x"] < c["x"] + c["w"] and c["entradas"]), None)
    if not col:
        return ""
    e = col["entradas"][0]
    achou = re.search(r"VRAM \((\d+), (\d+)\)", e.get("alias", ""))
    if not achou or e.get("row_offsets"):
        return ""
    per = {4: 4, 8: 2, 16: 1}[e["bpp"]]
    u = pt["x"] - col["x"]
    linha = pt["y"] + pt["h"] // 2
    palavras = min(8, max(1, pt["w"] // per))
    vx = int(achou.group(1)) + u // per
    vy = int(achou.group(2)) + linha
    c = os.path.join(comum.AQUI, ".originais", "_disco", e["archive"])
    try:
        with open(c, "rb") as f:
            f.seek(e["offset"] + linha * e["stride"] * 2 + (u // per) * 2)
            dados = f.read(palavras * 2)
    except OSError:
        return ""
    if len(dados) != palavras * 2 or not any(dados):
        return ""
    return f"{vx},{vy},{dados.hex().upper()}"


def geometria_peca(caminho: str, p: dict) -> tuple[int, int, int, int]:
    """Onde a imagem editada de uma peca inteira fica na tela (em pixels do jogo): pode ser maior que o original
    e de outra proporcao (um texto mais alto, inclinado...), e nada e cortado. A escala e a do lado que menos
    cresceu (3x num PUSH START de 726x87 sobre 232x16); o que passa disso aumenta o retangulo, centrado no
    original. Maximo 255x255 em pixels do jogo (o lugar no banco)."""
    from PIL import Image
    with Image.open(caminho) as im:
        W, H = im.size
    w0, h0 = p["w"], p["h"]
    e = max(1, round(min(W / w0, H / h0)))
    while -(-W // e) > 255 or -(-H // e) > 255:
        e += 1
    w, h = -(-W // e), -(-H // e)
    if abs(w - w0) <= 1 and abs(h - h0) <= 1:   # o tamanho de sempre (escala inteira ou quase)
        return p["x"], p["y"], w0, h0
    return p["x"] - (w - w0) // 2, p["y"] - (h - h0) // 2, w, h


# pecas.txt é lido por ler_pecas em personagens_hd.c. Mantenha os campos opcionais de
# identificação antes do caminho, que pode conter espaços.
def escrever_pecas(indice: dict) -> None:
    """O pecas.txt que o codigo do mod (personagens_hd.c) le: banco, quadro, posicao e tamanho (em 1x) e a
    imagem inteira editada (copiada para textures\\pecas_inteiras\\). So as editadas."""
    pasta = os.path.join(comum.TEXTURAS, PASTA_PECAS)
    linhas = ["# banco quadro x y w h banco_de_textura imagem (o montar.bat escreve; nao edite)"]
    querem = {os.path.normcase(PECAS_TXT)}
    for p in indice.get("pecas_inteiras", []):
        if not _editada(indice, p["imagem"]):
            continue
        nome = p["imagem"].replace(os.sep, "/").split("/", 1)[-1].replace("/", "_")   # menu_codigo_o00_...png
        x, y, w, h = geometria_peca(os.path.join(comum.INTEIRAS, p["imagem"]), p)
        destino = os.path.join(pasta, nome)
        copiar_se_mudou(os.path.join(comum.INTEIRAS, p["imagem"]), destino)
        querem.add(os.path.normcase(destino))
        # o banco de texturas no jogo: todos os botoes no 27 (o codigo do mod tambem aceita 28 aqui)
        banco_tex = 27
        sig = assinatura_peca(p)
        vram = vram_peca(indice, p)
        linhas.append(f"0x{p['banco']:X} 0x{p['quadro']:X} {x} {y} {w} {h} {banco_tex} "
                      + (f"sig={sig} " if sig else "") + (f"vram={vram} " if vram else "") +
                      f"textures/{PASTA_PECAS}/{nome}")
    if len(linhas) == 1:
        if os.path.isdir(pasta):
            shutil.rmtree(pasta, ignore_errors=True)
        return
    for a in os.listdir(pasta) if os.path.isdir(pasta) else []:
        c = os.path.join(pasta, a)
        if os.path.normcase(c) not in querem and os.path.isfile(c):
            os.remove(c)
    novo = "\n".join(linhas) + "\n"
    try:
        velho = open(PECAS_TXT, encoding="utf-8").read()
    except OSError:
        velho = None
    if novo != velho:
        os.makedirs(pasta, exist_ok=True)
        with open(PECAS_TXT, "w", encoding="utf-8", newline="\n") as f:
            f.write(novo)
        print(f"  pecas inteiras (codigo): {len(linhas) - 1} imagem(ns)")


def personagens_por_codigo(indice: dict) -> set[str]:
    """As imagens inteiras dos personagens que o codigo do mod desenha (os que voce editou): os pedacos da
    folha que vem delas nao vao mais para o pacote de texturas, o jogo nem desenha esses pedacos."""
    montagens = indice.get("montagens", {})
    lista = indice.get("personagens", [])
    marcados = set()
    for p in lista:
        c = os.path.join(comum.INTEIRAS, p["imagem"])
        reg = montagens.get(p["imagem"])
        if reg and os.path.isfile(c) and comum.hash_rapido(c) != reg["hash"]:
            marcados.add(p["efeito"])
    return {p["imagem"] for p in lista if p["efeito"] in marcados} | pecas_por_codigo(indice)


# A chave em personagens_hd.c reúne efeito, corpo, olhos e boca. Uma imagem escolhida aqui
# substitui a linha inteira da grade do jogo, inclusive as camadas que não foram editadas.
def escrever_personagens(indice: dict) -> list[str]:
    """O personagens.txt que o codigo do mod (personagens_hd.c) le: cada imagem inteira de personagem e o
    quadro que cada camada (corpo, olhos, boca) mostra nela. So entram os personagens que voce editou (os
    outros o jogo desenha como sempre); duas imagens da mesma pose: fica a editada. Devolve as imagens."""
    montagens = indice.get("montagens", {})

    def editada(img: str) -> bool:
        c = os.path.join(comum.INTEIRAS, img)
        reg = montagens.get(img)
        return bool(reg) and os.path.isfile(c) and comum.hash_rapido(c) != reg["hash"]

    lista = [p for p in indice.get("personagens", []) if os.path.isfile(os.path.join(comum.INTEIRAS, p["imagem"]))]
    marcados = {p["efeito"] for p in lista if editada(p["imagem"])}
    escolhidas: dict[tuple, dict] = {}
    for p in lista:
        if p["efeito"] not in marcados:
            continue
        chave = (p["efeito"], p["corpo"], p["olhos"], p["boca"])
        if chave not in escolhidas or (editada(p["imagem"]) and not editada(escolhidas[chave]["imagem"])):
            escolhidas[chave] = p
    escrever_pecas(indice)
    linhas = ["# efeito corpo olhos boca tipo x y w h imagem (o montar.bat escreve; nao edite)"]
    imagens = []
    pasta = os.path.join(comum.TEXTURAS, PASTA_PERS)
    querem = set()
    for p in escolhidas.values():
        img = p["imagem"].replace(os.sep, "/")
        dentro = img.split("montadas/personagens/", 1)[-1]   # NN_nome/expressaoX....png
        destino = os.path.join(pasta, *dentro.split("/"))
        copiar_se_mudou(os.path.join(comum.INTEIRAS, p["imagem"]), destino)
        querem.add(os.path.normcase(destino))
        linhas.append(f"{p['efeito']} {p['corpo']} {p['olhos']} {p['boca']} {p['tipo']} "
                      f"{p['x']} {p['y']} {p['w']} {p['h']} textures/{PASTA_PERS}/{dentro}")
        imagens.append(dentro)
    # As camadas de fala e de piscada mudam de forma independente.
    # Combine fala e piscada somente depois de escrever os PNGs de origem. O conjunto querem
    # também protege as combinações geradas da limpeza de arquivos obsoletos.
    from Remasterizacao.quadros500 import combinar
    combinar(pasta, linhas, imagens, querem)
    querem.add(os.path.normcase(PERSONAGENS_TXT))
    for raiz, _, arqs in os.walk(pasta):  # as que nao sao mais usadas saem
        for a in arqs:
            c = os.path.join(raiz, a)
            if os.path.normcase(c) not in querem:
                try:
                    os.remove(c)
                except OSError:
                    pass
    for raiz, dirs, _ in sorted(os.walk(pasta), reverse=True):
        if raiz != pasta and not os.listdir(raiz):
            os.rmdir(raiz)
    velho_raiz = os.path.join(comum.AQUI, "personagens.txt")  # de uma versao anterior
    if os.path.isfile(velho_raiz):
        os.remove(velho_raiz)
    novo = "\n".join(linhas) + "\n"
    try:
        velho = open(PERSONAGENS_TXT, encoding="utf-8").read()
    except OSError:
        velho = None
    if novo != velho:
        os.makedirs(os.path.dirname(PERSONAGENS_TXT), exist_ok=True)
        with open(PERSONAGENS_TXT, "w", encoding="utf-8", newline="\n") as f:
            f.write(novo)
        if marcados:
            print(f"  personagens inteiros (codigo): {len(imagens)} imagem(ns) de {len(marcados)} personagem(ns)")
    return imagens


EDITOR_DADOS = os.path.join(comum.TEXTURAS, "_editor")   # vai junto com o pacote: o editor do jogador le daqui


def aba_de(rel: str) -> str:
    if rel.startswith("montadas/personagens/"):
        return "Personagens"
    if rel.startswith(("montadas/cenas/", "montadas/cenas_geradas/")):
        return "Cenas"
    if rel.startswith(("montadas/menu/", "montadas/titulo/")):
        return "Menu e titulo"
    if rel.startswith("montadas/free_duel/"):
        return "Free Duel"
    if rel.startswith(("montadas/guardian_stars/", "montadas/pecas_do_codigo/build_deck/")):
        return "Icones"
    if rel.startswith(("montadas/duelo_", "montadas/resultados/", "montadas/pecas_do_codigo/duelo/")):
        return "Duelo"
    if rel.startswith("montadas/"):
        return "Telas"
    if rel.startswith("portraits/"):
        return "Retratos"
    if rel.startswith("cards/"):
        return "Cartas"
    return "Outras"


# O editor do jogador não tem o índice completo do criador. Exporte os vínculos necessários
# para recompor no pacote as montagens que ainda possuem peças editáveis.
def escrever_mapa(indice: dict, no_pacote: dict) -> None:
    """textures\\_editor\\mapa.json: para o editor de quem so tem o pacote. Diz, de cada imagem montada cujas
    pecas estao todas no pacote, onde cada peca fica na folha (posicoes e o mapa de qual peca aparece em cada
    pixel). Nenhuma imagem do jogo vai aqui: so posicoes; as imagens sao as do pacote."""
    imagens = indice.get("imagens", {})
    arquivos: dict[str, list] = {}   # camada -> [(x, w, arquivo) das colunas que estao no pacote]
    for rel, entradas in no_pacote.items():
        reg = imagens.get(rel)
        if not reg:
            continue
        files = {e["file"] for e in entradas}
        cols = []
        for k, parte in enumerate(reg["partes"]):
            arq = arquivo_no_pacote(rel, None if len(reg["partes"]) == 1 else k)
            if arq in files:
                cols.append({"x": parte["x"], "w": parte["w"], "arquivo": arq})
        if cols:
            arquivos[rel] = {"w": reg["w"], "h": reg["h"], "colunas": cols}

    def coberta(cam: str, x: int, w: int) -> bool:
        c = arquivos.get(cam)
        if not c:
            return False
        fim = x
        for col in sorted(c["colunas"], key=lambda q: q["x"]):
            if col["x"] <= fim < col["x"] + col["w"]:
                fim = col["x"] + col["w"]
        return fim >= x + w

    donos_dir = os.path.join(EDITOR_DADOS, "donos")
    montadas, querem = [], set()
    for nome, m in indice.get("montagens", {}).items():
        if nome.startswith("montadas/personagens/"):
            continue  # os personagens vao inteiros (personagens_inteiros)
        if not m["partes"] or not all(coberta(p["camada"], p["x"], p["w"]) for p in m["partes"]):
            continue
        dono = None
        orig = os.path.join(comum.ORIGINAIS, nome[:-4] + ".dono.png")
        if os.path.isfile(orig):
            dono = nome[:-4].replace("/", "__") + ".dono.png"
            copiar_se_mudou(orig, os.path.join(donos_dir, dono))
            querem.add(dono)
        montadas.append({"nome": nome, "aba": aba_de(nome), "w": m["w"], "h": m["h"], "dono": dono,
                         "partes": [{k: p[k] for k in ("camada", "x", "y", "w", "h", "fx", "fy", "espelho", "id")
                                     if k in p} for p in m["partes"]]})
    soltas = []
    for rel, info in arquivos.items():
        if rel.startswith(("cards/", "portraits/")) and len(info["colunas"]) == 1:
            soltas.append({"nome": rel, "aba": aba_de(rel), "w": info["w"], "h": info["h"],
                           "arquivo": info["colunas"][0]["arquivo"]})
    mapa = {"versao": 1, "camadas": arquivos, "montadas": montadas, "soltas": soltas}
    os.makedirs(EDITOR_DADOS, exist_ok=True)
    novo = json.dumps(mapa, ensure_ascii=False, separators=(",", ":"))
    destino = os.path.join(EDITOR_DADOS, "mapa.json")
    try:
        velho = open(destino, encoding="utf-8").read()
    except OSError:
        velho = None
    if novo != velho:
        with open(destino, "w", encoding="utf-8") as f:
            f.write(novo)
    if os.path.isdir(donos_dir):
        for a in os.listdir(donos_dir):
            if a not in querem:
                try:
                    os.remove(os.path.join(donos_dir, a))
                except OSError:
                    pass


def copiar_se_mudou(de: str, para: str) -> None:
    try:
        a, b = os.stat(de), os.stat(para)
        if a.st_size == b.st_size and int(a.st_mtime) <= int(b.st_mtime):
            return
    except OSError:
        pass
    os.makedirs(os.path.dirname(para), exist_ok=True)
    shutil.copy2(de, para)


# Este caminho é ativado por Remasterizacao/mods-local.txt. O arquivo de propriedade vincula
# a cópia ao diretório do editor e impede assumir uma instalação de outra origem.
def publicar_hd(config):
    """Publica só o pacote do criador, sem alterar a distribuição instalada."""
    from pathlib import Path
    import tempfile
    raiz = Path(config).read_text(encoding="utf-8-sig").strip()
    pasta = Path(raiz)
    if not pasta.is_absolute() or pasta.name != "mods" or not pasta.is_dir():
        raise ValueError("Pasta de mods indisponível: " + raiz)
    destino = pasta / "yu-gi-oh-hd"
    if destino.resolve().is_relative_to(Path(comum.REPO).resolve()):
        raise ValueError("Escolha um destino fora da árvore de fontes do jogo.")
    marca = ".gerenciado-pelo-editor"
    if destino.exists() and not (destino / marca).is_file():
        raise ValueError("A pasta já pertence a outro pacote: " + str(destino))
    if destino.exists() and (destino / marca).read_text(encoding="utf8") != comum.AQUI:
        raise ValueError("A pasta pertence a outro editor: " + str(destino))

    def tentar(fn):
        # O OneDrive pode manter um arquivo recém-criado aberto por alguns segundos.
        for atraso in (0.1, 0.25, 0.5, 1, 2, 3, 5):
            try:
                return fn()
            except PermissionError:
                time.sleep(atraso)
        return fn()

    destino.mkdir(exist_ok=True)
    if not (destino / marca).exists():
        (destino / marca).write_text(comum.AQUI, encoding="utf8")
    tx = Path(comum.TEXTURAS)
    arquivos = {Path("textures") / f.relative_to(tx): f for f in tx.rglob("*")
                if f.is_file() and "_editor" not in f.parts and f.name != "MOVIE.mp4" and f.suffix != ".tmp"}
    for nome in ("mod.json", "yu-gi-oh-hd.o", "yu-gi-oh-hd.x86_64-windows.o", "yu-gi-oh-hd.aarch64-translated.o"):
        arquivos[Path(nome)] = Path(comum.AQUI) / nome
    # Só retirar arquivos que o manifesto ou o índice anterior do editor administrava.
    # publicados.json registra os arquivos gerenciados. Uma remoção no pacote de origem precisa
    # ser refletida no destino sem remover arquivos que não faziam parte do conjunto anterior.
    indice = Path(config).parent / "publicados.json"
    anteriores = set()
    if indice.is_file():
        anteriores = set(json.loads(indice.read_text(encoding="utf8")))
    elif (destino / "textures" / "manifest.json").exists():
        anteriores = {f.relative_to(destino).as_posix() for f in (destino / "textures").rglob("*")
                      if f.is_file() and f.suffix in (".png", ".txt", ".json")}
    import filecmp
    filecmp.clear_cache()
    for rel in sorted(arquivos, key=lambda r: r.suffix in (".json", ".txt")):
        de, para = arquivos[rel], destino / rel
        if para.exists() and filecmp.cmp(de, para, shallow=False):
            continue
        para.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=para.parent, delete=False, suffix=".tmp") as t:
            tmp = Path(t.name)
        try:
            shutil.copyfile(de, tmp)
            tentar(lambda: tmp.replace(para))
        finally:
            if tmp.exists():
                tentar(tmp.unlink)
    atuais = {r.as_posix() for r in arquivos}
    for nome in anteriores - atuais:
        velho = (destino / nome).resolve()
        if velho.is_relative_to((destino / "textures").resolve()) and velho.is_file():
            tentar(velho.unlink)
    indice.with_suffix(".tmp").write_text(json.dumps(sorted(atuais)), encoding="utf8")
    indice.with_suffix(".tmp").replace(indice)


# A sincronização com a instalação configurada tem precedência sobre a prévia local. Confira
# esse destino ao executar testes em uma cópia de uma biblioteca já existente.
def espelhar(imagens: list[str] | None = None) -> None:
    """Usa o destino local configurado ou a prévia isolada no projeto do mod."""
    config = os.path.join(comum.AQUI, "Remasterizacao", "mods-local.txt")
    if os.path.isfile(config):
        return publicar_hd(config)
    pasta_mods = os.path.dirname(comum.COPIA_DO_JOGO)
    if not os.path.isdir(pasta_mods):
        return
    dest = os.path.join(comum.COPIA_DO_JOGO, "textures")
    videos_dest = os.path.join(dest, "videos")
    if os.path.isdir(dest):
        for nome in os.listdir(dest):  # a pasta dos videos fica (grande: so copia o que mudou)
            c = os.path.join(dest, nome)
            if nome == "videos":
                continue
            shutil.rmtree(c, ignore_errors=True) if os.path.isdir(c) else os.remove(c)
    shutil.copytree(comum.TEXTURAS, dest, dirs_exist_ok=True, ignore=shutil.ignore_patterns("videos"))
    videos_src = os.path.join(comum.TEXTURAS, "videos")
    for nome in ("MOVIE.video.txt", "MOVIE.audio.txt"):   # o jogo nao precisa do .mp4
        c = os.path.join(videos_src, nome)
        if os.path.isfile(c):
            copiar_se_mudou(c, os.path.join(videos_dest, nome))
        elif os.path.isfile(os.path.join(videos_dest, nome)):
            os.remove(os.path.join(videos_dest, nome))
    shutil.copyfile(os.path.join(comum.AQUI, "mod.json"), os.path.join(comum.COPIA_DO_JOGO, "mod.json"))
    for arq in CODIGO:
        if os.path.isfile(os.path.join(comum.AQUI, arq)):
            copiar_se_mudou(os.path.join(comum.AQUI, arq), os.path.join(comum.COPIA_DO_JOGO, arq))
    # o editor vai junto (o do jogador funciona so com o pacote: textures\\_editor\\mapa.json)
    for de, para in ((os.path.join("Editor", "editor.html"), os.path.join("Editor", "editor.html")),
                     (os.path.join("Editor", "servidor.py"), os.path.join("Editor", "servidor.py")),
                     (os.path.join("Editor", "abrir_editor.bat"), os.path.join("Editor", "abrir_editor.bat")),
                     ("videos.py", os.path.join("Editor", "videos.py"))):
        if os.path.isfile(os.path.join(comum.AQUI, de)):
            copiar_se_mudou(os.path.join(comum.AQUI, de), os.path.join(comum.COPIA_DO_JOGO, para))
    for velho in ("inteiras", "personagens.txt"):  # de uma versao anterior (agora fica em textures)
        c = os.path.join(comum.COPIA_DO_JOGO, velho)
        if os.path.isdir(c):
            shutil.rmtree(c, ignore_errors=True)
        elif os.path.isfile(c):
            os.remove(c)


PASTA_MARGENS = "margens"   # dentro de textures\\


def geometria_margem(W: int, H: int, w0: int, h0: int):
    """Uma edicao de W x H sobre um original de w0 x h0: a escala (o lado que menos cresceu) e quanto passa de
    cada lado, em pixels do jogo, centrado no original. None quando cabe no original (a escala inteira de sempre)."""
    e = max(1, round(min(W / w0, H / h0)))
    w1, h1 = -(-W // e), -(-H // e)
    if w1 <= w0 + 1 and h1 <= h0 + 1:
        return None
    w1, h1 = max(w1, w0), max(h1, h0)
    esq, cima = (w1 - w0) // 2, (h1 - h0) // 2
    return e, esq, cima, w1 - w0 - esq, h1 - h0 - cima


def aplicar_margens(indice: dict, lista: list, por_codigo: set) -> int:
    """As imagens montadas que voce editou maiores que o original (ou de outra proporcao): cada pedaco que o jogo
    desenha ganha, no manifest.json, uma "margem" com o pedaco da sua imagem e a sobra do lado de fora. O jogo
    (texture_pack.c, "margens") desenha esse pedaco maior, e nada e cortado. Devolve quantos pedacos."""
    pasta = os.path.join(comum.TEXTURAS, PASTA_MARGENS)
    feitos: set = set()
    por_arquivo = {}
    for e in lista:
        por_arquivo.setdefault(e["file"], e)
    n = 0
    for nome, mreg in sorted(indice.get("montagens", {}).items()):
        if nome in por_codigo:
            continue
        c = os.path.join(comum.INTEIRAS, nome)
        if not os.path.isfile(c) or comum.hash_rapido(c) == mreg["hash"]:
            continue
        im = Image.open(c).convert("RGBA")
        g = geometria_margem(im.width, im.height, mreg["w"], mreg["h"])
        if not g:
            continue
        e, L, T, R, B = g
        w0, h0 = mreg["w"], mreg["h"]
        for i, pt in enumerate(mreg["partes"]):
            creg = indice["imagens"].get(pt["camada"])
            if not creg:
                continue
            k = next((j for j, p in enumerate(creg["partes"]) if p["x"] <= pt["x"] < p["x"] + p["w"]), None)
            if k is None or not creg["partes"][k]["entradas"]:
                continue
            col = creg["partes"][k]
            arq = arquivo_no_pacote(pt["camada"], None if len(creg["partes"]) == 1 else k)
            entrada = por_arquivo.get(arq)
            if entrada is None:   # a coluna nao mudou: entra a original, so para levar a margem
                orig = os.path.join(ORIGINAIS, pt["camada"])
                if not os.path.isfile(orig):
                    continue
                hh = max(x["rows"] for x in col["entradas"])
                destino = os.path.join(comum.TEXTURAS, arq)
                os.makedirs(os.path.dirname(destino), exist_ok=True)
                with Image.open(orig) as o:
                    o.convert("RGBA").crop((col["x"], 0, col["x"] + col["w"], hh)).save(destino)
                novas = [dict(x, file=arq, fonte=pt["camada"]) for x in col["entradas"]]
                lista += novas
                entrada = por_arquivo[arq] = novas[0]
            # os lados deste pedaco que ficam na borda da imagem montada recebem a sobra
            se = L if pt["fx"] <= 0 else 0
            sd = R if pt["fx"] + pt["w"] >= w0 else 0
            sc = T if pt["fy"] <= 0 else 0
            sb = B if pt["fy"] + pt["h"] >= h0 else 0
            corte = im.crop(((L + pt["fx"] - se) * e, (T + pt["fy"] - sc) * e,
                             (L + pt["fx"] + pt["w"] + sd) * e, (T + pt["fy"] + pt["h"] + sb) * e))
            if pt["espelho"]:   # o jogo desenha este pedaco virado: na textura, a direita da tela e a esquerda
                corte = corte.transpose(Image.FLIP_LEFT_RIGHT)
                se, sd = sd, se
            if pt["w"] + se + sd > 256 or pt["h"] + sc + sb > 256:
                print(f"  {nome}: pedaco {i} grande demais para a margem (max. 256x256 do jogo)")
                continue
            png = f"{PASTA_MARGENS}/{nome[:-4].replace('/', '_')}_p{i:02d}.png"
            os.makedirs(pasta, exist_ok=True)
            corte.save(os.path.join(comum.TEXTURAS, *png.split("/")))
            feitos.add(os.path.normcase(os.path.join(comum.TEXTURAS, *png.split("/"))))
            entrada.setdefault("margens", []).append({"sprite": [pt["x"] - col["x"], pt["y"], pt["w"], pt["h"]],
                                                      "margem": [se, sc, sd, sb], "file": png})
            n += 1
    if os.path.isdir(pasta):   # as de edicoes que voltaram ao tamanho de sempre saem
        for a in os.listdir(pasta):
            c = os.path.join(pasta, a)
            if os.path.normcase(c) not in feitos and os.path.isfile(c):
                os.remove(c)
    if n:
        print(f"  margens: {n} pedaco(s) desenhado(s) maior(es) pelo jogo (sem corte)")
    return n


# Conserve o vínculo entre a entrada agrupada do jogo e as partes do editor. O próximo
# ciclo de montagem precisa voltar das regiões publicadas às fontes individuais.
def fontes_hd(lista):
    """Reabrir no editor as peças originais de uma folha compartilhada."""
    import json
    for e in lista:
        if e.get("grupo_hd") and os.path.isfile(os.path.join(comum.TEXTURAS, "_editor", os.path.basename(e["grupo_hd"]))):
            with open(os.path.join(comum.TEXTURAS, "_editor", os.path.basename(e["grupo_hd"])), encoding="utf8") as f:
                yield from json.load(f)
        else:
            yield e


def completar_mira(tela, escala, indice):
    """A mira tem quatro peças próprias, distintas do cursor de movimento.
    O jogo as espelha em tempo real e alterna as quatro paletas de cada cor.
    Deixar as peças sem sobreposição garante prioridade a recortes manuais.
    """
    from pathlib import Path
    caminho = Path(comum.AQUI) / "Remasterizacao" / "cursores-499" / f"alvo-{indice}.png"
    if not caminho.is_file():  # Sem arte local, mantenha a mira original.
        return
    with Image.open(caminho) as arquivo:
        alvo = arquivo.convert("RGBA")
    if escala != 16:
        alvo = alvo.resize((48 * escala, 56 * escala), Image.Resampling.LANCZOS)
    for x,y,w,h in ((208,16,32,32),(240,0,16,32),(240,32,16,24),(224,48,16,8)):
        reg = tuple(v * escala for v in (x,y,x+w,y+h))
        if not tela.crop(reg).getbbox():
            parte = alvo.crop(tuple(v * escala for v in (x-208,y,x-208+w,y+h)))
            tela.paste(parte, reg[:2])


def agrupar_hd(lista):
    """Uma entrada por área e paleta. O jogo escolhe a área antes de escolher
    a paleta, inclusive para os cursores que ele espelha um pixel à esquerda.
    """
    import hashlib
    from pathlib import Path
    tx = Path(comum.TEXTURAS)
    pasta = tx / "sheets" / "regioes"
    pasta.mkdir(parents=True, exist_ok=True)
    (tx / "_editor").mkdir(exist_ok=True)
    grupos, saida = {}, []
    for e in lista:
        o, q = e["offset"], e.get("clut_offset")
        alvo = None
        if q is not None and e["archive"] == "WA_MRG.MRG" and e["bpp"] == 4 and e.get("stride") == 64 and not e.get("row_offsets"):
            if 0xb48000 <= o < 0xb50000 and e["rows"] in (12, 16):
                alvo = 0xb48000, 256, 168
            elif 0xefe800 <= o < 0xf02800 and 0xf06800 <= q <= 0xf06940:
                # A coleção repete o painel do duelo, incluindo o seletor espelhado.
                alvo = 0xefe800, 256, 128
            elif 0xf1c800 <= o < 0xf20800 and q in (0xf20a00, 0xf20a20):
                alvo = 0xf1c800, 256, 128
            elif 0x1033000 <= o < 0x103b000 and q in (0x103b040, 0x103b060):
                alvo = 0x1033000, 256, 256
            elif 0xb50000 <= o < 0xb58000 and q == 0xb60800:
                alvo = 0xb50000, 256, 256
            elif o == 0xb5e400 and q == 0xb60060:
                alvo = 0xb58000, 256, 256
            else:
                for j in range(7):
                    # As outras paletas já usam 128x64 e 256x128. Montar só os
                    # recortes menores, nas mesmas coordenadas, nos sete campos.
                    efeito = 0xb99000 + j * 0x75800
                    if efeito + 0x40 <= o < efeito + 0x2000 and q in (efeito - 0xe00, efeito - 0xde0):
                        alvo = efeito + 0x40, 128, 64
                        break
                    if o in (efeito + 0xc000, efeito + 0xc060) and q == efeito - 0x9c0:
                        alvo = efeito + 0xc000, 256, 128
                        break
                    painel = 0xb7b000 + j * 0x75800
                    friso = 0xbd0800 + j * 0x75800
                    if painel <= o < painel + 0x4000 and painel + 0x8000 <= q <= painel + 0x8140:
                        alvo = painel, 256, 128
                        break
                    if friso <= o < friso + 0x8000 and q == friso + 0x7280:
                        alvo = friso, 256, 256
                        break
        if e["bpp"] == 8 and e.get("stride") == 64 and not e.get("row_offsets"):
            if e["archive"] == "WA_MRG.MRG":
                if o in (0xefa800, 0xefa93a) and q in (0xf06a00, 0xf06e00, 0xf07200, 0xf07400):
                    # Os outros dois tipos de moldura da Library já medem 108x60.
                    alvo = 0xefa800, 108, 60
                else:
                    for j in range(7):
                        efeito = 0xb99000 + j * 0x75800
                        if o in (efeito, efeito + 0x2000) and q == efeito - 0x1000:
                            alvo = efeito, 64, 128
                            break
            elif e["archive"] == "SU.MRG" and o in (0x245800, 0x245840, 0x24587e) and q == 0x245200:
                # O clarão e os outros recortes da estrela leem uma só área.
                alvo = 0x245800, 128, 128
        if alvo:
            grupos.setdefault((*alvo, q, e["archive"], e["bpp"]), []).append(e)
        else:
            saida.append(e)
    feitos = {}
    # As duplicatas da coleção reutilizam os mesmos arquivos do duelo
    # quando não receberam uma edição manual própria.
    for (inicio, w, h, q, banco, bits), itens in sorted(grupos.items(), key=lambda par: par[0][0] == 0xefe800):
        # As áreas menores têm prioridade sobre o fundo. Os recortes
        # alinhados têm prioridade sobre a sobra de um espelhamento.
        partes = []
        escala = 1
        for e in sorted(itens, key=lambda e: (-e["width"]*e["rows"], -e.get("crop_left", 0), e["offset"])):
            y, x = divmod(e["offset"] - inicio, 128)
            x = (8 // bits)*x + e.get("crop_left", 0)
            with Image.open(tx / e["file"]) as im:
                escala = max(escala, round(im.width / e["width"]))
            partes.append((x, y, e["width"], e["rows"], e["file"]))
        if any(x+sw > w or y+sh > h for x,y,sw,sh,_ in partes):
            saida.extend(itens)
            continue
        escala = min(escala, 4096 // max(w,h))
        mira = None
        if (banco == "WA_MRG.MRG" and bits == 4 and
                (inicio == 0xefe800 or inicio in (0xb7b000 + j * 0x75800 for j in range(7)))
                and q - inicio in range(0x8060, 0x8160, 0x20)):
            mira = (q - inicio - 0x8060) // 0x20
        chave = (w,h,tuple(partes),mira)
        if chave not in feitos:
            tela = Image.new("RGBA", (w*escala, h*escala))
            for x,y,sw,sh,f in partes:
                with Image.open(tx / f) as im:
                    recorte = im.convert("RGBA")
                tamanho = sw*escala, sh*escala
                if recorte.size != tamanho:
                    recorte = recorte.resize(tamanho, Image.Resampling.LANCZOS)
                tela.paste(recorte, (x*escala, y*escala))
            if mira is not None:
                completar_mira(tela, escala, mira)
            arq = pasta / f"{inicio:x}-{q:x}.png"
            tela.save(arq, compress_level=2)
            feitos[chave] = arq.relative_to(tx).as_posix()
        # A geometria da região agrupada perde as fronteiras das partes. Serialize os itens originais
        # em _editor para que fontes_hd consiga reabrir o grupo na próxima sessão.
        dados = json.dumps(itens, ensure_ascii=False).encode("utf8")
        grupo = "regiao-" + hashlib.sha256(dados).hexdigest()[:24] + ".json"
        (tx / "_editor" / grupo).write_bytes(dados)
        saida.append(dict(archive=banco, offset=inicio, width=w, words=w*bits//16, rows=h, stride=64,
                          bpp=bits, clut_offset=q, clut_entries=1 << bits, crop_left=0, file=feitos[chave], grupo_hd=grupo))
    return saida


def estatisticas_hd(entradas):
    """Usar a faixa de números do motor apenas com as molduras HD.
    Respeitar a restauração global e substituições manuais de glifos.
    """
    from pathlib import Path
    config = Path(comum.AQUI) / "Remasterizacao" / "estatisticas-498.json"
    if not config.is_file():
        return
    dados = json.loads(config.read_text(encoding="utf8"))
    caminho = Path(comum.AQUI) / "mod.json"
    mod = json.loads(caminho.read_text(encoding="utf-8-sig"))
    if mod.get("card_layout") not in (None, dados["layout"]):
        return
    arquivos = {e["file"] for e in entradas}
    glifos = {"sheets/complementos/cartas/" + f for f in _GLIFOS_NATIVOS}
    usar = ("sheets/complementos/molduras/frame_monster-0.png" in arquivos
            and not arquivos.intersection(glifos))
    antes = json.dumps(mod)
    if usar:
        mod["card_layout"] = dados["layout"]
        if not any(s.get("key") == "full_bleed" for s in mod["settings"]):
            mod["settings"].append(dados["opcao"])
    else:
        mod.pop("card_layout", None)
        mod["settings"] = [s for s in mod["settings"] if s != dados["opcao"]]
    if json.dumps(mod) != antes:
        tmp = caminho.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(mod, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
        tmp.replace(caminho)


# O vigia e o editor web compartilham este fluxo. dono indica quais camadas refazer para
# um caminho alterado e usam lista as montagens que alimentam cada camada.
class Montador:
    def __init__(self) -> None:
        self.indice = comum.ler_indice()
        guardar_originais(self.indice)
        renomear_pontos(comum.TEXTURAS)
        self.dono: dict[str, set] = {}  # arquivo editavel -> imagens inteiras que ele muda
        for rel, reg in self.indice["imagens"].items():
            self.dono.setdefault(os.path.normcase(comum.editavel(rel)), set()).add(rel)
            for s in reg["sprites"]:
                self.dono.setdefault(os.path.normcase(os.path.join(comum.RECORTADAS, s["arquivo"])), set()).add(rel)
        self.usam: dict[str, list] = {}  # camada -> (imagem montada, registro, pedaco)
        for nome, mreg in self.indice.get("montagens", {}).items():
            for pt in mreg["partes"]:
                self.usam.setdefault(pt["camada"], []).append((nome, mreg, pt))
                self.dono.setdefault(os.path.normcase(os.path.join(comum.INTEIRAS, nome)), set()).add(pt["camada"])
        self.por_codigo: set[str] = set()
        self.no_pacote: dict[str, list[dict]] = {}
        if os.path.isfile(MANIFEST):
            try:
                for e in fontes_hd(json.load(open(MANIFEST, encoding="utf-8-sig"))):
                    if "fonte" not in e:
                        continue
                    if e["fonte"] not in self.indice["imagens"]:  # nome antigo (o extrator renomeou): sai
                        c = os.path.join(comum.TEXTURAS, e["file"])
                        if os.path.isfile(c):
                            os.remove(c)
                        continue
                    self.no_pacote.setdefault(e["fonte"], []).append(e)
            except Exception:
                pass

    # Reconstrua a camada a partir do estado atual de todas as fontes. Manter um recorte antigo
    # por engano também manteria uma substituição depois de restaurar a edição.
    def refazer(self, rel: str) -> None:
        reg = self.indice["imagens"][rel]
        inteira, sprites = editados(reg, rel)
        pecas = montagens_editadas([u for u in self.usam.get(rel, []) if u[0] not in self.por_codigo])
        destino = os.path.join(comum.TEXTURAS, rel)
        if not inteira and not sprites and not pecas:
            if rel in self.no_pacote:
                for velho in self.no_pacote.pop(rel):
                    c = os.path.join(comum.TEXTURAS, velho["file"])
                    if os.path.isfile(c):
                        os.remove(c)
                print(f"  {rel}: igual ao original, saiu do pacote")
            return
        for velho in self.no_pacote.pop(rel, []):
            c = os.path.join(comum.TEXTURAS, velho["file"])
            if os.path.isfile(c):
                os.remove(c)
        tam, entradas = montar(rel, reg, inteira, sprites, pecas)
        if entradas:
            self.no_pacote[rel] = entradas
        elif not inteira and not sprites:
            return  # a montada mudou, mas nao na parte que vem desta imagem: nada a dizer
        partes = (["a camada/inteira"] if inteira else []) + ([f"{len(sprites)} sprite(s)"] if sprites else []) \
            + ([f"{len({p[0] for p in pecas})} imagem(ns) montada(s)"] if pecas else [])
        cols = len({e["file"] for e in entradas})
        print(f"  {rel}: {' + '.join(partes)} -> {tam}, em {cols} pedaco(s), {len(entradas)} entrada(s)")

    # Remonte primeiro as entradas da extração e incorpore as do inspetor. Agrupar antes de
    # expandir as variantes evita que uma cópia de paleta substitua uma edição específica.
    def gravar(self) -> None:
        lista = [dict(e) for es in self.no_pacote.values() for e in es]
        for e in lista:
            e.pop("margens", None)
        try:  # as entradas do montador das telas (sem "fonte") ficam
            with open(MANIFEST, encoding="utf-8-sig") as f:
                lista = [e for e in json.load(f) if "fonte" not in e and not e.get("grupo_hd")] + lista
        except (OSError, ValueError):
            pass
        from Remasterizacao.variantes501 import completar
        lista = completar(agrupar_hd(lista))
        # as margens (do jogo modificado) sairam: a pasta delas, se ficou de um teste, sai tambem
        shutil.rmtree(os.path.join(comum.TEXTURAS, PASTA_MARGENS), ignore_errors=True)
        # Troque o manifesto por inteiro para que leitores não encontrem JSON parcial. Essa troca
        # cobre apenas o manifesto. Os mapas, índices e PNGs são atualizados separadamente.
        tmp = MANIFEST + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(lista, f, ensure_ascii=False, indent=1)
        os.replace(tmp, MANIFEST)
        estatisticas_hd(lista)
        imagens = escrever_personagens(self.indice)
        try:
            escrever_mapa(self.indice, self.no_pacote)
        except Exception as e:  # o mapa do editor nao pode parar o pacote
            print(f"  (mapa do editor: {e})")
        comum.salvar_cache()
        espelhar(imagens)
        print(f"  pacote: {len(self.no_pacote)} imagem(ns), {len(lista)} entrada(s). Reabra a tela no jogo.")

    def video(self) -> None:
        """O MOVIE.mp4 trocado: prepara o video da abertura (videos.py)."""
        try:
            import videos
            videos.preparar()
        except SystemExit as e:
            print(f"  abertura: {e}")
        except Exception as e:
            print(f"  abertura: erro: {e}")

    # O cálculo de por_codigo deve preceder refazer(). Imagens desenhadas pelo hook nativo
    # não devem ser reaplicadas sobre os fragmentos da folha.
    def tudo(self) -> None:
        self.video()
        self.por_codigo = personagens_por_codigo(self.indice)
        for rel in self.indice["imagens"]:
            try:
                self.refazer(rel)
            except Exception as e:  # um arquivo ruim nao para o resto
                print(f"  {rel}: erro: {e}")
        self.gravar()


def fotografar(pastas: list[str]) -> dict[str, tuple[float, int]]:
    out = {}
    for pasta in pastas:
        for raiz, _, arqs in os.walk(pasta):
            for a in arqs:
                if a.lower().endswith(".png"):
                    c = os.path.join(raiz, a)
                    try:
                        st = os.stat(c)
                        out[os.path.normcase(c)] = (st.st_mtime, st.st_size)
                    except OSError:
                        pass
    return out


def main() -> int:
    if not os.path.isfile(comum.INDICE):
        sys.exit("Rode o extrair.bat primeiro.")
    m = Montador()
    print("Conferindo o que ja foi editado...")
    m.tudo()
    if "--uma-vez" in sys.argv:
        return 0
    print()
    print("Vigiando inteiras\\ e recortadas\\ (Ctrl+C para sair). Edite e salve.")
    antes = fotografar([comum.INTEIRAS, comum.PECAS, comum.RECORTADAS])
    mp4 = os.path.join(comum.TEXTURAS, "videos", "MOVIE.mp4")

    def marca_video():
        try:
            st = os.stat(mp4)
            return st.st_mtime, st.st_size
        except OSError:
            return None
    video_antes = marca_video()
    # O vigia usa data e tamanho apenas para encontrar mudanças. refazer() ainda compara os
    # pixels com os originais e pode concluir que a edição não precisa entrar no pacote.
    while True:
        time.sleep(1.0)
        agora = fotografar([comum.INTEIRAS, comum.PECAS, comum.RECORTADAS])
        mudaram = [c for c, v in agora.items() if antes.get(c) != v]
        if marca_video() != video_antes:
            time.sleep(2.0)  # o editor termina de gravar o video
            video_antes = marca_video()
            print(time.strftime("%H:%M:%S") + " - o MOVIE.mp4 mudou")
            m.video()
            espelhar(escrever_personagens(m.indice))
        if not mudaram:
            continue
        time.sleep(0.8)  # o editor termina de gravar
        agora = fotografar([comum.INTEIRAS, comum.PECAS, comum.RECORTADAS])
        afetadas = sorted({r for c in mudaram if c in m.dono for r in m.dono[c]})
        estranhos = [c for c in mudaram if c not in m.dono]
        for c in estranhos:
            print(f"  (ignorado, nao veio do extrator: {c})")
        if afetadas:
            print(time.strftime("%H:%M:%S") + f" - {len(afetadas)} imagem(ns) mudou(aram)")
            m.por_codigo = personagens_por_codigo(m.indice)
            for rel in afetadas:
                try:
                    m.refazer(rel)
                except Exception as e:
                    print(f"  {rel}: erro (o editor ainda estava salvando?): {e}")
                    agora.pop(next((c for c in mudaram if rel in m.dono.get(c, ())), ""), None)
            m.gravar()
        antes = agora


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        pass
