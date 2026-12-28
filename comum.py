"""Coisas usadas pelo extrair.py e pelo montar.py."""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
INTEIRAS = os.path.join(AQUI, "inteiras")
RECORTADAS = os.path.join(AQUI, "recortadas")
# as folhas como estao no disco (o quebra-cabeca): fora de inteiras\, que fica so com imagens prontas
PECAS = os.path.join(AQUI, "pecas_do_disco")


# Este é o ponto de tradução entre o identificador relativo do índice e o arquivo editável.
# Mudar o diretório físico de uma família não exige mudar as chaves das montagens.
def editavel(rel: str) -> str:
    """Onde fica o arquivo editavel de uma imagem do indice."""
    if rel.startswith(("sheets/", "scenes/")):
        return os.path.join(PECAS, rel)
    return os.path.join(INTEIRAS, rel)
TEXTURAS = os.path.join(AQUI, "textures")
INDICE = os.path.join(AQUI, "indice.json")
ORIGINAIS = os.path.join(AQUI, ".originais")  # copia intocada de cada inteira
# A árvore do jogo só fornece entradas. Gere as prévias no projeto do mod.
def _diretorio_fonte() -> str:
    if os.environ.get("YFM_SOURCE"):
        return os.path.abspath(os.environ["YFM_SOURCE"])
    nome = "Yu-Gi-Oh-Forbidden-Memories-Recompiled"
    locais = (os.path.join(AQUI, "..", nome), os.path.join(AQUI, "..", "..", "YuGiOh", nome))
    for pasta in locais:
        if os.path.isfile(os.path.join(pasta, "tools", "pc", "yfm_control.py")):
            return os.path.abspath(pasta)
    return os.path.abspath(locais[0])


# A configuração é lida no carregamento do módulo. Defina as variáveis de ambiente antes de
# abrir o editor ou iniciar a extração, pois os módulos consumidores reutilizam estes caminhos.
REPO = _diretorio_fonte()
DISCO_USA = os.environ.get("YFM_USA_BIN") or os.path.join(REPO, "game", "Yu-Gi-Oh! Forbidden Memories (USA).bin")
COPIA_DO_JOGO = os.path.join(AQUI, "build", "preview", "mods", "yu-gi-oh-hd")


def precisa(*modulos: str) -> None:
    """Instala numpy / Pillow se faltarem."""
    faltam = []
    for nome, pacote in (("numpy", "numpy"), ("PIL", "pillow")):
        if nome in modulos:
            try:
                __import__(nome)
            except ImportError:
                faltam.append(pacote)
    if faltam:
        print("Instalando " + ", ".join(faltam) + " ...")
        subprocess.call([sys.executable, "-m", "pip", "install", "--user", *faltam])
        subprocess.call([sys.executable, "-m", "pip", "install", *faltam])


# A normalização deve produzir o mesmo valor que extrair.digest_limpo. Preserve as dimensões
# na entrada para distinguir buffers idênticos interpretados com larguras diferentes.
def hash_arquivo(caminho: str) -> str:
    """Hash dos PIXELS (nao dos bytes): salvar de novo sem mudar nada nao conta como edicao."""
    import numpy as np
    from PIL import Image
    with Image.open(caminho) as im:
        a = np.array(im.convert("RGBA"))
    a[a[:, :, 3] == 0] = 0  # editores mudam a cor escondida dos pixels transparentes: nao conta
    return hashlib.sha1(f"{a.shape[1]}x{a.shape[0]}".encode() + a.tobytes()).hexdigest()


def ler_indice() -> dict:
    with open(INDICE, encoding="utf-8") as f:
        return json.load(f)


# --- cache: so rele (e calcula o hash de) um arquivo cuja data ou tamanho mudou ---
CACHE = os.path.join(AQUI, ".hashes.json")
_cache: dict | None = None


# O cache só acelera comparações. Se o arquivo estiver ausente ou ilegível, a próxima consulta
# pode reconstruir as entradas diretamente a partir dos PNGs.
def _carregar() -> dict:
    global _cache
    if _cache is None:
        try:
            with open(CACHE, encoding="utf-8") as f:
                _cache = json.load(f)
        except Exception:
            _cache = {}
    return _cache


def lembrar(caminho: str, h: str) -> None:
    st = os.stat(caminho)
    _carregar()[os.path.relpath(caminho, AQUI)] = [st.st_mtime, st.st_size, h]


# Data e tamanho são uma heurística local. Se outra ferramenta substituir os pixels preservando
# ambos, use hash_arquivo() para conferir o conteúdo sem reutilizar o resultado anterior.
def hash_rapido(caminho: str) -> str:
    c = _carregar()
    k = os.path.relpath(caminho, AQUI)
    st = os.stat(caminho)
    v = c.get(k)
    if v and v[0] == st.st_mtime and v[1] == st.st_size:
        return v[2]
    h = hash_arquivo(caminho)
    c[k] = [st.st_mtime, st.st_size, h]
    return h


def salvar_cache() -> None:
    if _cache is not None:
        tmp = CACHE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(_cache, f)
        os.replace(tmp, CACHE)
