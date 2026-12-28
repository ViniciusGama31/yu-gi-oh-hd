"""Os bancos de exibicao do jogo: como ele MONTA as imagens.

Cada pacote de tela carrega um setor (0x800 bytes) em 0x801AF000, o banco de
recursos de exibicao. Os objetos da tela (botoes, molduras, cursores, paineis)
leem dele o que desenhar (src/game/display_object_update_command_stream.c,
display_object_stream_read_next_command.c, display_object_render_sprite_sheet.c):

  banco:   u16[objeto] -> u16[variante] -> u16[animacao] -> fluxo
  fluxo:   (duracao, u16 quadro) ... e comandos 0xF9-0xFF
           FF para, FE volta ao inicio, FD nada, FC/FB pula (u16),
           FA pula para um de N (n, u16 * n), F9 rotacao (4 bytes)
  quadro:  u8 n, u8 flags, u8 pagina, u8 paleta; n pedacos de 6 bytes:
           s8 dx, s8 dy, u16 cell, u16 size
           u = (cell & 0x1F) * 8, v = ((cell >> 5) & 0x1F) * 8,
           pagina += (cell >> 10) & 7 (flags & 0xE0), 0x2000 espelhado,
           larg = ((size >> 5) & 0xF) * 8 + 8, alt = ((size >> 9) & 0xF) * 8 + 8,
           flags & 0x10: dx/dy de 10 bits (bits altos em cell/size >> 14)

Um quadro e uma imagem montada de varios pedacos de folha, cada um no seu
lugar: e isso que o extrator monta inteiro e desmonta de volta.
"""
from __future__ import annotations

import struct

SETOR = 0x800


def u16(b: bytes, o: int) -> int:
    return b[o] | (b[o + 1] << 8)


# Um deslocamento de destino é relativo ao começo do banco. A leitura de uma tabela não deve
# consumir os primeiros bytes de outra como se fossem ponteiros adicionais.
def tabela(b: bytes, o: int, fim: int, vizinhas: list[int] | None = None) -> list[int] | None:
    """Uma tabela de u16 que termina onde o primeiro alvo comeca (ou onde comeca a proxima tabela
    do mesmo nivel, quando elas estao encostadas)."""
    if o < 0 or o + 2 > fim:
        return None
    # a tabela acaba no menor alvo ja visto (ou na proxima tabela do mesmo nivel); 0 e uma entrada vazia
    lim = fim
    if vizinhas:
        prox = [v for v in vizinhas if v > o]
        if prox:
            lim = min(lim, min(prox))
    i = 0
    while o + 2 * i + 2 <= lim and i < 256:
        v = u16(b, o + 2 * i)
        if v:
            if v <= o:
                return None
            lim = min(lim, v)
        i += 1
    n = i
    if not n or n > 256 or lim >= fim:
        return None
    alvos = [u16(b, o + 2 * i) for i in range(n)]
    if any(a and (a < o + 2 * n or a >= fim) for a in alvos):
        return None
    return alvos


# Um candidato de quadro só é útil se seus descritores de partes couberem no banco. Rejeitar
# cedo registros truncados reduz falsos positivos durante a busca setor a setor.
def quadro(b: bytes, o: int) -> dict | None:
    if o + 4 > len(b):
        return None
    n, flags, pagina, paleta = b[o], b[o + 1], b[o + 2], b[o + 3]
    if n > 64 or o + 4 + 6 * n > len(b):
        return None
    partes = []
    for i in range(n):
        dx, dy, cell, size = struct.unpack_from("<bbHH", b, o + 4 + 6 * i)
        if flags & 0x10:
            dx = (dx & 0xFF) | ((cell & 0xC000) >> 6)
            if dx & 0x200:
                dx -= 0x400
            dy = (dy & 0xFF) | ((size & 0xC000) >> 6)
            if dy & 0x200:
                dy -= 0x400
        if size & 0x2000 and not flags & 0xE0:
            return None  # bit que nao existe num tamanho: nao e um quadro
        partes.append({
            "dx": dx, "dy": dy,
            "u": (cell & 0x1F) * 8, "v": ((cell >> 5) & 0x1F) * 8,
            "pagina_mais": (cell >> 10) & 7 if flags & 0xE0 else 0,
            "espelho": bool(cell & 0x2000),
            "w": ((size >> 5) & 0xF) * 8 + 8, "h": ((size >> 9) & 0xF) * 8 + 8,
            "paleta_mais": size & 0x1F if flags & 0xE0 else 0,
        })
    return {"offset": o, "flags": flags, "pagina": pagina, "paleta": paleta, "partes": partes}


