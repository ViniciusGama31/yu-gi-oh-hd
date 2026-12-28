"""O que cada tela cria, lido do codigo do jogo (src/ do projeto).

Os objetos que o codigo cria com DisplayObject_ConfigureSpriteResource / ...AtPosition sem dizer o
banco usam o banco padrao do executavel (tail_data_start, 0x801AC000; DisplayObject_AcquireSlot).
Cada chamada diz (display_object_core.c, DisplayObject_ConfigureSpriteResource):
  objeto, variante, animacao  -> o caminho no banco
  cor      -> pagina base = cor & 0xFF; u += (cor >> 16) & 0xFF; v += (cor >> 8) & 0xFF
  textura  -> paleta x = textura & 0x3F0, y = 240 + (textura & 0xF); 0x8000: a paleta do quadro soma
              (o mesmo que a flag DISPLAY_OBJECT_FLAG_TEXTURE_CELL_OFFSET que o codigo liga depois)
4 bits, a menos que o codigo ligue DISPLAY_OBJECT_ATTRIBUTE_8BPP depois (nenhuma destas liga).

As folhas sao as de extract_images.py (VRAM x, y de cada pacote) e as paletas os retangulos que cada
pacote sobe para a VRAM (notes/mrg-files.md e os comentarios de extract_images.py).
"""

SETOR = 0x800

# (offset no WA_MRG, x, y, largura, altura) de cada bloco de paleta na VRAM
# Cada bloco descreve a cópia de uma paleta para a VRAM. O deslocamento de origem conta bytes
# e a largura da região conta palavras. paleta() faz a conversão entre esses espaços.
PAL_BOOT = [(0xB60000, 512, 248, 256, 8), (0xB61000, 640, 232, 16, 8)]
PAL_SENHA = [(0xFB7800, 256, 240, 256, 16)]
PAL_LIBRARY = [(0xF20800, 256, 246, 256, 2), (0xF06800, 256, 240, 256, 16)]
PAL_DECK = [(0x10E8800, 256, 240, 256, 16)]
PAL_NOME = [(0xF8F800, 256, 240, 256, 4)]

VERSO_CARTA = (0, 2, 0, 0xD, 0x107, False)   # func_800283F4.c: o verso/frente do visualizador de carta

TERRENOS = ("normal", "forest", "wasteland", "mountain", "meadow", "sea", "dark")


