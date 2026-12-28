#!/usr/bin/env python3
"""O editor do Sprites do WA_MRG: um servidor so no seu computador (http://127.0.0.1:8765) que mostra as
imagens inteiras (como aparecem no jogo), recebe a versao nova, ajusta o tamanho e ja instala no pacote.
Nada sai do seu computador; nao mexe em arquivo do jogo nem de outro mod.

Dois modos, escolhidos sozinhos:
  - CRIADOR: a pasta do mod tem o indice.json do extrair.bat. Compara com as originais do disco e instala
    como o montar.bat (inclusive o .bin para tirar o video original).
  - JOGADOR: so o pacote (textures\\). Monta cada imagem com as pecas do proprio pacote, pelo mapa que vem
    junto (textures\\_editor\\mapa.json), e ao enviar troca as pecas nas folhas do pacote. "Voltar" devolve
    a versao que veio com o mod (guardada em textures\\_editor\\versao_do_mod\\ na primeira edicao).

Uso: abrir_editor.bat (ou: python servidor.py)
"""
from __future__ import annotations

import io
import json
import os
import shutil
import subprocess
import sys
import threading
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

EDITOR = os.path.dirname(os.path.abspath(__file__))
MOD = os.path.dirname(EDITOR)
TEXTURAS = os.path.join(MOD, "textures")
DADOS = os.path.join(TEXTURAS, "_editor")
BACKUP = os.path.join(DADOS, "versao_do_mod")
PORTA = 8765
# ThreadingHTTPServer atende várias requisições ao mesmo tempo. A trava coordena as alterações
# desta instância, mas outro processo executando montar.py não participa desse bloqueio.
TRAVA = threading.Lock()


def precisa_pillow() -> None:
    for nome, pacote in (("PIL", "pillow"), ("numpy", "numpy")):
        try:
            __import__(nome)
        except ImportError:
            print(f"Instalando {pacote} ...")
            subprocess.call([sys.executable, "-m", "pip", "install", "--user", pacote])
            subprocess.call([sys.executable, "-m", "pip", "install", pacote])


precisa_pillow()
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

sys.path.insert(0, MOD)
# Os dois modos usam as mesmas rotas. O criador remonta o pacote a partir da extração completa.
# O jogador edita os arquivos já presentes no pacote usando os mapas que o acompanham.
CRIADOR = os.path.isfile(os.path.join(MOD, "indice.json")) and os.path.isfile(os.path.join(MOD, "montar.py"))
if CRIADOR:
    import comum  # noqa: E402
    import montar  # noqa: E402
    import hd
sys.path.insert(0, EDITOR)
try:
    import videos  # noqa: E402  (na pasta do mod no criador, na do editor no jogador)
except ImportError:
    videos = None
if videos:
    videos.DESTINO = os.path.join(TEXTURAS, "videos")
    if not CRIADOR:
        videos.ORIGINAL = os.path.join(BACKUP, "videos", "MOVIE.mp4")
VIDEO_ATUAL = os.path.join(TEXTURAS, "videos", "MOVIE.mp4")


def ajustar(im, w0: int, h0: int, livre: bool = False) -> tuple:
    """A regra do editor: o tamanho original vezes um inteiro. Fora disso, o multiplo mais proximo.
    Livre (personagens: o codigo do mod desenha o PNG inteiro no lugar, de qualquer tamanho): qualquer
    tamanho na mesma proporcao fica como veio."""
    W, H = im.size
    if livre and abs(W / H - w0 / h0) / (w0 / h0) <= 0.03:
        return im, round(W / w0, 2), []
    e = max(1, round(W / w0))
    avisos = []
    if (W, H) != (w0 * e, h0 * e):
        if abs(W / H - w0 / h0) / (w0 / h0) > 0.03:
            avisos.append(f"A proporcao e diferente da original ({W}x{H} contra {w0}x{h0}): a imagem foi esticada.")
        im = im.resize((w0 * e, h0 * e), Image.LANCZOS)
        avisos.append(f"Tamanho {W}x{H} nao e {e}x exato: ajustado para {w0 * e}x{h0 * e} ({e}x).")
    return im, e, avisos


