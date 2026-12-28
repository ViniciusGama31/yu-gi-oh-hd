"""Vigia de texturas: roda ao lado do jogo.

1. Voce aperta QUADRADO no inspetor (jogo) -> sai uma extracao nova em
   mod-data/inspetor-texturas/extracoes.
2. O vigia ve a pasta nova, copia o sprite para minhas-texturas/editando/ e
   abre essa copia no editor (vigia_config.txt diz qual).
3. Voce edita e SALVA (Ctrl+S, como PNG, mesmo nome).
4. O vigia ve que o arquivo mudou e ja instala: textures/<nome certo>.png e
   a entrada no textures/manifest.json, aqui e na pasta que o jogo le
   (build/preview/mods). Pode salvar quantas vezes quiser: cada vez reinstala.
5. No jogo: desligue e ligue "Minhas texturas" no gerenciador de mods (ou
   reabra o jogo) para ver.
Feche esta janela para parar."""
import json, os, shutil, struct, subprocess, sys, time, warnings
warnings.filterwarnings("ignore")

AQUI = os.path.dirname(os.path.abspath(__file__))
import comum
RAIZ = comum.REPO
EDITANDO = os.path.join(AQUI, "telas")
CONFIG = os.path.join(AQUI, "telas_config.txt")
PADRAO = """# Configuracao do vigia de texturas (linhas chave=valor)
# editor: o programa que abre o sprite. Deixe "padrao" para o programa que o
# Windows usa para PNG, ou ponha o caminho, ex.:
#   editor=C:\\Program Files\\paint.net\\paintdotnet.exe
#   editor=mspaint
editor=mspaint
# qualquer_paleta=1: a imagem nova vale com qualquer paleta (resolve o sprite
# que pisca de outra cor, mas o efeito de piscar some). 0: so com a paleta do disco.
qualquer_paleta=1
# abrir: o que abrir no editor a cada QUADRADO: sprite, pagina ou os_dois.
# A pagina pode ser editada a vontade: o vigia compara com a original e
# instala SO os pedacos que mudaram (o resto da pagina fica o do jogo).
abrir=os_dois
# abrir_tela: no TRIANGULO, o que abrir: camadas (a pasta com CAMADA_01, 02...),
# camadas_editor (cada camada direto no editor), tela (a TELA_COMPLETA) ou tudo.
abrir_tela=camadas
# ampliar: abrir o sprite ja ampliado N vezes para editar em HD (1 = tamanho real)
ampliar=1
"""


# O arquivo de preferências é local. Os valores são strings, inclusive os interruptores
# que o vigia compara com o texto '0'.
def config():
    if not os.path.exists(CONFIG):
        with open(CONFIG, "w", encoding="utf-8") as f:
            f.write(PADRAO)
    c = {"editor": "mspaint", "qualquer_paleta": "1", "ampliar": "1", "abrir": "sprite"}
    with open(CONFIG, encoding="utf-8") as f:
        for linha in f:
            linha = linha.strip()
            if linha and not linha.startswith("#") and "=" in linha:
                k, v = linha.split("=", 1)
                c[k.strip()] = v.strip()
    return c


def pasta_extracoes():
    """Extracoes de QUADRADO nao sao daqui (o minhas-texturas cuida delas): uma pasta vazia."""
    p = os.path.join(AQUI, "capturas", "extracoes")
    os.makedirs(p, exist_ok=True)
    return p


def dados_do_jogo():
    """mod-data/inspetor-texturas do jogo: onde a captura automatica grava (auto_*)."""
    for base in [os.path.join(RAIZ, "tmp", "pc", "game32", "user"), os.path.join(RAIZ, "user"),
                 os.path.expanduser(os.path.join("~", "Documents", "My Games", "YFM Re-Decomp")),
                 os.path.expanduser(os.path.join("~", "OneDrive", "Documents", "My Games", "YFM Re-Decomp")),
                 os.path.expanduser(os.path.join("~", "OneDrive", "Documentos", "My Games", "YFM Re-Decomp"))]:
        p = os.path.join(base, "mod-data", "inspetor-texturas")
        if os.path.isdir(p):
            return p
    p = os.path.expanduser(os.path.join("~", "Documents", "My Games", "YFM Re-Decomp", "mod-data", "inspetor-texturas"))
    os.makedirs(p, exist_ok=True)
    return p