# Este catálogo vincula a configuração que o roteiro pede aos bancos que extrair.py lê.
# Ao acrescentar uma tela, confira o arquivo, as folhas e a ordem das paletas em conjunto.
def telas() -> dict:
    t = {
        # overlays/password/shop.c:224 e :250
        "senha": {"folhas": ["sheets/password/a", "sheets/boot/a"], "paletas": PAL_SENHA + PAL_BOOT,
                  "objetos": [(0, 2, 3, 31, 0x101, False), (3, 1, None, 11, 0x20C, True)]},
        # game/library_runtime.c:180, 248, 785, 793
        "library": {"folhas": ["sheets/library/a", "sheets/library/b", "sheets/boot/a"],
                    "paletas": PAL_LIBRARY + PAL_BOOT,
                    # depois de criar, o codigo faz B(o, 0x5F) = 0x80: v base = 128 (cor | 0x80 << 8)
                    "objetos": [(0, 2, 0, 0x801B, 0x107, False), (0, 2, 1, 0x801B, 0x127, False),
                                (0, 2, 2, 0x801B, 0x147, False), (3, 0, 2, 0xB, 0x20C, True)]},
        # game/func_800323F8.c:308-373 (Build Deck) e o visualizador de carta
        "build_deck": {"folhas": ["sheets/deck/a", "sheets/deck/b", "sheets/boot/a"], "paletas": PAL_DECK + PAL_BOOT,
                       "objetos": [(0, 4, k, 0xC, 0x208, False) for k in (0, 1, 2, 9, 10, 11, 12)]
                       + [(0, 4, 3, 0xC, 0x218, False), (3, 0, 3, 0xB, 0x2F8, False), VERSO_CARTA]},
        # overlays/password/func_801680B4.c e name_entry_dialog.c:77
        "nome": {"folhas": ["sheets/name/a", "sheets/name/b", "sheets/boot/a"], "paletas": PAL_NOME + PAL_BOOT,
                 "objetos": [(0, 0, 0, 0x17, 0x101, False)]},
    }
    # game/duel_init_scene.c:146 (o nome do campo) e o visualizador de carta, em cada campo
    for n, nome in enumerate(TERRENOS):
        base = 0xB63000 + n * 0xEB * SETOR
        t[f"duelo_{nome}"] = {
            "folhas": [f"sheets/duel/{nome}-p0", f"sheets/duel/{nome}-p6", f"sheets/duel/{nome}-p10",
                       f"sheets/duel/{nome}-p12", "sheets/boot/a"],
            "paletas": [(base + 64 * SETOR, 256, 240, 256, 16), (base + 106 * SETOR, 0, 240, 256, 8)] + PAL_BOOT,
            "objetos": [(4, 2, n, 11, 0x2DC, False), VERSO_CARTA]}
        # Duel_DrawCardFrame usa a primeira paleta para numerais, tipos
        # e icones. Magia e ritual compartilham as folhas dos sete campos.
        p0 = f"sheets/duel/{nome}-p0"
        fixas = [("mao_estatisticas", p0, 8, base + 64 * SETOR + 0x200, 256, 80, 128, 48)]
        if n == 0:
            fixas.extend([("mao_magia", p0, 8, 0xB83400, 256, 128, 108, 60),
                          ("mao_ritual", p0, 8, 0xB83800, 256, 128, 108, 60)])
        t[f"duelo_{nome}"]["fixas"] = fixas
    # func_800218F0, objeto 3/4/0, pagina 11 e paleta 524 + 1.
    t["duelo_premio"] = {"folhas": ["sheets/boot/a"], "paletas": PAL_BOOT, "objetos": [],
        "fixas": [("estrela", "sheets/boot/a", 4, 0xB60820, 336, 128, 16, 16),
                  ("brilho_1", "sheets/boot/a", 4, 0xB60820, 256, 136, 8, 8),
                  ("brilho_2", "sheets/boot/a", 4, 0xB60820, 264, 136, 8, 8),
                  ("brilho_3", "sheets/boot/a", 4, 0xB60820, 272, 232, 8, 8)]}
    # overlays/overworld/set_location.c:67, 229, 276: o mapa usa o banco do proprio pacote (o setor +140,
    # CampaignMap_LoadPackageStage fase 2 -> 0x801AF000), pagina 0x17 = a faixa (448, 256) da fase 3,
    # paleta 0x100 = (256, 240), da fase 4 (+157 setores). O chao do mapa e um modelo 3D (func_80056250).
    for n, nome in enumerate(("antes", "depois")):
        base = 0xFEC800 + n * 0x9E * SETOR
        t[f"mapa_{nome}"] = {
            "folhas": [f"sheets/map/{'before' if n == 0 else 'after'}", "sheets/boot/a"],
            "paletas": [(base + 157 * SETOR, 256, 240, 256, 4)] + PAL_BOOT,
            "banco": base + 140 * SETOR,
            "objetos": [(0, 2, None, 0x17, 0x100, False), (0, 1, 0, 0x17, 0x100, False),
                        (0, 0, 0, 0x17, 0x100, True)]}
    # telas com banco do proprio pacote (D_801AF000), lidas do codigo:
    # game/options_screen.c:100 (s2 = 0x10)
    t["opcoes"] = {"folhas": ["sheets/options/a"], "paletas": [(0x109A800, 256, 240, 256, 4)], "banco": 0x109B000,
                   "objetos": [(0, 0, 0, 0x10, 0x100, False, 4)]}
    # overlays/free_duel/screen_runtime.c:188, 522-533 (8 bits onde o codigo liga 0x1000000; v = 128 onde
    # o codigo faz field_5E[1] = 128)
    t["free_duel"] = {"folhas": ["sheets/freeduel/a"], "paletas": [(0xF54000, 0, 240, 256, 4)], "banco": 0xF54800,
                      "objetos": [(0, 0, 0, 16, 0, False, 8), (0, 0, 1, 16, 0, True, 8),
                                  (0, 0, 2, 17 | 0x8000, 3, True, 4), (0, 0, 3, 0x11 | 0x8000, 3, True, 4)]}
    # overlays/free_duel/screen_runtime.c:259: as setas vermelhas de cada lado da pagina (banco do executavel)
    t["free_duel_setas"] = {"folhas": ["sheets/boot/a"], "paletas": PAL_BOOT, "pasta": "free_duel", "prefixo": "seta",
                            "objetos": [(3, 1, 0, 0xB, 0x20C, False), (3, 1, 2, 0xB, 0x20C, False)]}
    # game/game_over.c:29 (field_5E = 128: u base 128)
    t["game_over"] = {"folhas": ["sheets/gameover/a"], "paletas": [(0x10C3800, 0, 240, 256, 4)], "banco": 0x10C4000,
                      "objetos": [(0, None, None, 18 | (128 << 16), 1, True, 4)]}
    # game/duel_result_runtime.c:100, 276
    t["resultados"] = {"folhas": ["sheets/results/a"], "paletas": [(0xEE5800, 0, 248, 256, 4)], "banco": 0xEE6000,
                       # Mensagens de vitoria/derrota na direita. Paineis e
                       # classificacao na esquerda (game/func_800218F0.c).
                       "objetos": [(0, v, None, 0x11, 9, True, 4) for v in range(4)] +
                                  [(0, v, None, 0x10, 8, True, 4) for v in (4, 5, 6)]}
    # game/main_run_boot_sequence.c:50, 69: a tela do titulo (pacote 0x1F85, o banco no ultimo setor)
    t["titulo"] = {"folhas": ["sheets/boot/b"], "paletas": [(0xFD2800, 256, 240, 256, 4)], "banco": 0xFD3000,
                   "objetos": [(0, 0, None, 0x10, 0x100, True, 4)]}
    # game/display_effect_resource_setup.c: a apresentacao de cada duelista: o objeto c, variantes 0 (corpo),
    # 1 e 2 (rosto), todas na mesma posicao, 8 bits, pagina 0x1D e paleta (512, 240) no lugar 0x801AF000
    for n in range(65):
        base = (15182 + n * 50) * SETOR
        t[f"efeito_{n:02d}"] = {
            "folhas": [f"sheets/effects/{n:02d}"], "paletas": [(base + 48 * SETOR, 512, 240, 256, 2)],
            "banco": base + 49 * SETOR, "completa": True, "personagem": n,
            "objetos": [(c, None, None, 0x1D, 0x200, False, 8) for c in range(4)]}
    # game/func_8002E3FC.c (Campaign_CreatePrimaryDisplayObject): a interface da campanha, criada quando a cena
    # carrega o pacote 0x1E57 (Campaign_LoadScenePackageStage: 16 setores em (0x340, 0), paleta 256x1 em
    # (256, 240) de 0xF33800, sem banco proprio): objeto 0 do banco padrao, variante 0, cor 0xD, textura 0x100
    t["campanha"] = {"folhas": ["sheets/campaign/ui"], "paletas": [(0xF33800, 256, 240, 256, 1)],
                     "objetos": [(0, 0, None, 0xD, 0x100, False)]}
    # game/script_op_duel_result.c (Script_OpDuelResult): a faixa de vitoria/derrota do duelo na historia. O pacote
    # 0x1FA7 (func_8002F4C0): 48 setores em (0x1C0, 0x100) (sheets/story/ui), a paleta 256x2 em (0, 0xF4) e o banco
    # (1 setor) em 0x801AF000. A faixa: objeto 0, cor 0x17, textura 4, 8 bits com a paleta do quadro
    t["resultado_campanha"] = {"folhas": ["sheets/story/ui"], "paletas": [(0xFEB800, 0, 0xF4, 256, 2)],
                               "banco": 0xFEC000, "objetos": [(0, None, None, 0x17, 4, True, 8)]}
    # overlays/main_menu/frontend.c: o menu principal (titulo), do SU.MRG (MainMenu_LoadPackageStage): folha a
    # (64 setores), folha b (32), paleta 256x8 em (0, 240) (2 setores, +0x30000), 16 setores de codigo e o banco
    # (1 setor, +0x39000) em 0x801AF800. O logo e o que fica com ele: objeto 5, variantes 0, 2 e 1, cor 0x1A,
    # textura 1, 8 bits (atributo 0x1000000) com a paleta do quadro (flag 0x10). Os itens do menu: objeto 0,
    # variante 0, animacao 2*item (+1 apagado), cor 0x18, textura 0, 8 bits.
    t["menu"] = {"arquivo": "SU.MRG", "folhas": ["sheets/menu/a", "sheets/menu/b"],
                 "paletas": [(0x30000, 0, 240, 256, 8)], "banco": 0x39000,
                 "objetos": [(5, None, None, 0x1A, 1, True, 8),
                             # os itens: frontend.c escolhe o item pela ANIMACAO (SetResourceVariant(2*item, +1
                             # apagado) muda field_69, a animacao): 22 animacoes, cuja tabela se sobrepoe as
                             # seguintes no banco (lidas direto, bancos.caminho_direto)
                             (0, 0, None, 0x18, 0, False, 8, tuple(range(22))),
                             # value_setup.c:95: o painel do Value Setup / Trade, objeto 6, cor 0xE, textura 5,
                             # 4 bits com a paleta do quadro
                             (6, 0, None, 0xE, 5, True)],
                 # frontend_background.c: a parede de hieroglifos, um POLY_FT4 por 64 colunas, tpage 15 (4 bits,
                 # x 0x3C0), paleta (0, 244): os 256x240 da segunda coluna da folha b, repetidos na tela
                 "fixas": [("fundo_parede", "sheets/menu/b", 4, 0x30800, 256, 0, 256, 240)],
                 # os botoes (objeto 0) e o PUSH START BUTTON (objeto 5): editados, o codigo do mod
                 # (personagens_hd.c) desenha a imagem inteira no lugar dos pedacos, como os personagens, de
                 # qualquer tamanho (o logo e o copyright passam de 255 e ficam como estao). O banco do menu fica
                 # em 0x801AF800 (o que o objeto aponta em field_54)
                 "inteiras": {0: 0x801AF800, 5: 0x801AF800}}
    # overlays/main_menu/trade_update.c e value_setup.c: o que o Trade e o Value Setup criam do banco padrao do
    # executavel: o fundo e os cartoes (objeto 0, variante 4, animacoes 0xB, 4 e 8, cor 0xC, textura 0x208, as
    # folhas do Build Deck) e as setas/numeros (objeto 3, variante 4, cor 0xB, textura 0x20C, a folha do boot)
    t["trade"] = {"pasta": "menu", "prefixo": "trade", "folhas": ["sheets/deck/a", "sheets/deck/b", "sheets/boot/a"],
                  "paletas": PAL_DECK + PAL_BOOT,
                  "objetos": [(0, 4, k, 0xC, 0x208, False) for k in (0xB, 4, 8)] + [(3, 4, None, 0xB, 0x20C, False)]}
    # os simbolos das guardian stars (Marte, Jupiter, Saturno, Urano, Plutao, Netuno, Mercurio, Sol / Lua, Venus):
    # 16x16 cada, na coluna 1 da folha do boot (x 128-255, y 48-79), paleta 0xB60500. O codigo desenha direto,
    # sem objeto do banco, por isso nenhum objeto da a paleta (offsets do mod "HD Icons"/Forbidden Memories HD)
    t["guardian_stars"] = {"folhas": ["sheets/boot/a"], "paletas": PAL_BOOT, "objetos": [],
                           "fixas": [("guardian_stars_1", "sheets/boot/a", 4, 0xB60500, 256 + 128, 48, 128, 16),
                                     ("guardian_stars_2", "sheets/boot/a", 4, 0xB60500, 256 + 128, 64, 32, 16)]}
    return t


