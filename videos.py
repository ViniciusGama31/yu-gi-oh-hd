#!/usr/bin/env python3
"""Tira o video do disco do jogo (DATA\\MOVIE.STR, a abertura) e grava como MP4 em
textures\\videos\\MOVIE.mp4, para voce editar.

  - le o .bin da pasta game\\ do projeto (so le, nao muda nada);
  - copia os setores do MOVIE.STR inteiros (2352 bytes: imagem e som juntos);
  - o ffmpeg (instalado sozinho pelo pip, pacote imageio-ffmpeg) converte para MP4.

Se o MP4 ja existe ele nao e sobrescrito (pode ser o seu editado). Para refazer: videos.py --refazer

O jogo toca o MOVIE.mp4 na abertura pelo codigo do mod (abertura.c): o montar.bat converte o
MP4 para MOVIE.video.txt e MOVIE.audio.txt sempre que voce trocar o video.

Uso: videos.py [--bin caminho.bin] [--refazer]
"""
from __future__ import annotations

import argparse
import glob
import os
import struct
import subprocess
import sys
import shutil
import tempfile

AQUI = os.path.dirname(os.path.abspath(__file__))
if os.path.isfile(os.path.join(AQUI, "comum.py")):
    import comum
    REPO = comum.REPO
else:  # O editor do jogador pode vir sem as ferramentas do criador.
    REPO = os.environ.get("YFM_SOURCE", os.path.abspath(os.path.join(AQUI, "..", "..")))
DESTINO = os.path.join(AQUI, "textures", "videos")
VIDEOS = [(["DATA", "MOVIE.STR"], "MOVIE.mp4", (202734, 35430400))]  # (caminho no disco, saida, posicao conhecida)


FERRAMENTAS = os.path.join(AQUI, ".ferramentas")  # o ffmpeg fica aqui, dentro do mod


def _achar_no_pacote() -> str | None:
    if FERRAMENTAS not in sys.path:
        sys.path.insert(0, FERRAMENTAS)
    try:
        import importlib
        importlib.invalidate_caches()
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


def _baixar_roda() -> None:
    """Sem pip (o Python embutido do projeto nao tem): baixa o pacote do PyPI e abre aqui."""
    import json
    import urllib.request
    import zipfile
    import io
    import platform
    alvo = "win_amd64" if os.name == "nt" else ("macosx" if sys.platform == "darwin" else "manylinux")
    if os.name == "nt" and platform.architecture()[0] == "32bit":
        alvo = "win32"
    with urllib.request.urlopen("https://pypi.org/pypi/imageio-ffmpeg/json", timeout=60) as r:
        info = json.load(r)
    rodas = [u for u in info["urls"] if u["filename"].endswith(".whl") and alvo in u["filename"]]
    if not rodas:
        raise RuntimeError(f"nao achei o pacote do ffmpeg para {alvo}")
    print(f"Baixando {rodas[0]['filename']} ({rodas[0]['size'] // 1_000_000} MB)...")
    with urllib.request.urlopen(rodas[0]["url"], timeout=300) as r:
        dados = r.read()
    zipfile.ZipFile(io.BytesIO(dados)).extractall(FERRAMENTAS)


# A primeira execução pode obter o FFmpeg pela rede. Quem já dispõe do executável pode passar
# seu caminho a extrair() ou preparar() e dispensar a descoberta automática.
def ffmpeg() -> str:
    import shutil as sh
    exe = _achar_no_pacote()
    if exe:
        return exe
    os.makedirs(FERRAMENTAS, exist_ok=True)
    print("Instalando o ffmpeg dentro do mod (.ferramentas) ...")
    subprocess.call([sys.executable, "-m", "pip", "install", "--target", FERRAMENTAS, "imageio-ffmpeg"])
    exe = _achar_no_pacote()
    if not exe:
        try:
            _baixar_roda()
        except Exception as e:
            print(f"  nao consegui baixar: {e}")
        exe = _achar_no_pacote()
    if not exe:
        exe = sh.which("ffmpeg")
    if not exe:
        sys.exit("Nao consegui o ffmpeg. Instale o ffmpeg (ffmpeg.org) ou rode: python -m pip install imageio-ffmpeg")
    return exe


