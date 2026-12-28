#!/usr/bin/env python3
"""Extrator completo de sprites do WA_MRG.MRG.

Execute e ele:
  1. acha o disco do jogo (a pasta game\\ do projeto, o .bin), le o WA_MRG.MRG
     de dentro dele (nao muda nada no disco);
  2. varre o WA_MRG inteiro pelos lugares onde o proprio jogo carrega imagens
     (as tabelas do projeto, tools/pc/extract_images.py, copiadas em
     _locais_do_jogo.py): as 722 cartas (arte, faixas e miniatura), os
     retratos, todas as telas (menu de boot, historia, campanha, Free Duel,
     nome, senha, opcoes, game over, resultados, Build Deck, Library), os 7
     campos de duelo, o mapa, os 65 efeitos de duelista e as cenas da historia;
  3. salva cada imagem INTEIRA em inteiras\\ (com a paleta certa; uma por
     paleta quando o jogo le a mesma imagem com mais de uma);
  4. recorta cada sprite (cada grupo de pixels separado por transparencia)
     em recortadas\\<nome da imagem inteira>\\.

Depois rode o montar.bat: ele vigia as duas pastas e monta a textura a cada
edicao.

Uso: extrair.py [--bin caminho.bin | --wa WA_MRG.MRG] [--refazer]
  --refazer  regrava tambem as imagens que voce ja editou (perde as edicoes)
"""
from __future__ import annotations

import argparse
import csv
import glob
import hashlib
import json
import os
import re
import struct
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comum  # noqa: E402

comum.precisa("numpy", "PIL")
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

import _locais_do_jogo as locais  # noqa: E402

WA = "WA_MRG.MRG"
WA_LBA, WA_TAMANHO = 10102, 37748736  # notes/disc-layout.md (se o ISO nao for lido)
SU = "SU.MRG"   # o menu principal (titulo): sheets/menu/a e b (MainMenu_LoadPackageStage)
ARQUIVOS: dict[str, bytes] = {}   # nome do arquivo do disco -> bytes (WA_MRG e SU.MRG)


# --- o disco ---------------------------------------------------------------
# Disco expõe blocos de dados ISO de 2048 bytes mesmo quando o BIN inclui cabeçalhos por setor.
# Os LBAs do diretório apontam para setores, enquanto os tamanhos dos arquivos contam bytes úteis.
class Disco:
    def __init__(self, caminho: str) -> None:
        self.f = open(caminho, "rb")
        inicio = self.f.read(16)
        if inicio[:12] == b"\x00" + b"\xff" * 10 + b"\x00":
            self.bruto, self.dados = 2352, 24  # MODE2/2352: 12 sync + 4 cabecalho + 8 subcabecalho
            if inicio[15] == 1:
                self.dados = 16  # MODE1
        else:
            self.bruto, self.dados = 2048, 0

    def ler(self, lba: int, tamanho: int) -> bytes:
        setores = (tamanho + 2047) // 2048
        if self.bruto == 2048:
            self.f.seek(lba * 2048)
            return self.f.read(tamanho)
        out = bytearray()
        self.f.seek(lba * self.bruto)
        bloco = 1024  # setores por leitura
        while setores > 0:
            n = min(bloco, setores)
            cru = self.f.read(n * self.bruto)
            for i in range(len(cru) // self.bruto):
                out += cru[i * self.bruto + self.dados:i * self.bruto + self.dados + 2048]
            setores -= n
        return bytes(out[:tamanho])

    def achar(self, caminho: list[str]) -> tuple[int, int] | None:
        pvd = self.ler(16, 2048)
        if pvd[1:6] != b"CD001":
            return None
        raiz = pvd[156:156 + 34]
        lba, tam = struct.unpack_from("<I", raiz, 2)[0], struct.unpack_from("<I", raiz, 10)[0]
        for parte in caminho:
            dados = self.ler(lba, tam)
            achou = None
            i = 0
            while i < len(dados):
                n = dados[i]
                if n == 0:
                    i = (i // 2048 + 1) * 2048  # o resto do setor e vazio
                    continue
                nome = dados[i + 33:i + 33 + dados[i + 32]].decode("ascii", "replace").split(";")[0]
                if nome.upper() == parte.upper():
                    achou = struct.unpack_from("<I", dados, i + 2)[0], struct.unpack_from("<I", dados, i + 10)[0]
                    break
                i += n
            if not achou:
                return None
            lba, tam = achou
        return lba, tam


# As tabelas de coordenadas em codigo_telas.py correspondem à edição americana. Uma imagem
# de outra edição pode ter arquivos com os mesmos nomes e endereços internos incompatíveis.
def ler_wa(args) -> bytes:
    if args.wa or (args.bin and os.path.realpath(args.bin) != os.path.realpath(comum.DISCO_USA)):
        sys.exit("Este projeto usa apenas o BIN americano em " + comum.DISCO_USA)
    if not os.path.isfile(comum.DISCO_USA):
        sys.exit(f"Não encontrei o disco do projeto: {comum.DISCO_USA}")
    disco = Disco(comum.DISCO_USA)
    onde = disco.achar(["DATA", WA])
    if not onde:
        print("  (nao li o diretorio do disco; usando a posicao conhecida do WA_MRG)")
        onde = (WA_LBA, WA_TAMANHO)
    print(f"Lendo {WA} de {comum.DISCO_USA} (LBA {onde[0]}, {onde[1]:,} bytes)")
    return disco.ler(*onde)


def ler_su(args) -> bytes | None:
    """O SU.MRG (o menu principal), do mesmo disco; None se nao achar."""
    candidatos = [comum.DISCO_USA]
    for c in candidatos:
        if c and os.path.isfile(c):
            d = Disco(c)
            onde = d.achar(["DATA", SU])
            if onde:
                print(f"Lendo {SU} de {c} (LBA {onde[0]}, {onde[1]:,} bytes)")
                return d.ler(*onde)
    return None


def ler_slus(args) -> bytes | None:
    """O executavel do jogo (SLUS_014.11): o banco de exibicao padrao (as cenas da historia) fica nele."""
    candidatos = [comum.DISCO_USA]
    for c in candidatos:
        if c and os.path.isfile(c):
            d = Disco(c)
            onde = d.achar(["SLUS_014.11"])
            if onde:
                return d.ler(*onde)
    return None


# --- os lugares das imagens: as tabelas do projeto, sem gravar nada --------
# A subclasse reaproveita as tabelas do extrator original. image() coleta pedidos para processar
# as colunas em conjunto mais tarde, quando já conhecemos todas as leituras de cada folha.
class Locais(locais.Extractor):
    def __init__(self, wa: bytes, su: bytes | None = None) -> None:
        super().__init__("", "")
        self.archives[WA] = wa
        if su:
            self.archives[SU] = su
        self.pedidos: list[dict] = []

    def image(self, archive, offset, words, rows, bpp, clut_offset, path, alias, clut_entries=None,
              stride=None, row_offsets=None, crop=None, sheet=None, column=0):
        if archive not in ARQUIVOS:
            return
        entries = clut_entries if clut_entries is not None else {4: 16, 8: 256, 16: 0}[bpp]
        # Uma mesma faixa de bytes pode aparecer com paletas e recortes distintos. A chave deve
        # preservar essas alternativas mesmo que o endereço de origem coincida.
        identidade = (archive, offset, words, rows, bpp, clut_offset if entries else None, stride, crop)
        if identidade in self.emitted:
            return
        self.emitted.add(identidade)
        self.pedidos.append(dict(offset=offset, words=words, rows=rows, bpp=bpp, clut_offset=clut_offset or 0,
                                 clut_entries=entries, stride=words if stride is None else stride,
                                 crop=crop, path=path.replace(os.sep, "/"), alias=alias, sheet=sheet,
                                 column=column, archive=archive))


def nomes_das_cartas() -> dict[int, str]:
    csvs = [os.path.join(comum.REPO, "notes", "card-catalog.csv")]
    for c in csvs:
        if not os.path.isfile(c):
            continue
        try:
            with open(c, encoding="utf-8") as f:
                linhas = list(csv.DictReader(f))
            if not linhas:
                continue
            chaves = {k.lower(): k for k in linhas[0]}
            num = next((chaves[k] for k in ("card_number", "number", "id", "card", "no") if k in chaves), None)
            nome = next((chaves[k] for k in ("name", "card_name", "nome") if k in chaves), None)
            if num and nome:
                return {int(l[num]): l[nome] for l in linhas if str(l[num]).strip().isdigit()}
        except Exception:
            pass
    return {}


# --- decodificar ------------------------------------------------------------
def expandir(cores: np.ndarray) -> np.ndarray:
    """Palavras de 15 bits -> RGBA, como o jogo expande (c << 3 | c >> 2); 0 e transparente."""
    r, g, b = cores & 31, (cores >> 5) & 31, (cores >> 10) & 31
    out = np.zeros(cores.shape + (4,), np.uint8)
    out[..., 0] = (r << 3) | (r >> 2)
    out[..., 1] = (g << 3) | (g >> 2)
    out[..., 2] = (b << 3) | (b >> 2)
    out[..., 3] = np.where(cores == 0, 0, 255)
    out[cores == 0] = 0
    return out


# offset e clut_offset contam bytes. words e stride contam palavras de 16 bits. Separe os
# índices de paleta do menos para o mais significativo antes de recortar em pixels.
def decodificar(wa: bytes, p: dict) -> np.ndarray:
    wa = ARQUIVOS.get(p.get("archive", WA), wa)   # a imagem pode ser do SU.MRG
    words, rows, stride = p["words"], p["rows"], p["stride"]
    pal = np.zeros(256, np.uint16)
    if p["clut_entries"]:
        n = p["clut_entries"]
        pal[:n] = np.frombuffer(wa, "<u2", n, p["clut_offset"])
    linhas = [np.frombuffer(wa, "<u2", words, p["offset"] + y * stride * 2) for y in range(rows)]
    w = np.stack(linhas)
    if p["bpp"] == 16:
        img = expandir(w)
    elif p["bpp"] == 8:
        idx = np.stack([w & 0xFF, w >> 8], axis=2).reshape(rows, words * 2)
        img = expandir(pal[idx])
    else:
        idx = np.stack([w & 15, (w >> 4) & 15, (w >> 8) & 15, w >> 12], axis=2).reshape(rows, words * 4)
        img = expandir(pal[idx])
    if p["crop"]:
        esq, larg = p["crop"]
        img = img[:, esq:esq + larg]
    return np.ascontiguousarray(img)


# --- recortar ----------------------------------------------------------------
def caixas(alfa: np.ndarray, folga: int = 1) -> list[tuple[int, int, int, int]]:
    """Cada grupo de pixels visiveis (encostados, ate `folga` px de distancia) -> x, y, w, h."""
    h, w = alfa.shape
    pai: list[int] = []

    def raiz(i):
        while pai[i] != i:
            pai[i] = pai[pai[i]]
            i = pai[i]
        return i

    trechos = []  # por linha: (x0, x1, id)
    anteriores: list[tuple[int, int, int]] = []
    caixa: list[list[int]] = []
    for y in range(h):
        linha = alfa[y]
        if not linha.any():
            anteriores = []
            continue
        d = np.diff(np.concatenate(([0], linha.astype(np.int8), [0])))
        ini, fim = np.flatnonzero(d == 1), np.flatnonzero(d == -1)
        atuais = []
        for x0, x1 in zip(ini.tolist(), fim.tolist()):
            i = len(pai)
            pai.append(i)
            caixa.append([x0, y, x1, y + 1])
            for a0, a1, j in anteriores:
                if x0 < a1 + folga and a0 < x1 + folga:  # encosta (8-vizinhanca)
                    ri, rj = raiz(i), raiz(j)
                    if ri != rj:
                        pai[ri] = rj
            atuais.append((x0, x1, i))
        anteriores = atuais
        trechos.append(atuais)
    grupos: dict[int, list[int]] = {}
    for i in range(len(pai)):
        r = raiz(i)
        c = caixa[i]
        g = grupos.get(r)
        if g is None:
            grupos[r] = list(c)
        else:
            g[0], g[1], g[2], g[3] = min(g[0], c[0]), min(g[1], c[1]), max(g[2], c[2]), max(g[3], c[3])
    bx = list(grupos.values())
    # caixas que se cruzam viram uma so: os recortes nunca se sobrepoem
    mudou = True
    while mudou:
        mudou = False
        bx.sort()
        i = 0
        while i < len(bx):
            j = i + 1
            while j < len(bx):
                a, b = bx[i], bx[j]
                if a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]:
                    bx[i] = [min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])]
                    del bx[j]
                    mudou = True
                else:
                    j += 1
            i += 1
    bx.sort(key=lambda c: (c[1], c[0]))
    return [(c[0], c[1], c[2] - c[0], c[3] - c[1]) for c in bx]