# Quem e cada registro de apresentacao (o numero que o comando de texto da fala escolhe). So os que
# da para reconhecer com certeza pela imagem; os outros ficam personagem_NN.
PERSONAGENS = {
    2: "Jono", 3: "Teana", 8: "Dono_do_Card_Shop", 4: "Seto_sacerdote", 7: "Heishin", 12: "Yugi", 13: "Joey", 14: "Kaiba",
    15: "Shadi", 16: "Rex_Raptor", 17: "Weevil", 18: "Mai", 19: "Bandit_Keith", 20: "Bakura",
    21: "Pegasus", 22: "Tea", 38: "DarkNite", 42: "Duel_Master_K", 48: "Jono", 49: "Teana",
    50: "Seto_sacerdote", 51: "Heishin", 52: "Kaiba", 53: "Rex_Raptor", 54: "Weevil", 55: "Mai",
    56: "Bandit_Keith", 58: "Pegasus",
}


# src/pc/cards/tables.c, Tables_DuelistNames: o numero do duelista (o retrato N do Free Duel e o duelista N;
# o retrato 0 e o icone do Build Deck)
# O nome aqui serve para organizar arquivos. Mantenha os números do roteiro estáveis, inclusive
# a posição reservada no começo da sequência, para que os retratos continuem alinhados.
DUELISTAS = ("Unused", "Simon Muran", "Teana", "Jono", "Villager 1", "Villager 2", "Villager 3", "Seto", "Heishin",
             "Rex Raptor", "Weevil Underwood", "Mai Valentine", "Bandit Keith", "Shadi", "Yami Bakura", "Pegasus",
             "Isis", "Kaiba", "Mage Soldier", "Jono 2nd", "Teana 2nd", "Ocean Mage", "High Mage Secmeton",
             "Forest Mage", "High Mage Anubisius", "Mountain Mage", "High Mage Atenza", "Desert Mage",
             "High Mage Martis", "Meadow Mage", "High Mage Kepura", "Labyrinth Mage", "Seto 2nd", "Guardian Sebek",
             "Guardian Neku", "Heishin 2nd", "Seto 3rd", "DarkNite", "Nitemare", "Duel Master K")


def nome_duelista(n: int) -> str:
    return (DUELISTAS[n] if 0 <= n < len(DUELISTAS) else f"duelista {n}").replace(" ", "_")


def pasta_personagem(n: int) -> str:
    return f"{n:02d}_{PERSONAGENS.get(n, 'personagem')}"


def bancos_cobertos() -> set:
    """Os bancos de pacote que esta tabela ja monta pelo codigo (o extrator nao adivinha esses)."""
    return {d["banco"] for d in telas().values() if d.get("banco") is not None
            and d.get("arquivo", "WA_MRG.MRG") == "WA_MRG.MRG"}


# A ordem dos blocos resolve sobreposições da mesma coordenada. Uma ausência retorna None
# para que o chamador possa ignorar a leitura sem escolher uma cor arbitrária.
def paleta(paletas: list, cx: int, cy: int) -> int | None:
    """O offset no WA_MRG da paleta que esta em (cx, cy) na VRAM; o primeiro bloco que a cobre."""
    for disco, x, y, w, h in paletas:
        if x <= cx < x + w and y <= cy < y + h:
            return disco + ((cy - y) * w + (cx - x)) * 2
    return None