def fluxo(b: bytes, o: int, fim: int) -> list[int] | None:
    """Os quadros de um fluxo (offsets), seguindo os pulos uma vez."""
    # Registre os endereços das instruções visitadas. Uma animação que volta ao começo precisa
    # ser enumerada uma vez, mesmo quando outro ramo também aponta para ela.
    vistos, quadros, fila = set(), [], [o]
    while fila:
        p = fila.pop()
        passos = 0
        while p not in vistos and p < fim and passos < 256:
            vistos.add(p)
            passos += 1
            op = b[p]
            if op == 0xFF or op == 0xFE:
                break
            if op == 0xFD:
                return None  # nunca usado de verdade (prenderia o jogo)
            if op in (0xFC, 0xFB):
                if p + 3 > fim:
                    return None
                fila.append(u16(b, p + 1))
                break
            if op == 0xFA:
                n = b[p + 1] if p + 1 < fim else 0
                if not 1 <= n <= 16 or p + 2 + 2 * n > fim:
                    return None
                fila += [u16(b, p + 2 + 2 * i) for i in range(n)]
                break
            if op == 0xF9:
                p += 5
                continue
            if op >= 0xF0:
                return None
            if p + 3 > fim:
                return None
            q = u16(b, p + 1)
            if q >= fim:
                return None
            quadros.append(q)
            p += 3
            if op == 0:
                break  # duracao 0: fica neste quadro (o jogo nao le mais o fluxo)
    return quadros


def ler_banco(b: bytes) -> dict | None:
    """O banco inteiro: {(obj, var, anim): [quadros]} e os quadros por offset. None se nao e um banco."""
    fim = len(b)
    nivel1 = tabela(b, 0, fim)
    if not nivel1:
        return None
    caminhos: dict[tuple[int, int, int], list[int]] = {}
    quadros: dict[int, dict] = {}
    ruins = 0

    def nivel(inicios: list[int], limite_extra: int) -> dict[int, list[int] | None]:
        """As tabelas de um nivel, em ordem de endereco: cada uma acaba na proxima tabela do nivel
        ou no primeiro alvo (do nivel de baixo) ja visto depois dela, o que vier antes."""
        out, alvos_vistos = {}, []
        ordem = sorted(set(inicios))
        for n_, o in enumerate(ordem):
            cand = [x for x in alvos_vistos if x > o]
            if n_ + 1 < len(ordem):
                cand.append(ordem[n_ + 1])
            lim = min(cand) if cand else fim
            t = tabela(b, o, fim, [lim] if lim < fim else None)
            out[o] = t
            if t:
                alvos_vistos += [x for x in t if x]
        return out

    # Preserve os índices originais dos três níveis. Uma posição vazia ainda ocupa um número
    # que pode ser referenciado pelas chamadas de criação de objetos em codigo_telas.py.
    tabs2 = nivel([o for o in nivel1 if o], 0)
    tabs3 = nivel([o for t in tabs2.values() if t for o in t if o], 0)
    for i, o1 in enumerate(nivel1):
        if not o1:
            continue
        nivel2 = tabs2.get(o1)
        if not nivel2:
            ruins += 1
            continue
        for j, o2 in enumerate(nivel2):
            if not o2:
                continue
            nivel3 = tabs3.get(o2)
            if not nivel3:
                ruins += 1
                continue
            for k, o3 in enumerate(nivel3):
                if not o3:
                    continue
                qs = fluxo(b, o3, fim)
                if qs is None:
                    ruins += 1
                    continue
                bons = []
                for q in qs:
                    if q not in quadros:
                        f = quadro(b, q)
                        if f is None:
                            ruins += 1
                            continue
                        quadros[q] = f
                    bons.append(q)
                caminhos[(i, j, k)] = bons
    # A detecção automática tolera alguns caminhos inválidos em um banco parcialmente conhecido,
    # mas também exige que exista ao menos um quadro com peças desenháveis.
    if ruins > max(2, len(caminhos) // 4):
        return None  # muita coisa sem sentido: nao e um banco
    if not any(f["partes"] for f in quadros.values()):
        return None
    return {"caminhos": caminhos, "quadros": quadros}


def achar_bancos(wa: bytes, inicio: int, fim: int) -> dict[int, dict]:
    """Todo setor entre inicio e fim que e um banco valido."""
    achados = {}
    for o in range(inicio - inicio % SETOR, min(fim, len(wa)), SETOR):
        setor = wa[o:o + SETOR]
        if not any(setor):
            continue
        try:
            banco = ler_banco(setor)
        except (IndexError, struct.error):
            banco = None
        if banco and sum(len(f["partes"]) for f in banco["quadros"].values()) >= 2:
            achados[o] = banco
    return achados


# Use a leitura direta quando o roteiro especifica os três índices. Para descobrir bancos em
# regiões desconhecidas, prefira achar_bancos(), que valida a estrutura como um todo.
def caminho_direto(b: bytes, i: int, j: int, k: int) -> tuple[list[int], dict[int, dict]] | None:
    """O fluxo (objeto i, variante j, animacao k) lido como o jogo le: so seguindo os ponteiros, sem saber o
    tamanho das tabelas. Algumas tabelas se sobrepoem (a de animacoes dos itens do menu do SU.MRG continua
    por cima das tabelas seguintes) e ler_banco, que corta cada tabela onde comeca a proxima, nao as ve."""
    fim = len(b)
    try:
        o = u16(b, 2 * i)
        o = u16(b, o + 2 * j)
        o = u16(b, o + 2 * k)
    except IndexError:
        return None
    if not 0 < o < fim:
        return None
    qs = fluxo(b, o, fim)
    if not qs:
        return None
    quadros = {}
    for q in qs:
        f = quadro(b, q)
        if f is None:
            return None
        quadros[q] = f
    return qs, quadros