def abrir_png(dados: bytes):
    im = Image.open(io.BytesIO(dados))
    im.load()
    return im.convert("RGBA")


def capturar(fn, *a):
    saida, velho = io.StringIO(), sys.stdout
    sys.stdout = saida
    try:
        ok = fn(*a)
    except SystemExit as e:
        print(e)
        ok = False
    finally:
        sys.stdout = velho
    linhas = [l.strip() for l in saida.getvalue().splitlines() if l.strip()]
    print("\n".join(linhas))
    return ok, linhas


# ===================================================================== modo CRIADOR (com a extracao)
# Ponte entre a API do navegador e o índice do criador. A lista de recursos editáveis combina
# montagens com as cartas e retratos visíveis, deixando as folhas internas fora da galeria.
class Criador:
    nome = "criador"
    rotulo_original = "Original do jogo"

    def __init__(self):
        self.m = montar.Montador()
        self.m.por_codigo = montar.personagens_por_codigo(self.m.indice)

    def pecas(self) -> set:
        """As imagens que o codigo do mod desenha inteiras (botoes do menu, PUSH START): qualquer tamanho serve."""
        return {p["imagem"] for p in self.m.indice.get("pecas_inteiras", [])}

    def registros(self) -> dict:
        ind = self.m.indice
        out = {}
        for rel, reg in ind.get("montagens", {}).items():
            out[rel] = reg
        for rel, reg in ind.get("imagens", {}).items():
            if rel.startswith(("cards/", "portraits/")) and not reg.get("oculta"):
                out[rel] = reg
        return out

    def caminho(self, rel):
        return os.path.join(comum.INTEIRAS, *rel.split("/"))

    def lista(self):
        out = []
        pecas = self.pecas()
        dados_hd = hd.ler()["itens"]
        for rel, r in sorted(self.registros().items()):
            c = self.caminho(rel)
            if not os.path.isfile(c):
                continue
            try:
                with Image.open(c) as im:
                    w, h = im.size
            except OSError:
                continue
            h_atual = comum.hash_rapido(c)
            out.append({"instalada": h_atual == dados_hd.get(rel, {}).get("aprovada_hash"),
                        "rel": rel, "aba": montar.aba_de(rel), "w": r["w"], "h": r["h"], "atual_w": w, "atual_h": h,
                        "editada": h_atual != r["hash"], "tem_original": True,
                        "solta": rel in pecas,
                        "mtime": int(os.path.getmtime(c))})
        return out

    def png(self, rel, qual):
        if rel not in self.registros():
            return None
        arq = os.path.join(comum.ORIGINAIS, *rel.split("/")) if qual == "original" else self.caminho(rel)
        return open(arq, "rb").read() if os.path.isfile(arq) else None

    # O destino depende da forma de desenho. As peças inteiras têm geometria própria e as demais
    # imagens precisam voltar à grade ou respeitar a proporção da pose. hd.manual guarda a edição.
    def enviar(self, rel, dados):
        reg = self.registros().get(rel)
        if not reg:
            return {"ok": False, "msg": "Essa imagem nao e do extrator."}
        if rel in self.pecas():   # desenhada inteira pelo codigo: fica como veio, maior ou de outra proporcao
            im, avisos = abrir_png(dados), []
            e = round(min(im.width / reg["w"], im.height / reg["h"]), 2)
        else:
            im, e, avisos = ajustar(abrir_png(dados), reg["w"], reg["h"], rel.startswith("montadas/personagens/"))
        hd.manual(self, rel, im)
        return {"ok": True, "escala": e, "w": im.width, "h": im.height, "avisos": avisos,
                "log": ["Edição manual protegida."]}

    def restaurar(self, rel):
        return hd.executar(self, {"acao": "original", "rel": rel})

    def restaurar_todas(self):
        return hd.executar(self, {"acao": "original"})

    def video_instalado(self):
        montar.espelhar(montar.escrever_personagens(self.m.indice))