# Nesta leitura, preserve os setores físicos da faixa de vídeo para o demultiplexador psxstr.
# O caminho de extração de texturas em extrair.py trabalha só com os dados úteis do setor.
class Disco:
    def __init__(self, caminho: str) -> None:
        self.f = open(caminho, "rb")
        inicio = self.f.read(16)
        if inicio[:12] != b"\x00" + b"\xff" * 10 + b"\x00":
            sys.exit("Este .bin nao tem setores inteiros (2352 bytes): o video precisa deles. Use o .bin do .cue.")
        self.dados = 16 if inicio[15] == 1 else 24

    def ler(self, lba: int, tamanho: int) -> bytes:
        out = bytearray()
        for n in range((tamanho + 2047) // 2048):
            self.f.seek((lba + n) * 2352 + self.dados)
            out += self.f.read(2048)
        return bytes(out[:tamanho])

    def achar(self, caminho: list[str]) -> tuple[int, int] | None:
        pvd = self.ler(16, 2048)
        if pvd[1:6] != b"CD001":
            return None
        lba, tam = struct.unpack_from("<I", pvd, 156 + 2)[0], struct.unpack_from("<I", pvd, 156 + 10)[0]
        for nome in caminho:
            dados = self.ler(lba, tam)
            i, achou = 0, None
            while i < len(dados):
                n = dados[i]
                if n == 0:
                    i = (i // 2048 + 1) * 2048
                    continue
                ln = dados[i + 32]
                ident = dados[i + 33:i + 33 + ln].decode("ascii", "replace").split(";")[0]
                if ident.upper() == nome.upper():
                    achou = struct.unpack_from("<I", dados, i + 2)[0], struct.unpack_from("<I", dados, i + 10)[0]
                    break
                i += n
            if not achou:
                return None
            lba, tam = achou
        return lba, tam

    def setores_brutos(self, lba: int, tamanho: int, para: str) -> None:
        setores = (tamanho + 2047) // 2048
        self.f.seek(lba * 2352)
        with open(para, "wb") as o:
            while setores > 0:
                n = min(1024, setores)
                o.write(self.f.read(n * 2352))
                setores -= n


# O leitor em abertura.c reinicia a decodificação de base64 em cada linha. Blocos de 57 bytes
# produzem 76 caracteres sem partir quartetos entre duas leituras de fgets.
def _base64_em_linhas(dados_arq: str, saida: str, cabecalho: str) -> None:
    import base64
    tmp = saida + ".tmp"
    with open(dados_arq, "rb") as f, open(tmp, "w", encoding="ascii", newline="\n") as o:
        o.write(cabecalho + "\n")
        while True:
            bloco = f.read(57 * 4096)
            if not bloco:
                break
            for i in range(0, len(bloco), 57):
                o.write(base64.b64encode(bloco[i:i + 57]).decode("ascii") + "\n")
    os.replace(tmp, saida)


VERSAO_PREPARO = "2"  # muda quando o jeito de preparar muda: refaz o video


def preparar(exe: str | None = None, forcar: bool = False) -> bool:
    """O MOVIE.mp4 (o seu) no formato que o codigo do mod toca (abertura.c): MOVIE.video.txt (MPEG-1 ate 640x480,
    base64) e MOVIE.audio.txt (16 bits estereo 22050 Hz, base64). So refaz quando o MP4 muda. True se fez."""
    mp4 = os.path.join(DESTINO, "MOVIE.mp4")
    vid = os.path.join(DESTINO, "MOVIE.video.txt")
    aud = os.path.join(DESTINO, "MOVIE.audio.txt")
    if not os.path.isfile(mp4):
        return False
    # Considere a versão do preparo e a data dos dois fluxos. Uma mudança no formato de saída
    # exige atualizar VERSAO_PREPARO mesmo que o arquivo de entrada permaneça idêntico.
    def versao_ok() -> bool:
        try:
            with open(vid, encoding="ascii") as f:
                return f"preparo={VERSAO_PREPARO}" in f.readline()
        except OSError:
            return False
    if not forcar and os.path.isfile(vid) and os.path.isfile(aud) and versao_ok() and \
            os.path.getmtime(vid) >= os.path.getmtime(mp4) and os.path.getmtime(aud) >= os.path.getmtime(mp4):
        return False
    exe = exe or ffmpeg()
    print("  abertura: preparando o MOVIE.mp4 para o jogo (ate 640x480)...")
    with tempfile.TemporaryDirectory() as tmp:
        m1v = os.path.join(tmp, "v.m1v")
        raw = os.path.join(tmp, "a.raw")
        # O decodificador nativo recebe vídeo MPEG-1 elementar e PCM estéreo em arquivos separados.
        # A taxa de quadros e a resolução precisam caber na rotina de exibição de abertura.c.
        r = subprocess.call([exe, "-hide_banner", "-loglevel", "error", "-y", "-i", mp4, "-an",
                             "-vf", "scale=640:480:force_original_aspect_ratio=decrease:force_divisible_by=2,"
                                    "fps=30",
                             "-c:v", "mpeg1video", "-q:v", "3", "-bf", "0", "-f", "mpeg1video", m1v])
        if r != 0 or not os.path.isfile(m1v):
            print(f"  abertura: o ffmpeg nao converteu o video (codigo {r})")
            return False
        _base64_em_linhas(m1v, vid, f"# video MPEG-1 ate 640x480 30fps preparo={VERSAO_PREPARO} (o montar.bat faz a partir do MOVIE.mp4)")
        r = subprocess.call([exe, "-hide_banner", "-loglevel", "error", "-y", "-i", mp4, "-vn",
                             "-ac", "2", "-ar", "22050", "-f", "s16le", raw])
        if r == 0 and os.path.isfile(raw) and os.path.getsize(raw) > 0:
            _base64_em_linhas(raw, aud, "# audio s16le stereo rate=22050")
        else:
            with open(aud, "w", encoding="ascii") as o:   # video sem som
                o.write("# audio s16le stereo rate=22050 (sem som)\n")
    print(f"  abertura: pronta ({os.path.getsize(vid) // 1_000_000} MB de video)")
    return True


ORIGINAL = os.path.join(AQUI, ".originais", "videos", "MOVIE.mp4")   # a abertura do disco, intocada


def achar_bin(dado: str | None = None) -> str | None:
    if os.path.isfile(os.path.join(AQUI, "indice.json")):
        import comum
        if dado and os.path.realpath(dado) != os.path.realpath(comum.DISCO_USA):
            raise ValueError("Use o disco americano do projeto: " + comum.DISCO_USA)
        return comum.DISCO_USA if os.path.isfile(comum.DISCO_USA) else None
    cands = ([dado] if dado else []) + sorted(glob.glob(os.path.join(REPO, "game", "*.bin")) +
                                              glob.glob(os.path.join(REPO, "game", "*.BIN")))
    cands = [c for c in cands if os.path.isfile(c)]
    return cands[0] if cands else None


# A descoberta por diretório usa o sistema de arquivos do disco. A posição conhecida é uma
# alternativa específica da edição americana usada pelo projeto.
def extrair(destino: str, bin_: str | None = None, exe: str | None = None) -> bool:
    """O MOVIE.STR do disco convertido para MP4 em `destino`. True se deu certo."""
    caminho_bin = achar_bin(bin_)
    if not caminho_bin:
        print("Nao achei o .bin do jogo na pasta game\\ do projeto.")
        return False
    disco = Disco(caminho_bin)
    exe = exe or ffmpeg()
    caminho, saida, conhecida = VIDEOS[0]
    onde = disco.achar(caminho) or conhecida
    print(f"Lendo {'/'.join(caminho)} (LBA {onde[0]}, {onde[1]:,} bytes) de {caminho_bin}")
    with tempfile.TemporaryDirectory() as tmp:
        bruto = os.path.join(tmp, "MOVIE.STR")
        disco.setores_brutos(onde[0], onde[1], bruto)
        temp = os.path.join(tmp, saida)
        print("Convertendo para MP4 (pode levar um minuto)...")
        r = subprocess.call([exe, "-hide_banner", "-loglevel", "error", "-stats", "-f", "psxstr", "-i", bruto,
                             "-c:v", "libx264", "-crf", "16", "-preset", "veryfast", "-pix_fmt", "yuv420p",
                             "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", "-y", temp])
        if r != 0 or not os.path.isfile(temp):
            print(f"  o ffmpeg nao conseguiu converter (codigo {r}).")
            return False
        os.makedirs(os.path.dirname(destino), exist_ok=True)
        shutil.move(temp, destino)
    return True


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bin")
    ap.add_argument("--refazer", action="store_true")
    args = ap.parse_args()
    exe = ffmpeg()
    os.makedirs(DESTINO, exist_ok=True)
    final = os.path.join(DESTINO, "MOVIE.mp4")
    # A primeira extração cria uma referência para restauração. A opção --refazer também permite
    # substituir o MP4 de trabalho, que pode conter uma edição do usuário.
    if not os.path.isfile(ORIGINAL) or args.refazer:   # a original fica guardada (o editor mostra e restaura)
        if not extrair(ORIGINAL, args.bin, exe):
            return 1
    if os.path.isfile(final) and not args.refazer:
        print("  MOVIE.mp4: ja existe (pode ser o seu editado), nao mexi. Use --refazer para tirar de novo.")
    else:
        shutil.copyfile(ORIGINAL, final)
        print(f"  pronto: {final}")
    preparar(exe)
    print()
    print("O video fica em textures\\videos\\MOVIE.mp4. Troque pelo seu (mesmo nome) e rode o montar.bat:")
    print("ele prepara o video para o jogo, que toca na abertura.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