def tamanho_png(caminho):
    try:
        with open(caminho, "rb") as f:
            cab = f.read(24)
    except OSError:
        return None
    if cab[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    return struct.unpack(">II", cab[16:24])


def ampliar(origem, destino, n):
    """Copia o PNG ampliado n vezes (vizinho mais proximo), se o Pillow existe."""
    if n > 1:
        try:
            from PIL import Image
            im = Image.open(origem)
            im.resize((im.width * n, im.height * n), Image.NEAREST).save(destino)
            return
        except Exception:
            print("  (sem Pillow: abrindo no tamanho real)")
    shutil.copyfile(origem, destino)


# O inspetor fornece a geometria que identifica a textura no port. As entradas deste fluxo
# ficam sem fonte para que Montador.gravar() as preserve ao regenerar o manifesto.
def instalar(entrada, imagem, qualquer_paleta):
    entrada = dict(entrada)
    if qualquer_paleta:
        entrada["clut_offset"] = 0
        entrada["clut_entries"] = 0
    nome = entrada["file"]
    chave = (entrada["archive"], entrada["offset"], entrada["bpp"])
    destinos = [AQUI]
    if os.path.isdir(os.path.dirname(comum.COPIA_DO_JOGO)):
        destinos.append(comum.COPIA_DO_JOGO)
    for d in destinos:
        tex = os.path.join(d, "textures")
        os.makedirs(tex, exist_ok=True)
        if d != AQUI:
            shutil.copy2(os.path.join(AQUI, "mod.json"), os.path.join(d, "mod.json"))
        man = os.path.join(tex, "manifest.json")
        lista = []
        if os.path.exists(man):
            try:
                with open(man, encoding="utf-8-sig") as f:
                    lista = json.load(f)
            except ValueError:
                lista = []
        lista = [e for e in lista if (e.get("archive"), e.get("offset"), e.get("bpp")) != chave]
        lista.append(entrada)
        shutil.copyfile(imagem, os.path.join(tex, nome))
        with open(man, "w", encoding="utf-8") as f:
            json.dump(lista, f, indent=1)
    return nome, len(destinos)


# --- PNG sem depender do Pillow ---------------------------------------------
import zlib


# A rotina de leitura e gravar_png trabalham com pixels RGBA em ordem de varredura.
# Um formato sem suporte deve ser tratado antes da comparação com a página original.
def ler_png(caminho):
    """(largura, altura, lista de (r,g,b,a))."""
    try:
        from PIL import Image
        im = Image.open(caminho).convert("RGBA")
        return im.width, im.height, list(im.getdata())
    except ImportError:
        pass
    with open(caminho, "rb") as f:
        d = f.read()
    pos, idat, plte, trns = 8, b"", None, None
    while pos < len(d):
        n, t = struct.unpack(">I4s", d[pos:pos + 8])
        corpo = d[pos + 8:pos + 8 + n]
        if t == b"IHDR":
            w, h, bits, tipo, _, _, inter = struct.unpack(">IIBBBBB", corpo)
        elif t == b"PLTE":
            plte = corpo
        elif t == b"tRNS":
            trns = corpo
        elif t == b"IDAT":
            idat += corpo
        pos += 12 + n
    if bits != 8 or inter:
        raise ValueError("PNG de 8 bits sem entrelacamento, por favor (ou instale o Pillow: pip install pillow)")
    canais = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[tipo]
    raw = zlib.decompress(idat)
    lin = w * canais
    out, ant = [], bytearray(lin)
    i = 0
    for _ in range(h):
        filtro = raw[i]; i += 1
        cur = bytearray(raw[i:i + lin]); i += lin
        for x in range(lin):
            a = cur[x - canais] if x >= canais else 0
            b = ant[x]
            c = ant[x - canais] if x >= canais else 0
            if filtro == 1: cur[x] = (cur[x] + a) & 255
            elif filtro == 2: cur[x] = (cur[x] + b) & 255
            elif filtro == 3: cur[x] = (cur[x] + (a + b) // 2) & 255
            elif filtro == 4:
                p = a + b - c; pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                cur[x] = (cur[x] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        for x in range(w):
            px = cur[x * canais:(x + 1) * canais]
            if tipo == 6: out.append(tuple(px))
            elif tipo == 2: out.append((px[0], px[1], px[2], 255))
            elif tipo == 0: out.append((px[0], px[0], px[0], 255))
            elif tipo == 4: out.append((px[0], px[0], px[0], px[1]))
            else:
                k = px[0]
                out.append((plte[k * 3], plte[k * 3 + 1], plte[k * 3 + 2], trns[k] if trns and k < len(trns) else 255))
        ant = cur
    return w, h, out


def gravar_png(caminho, w, h, px):
    raw = b"".join(b"\0" + bytes(v for p in px[y * w:(y + 1) * w] for v in p) for y in range(h))
    def ped(t, c):
        return struct.pack(">I", len(c)) + t + c + struct.pack(">I", zlib.crc32(t + c) & 0xffffffff)
    with open(caminho, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + ped(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)) +
                ped(b"IDAT", zlib.compress(raw, 9)) + ped(b"IEND", b""))


def instalar_pagina(entrada, original, editada, qualquer_paleta):
    """Compara a pagina editada com a original e instala so os pedacos que
    mudaram, cada um uma entrada (offset do pedaco, o mesmo stride)."""
    wo, ho, po = ler_png(original)
    we, he, pe = ler_png(editada)
    bpp = entrada["bpp"]
    per = {4: 4, 8: 2, 16: 1}[bpp]
    sx, sy = we / wo, he / ho

    def ed(x, y):   # o pixel da editada no texel x, y da original
        return pe[min(he - 1, int((y + 0.5) * sy)) * we + min(we - 1, int((x + 0.5) * sx))]

    # Ignore a cor invisível e desvios pequenos de quantização. Falsas diferenças fariam o
    # instalador incluir blocos que a edição pretendia manter sob controle do jogo.
    def igual(a, b):
        if a[3] < 128 and b[3] < 128:
            return True
        return a[3] >= 128 and b[3] >= 128 and all(abs(a[i] - b[i]) <= 4 for i in range(3))

    # A comparação usa a grade da página original, mesmo que a cópia do editor esteja ampliada.
    # Cada bloco marcado contribuirá para os retângulos de substituição.
    T = 8
    tx, ty = (wo + T - 1) // T, (ho + T - 1) // T
    mudou = [[False] * tx for _ in range(ty)]
    for y in range(ho):
        for x in range(wo):
            if not igual(po[y * wo + x], ed(x, y)):
                mudou[y // T][x // T] = True
    # retangulos: corridas de blocos em cada linha, juntadas com as de baixo iguais
    corridas = []
    for j in range(ty):
        i = 0
        while i < tx:
            if mudou[j][i]:
                k = i
                while k < tx and mudou[j][k]: k += 1
                corridas.append([i, j, k - i, 1]); i = k
            else:
                i += 1
    rets = []
    for c in corridas:
        for r in rets:
            if r[0] == c[0] and r[2] == c[2] and r[1] + r[3] == c[1]:
                r[3] += 1; break
        else:
            rets.append(c)
    base = entrada["alias"]
    stride = entrada.get("stride") or entrada["words"]
    linhas = entrada.get("row_offsets")
    novas = []
    for i, j, w, h in rets:
        x0, y0 = i * T, j * T
        x1, y1 = min(wo, (i + w) * T), min(ho, (j + h) * T)
        nome = f"{base}_x{x0}_y{y0}_{x1 - x0}x{y1 - y0}.png"
        ex0, ey0, ex1, ey1 = round(x0 * sx), round(y0 * sy), round(x1 * sx), round(y1 * sy)
        corte = [pe[yy * we + xx] for yy in range(ey0, ey1) for xx in range(ex0, ex1)]
        gravar_png(os.path.join(EDITANDO, nome), ex1 - ex0, ey1 - ey0, corte)
        e = dict(entrada)
        e.update({"file": nome, "alias": f"{base}_x{x0}_y{y0}", "words": (x1 - x0) // per, "rows": y1 - y0,
                  "width": x1 - x0, "height": y1 - y0, "crop_left": 0, "stride": stride, "row_offsets": None,
                  "offset": entrada["offset"] + ((linhas[y0] if linhas else y0 * stride * 2)) + (x0 // per) * 2,
                  "pagina": base})
        if linhas:
            e["row_offsets"] = [linhas[y] - linhas[y0] for y in range(y0, y1)]
        if qualquer_paleta:
            e["clut_offset"] = 0; e["clut_entries"] = 0
        novas.append(e)
    destinos = [AQUI]
    if os.path.isdir(os.path.dirname(comum.COPIA_DO_JOGO)):
        destinos.append(comum.COPIA_DO_JOGO)
    for d in destinos:
        tex = os.path.join(d, "textures")
        os.makedirs(tex, exist_ok=True)
        if d != AQUI:
            shutil.copy2(os.path.join(AQUI, "mod.json"), os.path.join(d, "mod.json"))
        man = os.path.join(tex, "manifest.json")
        lista = []
        if os.path.exists(man):
            try:
                with open(man, encoding="utf-8-sig") as f:
                    lista = json.load(f)
            except ValueError:
                lista = []
        for e in lista:   # os pedacos antigos desta pagina saem
            if e.get("pagina") == base:
                try: os.remove(os.path.join(tex, e["file"]))
                except OSError: pass
        lista = [e for e in lista if e.get("pagina") != base] + novas
        for e in novas:
            shutil.copyfile(os.path.join(EDITANDO, e["file"]), os.path.join(tex, e["file"]))
        with open(man, "w", encoding="utf-8") as f:
            json.dump(lista, f, indent=1)
    return len(novas), len(destinos)


def alinhar(po, wo, ho, pe, we, he):
    """Acha a escala s e o deslocamento (dx, dy) em que a arte editada encaixa
    na original: o pixel (x, y) da original fica em (x*s+dx, y*s+dy) da
    editada. Compara as cores onde a original e opaca. Devolve (s, dx, dy,
    erro_identidade, erro_melhor)."""
    import random
    # Amostre sempre os mesmos pixels opacos para que uma segunda gravação da mesma imagem
    # não mude a estimativa de posição entre execuções.
    rnd = random.Random(1)
    opacos = [(x, y) for y in range(0, ho, 2) for x in range(0, wo, 2) if po[y * wo + x][3] >= 128]
    if not opacos:
        return None
    pts = rnd.sample(opacos, min(700, len(opacos)))

    def erro(s, dx, dy, pts=pts, sy=None):
        t = 0
        sy = s if sy is None else sy
        for x, y in pts:
            ex, ey = int((x + 0.5) * s + dx), int((y + 0.5) * sy + dy)
            if ex < 0 or ey < 0 or ex >= we or ey >= he:
                t += 400
                continue
            a = pe[ey * we + ex]
            if a[3] < 128:
                t += 400
                continue
            b = po[y * wo + x]
            t += abs(a[0] - b[0]) + abs(a[1] - b[1]) + abs(a[2] - b[2])
        return t / len(pts)

    s0 = we / wo
    ident = erro(s0, 0, 0, pts, he / ho)   # a imagem so ampliada (cada eixo pelo seu fator)
    melhor = (ident, s0, 0.0, 0.0)
    smin, smax = min(we / wo, he / ho) * 0.7, max(we / wo, he / ho) * 1.4
    poucos = pts[:150]
    n = 24
    for i in range(n + 1):
        sc = smin + (smax - smin) * i / n
        passo = max(2, int(sc * 3))
        for dy in range(-int(ho * sc * 0.4), int(ho * sc * 0.4) + 1, passo):
            for dx in range(-int(wo * sc * 0.4), int(wo * sc * 0.4) + 1, passo):
                e = erro(sc, dx, dy, poucos)
                if e < melhor[0]:
                    melhor = (e, sc, dx, dy)
    e, sc, dx, dy = melhor
    e = erro(sc, dx, dy)
    melhor = (e, sc, dx, dy)
    for passo_s, passo_d in ((0.02, 2), (0.005, 1)):   # refina
        melhorou = True
        while melhorou:
            melhorou = False
            e0, sc, dx, dy = melhor
            for a in (-passo_s, 0, passo_s):
                for b in (-passo_d, 0, passo_d):
                    for c in (-passo_d, 0, passo_d):
                        e = erro(sc + a, dx + b, dy + c)
                        if e < melhor[0] - 0.01:
                            melhor = (e, sc + a, dx + b, dy + c)
                            melhorou = True
    return melhor[1], melhor[2], melhor[3], ident, melhor[0]


# O mapa do inspetor liga a tela composta aos sprites de origem. Reaplique as mudanças na
# cópia de cada sprite para conservar as edições anteriores fora da região visível.
def aplicar_tela(pasta, destino, editada, qualquer_paleta, vigiando, png="tela_completa.png", mapa="tela_mapa.bin"):
    """A tela inteira editada -> cada sprite: pelo tela_mapa.bin, cada pixel
    mudado vai para o texel do sprite que o desenhou; os sprites mudados sao
    gravados (na escala da tela editada) e instalados."""
    with open(os.path.join(pasta, mapa), "rb") as f:
        d = f.read()
    if d[:6] != b"ITMAP1":
        raise ValueError("tela_mapa.bin estranho")
    mw, mh = struct.unpack("<HH", d[6:10])
    wo, ho, po = ler_png(os.path.join(pasta, png))
    we, he, pe = ler_png(editada)
    # a arte foi movida/redimensionada? alinha antes de dividir
    al = alinhar(po, wo, ho, pe, we, he)
    if al:
        s_, dx_, dy_, e_id, e_al = al
        # so quando a arte esta claramente fora do lugar: do jeito que esta o erro e
        # alto e o encaixe achado e muito melhor (cores diferentes nao bastam)
        if e_id > 90 and e_al < e_id * 0.6 and (abs(dx_) > 1 or abs(dy_) > 1 or abs(s_ - we / wo) > 0.02):
            K0 = max(1, round(s_))
            W0, H0 = wo * K0, ho * K0
            novo = []
            for Y in range(H0):
                for X in range(W0):
                    ex, ey = int((X + 0.5) / K0 * s_ + dx_), int((Y + 0.5) / K0 * s_ + dy_)
                    novo.append(pe[ey * we + ex] if 0 <= ex < we and 0 <= ey < he else (0, 0, 0, 0))
            pe, we, he = novo, W0, H0
            gravar_png(os.path.join(os.path.dirname(editada), "ALINHADA_" + os.path.basename(editada)), we, he, pe)
            print(f"  A arte estava fora do lugar: alinhei (escala {s_:.3f}, desloc. {dx_:.0f},{dy_:.0f}; erro {e_id:.0f} -> {e_al:.0f}).")
            print(f"  Confira: ALINHADA_{os.path.basename(editada)}")
    kx, ky = we / wo, he / ho
    K = max(1, round(min(kx, ky)))
    itens = {}
    with open(os.path.join(pasta, "tela_itens.txt"), encoding="utf-8") as f:
        for linha in f:
            if "\t" in linha:
                n, sub = linha.rstrip("\r\n").split("\t", 1)
                itens[int(n)] = sub

    def igual(a, b):
        if a[3] < 128 and b[3] < 128:
            return True
        return a[3] >= 128 and b[3] >= 128 and all(abs(a[i] - b[i]) <= 4 for i in range(3))

    # o retangulo inteiro de cada sprite (o jogo desenha o PNG tambem onde o
    # original era transparente): a origem na tela, se o sprite e um retangulo 1:1
    origem, ruim = {}, set()
    for y in range(mh):
        for x in range(mw):
            o = 10 + (y * mw + x) * 6
            item, sx, sy = struct.unpack("<HHH", d[o:o + 6])
            if item:
                org = (x - sx, y - sy)
                if origem.setdefault(item, org) != org:
                    ruim.add(item)
    rets = []
    for item, (ox, oy) in origem.items():
        sub = itens.get(item)
        if item in ruim or not sub:
            continue
        try:
            with open(os.path.join(pasta, sub, "manifest.json"), encoding="utf-8-sig") as f:
                e = json.load(f)[0]
            bw, bh = tamanho_png(os.path.join(pasta, sub, e["file"]))
        except (OSError, ValueError, TypeError, IndexError):
            continue
        rets.append((item, ox, oy, bw, bh))
    rets.sort(reverse=True)   # o de numero maior foi desenhado depois: fica por cima

    def no_mapa(x, y):
        o = 10 + (y * mw + x) * 6
        item, sx, sy = struct.unpack("<HHH", d[o:o + 6])
        if item:
            return item, sx, sy
        for item, ox, oy, bw, bh in rets:
            if ox <= x < ox + bw and oy <= y < oy + bh:
                return item, x - ox, y - oy
        return 0, 0, 0

    mudancas, fora = {}, 0
    marcas = []
    todos = {}   # cada texel de cada sprite nesta imagem
    for y in range(min(ho, mh)):
        for x in range(min(wo, mw)):
            item, sx, sy = no_mapa(x, y)
            if item:
                todos.setdefault(item, []).append((x, y, sx, sy))
            # mudou? algum pixel da arte (na resolucao dela) difere do original
            mudou = False
            for yy in range(int(y * ky), max(int(y * ky) + 1, int((y + 1) * ky))):
                for xx in range(int(x * kx), max(int(x * kx) + 1, int((x + 1) * kx))):
                    if not igual(po[y * wo + x], pe[min(he - 1, yy) * we + min(we - 1, xx)]):
                        mudou = True
                        break
                if mudou:
                    break
            if not mudou:
                continue
            if not item:
                fora += 1
                marcas.append((x, y))
                continue
            mudancas.setdefault(item, True)
    # um sprite que mudou recebe TODOS os seus texels da arte (nada do original
    # fica misturado, nem nas bordas)
    mudancas = {item: todos[item] for item in mudancas if item in todos}
    # a previa: em vermelho o que ficou fora de qualquer sprite (o jogo nao desenha)
    if marcas:
        prev = list(pe)
        for x, y in marcas:
            for yy in range(int(y * ky), min(he, int((y + 1) * ky))):
                for xx in range(int(x * kx), min(we, int((x + 1) * kx))):
                    prev[yy * we + xx] = (255, 0, 0, 255)
        nome_prev = "FORA_" + os.path.basename(editada)
        gravar_png(os.path.join(os.path.dirname(editada), nome_prev), we, he, prev)
        print(f"  ATENCAO: {fora} pixel(s) ficaram FORA de qualquer sprite e nao aparecem no jogo.")
        print(f"  Veja em vermelho: {os.path.join(os.path.dirname(editada), nome_prev)}")
    feitos = []
    for item, lista in mudancas.items():
        sub = itens.get(item)
        if not sub:
            continue
        sp = os.path.join(pasta, sub)
        man = os.path.join(sp, "manifest.json")
        if not os.path.exists(man):
            print(f"  {sub}: sem origem no disco, nao da para instalar")
            continue
        with open(man, encoding="utf-8-sig") as f:
            entrada = json.load(f)[0]
        original = os.path.join(sp, entrada["file"])
        copia = os.path.join(destino, sub, entrada["file"])
        os.makedirs(os.path.dirname(copia), exist_ok=True)
        bw, bh, _ = ler_png(original)
        fonte = copia if os.path.exists(copia) else original
        cw, ch, cp = ler_png(fonte)
        # a copia na escala K da tela editada
        W, H = bw * K, bh * K
        px = [cp[min(ch - 1, int((yy + 0.5) * ch / H)) * cw + min(cw - 1, int((xx + 0.5) * cw / W))]
              for yy in range(H) for xx in range(W)]
        for x, y, sx, sy in lista:
            if sx >= bw or sy >= bh:
                continue
            for dy in range(K):
                for dx in range(K):
                    ex = min(we - 1, int((x + (dx + 0.5) / K) * kx))
                    ey = min(he - 1, int((y + (dy + 0.5) / K) * ky))
                    px[(sy * K + dy) * W + sx * K + dx] = pe[ey * we + ex]
        gravar_png(copia, W, H, px)
        nome, _ = instalar(entrada, copia, qualquer_paleta)
        vigiando[copia] = (entrada, os.path.getmtime(copia))
        feitos.append(f"{sub} ({len(lista)} px)")
    return feitos, fora


def abrir(editor, arquivo):
    try:
        if editor.lower() in ("padrao", "padrão", "") and hasattr(os, "startfile"):
            os.startfile(arquivo)
        else:
            subprocess.Popen([editor, arquivo])
    except OSError as e:
        print(f"  nao consegui abrir o editor ({e}); abra voce: {arquivo}")


def main():
    c = config()
    ext = pasta_extracoes()
    os.makedirs(EDITANDO, exist_ok=True)
    print("MONTADOR DAS TELAS (capturas -> telas)")
    print(f"  extracoes: {ext}")
    print(f"  editor:    {c['editor']}   (mude em {CONFIG})")
    print("Edite TELA_COMPLETA ou CAMADA_NN em telas\\<tela>\\ e salve. Feche esta janela para parar.\n")
    jogo = dados_do_jogo()
    print(f"  capturas automaticas: {jogo}\\auto_*")
    vistas = set(os.listdir(ext))
    antigas = sorted(vistas)
    telas_vistas = set()
    vigiando = {}   # caminho em editando -> (entrada, mtime)

    # Registre a cópia editável e sua data após prepará-la. O laço do vigia usa essa referência
    # para distinguir a criação da cópia de uma gravação posterior pelo usuário.
    def preparar(pasta, rotulo, destino, abrir_ja):
        """Copia o sprite (e a pagina) de uma extracao para `destino` e vigia."""
        man = os.path.join(pasta, "manifest.json")
        with open(man, encoding="utf-8-sig") as f:
            entrada = json.load(f)[0]
        os.makedirs(destino, exist_ok=True)
        modo = c.get("abrir", "sprite").lower()
        manp = os.path.join(pasta, "manifest_pagina.json")
        if modo in ("pagina", "os_dois") and os.path.exists(manp):
            with open(manp, encoding="utf-8-sig") as f:
                ep = json.load(f)[0]
            orig = os.path.join(pasta, ep["file"])
            copia_p = os.path.join(destino, ep["file"])
            if not os.path.exists(copia_p):
                shutil.copyfile(orig, copia_p)
            vigiando[copia_p] = (("pagina", ep, orig), os.path.getmtime(copia_p))
            if abrir_ja:
                print(f"[{rotulo}] abrindo a PAGINA {ep['file']} (so o que voce mudar sera instalado)")
                abrir(c["editor"], copia_p)
        if modo == "pagina":
            return
        sprite = os.path.join(pasta, entrada["file"])
        if not tamanho_png(sprite):
            print(f"[{rotulo}] o sprite nao esta la: {entrada['file']}")
            return
        copia = os.path.join(destino, entrada["file"])
        if not os.path.exists(copia):
            ampliar(sprite, copia, max(1, int(c.get("ampliar", "1") or 1)))
        vigiando[copia] = (entrada, os.path.getmtime(copia))
        if abrir_ja:
            print(f"[{rotulo}] abrindo {entrada['file']} no editor")
            abrir(c["editor"], copia)

    for nome in antigas:   # extracoes ja editadas antes: volta a vigiar as copias
        pasta = os.path.join(ext, nome)
        try:
            with open(os.path.join(pasta, "manifest.json"), encoding="utf-8-sig") as f:
                arq = json.load(f)[0]["file"]
        except (OSError, ValueError, KeyError, IndexError):
            continue
        if os.path.exists(os.path.join(EDITANDO, arq)):
            preparar(pasta, nome, EDITANDO, False)
    while True:
        try:
            # QUADRADO: uma extracao, aberta no editor
            for nome in sorted(os.listdir(ext)):
                if nome in vistas:
                    continue
                pasta = os.path.join(ext, nome)
                if not os.path.exists(os.path.join(pasta, "manifest.json")):
                    if time.time() - os.path.getmtime(pasta) > 10:
                        vistas.add(nome)
                        print(f"[{nome}] sem manifest.json (sem origem no disco): nao da para trocar por pacote")
                    continue
                time.sleep(0.5)
                vistas.add(nome)
                preparar(pasta, nome, EDITANDO, True)
            # TRIANGULO: tudo da tela; abre a pasta com as copias
            fontes = [(os.path.dirname(ext), n) for n in sorted(os.listdir(os.path.dirname(ext))) if n.startswith("tela_")]
            fontes += [(jogo, n) for n in sorted(os.listdir(jogo)) if n.startswith("auto_")]
            for base_t, nome in fontes:
                if nome in telas_vistas:
                    continue
                pasta = os.path.join(base_t, nome)
                if not os.path.exists(os.path.join(pasta, "lista.txt")):
                    continue   # o jogo ainda esta escrevendo
                time.sleep(0.5)
                telas_vistas.add(nome)
                destino = os.path.join(EDITANDO, nome)
                ja_existia = os.path.isdir(destino)   # ja preparada: so volta a vigiar, sem abrir nada
                os.makedirs(destino, exist_ok=True)
                n = 0
                for sub in sorted(os.listdir(pasta)):
                    sp = os.path.join(pasta, sub)
                    if os.path.isdir(sp) and os.path.exists(os.path.join(sp, "manifest.json")):
                        preparar(sp, sub, os.path.join(destino, sub), False)
                        n += 1
                completa = os.path.join(pasta, "tela_completa.png")
                tem_tela = os.path.exists(completa) and os.path.exists(os.path.join(pasta, "tela_mapa.bin"))
                tem_camadas = any(f.startswith(("camada_", "pose_", "folha_")) for f in os.listdir(pasta))
                if tem_tela or tem_camadas:
                    copia_t = os.path.join(destino, "TELA_COMPLETA.png")
                    if tem_tela:
                        if not os.path.exists(copia_t):
                            ampliar(completa, copia_t, max(1, int(c.get("ampliar", "1") or 1)))
                        vigiando[copia_t] = (("tela", pasta, destino, "tela_completa.png", "tela_mapa.bin"), os.path.getmtime(copia_t))
                    camadas = sorted(f for f in os.listdir(pasta) if f.startswith(("camada_", "pose_", "folha_")) and f.endswith(".png"))
                    for cam in camadas:
                        copia_c = os.path.join(destino, cam.upper().replace(".PNG", ".png"))
                        if not os.path.exists(copia_c):
                            ampliar(os.path.join(pasta, cam), copia_c, max(1, int(c.get("ampliar", "1") or 1)))
                        vigiando[copia_c] = (("tela", pasta, destino, cam, cam[:-4] + ".bin"), os.path.getmtime(copia_c))
                    if os.path.exists(os.path.join(pasta, "camadas.txt")):
                        shutil.copyfile(os.path.join(pasta, "camadas.txt"), os.path.join(destino, "CAMADAS.txt"))
                    modo_t = "nada"   # sao muitas: nada abre sozinho, edite em telas\\
                    print(f"[{nome}] {n} sprites, {len(camadas)} camada(s) prontas em:\n  {destino}\n"
                          "  CAMADA_01 e a de tras. Edite uma camada (ou a TELA_COMPLETA) e salve:\n"
                          "  cada pixel volta para o sprite dele e e instalado. CAMADAS.txt diz o que e cada uma.")
                    if not tem_tela and modo_t == "tela":
                        modo_t = "camadas"
                    if modo_t in ("tela", "tudo") and tem_tela:
                        abrir(c["editor"], copia_t)
                    if modo_t in ("camadas_editor", "tudo"):
                        for cam in camadas:
                            abrir(c["editor"], os.path.join(destino, cam.upper().replace(".PNG", ".png")))
                    if modo_t in ("camadas", "tudo") and hasattr(os, "startfile"):
                        os.startfile(destino)
                else:
                    print(f"[{nome}] {n} textura(s) da tela prontas para editar em:\n  {destino}")
                    if False:
                        os.startfile(destino)
            # Aplicar uma tela pode registrar outras cópias durante a iteração. A lista fixa deixa os
            # itens novos para a próxima passagem, sem invalidar o iterador do dicionário.
            for copia, (entrada, mt) in list(vigiando.items()):
                try:
                    agora = os.path.getmtime(copia)
                except OSError:
                    continue
                if agora != mt:
                    time.sleep(0.7)   # o editor termina de salvar
                    if not tamanho_png(copia):
                        print(f"  {os.path.basename(copia)}: salvo sem ser PNG, salve como PNG")
                        vigiando[copia] = (entrada, os.path.getmtime(copia))
                        continue
                    qp = c.get("qualquer_paleta", "1") != "0"
                    if isinstance(entrada, tuple) and entrada[0] == "tela":
                        feitos, fora = aplicar_tela(entrada[1], entrada[2], copia, qp, vigiando, entrada[3], entrada[4])
                        print(f"  TELA: {len(feitos)} sprite(s) atualizado(s) e instalado(s): {', '.join(feitos) or 'nenhum'}")
                        print("  No jogo: desligue/ligue 'Sprites do WA_MRG' ou reabra.")
                    elif isinstance(entrada, tuple):
                        _, ep, orig = entrada
                        n, d = instalar_pagina(ep, orig, copia, qp)
                        print(f"  PAGINA: {n} pedaco(s) mudado(s) instalado(s) ({d} pasta(s)). No jogo: desligue/ligue 'Sprites do WA_MRG' ou reabra.")
                    else:
                        n, d = instalar(entrada, copia, qp)
                        print(f"  INSTALADO: {n} ({d} pasta(s)). No jogo: desligue/ligue 'Sprites do WA_MRG' ou reabra.")
                    vigiando[copia] = (entrada, os.path.getmtime(copia))
        except Exception as e:
            print(f"  erro: {e}")
        time.sleep(1)


if __name__ == "__main__":
    main()