# Mantenha esta normalização em sincronia com comum.hash_arquivo. O editor compara seus
# resultados para decidir se um recurso local precisa ser preservado durante a reextração.
def digest_limpo(img: np.ndarray) -> str:
    a = img.copy()
    a[a[:, :, 3] == 0] = 0
    return hashlib.sha1(f"{img.shape[1]}x{img.shape[0]}".encode() + a.tobytes()).hexdigest()


def salvar(img: np.ndarray, caminho: str) -> None:
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    Image.fromarray(img, "RGBA").save(caminho, optimize=False, compress_level=6)


def entrada_de(p: dict, largura: int) -> dict:
    return {"archive": p.get("archive", WA), "offset": p["offset"], "words": p["words"], "rows": p["rows"], "bpp": p["bpp"],
            "width": largura, "crop_left": p["crop"][0] if p["crop"] else 0,
            "clut_offset": p["clut_offset"], "clut_entries": p["clut_entries"], "stride": p["stride"],
            "alias": p["alias"]}


def registrar(indice, estado, rel, img, base, mascara, partes) -> None:
    """Uma imagem editavel: `img` vai para inteiras\\rel, `base` (a leitura inteira, sem mascara) para
    .originais; `mascara` (grade de blocos) diz onde a camada vale; `partes`: (x, largura, entradas)
    = os pedacos que o jogo carrega (uma coluna de 64 palavras cada)."""
    h, w = img.shape[:2]
    # Duas máscaras podem exibir os mesmos pixels sobre bases diferentes. Deduplique apenas o par
    # inteiro para que a futura remontagem preserve o conteúdo encoberto de cada origem.
    digest = digest_limpo(img) + digest_limpo(base)
    if digest in estado["por_pixels"]:  # a mesma figura em outro pacote: um arquivo so
        reg = indice["imagens"][estado["por_pixels"][digest]]
        for parte, (_, _, ents) in zip(reg["partes"], partes):
            parte["entradas"] += ents
        return estado["por_pixels"][digest]
    estado["por_pixels"][digest] = rel
    destino = comum.editavel(rel)
    salvar(base, os.path.join(comum.ORIGINAIS, rel))
    velho = estado["antigo"].get("imagens", {}).get(rel)
    if not estado["refazer"] and velho and os.path.isfile(destino) and comum.hash_rapido(destino) != velho["hash"]:
        estado["preservadas"] += 1  # voce ja editou: fica como esta
    else:
        salvar(img, destino)
        comum.lembrar(destino, digest_limpo(img))
    reg = {"w": w, "h": h, "hash": digest_limpo(img), "mascara": mascara, "sprites": [],
           "partes": [{"x": x, "w": pw, "entradas": ents} for x, pw, ents in partes]}
    # Uma edição da imagem inteira e outra de um recorte podem coexistir. Confira o hash de cada
    # saída independentemente, inclusive quando a inteira foi preservada logo acima.
    bx = [b for b in caixas(img[:, :, 3] > 0) if b[2] * b[3] >= 4]  # pontinhos soltos ficam so na inteira
    if len(bx) > 1 or (bx and (bx[0][2] < w or bx[0][3] < h)):
        pasta = os.path.join(comum.RECORTADAS, rel[:-4])
        velhos = {s["arquivo"]: s for s in (velho or {}).get("sprites", [])}
        for k, (x, y, cw, ch) in enumerate(bx):
            nome = f"{k + 1:03d}_x{x}_y{y}_{cw}x{ch}.png"
            caminho = os.path.join(pasta, nome)
            pedaco = img[y:y + ch, x:x + cw]
            hs = digest_limpo(pedaco)
            relp = rel[:-4] + "/" + nome
            vs = velhos.get(relp)
            if not estado["refazer"] and vs and os.path.isfile(caminho) and comum.hash_rapido(caminho) != vs["hash"]:
                estado["preservadas"] += 1
            else:
                salvar(pedaco, caminho)
                comum.lembrar(caminho, hs)
            reg["sprites"].append({"arquivo": relp, "x": x, "y": y, "w": cw, "h": ch, "hash": hs})
        estado["sprites"] += len(bx)
    indice["imagens"][rel] = reg
    return rel


PPW = {4: 4, 8: 2, 16: 1}  # pixels por palavra


def aspereza(img: np.ndarray) -> float | None:
    """Quanto a cor pula de um pixel ao vizinho (so entre pixels visiveis). Lida do jeito errado
    (8 bits como 4, ou com a paleta errada) a imagem vira chuvisco e isso dispara."""
    op = img[:, :, 3] > 0
    rgb = img[:, :, :3].astype(np.int32)
    mh, mv = op[:, 1:] & op[:, :-1], op[1:] & op[:-1]
    n = int(mh.sum() + mv.sum())
    if n < 24:
        return None
    hz = np.abs(np.diff(rgb, axis=1)).sum(2)[mh].sum()
    vt = np.abs(np.diff(rgb, axis=0)).sum(2)[mv].sum()
    return float(hz + vt) / n


def coerencia(img: np.ndarray) -> float | None:
    """Diferenca entre vizinhos / diferenca entre pixels ao acaso (so os visiveis). Perto de 0: imagem
    de verdade; perto de 1: chuvisco (profundidade ou paleta errada). Uma imagem quase lisa (pouca cor)
    fica no meio: nao ganha so por ser escura."""
    op = img[:, :, 3] > 0
    rgb = img[:, :, :3].astype(np.int32)
    mh, mv = op[:, 1:] & op[:, :-1], op[1:] & op[:-1]
    n = int(mh.sum() + mv.sum())
    if n < 24:
        return None
    viz = (np.abs(np.diff(rgb, axis=1)).sum(2)[mh].sum() + np.abs(np.diff(rgb, axis=0)).sum(2)[mv].sum()) / n
    cores = rgb[op]
    rng = np.random.default_rng(0)
    a, b = cores[rng.integers(0, len(cores), 4000)], cores[rng.integers(0, len(cores), 4000)]
    acaso = np.abs(a - b).sum(1).mean()
    if acaso < 12:  # quase uma cor so
        return 0.5
    return float(viz / acaso)


def emendas(tela: np.ndarray, pecas: list, x0: int, y0: int) -> float | None:
    """Nas emendas entre pedacos vizinhos, quanto a cor salta, comparado com o salto logo ao lado
    (dentro dos pedacos). ~1: os pedacos continuam um no outro (mesma imagem); muito mais: nao.
    None se nenhum pedaco encosta em outro."""
    rgb = tela[:, :, :3].astype(np.int32)
    op = tela[:, :, 3] > 0
    saltos, dentro = [], []
    caixas = [(pt["dx"] - x0, pt["dy"] - y0, pt["w"], pt["h"]) for pt, *_ in pecas]
    for (ax, ay, aw, ah) in caixas:
        for (bx, by, bw, bh) in caixas:
            if bx == ax + aw and by < ay + ah and ay < by + bh and 1 <= bx < tela.shape[1] - 1:  # b a direita
                y_0, y_1 = max(ay, by), min(ay + ah, by + bh)
                m = op[y_0:y_1, bx - 1] & op[y_0:y_1, bx]
                m2 = op[y_0:y_1, bx - 2] & op[y_0:y_1, bx - 1] if bx >= 2 else m
                if m.any() and m2.any():
                    saltos.append(np.abs(rgb[y_0:y_1, bx] - rgb[y_0:y_1, bx - 1]).sum(1)[m].mean())
                    dentro.append(np.abs(rgb[y_0:y_1, bx - 1] - rgb[y_0:y_1, bx - 2]).sum(1)[m2].mean())
            if by == ay + ah and bx < ax + aw and ax < bx + bw and 2 <= by < tela.shape[0]:  # b embaixo
                x_0, x_1 = max(ax, bx), min(ax + aw, bx + bw)
                m = op[by - 1, x_0:x_1] & op[by, x_0:x_1]
                m2 = op[by - 2, x_0:x_1] & op[by - 1, x_0:x_1]
                if m.any() and m2.any():
                    saltos.append(np.abs(rgb[by, x_0:x_1] - rgb[by - 1, x_0:x_1]).sum(1)[m].mean())
                    dentro.append(np.abs(rgb[by - 1, x_0:x_1] - rgb[by - 2, x_0:x_1]).sum(1)[m2].mean())
    if not saltos:
        return None
    return float(np.mean(saltos) / (np.mean(dentro) + 8))