# ===================================================================== modo JOGADOR (so o pacote)
# Este caminho existe também no pacote de jogador, que pode vir sem montar.py. Ao ajustar a
# migração de nomes, confira a função homônima da montagem e os caminhos de restauração.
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


# No pacote instalado, a referência de restauração é a versão recebida do mod. Uma montagem
# pode ocupar várias colunas e compartilhar cada uma delas com outras imagens.
class Jogador:
    nome = "jogador"
    rotulo_original = "Versao do mod"

    def __init__(self):
        renomear_pontos(TEXTURAS)
        try:
            with open(os.path.join(DADOS, "mapa.json"), encoding="utf-8") as f:
                self.mapa = json.load(f)
        except (OSError, ValueError):
            self.mapa = {"camadas": {}, "montadas": [], "soltas": []}
        self.itens = {}
        for m in self.mapa.get("montadas", []):
            self.itens[m["nome"]] = dict(m, tipo="montada")
        for s in self.mapa.get("soltas", []):
            self.itens[s["nome"]] = dict(s, tipo="solta")
        for p in self.personagens():
            self.itens[p["nome"]] = p

    # --- os personagens inteiros (personagens.txt diz o tamanho 1x de cada um)
    def personagens(self):
        out, vistos = [], set()
        txt = os.path.join(TEXTURAS, "personagens_inteiros", "personagens.txt")
        try:
            linhas = open(txt, encoding="utf-8").read().splitlines()
        except OSError:
            return out
        for l in linhas:
            if l.startswith("#") or not l.strip():
                continue
            c = l.split(None, 9)
            if len(c) < 10:
                continue
            arq = c[9].strip()
            if arq in vistos or not arq.startswith("textures/"):
                continue
            vistos.add(arq)
            rel = arq[len("textures/"):]
            nome = "montadas/personagens/" + rel.split("personagens_inteiros/", 1)[-1]
            out.append({"nome": nome, "aba": "Personagens", "w": int(c[7]), "h": int(c[8]), "arquivo": rel,
                        "tipo": "personagem"})
        return out

    def arq(self, rel_pacote, backup=False):
        return os.path.join(BACKUP if backup else TEXTURAS, *rel_pacote.split("/"))

    # Guarde a primeira versão antes de alterar a coluna. Sobrescrever a cópia em toda gravação
    # faria o comando de restauração retornar somente à edição anterior.
    def guardar_versao(self, rel_pacote):
        """A primeira vez que um arquivo do pacote muda, a versao que veio com o mod fica guardada."""
        b = self.arq(rel_pacote, True)
        if not os.path.isfile(b) and os.path.isfile(self.arq(rel_pacote)):
            os.makedirs(os.path.dirname(b), exist_ok=True)
            shutil.copy2(self.arq(rel_pacote), b)

    # --- uma folha (camada) inteira, das colunas do pacote, na escala delas
    def folha(self, cam, backup=False):
        info = self.mapa["camadas"][cam]
        cols = sorted(info["colunas"], key=lambda q: q["x"])
        ims = []
        for col in cols:
            caminho = self.arq(col["arquivo"], backup)
            if backup and not os.path.isfile(caminho):
                caminho = self.arq(col["arquivo"])
            ims.append(Image.open(caminho).convert("RGBA"))
        s = max(1, round(ims[0].width / cols[0]["w"]))
        folha = Image.new("RGBA", (info["w"] * s, info["h"] * s), (0, 0, 0, 0))
        for col, im in zip(cols, ims):
            if im.size != (col["w"] * s, info["h"] * s):
                im = im.resize((col["w"] * s, info["h"] * s), Image.NEAREST)
            folha.paste(im, (col["x"] * s, 0))
        return folha, s, cols

    # As coordenadas do mapa estão em escala original. Use a mesma escala em todas as colunas
    # para não deslocar emendas depois que uma edição aumentar a resolução da folha.
    def gravar_folha(self, cam, folha, s, cols):
        info = self.mapa["camadas"][cam]
        for col in cols:
            self.guardar_versao(col["arquivo"])
            parte = folha.crop((col["x"] * s, 0, (col["x"] + col["w"]) * s, info["h"] * s))
            destino = self.arq(col["arquivo"])
            parte.save(destino + ".tmp.png")
            os.replace(destino + ".tmp.png", destino)

    def dono(self, item):
        if not item.get("dono"):
            return None
        c = os.path.join(DADOS, "donos", item["dono"])
        return np.asarray(Image.open(c)).astype(np.int32) if os.path.isfile(c) else None

    # Nesta direção o editor reúne os recortes para exibição. Em aplicar(), os mesmos campos
    # voltam a apontar para a área correta da folha, inclusive nas partes espelhadas.
    def compor(self, item, backup=False):
        """A imagem como aparece no jogo, montada com as pecas do pacote."""
        folhas = {}
        for p in item["partes"]:
            if p["camada"] not in folhas:
                folhas[p["camada"]] = self.folha(p["camada"], backup)
        S = max(f[1] for f in folhas.values())
        out = Image.new("RGBA", (item["w"] * S, item["h"] * S), (0, 0, 0, 0))
        dono = self.dono(item)
        for p in reversed(item["partes"]):   # a primeira peca fica por cima, como o jogo desenha
            folha, s, _ = folhas[p["camada"]]
            corte = folha.crop((p["x"] * s, p["y"] * s, (p["x"] + p["w"]) * s, (p["y"] + p["h"]) * s))
            if p.get("espelho"):
                corte = corte.transpose(Image.FLIP_LEFT_RIGHT)
            if s != S:
                corte = corte.resize((p["w"] * S, p["h"] * S), Image.NEAREST)
            mk = corte.getchannel("A").point(lambda a: 255 if a else 0)
            if dono is not None:
                d = dono[p["fy"]:p["fy"] + p["h"], p["fx"]:p["fx"] + p["w"]] == p["id"] + 1
                dm = Image.fromarray((d * 255).astype(np.uint8)).resize((p["w"] * S, p["h"] * S), Image.NEAREST)
                if dm.size == mk.size:
                    mk = Image.fromarray(np.minimum(np.asarray(mk), np.asarray(dm)))
            out.paste(corte, (p["fx"] * S, p["fy"] * S), mk)
        return out

    def aplicar(self, item, im):
        """As pecas da imagem nova de volta nas folhas do pacote (so os pixels que cada peca mostra)."""
        E = max(1, im.width // item["w"])
        dono = self.dono(item)
        # Agrupe as escritas por camada. Se dois pedaços vierem da mesma folha, o segundo deve
        # receber a versão que já contém a mudança do primeiro.
        folhas = {}
        for p in item["partes"]:
            if p["camada"] not in folhas:
                folha, s, cols = self.folha(p["camada"])
                if E > s:   # a edicao e maior que a folha: a folha inteira sobe para a escala dela
                    folha = folha.resize((folha.width * E // s, folha.height * E // s),
                                         Image.NEAREST if E % s == 0 else Image.LANCZOS)
                    s = E
                folhas[p["camada"]] = [folha, s, cols]
        for p in item["partes"]:
            folha, s, _ = folhas[p["camada"]]
            corte = im.crop((p["fx"] * E, p["fy"] * E, (p["fx"] + p["w"]) * E, (p["fy"] + p["h"]) * E))
            if dono is not None:
                d = dono[p["fy"]:p["fy"] + p["h"], p["fx"]:p["fx"] + p["w"]] == p["id"] + 1
                if not d.any():
                    continue
                mk = Image.fromarray((d * 255).astype(np.uint8)).resize((p["w"] * s, p["h"] * s), Image.NEAREST)
            else:
                mk = None
            if E != s:   # menor que a folha: cada pixel da edicao vira um bloco (fica como voce desenhou)
                corte = corte.resize((p["w"] * s, p["h"] * s), Image.NEAREST)
            if p.get("espelho"):
                corte = corte.transpose(Image.FLIP_LEFT_RIGHT)
                if mk is not None:
                    mk = mk.transpose(Image.FLIP_LEFT_RIGHT)
            caixa = (p["x"] * s, p["y"] * s)
            if mk is None:
                folha.paste(corte, caixa)
            else:
                folha.paste(corte, caixa, mk)
        for cam, (folha, s, cols) in folhas.items():
            self.gravar_folha(cam, folha, s, cols)
        return [f"{cam}: atualizada ({s}x)" for cam in folhas]

    def lista(self):
        out = []
        for nome, it in sorted(self.itens.items()):
            if it["tipo"] == "montada":
                ref = self.mapa["camadas"][it["partes"][0]["camada"]]["colunas"][0]["arquivo"]
                editada = self.montada_editada(it)
                S = max(self.escala_de(p["camada"]) for p in it["partes"])
                aw, ah = it["w"] * S, it["h"] * S
            else:
                ref = it["arquivo"]
                editada = os.path.isfile(self.arq(ref, True))
                try:
                    with Image.open(self.arq(ref)) as im:
                        aw, ah = im.size
                except OSError:
                    continue
            if not os.path.isfile(self.arq(ref)):
                continue
            out.append({"rel": nome, "aba": it["aba"], "w": it["w"], "h": it["h"], "atual_w": aw, "atual_h": ah,
                        "editada": editada, "tem_original": True, "mtime": int(os.path.getmtime(self.arq(ref)))})
        return out

    def montada_editada(self, it):
        """Se a imagem mudou em relacao a versao do mod (outra imagem da mesma folha pode ter mudado sozinha)."""
        cols = [c["arquivo"] for p in it["partes"] for c in self.mapa["camadas"][p["camada"]]["colunas"]]
        if not any(os.path.isfile(self.arq(c, True)) for c in cols):
            return False
        chave = (it["nome"], tuple(os.path.getmtime(self.arq(c)) for c in cols if os.path.isfile(self.arq(c))))
        cache = self.__dict__.setdefault("_ed", {})
        if chave not in cache:
            a, b = self.compor(it), self.compor(it, backup=True)
            if a.size != b.size:
                b = b.resize(a.size, Image.NEAREST)
            cache[chave] = not np.array_equal(np.asarray(a), np.asarray(b))
        return cache[chave]

    def escala_de(self, cam):
        col = self.mapa["camadas"][cam]["colunas"][0]
        try:
            with Image.open(self.arq(col["arquivo"])) as im:
                return max(1, round(im.width / col["w"]))
        except OSError:
            return 1

    def png(self, rel, qual):
        it = self.itens.get(rel)
        if not it:
            return None
        backup = qual == "original"
        if it["tipo"] == "montada":
            im = self.compor(it, backup)
        else:
            c = self.arq(it["arquivo"], backup)
            if not os.path.isfile(c):
                c = self.arq(it["arquivo"])
            if not os.path.isfile(c):
                return None
            return open(c, "rb").read()
        b = io.BytesIO()
        im.save(b, "PNG")
        return b.getvalue()

    def enviar(self, rel, dados):
        it = self.itens.get(rel)
        if not it:
            return {"ok": False, "msg": "Essa imagem nao esta no pacote."}
        im, e, avisos = ajustar(abrir_png(dados), it["w"], it["h"], it["tipo"] == "personagem")
        if it["tipo"] == "montada":
            log = self.aplicar(it, im)
        else:
            self.guardar_versao(it["arquivo"])
            destino = self.arq(it["arquivo"])
            im.save(destino + ".tmp.png")
            os.replace(destino + ".tmp.png", destino)
            log = [f"{it['arquivo']}: trocada"]
        return {"ok": True, "escala": e, "w": im.width, "h": im.height, "avisos": avisos, "log": log}

    def restaurar(self, rel):
        it = self.itens.get(rel)
        if not it:
            return {"ok": False, "msg": "Essa imagem nao esta no pacote."}
        if it["tipo"] == "montada":
            log = self.aplicar(it, self.compor(it, backup=True))
        else:
            b = self.arq(it["arquivo"], True)
            if not os.path.isfile(b):
                return {"ok": True, "log": ["Ja esta como veio no mod."]}
            shutil.copy2(b, self.arq(it["arquivo"]))
            log = [f"{it['arquivo']}: voltou a versao do mod"]
        return {"ok": True, "log": log}

    def video_instalado(self):
        pass


MODO = None


def modo():
    global MODO
    if MODO is None:
        MODO = Criador() if CRIADOR else Jogador()
    return MODO


# ===================================================================== o video da abertura
def video_info():
    def info(c):
        return {"bytes": os.path.getsize(c), "mtime": int(os.path.getmtime(c))} if os.path.isfile(c) else None
    orig = videos.ORIGINAL if videos else ""
    return {"atual": info(VIDEO_ATUAL), "original": info(orig), "disponivel": bool(videos),
            "rotulo_original": modo().rotulo_original, "pode_tirar": CRIADOR,
            "editado": bool(os.path.isfile(VIDEO_ATUAL) and os.path.isfile(orig)
                            and os.path.getsize(VIDEO_ATUAL) != os.path.getsize(orig)),
            "pronto_no_jogo": os.path.isfile(os.path.join(TEXTURAS, "videos", "MOVIE.video.txt"))}


def instalar_video():
    ok, log = capturar(lambda: videos.preparar(forcar=True))
    modo().video_instalado()
    return log


# O navegador envia o vídeo bruto. A troca do MP4 precede a conversão para os dois fluxos de
# texto, portanto verifique também o resultado da conversão ao diagnosticar falhas.
def enviar_video(dados):
    if not videos:
        return {"ok": False, "msg": "Falta o videos.py ao lado do editor."}
    if len(dados) < 1000:
        return {"ok": False, "msg": "O arquivo enviado esta vazio."}
    os.makedirs(os.path.dirname(VIDEO_ATUAL), exist_ok=True)
    if not CRIADOR and os.path.isfile(VIDEO_ATUAL) and not os.path.isfile(videos.ORIGINAL):
        os.makedirs(os.path.dirname(videos.ORIGINAL), exist_ok=True)   # a versao do mod fica guardada
        shutil.copy2(VIDEO_ATUAL, videos.ORIGINAL)
    with open(VIDEO_ATUAL + ".tmp", "wb") as f:
        f.write(dados)
    os.replace(VIDEO_ATUAL + ".tmp", VIDEO_ATUAL)
    log = instalar_video()
    ok = os.path.isfile(os.path.join(TEXTURAS, "videos", "MOVIE.video.txt"))
    return {"ok": ok, "msg": "" if ok else "O ffmpeg nao conseguiu ler esse video.", "log": log}


def restaurar_video():
    if not videos:
        return {"ok": False, "msg": "Falta o videos.py ao lado do editor."}
    if not os.path.isfile(videos.ORIGINAL):
        if not CRIADOR:
            return {"ok": True, "log": ["O video ja e o que veio com o mod."]}
        ok, log = capturar(videos.extrair, videos.ORIGINAL)
        if not ok:
            return {"ok": False, "msg": "Nao consegui tirar o video original do disco.", "log": log}
    shutil.copyfile(videos.ORIGINAL, VIDEO_ATUAL)
    return {"ok": True, "log": instalar_video()}


def extrair_video_original():
    if not (CRIADOR and videos):
        return {"ok": False, "msg": "So da para tirar o original com a extracao do disco."}
    ok, log = capturar(videos.extrair, videos.ORIGINAL)
    return {"ok": ok, "msg": "" if ok else "Nao consegui tirar o video original do disco.", "log": log}


# ===================================================================== o servidor
class Pedido(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def responder(self, codigo, corpo, tipo):
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(corpo)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(corpo)

    def json(self, obj, codigo=200):
        self.responder(codigo, json.dumps(obj, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    # Esta etapa rejeita formas de caminho externas. As operações específicas ainda precisam
    # confrontar o nome do recurso com o catálogo do modo ativo.
    def rel(self, q):
        rel = q.get("rel", [""])[0]
        if not rel or ".." in rel or rel.startswith(("/", "\\")) or ":" in rel:
            return None
        return rel

    # O navegador pode pedir só um trecho ao mover a barra do vídeo. Os limites de Range são
    # inclusivos e a resposta parcial precisa anunciar o tamanho exato desse trecho.
    def arquivo_video(self, arq):
        tam = os.path.getsize(arq)
        ini, fim = 0, tam - 1
        faixa = self.headers.get("Range")
        if faixa and faixa.startswith("bytes="):
            a, _, b = faixa[6:].partition("-")
            ini = int(a) if a else 0
            fim = min(int(b), tam - 1) if b else tam - 1
        n = fim - ini + 1
        self.send_response(206 if faixa else 200)
        self.send_header("Content-Type", "video/mp4")
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(n))
        if faixa:
            self.send_header("Content-Range", f"bytes {ini}-{fim}/{tam}")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        with open(arq, "rb") as f:
            f.seek(ini)
            while n > 0:
                bloco = f.read(min(n, 1 << 20))
                if not bloco:
                    break
                try:
                    self.wfile.write(bloco)
                except (BrokenPipeError, ConnectionResetError):
                    return
                n -= len(bloco)

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)
        if u.path in ("/", "/index.html"):
            with open(os.path.join(EDITOR, "editor.html"), "rb") as f:
                pagina = f.read()
            # Injete os recursos de revisão somente no modo criador. A interface base funciona com um
            # pacote que contém apenas o índice reduzido e as texturas do jogador.
            if CRIADOR:
                pagina = pagina.replace(b"</head>", b'<link rel="stylesheet" href="/hd.css"></head>')
                pagina = pagina.replace(b"</body>", b'<script src="/hd.js"></script></body>')
            return self.responder(200, pagina, "text/html; charset=utf-8")
        if CRIADOR and u.path in ("/hd.js", "/hd.css"):
            tipo = "text/javascript" if u.path.endswith(".js") else "text/css"
            with open(os.path.join(EDITOR, u.path[1:]), "rb") as f:
                return self.responder(200, f.read(), tipo + "; charset=utf-8")
        if CRIADOR and u.path == "/api/hd":
            return self.json(hd.ler())
        if CRIADOR and u.path == "/hd.png":
            r = self.rel(q)
            tipo = q.get("tipo", ["hd"])[0]
            if tipo in ("hd", "versao", "manual", "aprovada") and r in modo().registros():
                try:
                    img = hd.arquivo(hd.ler(), r, tipo, int(q.get("index", [-1])[0]))
                    return self.responder(200, img.read_bytes(), "image/png")
                except (OSError, KeyError, IndexError, ValueError):
                    pass
            return self.json({"ok":False}, 404)
        if u.path == "/api/modo":
            return self.json({"modo": modo().nome, "rotulo_original": modo().rotulo_original})
        if u.path == "/api/lista":
            return self.json(modo().lista())
        if u.path == "/api/video":
            return self.json(video_info())
        if u.path == "/video":
            arq = videos.ORIGINAL if (videos and q.get("qual", ["atual"])[0] == "original") else VIDEO_ATUAL
            if not os.path.isfile(arq):
                return self.json({"ok": False}, 404)
            return self.arquivo_video(arq)
        if u.path == "/zip":   # todas as imagens de uma pasta (como estao agora), num .zip
            pasta = q.get("pasta", [""])[0].strip("/")
            if not pasta or ".." in pasta or ":" in pasta:
                return self.json({"ok": False}, 400)
            import zipfile
            nome = "".join(ch for ch in q.get("nome", ["imagens"])[0] if ch.isalnum() or ch in "_-") or "imagens"
            b = io.BytesIO()
            with zipfile.ZipFile(b, "w", zipfile.ZIP_STORED) as z:   # PNG ja e comprimido
                for it in modo().lista():
                    rel = it["rel"]
                    if rel.rsplit("/", 1)[0] != pasta:
                        continue
                    dados = modo().png(rel, "atual")
                    if dados:
                        z.writestr(rel.rsplit("/", 1)[1], dados)
            corpo = b.getvalue()
            self.send_response(200)
            self.send_header("Content-Type", "application/zip")
            self.send_header("Content-Disposition", f'attachment; filename="{nome}.zip"')
            self.send_header("Content-Length", str(len(corpo)))
            self.end_headers()
            self.wfile.write(corpo)
            return
        if u.path == "/img":
            rel = self.rel(q)
            dados = modo().png(rel, q.get("qual", ["atual"])[0]) if rel else None
            if dados is None:
                return self.json({"ok": False}, 404)
            return self.responder(200, dados, "image/png")
        self.json({"ok": False}, 404)

    def do_POST(self):
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)
        n = int(self.headers.get("Content-Length") or 0)
        dados = self.rfile.read(n) if n else b""
        try:
            # A leitura do corpo termina antes da seção crítica. Mantenha a preparação, gravação e
            # remontagem de uma mesma operação de escrita juntas sob a trava.
            with TRAVA:
                if u.path == "/api/hd":
                    if not CRIADOR or self.headers.get("X-Editor") != "hd":
                        return self.json({"ok": False, "msg": "Acesso indisponível."}, 403)
                    return self.json(hd.executar(modo(), json.loads(dados)))
                if u.path == "/api/video/enviar":
                    return self.json(enviar_video(dados))
                if u.path == "/api/video/restaurar":
                    return self.json(restaurar_video())
                if u.path == "/api/video/original":
                    return self.json(extrair_video_original())
                if u.path == "/api/restaurar-todas":
                    if not CRIADOR or self.headers.get("X-Editor") != "restaurar-todas":
                        return self.json({"ok": False, "msg": "Restauração indisponível."}, 403)
                    return self.json(modo().restaurar_todas())
                rel = self.rel(q)
                if not rel:
                    return self.json({"ok": False, "msg": "Imagem invalida."}, 400)
                if u.path == "/api/enviar":
                    try:
                        return self.json(modo().enviar(rel, dados))
                    except OSError:
                        return self.json({"ok": False, "msg": "O arquivo enviado nao e uma imagem."})
                if u.path == "/api/restaurar":
                    return self.json(modo().restaurar(rel))
        except Exception as e:  # noqa: BLE001
            return self.json({"ok": False, "msg": f"Erro: {e}"}, 500)
        self.json({"ok": False}, 404)


def main():
    if not os.path.isdir(TEXTURAS):
        sys.exit("Nao achei a pasta textures do mod ao lado da pasta Editor.")
    print("Carregando...")
    m = modo()
    print(f"Modo: {'criador (com a extracao do disco)' if m.nome == 'criador' else 'jogador (so o pacote)'}")
    # O serviço manipula arquivos da máquina do usuário. A interface é local e usa as rotas
    # relativas do mesmo servidor para imagens, vídeo e comandos.
    srv = ThreadingHTTPServer(("127.0.0.1", PORTA), Pedido)
    url = f"http://127.0.0.1:{PORTA}/"
    print(f"Editor aberto em {url}  (feche esta janela para sair)")
    if CRIADOR:
        print("Enquanto usa o editor, deixe o montar.bat fechado: o editor ja instala cada envio.")
    threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