# Compare regiões em palavras para que candidatas de 4 e 8 bits disputem a mesma área do disco.
# Uma região sem amostras suficientes não fornece evidência para escolher uma leitura.
def melhor(leituras: dict, cands: list, x0: int, y0: int, ww: int, hh: int):
    """A leitura certa de um bloco (x0, y0, ww, hh em palavras/linhas): primeiro a profundidade,
    depois a paleta, a menos aspera. None se o bloco esta vazio."""
    notas = []
    for r in cands:
        ppw = PPW[r[0]]
        s = aspereza(leituras[r][y0:y0 + hh, x0 * ppw:(x0 + ww) * ppw])
        if s is not None:
            notas.append((s, r))
    if not notas:
        return None, None
    notas.sort()
    return notas[0][1], notas[0][0]


def folha(indice, estado, wa: bytes, stem: str, ps: list[dict]) -> dict:
    """Uma tela inteira: as colunas lado a lado (como ficam na VRAM), e uma camada por leitura,
    cada uma so com os blocos em que ela e a leitura certa."""
    colunas = sorted({p["column"] for p in ps})
    ncol = max(colunas) + 1
    linhas = max(p["rows"] for p in ps)
    por_leitura: dict[tuple, dict[int, dict]] = {}
    for p in ps:
        por_leitura.setdefault((p["bpp"], p["clut_offset"]), {})[p["column"]] = p
    leituras = {}
    for r, cols in por_leitura.items():
        ppw = PPW[r[0]]
        tela = np.zeros((linhas, ncol * 64 * ppw, 4), np.uint8)
        for c, p in cols.items():
            img = decodificar(wa, p)
            tela[:img.shape[0], c * 64 * ppw:c * 64 * ppw + img.shape[1]] = img
        leituras[r] = tela
    # a grade: blocos de 16 palavras x 16 linhas; cada um com a leitura certa
    GX, GY = 16, 16
    gw, gh = ncol * 64 // GX, (linhas + GY - 1) // GY
    grade = [[None] * gw for _ in range(gh)]
    if len(leituras) == 1:
        r0 = next(iter(leituras))
        grade = [[r0] * gw for _ in range(gh)]
    else:
        for c in range(ncol):
            cands = [r for r in leituras if c in por_leitura[r]]
            for sy in range(gh):
                # o setor inteiro (64 palavras x 16 linhas) decide; um bloco so troca se for bem melhor
                setor, _ = melhor(leituras, cands, c * 64, sy * GY, 64, GY)
                for bx_ in range(64 // GX):
                    gx = c * 64 // GX + bx_
                    r, s = melhor(leituras, cands, gx * GX, sy * GY, GX, GY)
                    if setor is None:
                        grade[sy][gx] = r
                        continue
                    so_setor = aspereza(leituras[setor][sy * GY:(sy + 1) * GY,
                                                        gx * GX * PPW[setor[0]]:(gx + 1) * GX * PPW[setor[0]]])
                    grade[sy][gx] = r if (r and s is not None and so_setor is not None and s < 0.6 * so_setor) \
                        else setor
    # um bloco sozinho no meio de outra leitura segue os vizinhos (a maioria dos 4 lados)
    for _ in range(2):
        nova = [row[:] for row in grade]
        for sy in range(gh):
            for gx in range(gw):
                viz = [grade[y][x] for y, x in ((sy - 1, gx), (sy + 1, gx), (sy, gx - 1), (sy, gx + 1))
                       if 0 <= y < gh and 0 <= x < gw and grade[y][x]]
                for r in set(viz):
                    if r != grade[sy][gx] and viz.count(r) >= 3 and (gx * GX) // 64 in por_leitura[r]:
                        nova[sy][gx] = r
        grade = nova
    usadas = {}
    for row in grade:
        for r in row:
            if r:
                usadas[r] = usadas.get(r, 0) + 1
    ordem = sorted(usadas, key=lambda r: -usadas[r])
    info = {"grade": grade, "leituras": leituras, "rel_de": {}, "ncol": ncol, "linhas": linhas, "GX": GX, "GY": GY}
    # A máscara registra a escolha por bloco para montar.montar(). Os zeros preservam os bytes
    # da base, mesmo onde a prévia desta camada é transparente.
    for k, r in enumerate(ordem, 1):
        bpp, clut = r
        ppw = PPW[bpp]
        base = leituras[r]
        img = np.zeros_like(base)
        mascara = []
        for sy in range(gh):
            linha = ""
            for gx in range(gw):
                if grade[sy][gx] == r:
                    linha += "1"
                    img[sy * GY:(sy + 1) * GY, gx * GX * ppw:(gx + 1) * GX * ppw] = \
                        base[sy * GY:(sy + 1) * GY, gx * GX * ppw:(gx + 1) * GX * ppw]
                else:
                    linha += "0"
            mascara.append(linha)
        if not img[:, :, 3].any():
            continue
        nome = f"{stem}/camada_{k:02d}_{bpp}b" + (f"_p{clut:x}" if bpp != 16 else "") + ".png"
        partes = []
        for c in range(ncol):
            p = por_leitura[r].get(c)
            ents = [entrada_de(p, 64 * ppw)] if p else []
            partes.append((c * 64 * ppw, 64 * ppw, ents))
        info["rel_de"][r] = registrar(indice, estado, nome, img, base,
                                      {"bloco_w": GX * ppw, "bloco_h": GY, "linhas": mascara}, partes)
    return info



def salvar_dono(nome: str, dono: np.ndarray, partes: list) -> list:
    """O mapa de qual pedaco aparece em cada pixel de uma imagem montada (.originais/<nome>.dono.png, o id + 1;
    0 = nenhum). O montar.py so devolve a cada pedaco os pixels dele: o que fica escondido embaixo de outro
    pedaco (o corpo embaixo dos olhos) nao recebe nada. Devolve so os pedacos que aparecem."""
    mapa = np.where(dono >= 0, dono + 1, 0).astype(np.uint16)
    caminho = os.path.join(comum.ORIGINAIS, nome[:-4] + ".dono.png")
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    Image.fromarray(mapa).save(caminho)
    usados = set(np.unique(mapa).tolist())
    return [p for p in partes if p.get("id") is None or p["id"] + 1 in usados]

# O retrato é uma composição vinculada às partes extraídas. Mantenha os vínculos para que
# uma edição na tela de Free Duel volte às entradas de textura que o jogo consulta.
def montar_retratos_free_duel(indice, estado, wa: bytes, rels: dict) -> int:
    """Os 40 retratos do Free Duel (FreeDuel_Init, screen_runtime.c: registros de 0x980 bytes em 0xF55000,
    24 palavras x 48 linhas de 8 bits e a paleta de 64 cores logo depois), cada um com o nome do duelista
    (Tables_DuelistNames, src/pc/cards/tables.c; o registro 0 e o icone do Build Deck, o N e o duelista N), e a grade com todos, no espaco que a tela da a cada um
    (56 x 52). Cada um volta para o retrato de onde saiu (o mesmo arquivo do retrato da campanha, quando o
    disco usa a mesma figura nos dois)."""
    import codigo_telas
    feitas = 0
    montagens = estado.setdefault("montagens", indice.setdefault("montagens", {}))
    retratos = []
    for i in range(40):
        rel = rels.get(f"portraits/freeduel-{i:02d}.png")
        if not rel or rel not in indice["imagens"]:
            continue
        base = 0xF55000 + i * 0x980
        p = dict(offset=base, words=24, rows=48, bpp=8, clut_offset=base + 0x900, clut_entries=64, stride=24, crop=None)
        img = decodificar(wa, p)
        if not img[:, :, 3].any():
            continue
        retratos.append((i, img, rel))

    def gravar(nome, img, partes):
        nonlocal feitas
        d = digest_limpo(img)
        salvar(img, os.path.join(comum.ORIGINAIS, nome))
        destino = os.path.join(comum.INTEIRAS, nome)
        velho = estado["antigo"].get("montagens", {}).get(nome)
        if not estado["refazer"] and velho and os.path.isfile(destino) and comum.hash_rapido(destino) != velho["hash"]:
            estado["preservadas"] += 1
        else:
            salvar(img, destino)
            comum.lembrar(destino, d)
        montagens[nome] = {"w": img.shape[1], "h": img.shape[0], "hash": d, "partes": partes}
        feitas += 1

    for i, img, rel in retratos:
        nome = "Build_Deck" if i == 0 else codigo_telas.nome_duelista(i)  # o registro 0 e o icone do Build Deck
        gravar(f"montadas/free_duel/retratos/{i:02d}_{nome}.png", img,
               [{"camada": rel, "x": 0, "y": 0, "w": 48, "h": 48, "fx": 0, "fy": 0, "espelho": False}])
    # a tela inteira como o jogo mostra (FreeDuel_Init): o painel, a primeira pagina de retratos na grade
    # (5 x 3 visiveis na janela: x = coluna * 56 + 20, y = linha * 52 + 40) e a moldura por cima
    pq = estado.get("primeiro_quadro", {})
    moldura, painel = pq.get(("free_duel", 0, 0, 0)), pq.get(("free_duel", 0, 0, 1))
    if moldura and painel and retratos:
        tela = np.zeros((240, 320, 4), np.uint8)
        partes = []

        dono = np.full((240, 320), -1, np.int32)

        def por(img, ps, x, y, dn):
            h, w = img.shape[:2]
            x0, y0 = max(0, x), max(0, y)
            x1, y1 = min(320, x + w), min(240, y + h)
            if x1 <= x0 or y1 <= y0:
                return
            pedaco = img[y0 - y:y1 - y, x0 - x:x1 - x]
            vis = pedaco[:, :, 3] > 0
            tela[y0:y1, x0:x1][vis] = pedaco[vis]
            base_id = len(partes)
            dono[y0:y1, x0:x1][vis] = dn[y0 - y:y1 - y, x0 - x:x1 - x][vis] + base_id
            partes.extend(dict(p, fx=p["fx"] + x, fy=p["fy"] + y, id=p["id"] + base_id) for p in ps)

        por(painel[0], painel[1], painel[2], painel[3], painel[4])
        um = np.zeros((48, 48), np.int32)
        for k, (i, img, rel) in enumerate(retratos[:15]):
            por(img, [{"camada": rel, "x": 0, "y": 0, "w": 48, "h": 48, "fx": 0, "fy": 0, "espelho": False, "id": 0}],
                (k % 5) * 56 + 20, (k // 5) * 52 + 40, um)
        por(moldura[0], moldura[1], moldura[2], moldura[3], moldura[4])
        # pedaco que sai da tela nao pode voltar (o recorte iria fora): so os que cabem inteiros
        for p in partes:
            if not (p["fx"] >= 0 and p["fy"] >= 0 and p["fx"] + p["w"] <= 320 and p["fy"] + p["h"] <= 240):
                dono[dono == p["id"]] = -2
        gravar("montadas/free_duel/tela_completa.png", tela, salvar_dono("montadas/free_duel/tela_completa.png", dono, partes))
    if retratos:
        colunas = 5
        linhas = (len(retratos) + colunas - 1) // colunas
        grade = np.zeros((linhas * 52 - 4, colunas * 56 - 8, 4), np.uint8)
        partes = []
        for k, (i, img, rel) in enumerate(retratos):
            fx, fy = (k % colunas) * 56, (k // colunas) * 52
            grade[fy:fy + 48, fx:fx + 48] = img
            partes.append({"camada": rel, "x": 0, "y": 0, "w": 48, "h": 48, "fx": fx, "fy": fy, "espelho": False})
        gravar("montadas/free_duel/retratos_todos.png", grade, partes)
    return feitas


def montar_bancos(indice, estado, wa: bytes, sheets, infos: dict, slus: bytes | None = None) -> int:
    """Le todos os bancos de exibicao do WA_MRG (bancos.py) e monta cada quadro de objeto com os
    pedacos que ele usa, cada um no lugar que o jogo poe. O banco nao diz a pagina base nem a paleta
    (quem cria o objeto no codigo diz): a pagina e a que encaixa mais pedacos nas telas do pacote, e
    a leitura (profundidade + paleta) a que deixa a imagem montada lisa. Cada pedaco lembra de qual
    leitura e de onde veio, para o montar.py desmontar a edicao de volta."""
    import bancos
    achados = bancos.achar_bancos(wa, 0, len(wa))
    feitas = 0
    vistos: dict[str, str] = {}
    estado["montagens"] = indice.setdefault("montagens", {})
    linhas_col = {}
    for s in sheets:
        linhas_col[s.stem] = [min(16, s.sectors - c * 16) * 16 for c in range((s.sectors + 15) // 16)]

    def palavras(s, lx, ly, ww, h):
        """Um retangulo de palavras da folha (colunas de 64 palavras, 0x8000 bytes cada)."""
        out = np.zeros((h, ww), np.uint16)
        for x in range(ww):
            c, cx = (lx + x) // 64, (lx + x) % 64
            if c >= len(linhas_col[s.stem]):
                return None
            n = min(h, linhas_col[s.stem][c] - ly)
            if n <= 0:
                return None
            dados = ARQUIVOS.get(s.archive, wa)   # a folha pode ser do SU.MRG
            at = s.base + c * 0x8000 + ly * 128 + cx * 2
            if at + (n - 1) * 128 + 2 > len(dados):
                return None
            out[:n, x] = np.frombuffer(dados, "<u2", (n - 1) * 64 + 1, at)[::64]
        return out

    fonte_pal = [wa]   # de onde vem a paleta da tela de agora (o SU.MRG no menu)

    def pintar(w, bpp, clut):
        pal = np.zeros(256, np.uint16)
        ne = {4: 16, 8: 256, 16: 0}[bpp]
        if ne:
            if clut + ne * 2 > len(fonte_pal[0]):
                return None
            pal[:ne] = np.frombuffer(fonte_pal[0], "<u2", ne, clut)
        h, ww = w.shape
        if bpp == 16:
            return expandir(w)
        if bpp == 8:
            return expandir(pal[np.stack([w & 0xFF, w >> 8], axis=2).reshape(h, ww * 2)])
        return expandir(pal[np.stack([w & 15, (w >> 4) & 15, (w >> 8) & 15, w >> 12], axis=2).reshape(h, ww * 4)])

    def onde(pt, f, base_pag, bpp, cands):
        # 8 bits (DISPLAY_OBJECT_ATTRIBUTE_8BPP, "wide"): o jogo dobra a pagina do quadro e a do pedaco
        if bpp == 8:
            pag = base_pag + f["pagina"] * 2 + pt["pagina_mais"] * 2
        else:
            pag = base_pag + f["pagina"] + pt["pagina_mais"]
        ppw = PPW[bpp]
        wx = (pag & 15) * 64 + pt["u"] // ppw
        wy = ((pag >> 4) & 1) * 256 + pt["v"]
        ww = max(1, pt["w"] // ppw)
        for s in cands:
            lx, ly = wx - s.x, wy - s.y
            if 0 <= lx and lx + ww <= len(linhas_col[s.stem]) * 64 and 0 <= ly and ly + pt["h"] <= 256:
                return s, lx, ly, ww
        return None

    # Um objeto pode exigir uma combinação de bits e paleta ausente na prévia da folha.
    # Registre essa leitura sob demanda para que também tenha um caminho de edição reversível.
    def leitura_de(s, bpp, clut) -> str:
        """O nome (no indice) da leitura inteira da folha com esta profundidade e paleta: a camada,
        se ha uma, ou uma leitura escondida (so em .originais) para o montar.py ter onde colar."""
        inf = infos.get(s.stem)
        if inf and (bpp, clut) in inf["rel_de"]:
            return inf["rel_de"][(bpp, clut)]
        rel = f"{s.stem}/.leitura_{bpp}b_p{clut:x}.png"
        if rel in indice["imagens"]:
            return rel
        ppw = PPW[bpp]
        ncol = len(linhas_col[s.stem])
        base = np.zeros((256, ncol * 64 * ppw, 4), np.uint8)
        partes = []
        for c, rows in enumerate(linhas_col[s.stem]):
            p = dict(offset=s.base + c * 0x8000, words=64, rows=rows, bpp=bpp, clut_offset=clut,
                     clut_entries={4: 16, 8: 256, 16: 0}[bpp], stride=64, crop=None,
                     alias=f"{s.alias}, coluna {c}, {bpp} bits, paleta 0x{clut:x} (usada por um objeto)",
                     archive=s.archive)
            im = decodificar(wa, p)
            base[:rows, c * 64 * ppw:(c + 1) * 64 * ppw] = im
            partes.append({"x": c * 64 * ppw, "w": 64 * ppw, "entradas": [entrada_de(p, 64 * ppw)]})
        salvar(base, os.path.join(comum.ORIGINAIS, rel))
        indice["imagens"][rel] = {"w": base.shape[1], "h": 256, "hash": "", "mascara": None, "sprites": [],
                                  "partes": partes, "oculta": True}
        return rel

    padrao = None   # o banco padrao do executavel (tail_data_start = 0x801AC000, SLUS +0x19C800)
    if slus and len(slus) > 0x19C800 + 0x3000:
        try:
            padrao = bancos.ler_banco(slus[0x19C800:0x19C800 + 0x3000])
        except (IndexError, struct.error):
            padrao = None
    trabalhos = []
    import codigo_telas as _ct
    cobertos = _ct.bancos_cobertos()
    for off, banco in sorted(achados.items()):
        # as folhas do mesmo pacote: carregadas antes do banco, e com a paleta logo antes dele
        cands = [s for s in sheets if s.archive == WA and s.stem in linhas_col and s.base <= off < s.base + 0x80000
                 and any(0 <= off - clut < 0x10000 for bpp, clut, _ in s.variants if bpp != 16)]
        if cands and off not in cobertos:
            trabalhos.append((f"banco_{off:x}", banco, cands, None))
    if padrao:
        # os objetos que o codigo cria sem dizer o banco usam o do executavel (DisplayObject_AcquireSlot):
        # o verso de carta, paineis, cursores... de qualquer tela. Tenta cada tela; so fica o que encaixa bem.
        grupos: dict[str, list] = {}
        for s in sheets:
            if s.archive == WA and s.stem in linhas_col and s.stem.startswith("sheets/") and "/effects/" not in s.stem:
                g = s.stem.rsplit("/", 1)[0] if "/duel/" not in s.stem else s.stem.split("-p")[0]
                grupos.setdefault(g, []).append(s)
        sem_cenas = {"caminhos": {k: v for k, v in padrao["caminhos"].items() if k[0] != 2},
                     "quadros": padrao["quadros"]}
        for g, ss in sorted(grupos.items()):
            if os.environ.get("SPRITES_TENTAR_EXECUTAVEL"):  # desligado: encaixa errado sem saber de que tela e
                trabalhos.append(("executavel", sem_cenas, ss, 0.30))
    for rotulo_b, banco, cands, limite in trabalhos:
        off = 0
        leituras = []
        setores_pal = set()
        for s in cands:
            for bpp, clut, _ in s.variants:
                if (bpp, clut) not in leituras:
                    leituras.append((bpp, clut))
                if bpp != 16:
                    setores_pal.add(clut - clut % 0x800)
        conhecidas = set(leituras)
        # todas as paletas dos setores de paleta do pacote (as conhecidas sao so as que um dump viu)
        for sp in sorted(setores_pal):
            for o in range(sp, sp + 0x800, 0x20):
                if any(wa[o:o + 0x20]) and (4, o) not in leituras:
                    leituras.append((4, o))
        todas = [(f, pt) for f in banco["quadros"].values() for pt in f["partes"]]
        paginas = {0}
        for s in cands:
            p0 = (s.x // 64) + (s.y // 256) * 16
            paginas |= {p0 + c for c in range(len(linhas_col[s.stem]))}

        def encaixa(p, lista=None):
            n = 0
            for f, pt in (todas if lista is None else lista):
                for bpp in (4, 8):
                    o = onde(pt, f, p, bpp, cands)
                    if o and (w := palavras(*o[:3], o[3], pt["h"])) is not None and w.any():
                            n += 1
                            break
            return n
        base_pag = max(sorted(paginas), key=encaixa) if limite is None else 0
        # cada objeto pode ter a sua pagina base (os dois lados de um registro de efeito, por exemplo)
        base_obj: dict[int, int] = {}
        if limite is None:
            for i_ in sorted({k[0] for k in banco["caminhos"]}):
                lista = [(banco["quadros"][q], pt) for k, qs in banco["caminhos"].items() if k[0] == i_
                         for q in set(qs) for pt in banco["quadros"][q]["partes"]]
                if lista:
                    melhor_n = max(encaixa(p, lista) for p in paginas)
                    base_obj[i_] = base_pag if encaixa(base_pag, lista) == melhor_n else \
                        max(sorted(paginas), key=lambda p: encaixa(p, lista))
        resultado: dict = {}

        def montar_quadro(q, i_obj=None):
            """O quadro q com a leitura que deixa ele com cara de imagem: (bpp, tela, pecas, x0, y0)."""
            # O mesmo quadro pode ter páginas de textura diferentes conforme o objeto que o solicita.
            # O índice do objeto precisa acompanhar o número do quadro na chave de reutilização.
            if (q, i_obj) in resultado:
                return resultado[(q, i_obj)]
            f = banco["quadros"][q]
            melhor = None
            notas_dbg = []
            if limite is None:
                paginas_q = [base_obj.get(i_obj, base_pag)]
            else:  # objeto do executavel: a pagina base e de quem o cria; as 3 onde mais pedacos caem em dados
                def cobre(p):
                    n = 0
                    for pt in f["partes"]:
                        for bpp_ in (4, 8):
                            o = onde(pt, f, p, bpp_, cands)
                            if o and (w := palavras(*o[:3], o[3], pt["h"])) is not None and w.any():
                                n += 1
                                break
                    return n
                notas_p = sorted(((cobre(p), p) for p in paginas), reverse=True)
                paginas_q = [p for n, p in notas_p[:3] if n == len(f["partes"])]
            for base_q, (bpp, clut) in [(p, l) for p in paginas_q for l in leituras]:
                pecas = []
                for pt in f["partes"]:
                    o = onde(pt, f, base_q, bpp, cands)
                    if not o:
                        continue
                    s, lx, ly, ww = o
                    w = palavras(s, lx, ly, ww, pt["h"])
                    if w is None:
                        continue
                    c_parte = clut + ((pt["paleta_mais"] & 0xF) * 0x20 if bpp == 4 else pt["paleta_mais"] * 0x200)
                    px = pintar(w, bpp, c_parte)
                    if px is None:
                        continue
                    pecas.append((pt, s, lx * PPW[bpp], ly, c_parte, px[:, :pt["w"]]))
                if not pecas:
                    continue
                x0 = min(pt["dx"] for pt, *_ in pecas)
                y0 = min(pt["dy"] for pt, *_ in pecas)
                x1 = max(pt["dx"] + pt["w"] for pt, *_ in pecas)
                y1 = max(pt["dy"] + pt["h"] for pt, *_ in pecas)
                if x1 - x0 > 1024 or y1 - y0 > 1024:
                    continue
                tela = np.zeros((y1 - y0, x1 - x0, 4), np.uint8)
                for pt, s, px_, py, c_parte, px in reversed(pecas):  # o primeiro pedaco fica por cima (OT)
                    if pt["espelho"]:
                        px = px[:, ::-1]
                    fx, fy = pt["dx"] - x0, pt["dy"] - y0
                    alvo = tela[fy:fy + px.shape[0], fx:fx + px.shape[1]]
                    vis = px[:alvo.shape[0], :alvo.shape[1], 3] > 0
                    alvo[vis] = px[:alvo.shape[0], :alvo.shape[1]][vis]
                if not tela[:, :, 3].any():
                    continue
                nota = coerencia(tela)
                if nota is None:
                    continue
                if os.environ.get("SPRITES_EMENDA") and limite is None and (bpp, clut) in conhecidas:
                    print("   emenda", rotulo_b, q, bpp, hex(clut), emendas(tela, pecas, x0, y0), round(nota, 3))
                if limite is not None:  # objeto do executavel: os pedacos tem que continuar um no outro
                    e = emendas(tela, pecas, x0, y0)
                    if os.environ.get("SPRITES_EMENDA"):
                        print("   EXE", q, bpp, hex(clut), e, round(nota, 3))
                    if e is None or e > 1.5:
                        continue
                    nota *= max(1.0, e)
                if (bpp, clut) not in conhecidas:
                    nota *= 1.4  # as paletas que um dump do jogo viu ganham quando a diferenca e pequena
                nota *= 1 + (len(f["partes"]) - len(pecas)) / len(f["partes"])  # pedacos que faltaram pesam
                if os.environ.get("SPRITES_DEBUG"):
                    notas_dbg.append((round(nota, 3), bpp, hex(clut), (bpp, clut) in conhecidas))
                if melhor is None or nota < melhor[0]:
                    melhor = (nota, bpp, tela, pecas, x0, y0)
            if os.environ.get("SPRITES_DEBUG"):
                notas_dbg.sort()
                print(f"    {off:x} quadro {q:x}:", notas_dbg[:3])
            if melhor and limite is not None and (melhor[0] > limite or len(melhor[3]) < len(f["partes"])):
                melhor = None  # do executavel: so o que encaixa inteiro e com cara de imagem
            resultado[(q, i_obj)] = melhor[1:] if melhor else None
            return resultado[(q, i_obj)]

        # Só a cópia em .originais representa o quadro extraído. O arquivo em inteiras pode conter
        # trabalho do usuário e é comparado com a versão registrada na extração anterior.
        def gravar(nome, tela, partes):
            nonlocal feitas
            d = digest_limpo(tela)
            if d in vistos:
                return
            cores = tela[tela[:, :, 3] > 0][:, :3]
            if tela.shape[0] * tela.shape[1] > 4096 and len(np.unique(cores.view("V3") if cores.size else cores)) <= 2:
                return  # chapada (uma ou duas cores): leitura errada ou uma mascara, nao uma imagem
            vistos[d] = nome
            salvar(tela, os.path.join(comum.ORIGINAIS, nome))
            destino = os.path.join(comum.INTEIRAS, nome)
            velho = estado["antigo"].get("montagens", {}).get(nome)
            if not estado["refazer"] and velho and os.path.isfile(destino) and \
                    comum.hash_rapido(destino) != velho["hash"]:
                estado["preservadas"] += 1
            else:
                salvar(tela, destino)
                comum.lembrar(destino, d)
            estado["montagens"][nome] = {"w": tela.shape[1], "h": tela.shape[0], "hash": d, "partes": partes}
            feitas += 1

        def partes_de(r, dx=0, dy=0):
            bpp, tela, pecas, x0, y0 = r
            return [{"camada": leitura_de(s, bpp, c_parte), "x": px_, "y": py, "w": pt["w"], "h": pt["h"],
                     "fx": pt["dx"] - x0 + dx, "fy": pt["dy"] - y0 + dy, "espelho": pt["espelho"]}
                    for pt, s, px_, py, c_parte, _ in pecas]

        def dona_de(rs):
            return max(cands, key=lambda c: sum(1 for r in rs for p in r[2] if p[1] is c)).stem.split("/", 1)[-1]

        for (i, j, k), qs in sorted(banco["caminhos"].items()):
            unicos = list(dict.fromkeys(qs))
            feitos = [(q, montar_quadro(q, i)) for q in unicos]
            feitos = [(q, r) for q, r in feitos if r]
            # cada quadro de mais de um pedaco: uma imagem montada
            for nq, (q, r) in enumerate(feitos):
                if len(r[2]) >= 2:
                    gravar(f"montadas/{dona_de([r])}/{rotulo_b}_o{i:02d}_v{j:02d}_a{k:02d}_q{nq:02d}.png",
                           r[1], partes_de(r))
            # a animacao inteira numa folha: os quadros lado a lado, alinhados pelo ponto do objeto
            if len(feitos) >= 2:
                rs = [r for _, r in feitos]
                gx0 = min(r[3] for r in rs)
                gy0 = min(r[4] for r in rs)
                gx1 = max(r[3] + r[1].shape[1] for r in rs)
                gy1 = max(r[4] + r[1].shape[0] for r in rs)
                cw, ch, gap = gx1 - gx0, gy1 - gy0, 4
                if len(rs) * (cw + gap) > 8192:
                    continue
                folha_img = np.zeros((ch, len(rs) * (cw + gap) - gap, 4), np.uint8)
                partes = []
                for n, r in enumerate(rs):
                    ox, oy = n * (cw + gap) + (r[3] - gx0), r[4] - gy0
                    t = r[1]
                    folha_img[oy:oy + t.shape[0], ox:ox + t.shape[1]] = t
                    partes += partes_de(r, ox, oy)
                gravar(f"montadas/{dona_de(rs)}/{rotulo_b}_o{i:02d}_v{j:02d}_a{k:02d}_animacao_{len(rs)}quadros.png",
                       folha_img, partes)

        # o objeto COMPLETO: as variantes de um objeto sao criadas na mesma posicao (corpo, parte do meio e
        # rosto dos duelistas: DisplayEffect_BuildResourceObjects), uma por cima da outra; uma imagem com
        # tudo junto, um quadro para cada quadro da variante animada (as expressoes do rosto)
        for i in sorted({k[0] for k in banco["caminhos"]}):
            camadas_v = []
            for j in sorted({k[1] for k in banco["caminhos"] if k[0] == i}):
                qs_j = []
                for k in sorted(kk for (ii, jj, kk) in banco["caminhos"] if (ii, jj) == (i, j)):
                    qs_j += banco["caminhos"][(i, j, k)]
                rs_j = [r for r in (montar_quadro(q, i) for q in dict.fromkeys(qs_j)) if r]
                if rs_j:
                    camadas_v.append(rs_j)
            if len(camadas_v) < 2:
                continue
            animada = max(range(len(camadas_v)), key=lambda n: len(camadas_v[n]))
            n_cel = len(camadas_v[animada])
            todas_r = [r for c in camadas_v for r in c]
            gx0 = min(r[3] for r in todas_r)
            gy0 = min(r[4] for r in todas_r)
            cw = max(r[3] + r[1].shape[1] for r in todas_r) - gx0
            ch = max(r[4] + r[1].shape[0] for r in todas_r) - gy0
            if n_cel * (cw + 4) > 8192:
                continue
            img_c = np.zeros((ch, n_cel * (cw + 4) - 4, 4), np.uint8)
            partes = []
            for cel in range(n_cel):
                for n, c in enumerate(camadas_v):
                    r = c[cel] if n == animada else c[0]
                    ox, oy = cel * (cw + 4) + r[3] - gx0, r[4] - gy0
                    t = r[1]
                    alvo = img_c[oy:oy + t.shape[0], ox:ox + t.shape[1]]
                    vis = t[:, :, 3] > 0
                    alvo[vis] = t[vis]
                    partes += [dict(p, so_opacos=True) for p in partes_de(r, ox, oy)]
            gravar(f"montadas/{dona_de(todas_r)}/{rotulo_b}_o{i:02d}_completo_{n_cel}quadros.png", img_c, partes)
    # --- as telas cujos objetos o codigo cria, com pagina e paleta exatas de cada chamada (codigo_telas.py),
    # montadas como DisplayObject_RenderSpriteSheet monta (display_object_render_sprite_sheet.c).
    import codigo_telas
    por_stem = {s.stem: s for s in sheets if s.stem in linhas_col}

    def gravar_c(nome, tela, partes, dono=None):
        nonlocal feitas
        # a mesma figura vinda de outro lugar do disco (o logo do titulo esta no WA_MRG e no SU.MRG) e outra imagem:
        # editar uma tem que mudar as pecas dela
        d_v = digest_limpo(tela) + "|" + ",".join(sorted({p["camada"] for p in partes}))
        d = digest_limpo(tela)
        if d_v in vistos:
            return vistos[d_v]
        vistos[d_v] = nome
        salvar(tela, os.path.join(comum.ORIGINAIS, nome))
        if dono is not None:
            partes = salvar_dono(nome, dono, partes)
        destino = os.path.join(comum.INTEIRAS, nome)
        velho = estado["antigo"].get("montagens", {}).get(nome)
        if not estado["refazer"] and velho and os.path.isfile(destino) and \
                comum.hash_rapido(destino) != velho["hash"]:
            estado["preservadas"] += 1
        else:
            salvar(tela, destino)
            comum.lembrar(destino, d)
        estado["montagens"][nome] = {"w": tela.shape[1], "h": tela.shape[0], "hash": d, "partes": partes}
        feitas += 1
        return nome

    personagens = indice.setdefault("personagens", [])
    pecas_inteiras = indice["pecas_inteiras"] = []   # as que o codigo do mod desenha inteiras (botoes do menu)

    def montar_c(f, cor, textura, celula, folhas, paletas, bpp):
        base_pag, ub, vb = cor & 0xFF, (cor >> 16) & 0xFF, (cor >> 8) & 0xFF
        cx0, cy0 = textura & 0x3F0, 240 + (textura & 0xF)
        if celula or textura & 0x8000:
            cx0 += (f["paleta"] & 0xF) << 4
            cy0 += f["paleta"] >> 4
        ppw = PPW[bpp]
        largo = bpp == 8
        pecas = []
        for pt in f["partes"]:
            pag = base_pag + (f["pagina"] * 2 if largo else f["pagina"])
            cx, cy = cx0, cy0
            if f["flags"] & 0xE0:
                if largo:
                    pag += pt["pagina_mais"] * 2
                    cy = cy0 + (pt["paleta_mais"] & 0x1F)
                else:
                    pag += pt["pagina_mais"]
                    valor = (cx0 & 0xFF) + ((pt["paleta_mais"] & 0xF) << 4)
                    cx, cy = (cx0 & 0x300) | (valor & 0xFF), cy0 + (valor >> 8)
            u = pt["u"] + ub
            pag += u >> 8
            u &= 0xFF
            wx = (pag & 15) * 64 + u // ppw
            wy = ((pag >> 4) & 1) * 256 + pt["v"] + vb
            ww = max(1, pt["w"] // ppw)
            alvo_s = None
            for st in folhas:
                s = por_stem.get(st)
                if s and s.x <= wx and wx + ww <= s.x + len(linhas_col[st]) * 64 and s.y <= wy and \
                        wy + pt["h"] <= s.y + 256:
                    alvo_s = s
                    break
            clut = codigo_telas.paleta(paletas, cx, cy) if bpp != 16 else 0
            if not alvo_s or clut is None:
                continue  # este pedaco vem de uma folha que nao e do disco (carregada em tempo de jogo)
            w = palavras(alvo_s, wx - alvo_s.x, wy - alvo_s.y, ww, pt["h"])
            if w is None:
                continue
            px = pintar(w, bpp, clut)
            if px is None:
                continue
            esp = pt["espelho"] and bool(f["flags"] & 0xE0)
            pecas.append((pt, alvo_s, (wx - alvo_s.x) * ppw, wy - alvo_s.y, clut, px[:, :pt["w"]], esp))
        if not pecas:
            return None
        x0 = min(pt["dx"] for pt, *_ in pecas)
        y0 = min(pt["dy"] for pt, *_ in pecas)
        x1 = max(pt["dx"] + pt["w"] for pt, *_ in pecas)
        y1 = max(pt["dy"] + pt["h"] for pt, *_ in pecas)
        tela = np.zeros((y1 - y0, x1 - x0, 4), np.uint8)
        dono = np.full((y1 - y0, x1 - x0), -1, np.int32)   # qual pedaco aparece em cada pixel
        for idx in range(len(pecas) - 1, -1, -1):  # o primeiro pedaco fica por cima (como o jogo desenha)
            pt, s, px_, py, clut, px, esp = pecas[idx]
            if esp:
                px = px[:, ::-1]
            fx, fy = pt["dx"] - x0, pt["dy"] - y0
            alvo = tela[fy:fy + px.shape[0], fx:fx + px.shape[1]]
            vis = px[:alvo.shape[0], :alvo.shape[1], 3] > 0
            alvo[vis] = px[:alvo.shape[0], :alvo.shape[1]][vis]
            dono[fy:fy + px.shape[0], fx:fx + px.shape[1]][vis] = idx
        if not tela[:, :, 3].any():
            return None
        partes = [{"camada": leitura_de(s, bpp, clut), "x": px_, "y": py, "w": pt["w"], "h": pt["h"],
                   "fx": pt["dx"] - x0, "fy": pt["dy"] - y0, "espelho": esp, "id": idx}
                  for idx, (pt, s, px_, py, clut, _, esp) in enumerate(pecas)]
        return tela, partes, x0, y0, dono

    def folha_de(rs, nome):
        """Quadros lado a lado, alinhados pelo ponto do objeto, numa imagem so."""
        gx0 = min(r[2] for r in rs)
        gy0 = min(r[3] for r in rs)
        cw = max(r[2] + r[0].shape[1] for r in rs) - gx0
        ch = max(r[3] + r[0].shape[0] for r in rs) - gy0
        if len(rs) * (cw + 4) > 8192:
            return
        img = np.zeros((ch, len(rs) * (cw + 4) - 4, 4), np.uint8)
        dono = np.full(img.shape[:2], -1, np.int32)
        partes = []
        for n, (t_, ps, rx, ry, dn, *_) in enumerate(rs):
            ox, oy = n * (cw + 4) + rx - gx0, ry - gy0
            img[oy:oy + t_.shape[0], ox:ox + t_.shape[1]] = t_
            base_id = len(partes)
            dono[oy:oy + t_.shape[0], ox:ox + t_.shape[1]] = np.where(dn >= 0, dn + base_id, -1)
            partes += [dict(p, fx=p["fx"] + ox, fy=p["fy"] + oy, id=p["id"] + base_id) for p in ps]
        gravar_c(nome, img, partes, dono)

    for nome_t, tela_def in codigo_telas.telas().items():
        if not any(st in por_stem for st in tela_def["folhas"]):
            continue
        pasta_t = tela_def.get("pasta", nome_t)        # mais de uma entrada pode ir para a mesma pasta
        prefixo_t = tela_def.get("prefixo", "codigo")
        fonte = ARQUIVOS.get(tela_def.get("arquivo", WA))   # o arquivo do disco da tela (SU.MRG no menu)
        if fonte is None:
            continue
        fonte_pal[0] = fonte
        banco_t = padrao
        if tela_def.get("banco") is not None:  # um banco do proprio pacote (carregado em 0x801AF000)
            try:
                banco_t = bancos.ler_banco(fonte[tela_def["banco"]:tela_def["banco"] + 0x800])
            except (IndexError, struct.error):
                banco_t = None
        if not banco_t and tela_def["objetos"]:   # sem objetos (so retangulos fixos) nao precisa de banco
            continue
        por_obj: dict[int, dict[int, list]] = {}
        for obj in tela_def["objetos"]:
            i, j, k, cor, textura, celula = obj[:6]
            bpp = obj[6] if len(obj) > 6 else 4
            caminhos = sorted(c for c in banco_t["caminhos"] if c[0] == i and (j is None or c[1] == j)
                              and (k is None or c[2] == k))
            extras = obj[7] if len(obj) > 7 else ()   # animacoes que o banco so tem lendo direto (tabelas sobrepostas)
            if extras and tela_def.get("banco") is not None:
                bruto = fonte[tela_def["banco"]:tela_def["banco"] + 0x800]
                for kk_x in extras:
                    jj_x = j or 0
                    if (i, jj_x, kk_x) in banco_t["caminhos"]:
                        continue
                    r_x = bancos.caminho_direto(bruto, i, jj_x, kk_x)
                    if r_x:
                        banco_t["caminhos"][(i, jj_x, kk_x)] = r_x[0]
                        banco_t["quadros"].update(r_x[1])
                        caminhos.append((i, jj_x, kk_x))
            for (_, jj, kk) in caminhos:
                feitos = []
                for nq, q in enumerate(dict.fromkeys(banco_t["caminhos"][(i, jj, kk)])):
                    r = montar_c(banco_t["quadros"][q], cor, textura, celula, tela_def["folhas"],
                                 tela_def["paletas"], bpp)
                    if r:
                        r = (*r, q)  # r[5]: o quadro no banco (o que o objeto aponta no jogo)
                        feitos.append(r)
                        estado.setdefault("primeiro_quadro", {}).setdefault((nome_t, i, jj, kk), r)
                        if not tela_def.get("completa"):  # personagens: so a imagem completa (abaixo)
                            nome_g = gravar_c(f"montadas/{pasta_t}/{prefixo_t}_o{i:02d}_v{jj:02d}_a{kk:02d}_q{nq:02d}.png",
                                              r[0], r[1], r[4])
                            end_banco = tela_def.get("inteiras", {}).get(i)
                            if end_banco is not None and nome_g and r[0].shape[1] <= 255 and r[0].shape[0] <= 255:
                                pecas_inteiras.append({"banco": end_banco, "quadro": q, "x": r[2], "y": r[3], "anim": kk,
                                                       "w": r[0].shape[1], "h": r[0].shape[0], "imagem": nome_g})
                por_obj.setdefault(i, {}).setdefault(jj, {})[kk] = feitos
                if len(feitos) >= 2 and not tela_def.get("completa"):  # a animacao inteira numa folha
                    folha_de(feitos, f"montadas/{pasta_t}/{prefixo_t}_o{i:02d}_v{jj:02d}_a{kk:02d}_animacao_{len(feitos)}quadros.png")
        for nome_f, stem_f, bpp_f, clut_f, fx_f, fy_f, fw_f, fh_f in tela_def.get("fixas", []):
            # um retangulo da folha que o codigo desenha direto (sem objeto), como ele e
            s_f = por_stem.get(stem_f)
            if not s_f:
                continue
            ppw_f = PPW[bpp_f]
            w_f = palavras(s_f, fx_f // ppw_f, fy_f, max(1, fw_f // ppw_f), fh_f)
            px_f = pintar(w_f, bpp_f, clut_f) if w_f is not None else None
            if px_f is None or not px_f[:, :, 3].any():
                continue
            partes_f = [{"camada": leitura_de(s_f, bpp_f, clut_f), "x": fx_f, "y": fy_f, "w": fw_f, "h": fh_f,
                         "fx": 0, "fy": 0, "espelho": False, "id": 0}]
            dono_f = np.where(px_f[:, :, 3] > 0, 0, -1).astype(np.int32)
            gravar_c(f"montadas/{pasta_t}/{nome_f}.png", px_f, partes_f, dono_f)
        if tela_def.get("completa"):
            # o personagem como o jogo monta na conversa (display_effect_resource_setup.c e
            # display_effect_process_menu_records.c): o OBJETO e a expressao (0-3, que o texto escolhe); dentro
            # dele a camada 0 e o corpo, a 1 os olhos (animacao 0 abertos, 1 a piscada que o jogo toca de
            # tempos em tempos) e a 2 a boca (animacao 0 fechada, N o formato que o texto pede ao falar).
            # Corpo embaixo, olhos e boca por cima, todos no mesmo ponto.
            n_pers = tela_def.get("personagem")
            pasta = f"montadas/personagens/{codigo_telas.pasta_personagem(n_pers)}" if n_pers is not None \
                else f"montadas/{pasta_t}"
            nomes_camada = {1: "piscada", 2: "fala"}
            for i, vs in sorted(por_obj.items()):
                camadas = {j: anims for j, anims in vs.items() if any(anims.values())}
                if not camadas:
                    continue
                parado = {}
                for j, anims in camadas.items():
                    base = anims.get(0) or next(a for _, a in sorted(anims.items()) if a)
                    parado[j] = base[0]
                # Todas as expressões usam os mesmos limites. Medir cada pose separadamente faria o rosto
                # mudar de posição ao alternar o quadro de olhos ou de boca.
                todas_r = [r for anims in camadas.values() for a in anims.values() for r in a]
                gx0 = min(r[2] for r in todas_r)
                gy0 = min(r[3] for r in todas_r)
                cw = max(r[2] + r[0].shape[1] for r in todas_r) - gx0
                ch = max(r[3] + r[0].shape[0] for r in todas_r) - gy0

                def pose(troca, tipo, nome_img):
                    """Para o codigo do mod (personagens_hd.c): o quadro de cada camada nesta imagem."""
                    if n_pers is None or nome_img is None:
                        return
                    qd = {j: troca.get(j, parado[j])[5] for j in camadas}
                    personagens.append({"efeito": n_pers, "corpo": qd.get(0, -1), "olhos": qd.get(1, -1),
                                        "boca": qd.get(2, -1), "tipo": tipo, "x": gx0, "y": gy0, "w": cw,
                                        "h": ch, "imagem": nome_img})

                def montar_pose(troca):
                    """O personagem com estas camadas trocadas. So voltam para o disco os pixels que cada pedaco
                    mostra (o de cima ganha), e so das camadas desta imagem: o corpo vem da imagem parada, a
                    piscada das imagens de piscada, cada boca da imagem dela; um pedaco, um arquivo dono."""
                    img = np.zeros((ch, cw, 4), np.uint8)
                    dono = np.full((ch, cw), -1, np.int32)
                    partes = []
                    for j in sorted(camadas):  # corpo embaixo, depois olhos e boca
                        t_, ps, rx, ry, dn = troca.get(j, parado[j])[:5]
                        ox, oy = rx - gx0, ry - gy0
                        alvo = img[oy:oy + t_.shape[0], ox:ox + t_.shape[1]]
                        vis = t_[:, :, 3] > 0
                        alvo[vis] = t_[vis]
                        base_id = len(partes)
                        # Em uma piscada ou fala, as demais camadas só dão contexto visual. Marcar sua área como
                        # sem dono impede que a remontagem copie parte do corpo para a camada editada.
                        meus = not troca or j in troca
                        area = dono[oy:oy + t_.shape[0], ox:ox + t_.shape[1]]
                        area[vis] = np.where(meus, dn[vis] + base_id, -2)  # -2: de uma camada que nao e desta imagem
                        partes += [dict(p, fx=p["fx"] + ox, fy=p["fy"] + oy, id=p["id"] + base_id) for p in ps]
                    return img, partes, dono

                nome_exp = f"{pasta}/expressao{i + 1}"
                img, partes, dono = montar_pose({})
                pose({}, "P", gravar_c(f"{nome_exp}.png", img, partes, dono))
                for j in sorted(camadas):
                    if j == 0 and len(camadas) > 1:
                        continue  # o corpo nao anima
                    rotulo = nomes_camada.get(j, f"camada{j}")
                    for k, quadros in sorted(camadas[j].items()):
                        for q, r in enumerate(quadros, 1):
                            if k == 0 and q == 1:
                                continue  # e o parado
                            img, partes, dono = montar_pose({j: r})
                            sufixo = f"_{k}" if (j != 1 or len(camadas[j]) > 2) else ""
                            pose({j: r}, "B" if j == 1 else "F",
                                 gravar_c(f"{nome_exp}_{rotulo}{sufixo}_{q:02d}.png", img, partes, dono))

    fonte_pal[0] = wa
    # --- pecas que o codigo desenha direto (sem objeto do banco), com a paleta que o jogo usa de verdade:
    # recortes_conhecidos.json (offset da coluna, profundidade, paleta e os retangulos), tirado das receitas
    # que o projeto fez capturando o jogo (tools/pc/hd_recipes): icones de tipo, guardian stars, numeros,
    # icones de ordem, painel de pontos de vida, molduras da mao no duelo...
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "recortes_conhecidos.json"),
                  encoding="utf-8") as f_rc:
            conhecidos = json.load(f_rc)
    except (OSError, ValueError):
        conhecidos = []
    contagem_rc: dict[str, int] = {}
    for item in conhecidos:
        o_rc, bpp_rc, clut_rc = item["offset"], item["bpp"], item["paleta"]
        s_rc, c_rc = None, None
        for s_ in por_stem.values():
            if s_.archive.upper() != WA or (o_rc - s_.base) % 0x8000:
                continue
            c_ = (o_rc - s_.base) // 0x8000
            if 0 <= c_ < len(linhas_col[s_.stem]):
                s_rc, c_rc = s_, c_
                break
        if s_rc is None:
            continue   # folha que o extrator nao conhece (texturas dos modelos 3D)
        ppw_rc = PPW[bpp_rc]
        nome_rc = re.sub(r"[^a-z0-9]+", "_", item["o_que"].lower()).strip("_")
        for rx, ry, rw, rh in item["retangulos"]:
            fx_rc = c_rc * 64 * ppw_rc + rx
            w_rc = palavras(s_rc, fx_rc // ppw_rc, ry, max(1, -(-rw // ppw_rc)), rh)
            px_rc = pintar(w_rc, bpp_rc, clut_rc) if w_rc is not None else None
            if px_rc is None:
                continue
            px_rc = px_rc[:, fx_rc % ppw_rc:fx_rc % ppw_rc + rw]
            if not px_rc[:, :, 3].any():
                continue
            chave = f"{item['grupo']}/{nome_rc}"
            n_rc = contagem_rc[chave] = contagem_rc.get(chave, 0) + 1
            partes_rc = [{"camada": leitura_de(s_rc, bpp_rc, clut_rc), "x": fx_rc, "y": ry, "w": rw, "h": rh,
                          "fx": 0, "fy": 0, "espelho": False, "id": 0}]
            dono_rc = np.where(px_rc[:, :, 3] > 0, 0, -1).astype(np.int32)
            gravar_c(f"montadas/pecas_do_codigo/{chave}_{n_rc:02d}_p{clut_rc:x}.png", px_rc, partes_rc, dono_rc)

    fonte_pal[0] = wa   # dali para baixo, tudo do WA_MRG
    # --- as cenas da historia (ScriptImage_RebuildObjects, script_image_rebuild.c): o fundo e as duas
    # figuras sao o objeto 2 do banco padrao do executavel (tail_data_start = 0x801AC000, SLUS +0x19C800),
    # nas paginas 0x10 (fundo, 8 bits), 0x12 / 0x14 (figura 1, 8 bits) e 0x14 / 0x16 (figura 2, 4 bits,
    # com transparencia). As cenas largas (modo 2) tem o fundo num sprite de 512x256 da pagina 0x10.
    cena_q = None
    if padrao and (2, 0, 0) in padrao["caminhos"] and padrao["caminhos"][(2, 0, 0)]:
        cena_q = padrao["quadros"][padrao["caminhos"][(2, 0, 0)][0]]
    if cena_q:
        tela_larga = {"pagina": 0, "flags": 0, "partes": [{"dx": 0, "dy": 0, "u": 0, "v": 0, "pagina_mais": 0,
                                                            "espelho": False, "w": 512, "h": 256, "paleta_mais": 0}]}
        for s in sheets:
            if not s.stem.startswith("scenes/") or s.stem not in linhas_col:
                continue
            modo = int(s.stem.split("/m")[1][0])
            pal = s.base + s.sectors * 0x800  # o ultimo setor do registro: a paleta 256x4
            camadas_cena = {0: [("fundo", cena_q, 0x10, 8)],
                            1: [("fundo", cena_q, 0x10, 8), ("figura1", cena_q, 0x12, 8), ("figura2", cena_q, 0x14, 4)],
                            2: [("fundo", tela_larga, 0x10, 8), ("figura1", cena_q, 0x14, 8),
                                ("figura2", cena_q, 0x16, 4)]}[modo]
            for n_cam, (rotulo, fq, pag, bpp) in enumerate(camadas_cena):
                # a camada n le a linha 240 + n da paleta (fundo 0, figura1 1 com o indice 0 transparente,
                # figura2 as paletas de 16 cores da linha 2)
                cl = [pal + n_cam * 0x200] if bpp == 8 else [pal + n_cam * 0x200 + k * 0x20 for k in range(16)]
                melhor = None
                for clut in cl:
                    if not any(wa[clut:clut + (0x200 if bpp == 8 else 0x20)]):
                        continue
                    pecas = []
                    for pt in fq["partes"]:
                        o = onde(pt, fq, pag, bpp, [s])
                        if not o:
                            continue
                        w = palavras(o[0], o[1], o[2], o[3], pt["h"])
                        if w is None or not w.any():
                            continue
                        px = pintar(w, bpp, clut)
                        if px is not None:
                            pecas.append((pt, s, o[1] * PPW[bpp], o[2], clut, px[:, :pt["w"]]))
                    if not pecas:
                        continue
                    x1 = max(pt["dx"] + pt["w"] for pt, *_ in pecas)
                    y1 = max(pt["dy"] + pt["h"] for pt, *_ in pecas)
                    tela = np.zeros((y1, x1, 4), np.uint8)
                    for pt, _, _, _, _, px in reversed(pecas):
                        alvo = tela[pt["dy"]:pt["dy"] + px.shape[0], pt["dx"]:pt["dx"] + px.shape[1]]
                        vis = px[:alvo.shape[0], :alvo.shape[1], 3] > 0
                        alvo[vis] = px[:alvo.shape[0], :alvo.shape[1]][vis]
                    nota = coerencia(tela)
                    if nota is not None and (melhor is None or nota < melhor[0]):
                        melhor = (nota, tela, pecas)
                if not melhor:
                    continue
                _, tela, pecas = melhor
                partes = [{"camada": leitura_de(s, bpp, c), "x": px_, "y": py, "w": pt["w"], "h": pt["h"],
                           "fx": pt["dx"], "fy": pt["dy"], "espelho": False} for pt, s_, px_, py, c, _ in pecas]
                d = digest_limpo(tela)
                if d in vistos:
                    continue
                nome = f"montadas/cenas/{s.stem.split('/', 1)[1]}_{rotulo}.png"
                vistos[d] = nome
                salvar(tela, os.path.join(comum.ORIGINAIS, nome))
                destino = os.path.join(comum.INTEIRAS, nome)
                velho = estado["antigo"].get("montagens", {}).get(nome)
                if not estado["refazer"] and velho and os.path.isfile(destino) and \
                        comum.hash_rapido(destino) != velho["hash"]:
                    estado["preservadas"] += 1
                else:
                    salvar(tela, destino)
                    comum.lembrar(destino, d)
                estado["montagens"][nome] = {"w": tela.shape[1], "h": tela.shape[0], "hash": d, "partes": partes}
                feitas += 1
    return feitas


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bin")
    ap.add_argument("--wa")
    ap.add_argument("--refazer", action="store_true")
    args = ap.parse_args()
    t0 = time.time()

    wa = ler_wa(args)
    if len(wa) < 0x1000000:
        sys.exit(f"O WA_MRG lido tem so {len(wa)} bytes: o disco nao e o esperado.")
    ARQUIVOS[WA] = wa
    try:  # uma copia, para conferir o que o extrator ainda nao tira (so le do disco, nao muda nada; pode apagar)
        copia = os.path.join(comum.ORIGINAIS, "_disco", WA)
        if not os.path.isfile(copia) or os.path.getsize(copia) != len(wa):
            os.makedirs(os.path.dirname(copia), exist_ok=True)
            with open(copia, "wb") as f:
                f.write(wa)
    except OSError:
        pass
    su = ler_su(args)
    if su:
        ARQUIVOS[SU] = su
        try:  # uma copia, para conferir o menu (so le do disco, nao muda nada)
            os.makedirs(os.path.join(comum.ORIGINAIS, "_disco"), exist_ok=True)
            with open(os.path.join(comum.ORIGINAIS, "_disco", SU), "wb") as f:
                f.write(su)
        except OSError:
            pass
    else:
        print(f"  (nao achei o {SU}: o menu principal fica de fora)")

    # Leia o índice antes de escrever qualquer PNG editável. Sem a referência anterior não há
    # como distinguir nessa comparação uma edição local de uma saída antiga do extrator.
    antigo = {}
    if os.path.isfile(comum.INDICE):
        try:
            antigo = comum.ler_indice()
        except Exception:
            antigo = {}

    if antigo and antigo.get("versao", 1) < 2:
        # a extracao velha (colunas soltas): guardada em _antigo, nada e apagado
        guarda = os.path.join(comum.AQUI, "_antigo")
        os.makedirs(guarda, exist_ok=True)
        for nome in ("inteiras", "recortadas", ".originais", "indice.json", ".hashes.json"):
            c = os.path.join(comum.AQUI, nome)
            if os.path.exists(c):
                os.replace(c, os.path.join(guarda, nome + time.strftime("_%Y%m%d_%H%M%S")))
        print(f"A extracao antiga (colunas separadas) foi movida para {guarda}")
        antigo = {}
        comum._cache = {}

    for nome in ("sheets", "scenes"):  # extracoes antigas: as folhas iam em inteiras\
        velho_dir = os.path.join(comum.INTEIRAS, nome)
        if os.path.isdir(velho_dir) and not os.path.exists(os.path.join(comum.PECAS, nome)):
            os.makedirs(comum.PECAS, exist_ok=True)
            os.replace(velho_dir, os.path.join(comum.PECAS, nome))
            for k in [k for k in comum._carregar() if k.replace("\\", "/").startswith(f"inteiras/{nome}/")]:
                del comum._carregar()[k]  # serao relidos do lugar novo

    loc = Locais(wa, su)
    loc.cards(nomes_das_cartas())
    loc.portraits()
    loc.sheets_family()
    loc.scenes_family()
    loc.sheets = [s for s in loc.sheets if s.archive in ARQUIVOS]  # WA_MRG e SU.MRG
    loc.share_variants()
    loc.emit_sheets()
    print(f"{len(loc.pedidos)} leituras de imagem no WA_MRG e no SU.MRG. Decodificando e recortando...")

    # O índice contém os vínculos duráveis. estado mantém a referência anterior e os índices
    # auxiliares necessários somente nesta passagem de extração.
    indice = {"versao": 2, "imagens": {}}
    estado = {"por_pixels": {}, "preservadas": 0, "sprites": 0, "antigo": antigo, "refazer": args.refazer}

    soltas = [p for p in loc.pedidos if not p["sheet"]]
    folhas: dict[str, list[dict]] = {}
    for p in loc.pedidos:
        if p["sheet"]:
            folhas.setdefault(p["sheet"], []).append(p)
    rels_soltas: dict[str, str] = {}   # o caminho pedido -> o arquivo (iguais viram um so)
    # os retratos com UM nome so, o do duelista: os do Free Duel primeiro (o retrato N e o duelista N, o 0 e
    # o icone do Build Deck), entao um retrato da campanha igual a um deles fica com o mesmo arquivo e nome;
    # os que so a campanha tem ficam campanha_NN
    import codigo_telas

    def nome_retrato(path: str) -> str:
        m = re.match(r"portraits/(freeduel|campaign)-(\d+)\.png$", path)
        if not m:
            return path
        n = int(m.group(2))
        if m.group(1) == "freeduel":
            return f"portraits/{n:02d}_{'Build_Deck' if n == 0 else codigo_telas.nome_duelista(n)}.png"
        return f"portraits/campanha_{n:02d}.png"

    soltas.sort(key=lambda p: 0 if p["path"].startswith("portraits/freeduel-") else 1)
    for n, p in enumerate(soltas, 1):
        img = decodificar(wa, p)
        if img[:, :, 3].any():
            rels_soltas[p["path"]] = registrar(indice, estado, nome_retrato(p["path"]), img, img, None,
                                               [(0, img.shape[1], [entrada_de(p, img.shape[1])])])
        if n % 500 == 0:
            print(f"  cartas e retratos: {n}/{len(soltas)}")
    print(f"  cartas e retratos: {len(soltas)} prontos. Juntando as {len(folhas)} telas em camadas...")
    infos = {}
    for n, (stem, ps) in enumerate(folhas.items(), 1):
        infos[stem] = folha(indice, estado, wa, stem, ps)
        if n % 50 == 0:
            print(f"  telas: {n}/{len(folhas)}  ({len(indice['imagens'])} imagens, {estado['sprites']} sprites)")
    print("  Lendo os bancos de exibicao (como o jogo monta cada objeto)...")
    # Monte os quadros depois de registrar as folhas. Os objetos do banco precisam resolver
    # suas coordenadas para as camadas já identificadas em infos.
    nm = montar_bancos(indice, estado, wa, loc.sheets, infos, ler_slus(args))
    nm += montar_retratos_free_duel(indice, estado, wa, rels_soltas)
    print(f"  {nm} imagens montadas em inteiras\\montadas\\ (telas, animacoes, cenas e personagens)")
    # as montadas de extracoes antigas que nao saem mais (feitas por adivinhacao) e que voce nao editou: saem
    # Recortes adicionais confirmados pelo inventário de disco em incluir.py.
    # Também permanecem no catálogo quando o usuário restaura os originais.
    for tipo, prefixo in (("imagens", "sheets/complementos/"), ("montagens", "montadas/complementos/")):
        for nome, reg in estado["antigo"].get(tipo, {}).items():
            if nome.startswith(prefixo) and os.path.isfile(os.path.join(comum.ORIGINAIS, nome)):
                indice[tipo].setdefault(nome, reg)
    tiradas = 0
    for nome, velho in estado["antigo"].get("montagens", {}).items():
        if nome in estado["montagens"]:
            continue
        c = os.path.join(comum.INTEIRAS, nome)
        try:
            if os.path.isfile(c) and comum.hash_rapido(c) == velho["hash"]:
                os.remove(c)
                tiradas += 1
            elif os.path.isfile(c):
                estado["montagens"][nome] = velho  # editada: fica, e o montar ainda sabe desmontar
        except OSError:
            pass
    for raiz, dirs, arqs in os.walk(comum.INTEIRAS, topdown=False):
        if raiz != comum.INTEIRAS and not os.listdir(raiz):
            try:
                os.rmdir(raiz)
            except OSError:
                pass
    if tiradas:
        print(f"  {tiradas} montada(s) antiga(s) (de adivinhacao, nao editadas) foram tiradas")
    # imagens de extracoes antigas com nome que nao existe mais (os retratos campaign-NN / freeduel-NN):
    # saem se voce nao mexeu; se mexeu, ficam e o aviso diz qual
    sobras = []
    for rel, velho in estado["antigo"].get("imagens", {}).items():
        if rel in indice["imagens"]:
            continue
        for c in (comum.editavel(rel), os.path.join(comum.ORIGINAIS, rel)):
            try:
                if not os.path.isfile(c):
                    continue
                if c.startswith(comum.ORIGINAIS) or comum.hash_rapido(c) == velho["hash"]:
                    os.remove(c)
                else:
                    sobras.append(c)
            except OSError:
                pass
    for c in sobras:
        print(f"  (nome antigo editado, ficou: {c})")
    preservadas, sprites_total = estado["preservadas"], estado["sprites"]

    comum.salvar_cache()
    # indice.json alimenta as ferramentas de criação. O jogo carrega textures/manifest.json,
    # que a montagem preenche conforme surgem substituições efetivas.
    with open(comum.INDICE, "w", encoding="utf-8") as f:
        json.dump(indice, f, ensure_ascii=False, indent=0)
    os.makedirs(comum.TEXTURAS, exist_ok=True)
    man = os.path.join(comum.TEXTURAS, "manifest.json")
    if not os.path.isfile(man):
        with open(man, "w", encoding="utf-8") as f:   # a reserva: um pacote vazio o jogo recusa
            f.write('[{"file": "_reserva.png", "archive": "WA_MRG.MRG", "offset": 0, "words": 1, "rows": 1, '
                    '"bpp": 16, "setting": "reserva"}]\n')
        Image.new("RGBA", (1, 1)).save(os.path.join(comum.TEXTURAS, "_reserva.png"))
    print()
    print(f"Pronto em {time.time() - t0:.0f}s:")
    print(f"  imagens prontas (cartas, retratos, montadas, animadas, cenas) em {comum.INTEIRAS}")
    print(f"  as folhas como estao no disco (camadas) em {comum.PECAS}")
    print(f"  {sprites_total} sprites recortados em     {comum.RECORTADAS}")
    if preservadas:
        print(f"  {preservadas} arquivo(s) que voce ja tinha editado foram mantidos")
    print("Agora rode o montar.bat e edite o que quiser.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
