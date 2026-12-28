/* Sprites do WA_MRG -- personagens inteiros (autor: PauloH-Gudang).
 *
 * Na conversa o jogo desenha cada personagem com tres objetos no mesmo ponto
 * (display_effect_resource_setup.c): o corpo (variante 0), os olhos (1, que
 * piscam) e a boca (2, que fala), cada um montado de pedacos da folha do
 * personagem. Este codigo troca isso pela IMAGEM INTEIRA que o extrair.bat
 * montou (inteiras\montadas\personagens\NN_nome\expressaoX*.png), a que voce
 * editou, que o montar.bat copia para textures\personagens_inteiros\: o corpo desenha a imagem da pose de agora (parado, piscando ou com
 * a boca daquele formato) e os olhos e a boca nao desenham nada.
 *
 * Qual imagem: o textures\personagens_inteiros\personagens.txt (o montar.bat
 * escreve, junto com a copia de cada imagem editada) diz, para cada
 * imagem, o quadro do banco que cada camada mostra nela; aqui se le o
 * quadro que cada um dos tres objetos mostra agora (field_4C - field_54) e
 * se escolhe a imagem que tem exatamente esses quadros (ou, se nao houver,
 * a da boca, a da piscada, a parada). Sem imagem para o personagem, o jogo
 * desenha como sempre.
 *
 * Como desenha: a imagem vai, em 1x, para um banco de texturas do software
 * GPU (o 12, numa parte que o 3D Monsters nao usa: x 0x100-0x3FF, y 256-511)
 * e o PNG inteiro e registrado sobre ela (TexturePack_AddBankSpriteCrop),
 * que acima de 1x e o que aparece. O PNG e lido pelo proprio jogo; este
 * codigo so le o personagens.txt, linha a linha (fgets). */
#include "types.h"
#include "psyq/libgte.h"
#include "psyq/libgpu.h"
#include "psyq/libgs.h"
#include "game/display_object.h"
#include "game/display_object_layout.h"
#include "game/menu_record.h"
#include "pc/render/texture_pack.h"
#include "pc/mods/modapi.h"
#include <ctype.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

void DisplayObject_RenderSpriteSheet(DisplayObject *object, GsOT *ot, s32 depth);
uint16_t *SoftGpu_Bank(int bank);
const uint16_t *SoftGpu_Vram(void);

/* Um banco de texturas do software GPU so deste mod. Na versao nova do jogo (32 bancos) os bancos 1-12 sao do
 * 3D Monsters, 13-15 do proprio jogo e 17-18 dos modelos grandes (soft_gpu.h): fica o 27, que ninguem usa. A
 * versao antiga so tem 16 bancos: la o 27 nao existe e fica o 12, que era livre nela. */
int SpritesWa_Banco(void)
{
    static int b = -1;
    if (b < 0) b = SoftGpu_Bank(27) ? 27 : 12;
    return b;
}
#define BANCO SpritesWa_Banco()
#define PAGINA_Y 256
#define PAGINAS 3
static const int pagina_x[PAGINAS] = {0x100, 0x200, 0x300};
#define LARGURA_VRAM 1024
#define DONO 0x50480D01u /* as imagens deste mod no pacote (TexturePack_BankSprites*) */

/* Uma pose descreve o que o editor exportou e o que o renderizador conseguiu registrar.
 * A geometria sobrevive à expulsão do banco. A chave e a posição UV só valem após registrar(). */
typedef struct {
    int efeito, corpo, olhos, boca;
    char tipo;          /* P parado, B piscada, F fala */
    int x, y, w, h;     /* tamanho e posicao na tela, em 1x */
    int tw, th;         /* janela UV do banco, independente do tamanho na tela e do PNG */
    char *arquivo;      /* caminho inteiro */
    int posta, pagina, u, v, espera;
    unsigned chave;
    int py, slot;
    unsigned uso;
    int banco;          /* o banco pedido (0: o principal, BANCO; 28: o dos selecionados) */
    int banco_real;     /* onde ficou */
    int avisou;         /* diagnostico: ja escreveu no log onde ficou */
    int peca;           /* 1: botao/peca inteira (lugar proprio, nunca apagado pelos personagens) */
} Pose;

static const MemoriesModHost *host;

/* O log do jogo e tambem o log.txt do mod (open_data: na pasta do jogador, Documents\My Games\YFM Re-Decomp,
 * na parte do sprites-wa; o mod nao pode escrever na propria pasta). Comeca vazio a cada vez que o jogo abre. */
static int log_novo = 1;
void SpritesWa_Log(const char *fmt, ...)
{
    char linha[600];
    va_list ap;
    FILE *f;
    int n;
    va_start(ap, fmt);
    n = vsnprintf(linha, sizeof(linha) - 1, fmt, ap);
    va_end(ap);
    if (n < 0) return;
    if (n > (int)sizeof(linha) - 2) n = (int)sizeof(linha) - 2;
    host->log(host, "%s", linha);
    f = host->open_data ? host->open_data(host, "log.txt", log_novo ? "w" : "a") : NULL;
    if (!f) return;
    log_novo = 0;
    linha[n++] = '\n';
    fwrite(linha, 1, (size_t)n, f);
    fclose(f);
}
static void (*original)(DisplayObject *, GsOT *, s32);
static Pose *poses;
static int n_poses;
/* Onde a proxima imagem cabe, em cada banco: [0] o principal (BANCO: personagens e botoes nao
 * selecionados), [1] o dos botoes selecionados (28). */
typedef struct { int pg, prat_x, prat_y, prat_h; } Prateleira;
/* [0] as pecas inteiras (botoes), [1] os personagens. Cada uma com as suas paginas e o seu dono
 * no pacote: quando os personagens enchem, so eles sao soltos; os botoes ficam onde estao
 * (antes tudo era solto junto e, por um quadro, um personagem lia o lugar de um botao). */
static Prateleira prat[2];
#define DONO_PECA 0x50480D02u

#define BANCO_SELECIONADO 28
/* O banco de uma imagem: o 28 so existe na versao nova; sem ele, tudo no principal. */


/* Pecas inteiras (os botoes do menu principal...): um objeto do banco em `banco` mostrando o quadro
 * `quadro` desenha a imagem inteira editada, em vez dos pedacos da folha. Lista em
 * textures\pecas_inteiras\pecas.txt (o montar.bat escreve, so com as imagens editadas). */
typedef struct {
    u32 banco;
    int quadro;
    unsigned char sig[16]; /* os primeiros bytes do quadro no disco: o mesmo banco e quadro numa conversa e outra coisa */
    int n_sig, avisou_sig;
    int vx, vy, n_vram, avisou_vram; /* palavras da VRAM onde a folha do menu fica, como estao no disco */
    uint16_t vram[8];
    Pose p;
} Peca;
static Peca *pecas;
static int n_pecas;
static int pecas_por_por; /* 1: por todas as pecas no banco no proximo desenho (de uma vez, lidas ja) */

/* As listas de desenho podem consultar a textura em um quadro posterior.
 * Reservar as seis áreas do banco 28 em duas linhas. Uma troca só libera
 * a página menos recente, nunca o conjunto ainda em exibição. */
#define PAGINAS_POSE (2 * PAGINAS)
#define DONO_SLOT 0x50480D10u
static Pose *residentes[PAGINAS_POSE];
static unsigned uso_pose;

static void reservar_pose(Pose *p)
{
    int i, n = 0;
    Pose *antes;
    for (i = 0; i < PAGINAS_POSE; ++i) {
        if (!residentes[i] || residentes[i] == p) { n = i; break; }
        if (residentes[i]->uso < residentes[n]->uso) n = i;
    }
    /* A entrada removida pode voltar em outra animação. Invalide sua residência antes de devolver
     * a mesma página para que por() faça novo registro quando ela reaparecer. */
    antes = residentes[n];
    if (antes) {
        antes->posta = 0;
        if (antes->tw != p->tw || antes->th != p->th)
            TexturePack_BankSpritesClear(DONO_SLOT + n);
    }
    residentes[n] = p;
    p->slot = n;
    p->pagina = n % PAGINAS;
    p->py = n < PAGINAS ? PAGINA_Y : 0;
    p->u = p->v = 0;
}

/* Libere primeiro os vínculos que apontam para poses. ler_indice() pode realocar o vetor
 * e qualquer ponteiro guardado em residentes ficaria inválido. */
static void soltar_personagens(void)
{
    int i;
    for (i = 0; i < PAGINAS_POSE; ++i) {
        TexturePack_BankSpritesClear(DONO_SLOT + i);
        residentes[i] = NULL;
    }
    uso_pose = 0;
    for (i = 0; i < n_poses; i++) poses[i].posta = poses[i].espera = 0;
    memset(&prat[1], 0, sizeof(prat[1]));
    TexturePack_BankSpritesClear(DONO);
}
static void soltar_tudo(void)
{
    int i;
    soltar_personagens();
    for (i = 0; i < n_pecas; i++) pecas[i].p.posta = pecas[i].p.espera = 0;
    pecas_por_por = n_pecas > 0;
    memset(&prat[0], 0, sizeof(prat[0]));
    TexturePack_BankSpritesClear(DONO_PECA);
}
/* O banco e as paginas de cada prateleira: com o 28 (versao nova), botoes no 27 e personagens
 * no 28, 3 paginas cada; sem ele, tudo no principal: botoes nas paginas 0-1, personagens na 2. */
static int banco_da(int qual) { return (qual == 1 && BANCO == 27 && SoftGpu_Bank(BANCO_SELECIONADO)) ? BANCO_SELECIONADO : BANCO; }
static int pagina_ini(int qual) { return (banco_da(1) != BANCO) ? 0 : (qual ? 2 : 0); }
static int pagina_fim(int qual) { return (banco_da(1) != BANCO) ? PAGINAS : (qual ? PAGINAS : 2); }

/* Contrato com montar.escrever_personagens e Remasterizacao/quadros500.py. Os quatro números
 * iniciais localizam a animação. Depois do tipo e do retângulo, o resto da linha é o caminho. */
static void ler_indice(void)
{
    char linha[1024], caminho[1100];
    FILE *f;
    int i;
    for (i = 0; i < n_poses; i++) free(poses[i].arquivo);
    free(poses);
    poses = NULL;
    n_poses = 0;

    f = host->open_asset(host, "textures/personagens_inteiros/personagens.txt");
    if (!f) {
        SpritesWa_Log("sprites-wa: sem personagens.txt (rode o montar.bat)");
        return;
    }
    while (fgets(linha, sizeof(linha), f)) {
        char *p = linha, *fim;
        long v[9];
        char tipo;
        Pose *mais;
        size_t n;
        if (*p == '#' || *p == '\n' || *p == '\r' || !*p) continue;
        for (i = 0; i < 4; i++) {
            v[i] = strtol(p, &fim, 0);
            if (fim == p) break;
            p = fim;
        }
        if (i < 4) continue;
        while (*p == ' ' || *p == '\t') p++;
        tipo = *p;
        if (!tipo) continue;
        p++;
        for (i = 4; i < 8; i++) {
            v[i] = strtol(p, &fim, 0);
            if (fim == p) break;
            p = fim;
        }
        if (i < 8) continue;
        while (*p == ' ' || *p == '\t') p++;
        n = strlen(p);
        while (n && (p[n - 1] == '\n' || p[n - 1] == '\r' || p[n - 1] == ' ')) p[--n] = 0;
        if (!n || v[6] <= 0 || v[7] <= 0 || v[6] > 32767 || v[7] > 32767) continue;
        snprintf(caminho, sizeof(caminho), "%s/%s", host->directory, p);
        mais = realloc(poses, (size_t)(n_poses + 1) * sizeof(*poses));
        if (!mais) break;
        poses = mais;
        memset(&poses[n_poses], 0, sizeof(Pose));
        poses[n_poses].efeito = (int)v[0];
        poses[n_poses].corpo = (int)v[1];
        poses[n_poses].olhos = (int)v[2];
        poses[n_poses].boca = (int)v[3];
        poses[n_poses].tipo = tipo;
        poses[n_poses].x = (int)v[4];
        poses[n_poses].y = (int)v[5];
        poses[n_poses].w = (int)v[6];
        poses[n_poses].h = (int)v[7];
        poses[n_poses].arquivo = malloc(strlen(caminho) + 1);
        if (!poses[n_poses].arquivo) break;
        strcpy(poses[n_poses].arquivo, caminho);
        n_poses++;
    }
    fclose(f);
    SpritesWa_Log("sprites-wa: %d imagem(ns) de personagem", n_poses);
}

static unsigned char linha_sig[16];
static int n_linha_sig;
static uint16_t linha_vram[8];
static int n_linha_vram, linha_vx, linha_vy;

/* Mantenha a ordem dos campos de montar.escrever_pecas. O primeiro banco identifica o objeto
 * do jogo, enquanto o banco opcional indica onde registrar sua imagem substituta. */
static void ler_pecas(void)
{
    char linha[1024], caminho[1100];
    FILE *f;
    int i;
    for (i = 0; i < n_pecas; i++) free(pecas[i].p.arquivo);
    free(pecas);
    pecas = NULL;
    n_pecas = 0;
    f = host->open_asset(host, "textures/pecas_inteiras/pecas.txt");
    if (!f) return;
    while (fgets(linha, sizeof(linha), f)) {
        char *p = linha, *fim;
        long v[6];
        unsigned long banco;
        Peca *mais;
        size_t n;
        if (*p == '#' || *p == '\n' || *p == '\r' || !*p) continue;
        banco = strtoul(p, &fim, 0);
        if (fim == p) continue;
        p = fim;
        for (i = 1; i < 6; i++) {
            v[i] = strtol(p, &fim, 0);
            if (fim == p) break;
            p = fim;
        }
        if (i < 6) continue;
        {   /* o banco (opcional): 27 os botoes nao selecionados, 28 os selecionados */
            long bb = strtol(p, &fim, 0);
            if (fim != p) {
                p = fim;
                v[0] = bb;
            } else {
                v[0] = 0;
            }
        }
        while (*p == ' ' || *p == '\t') p++;
        n_linha_sig = 0;
        if (!strncmp(p, "sig=", 4)) {   /* a assinatura (opcional): sig=<hex> */
            p += 4;
            while (n_linha_sig < 16 && isxdigit((unsigned char)p[0]) && isxdigit((unsigned char)p[1])) {
                char par[3];
                par[0] = p[0];
                par[1] = p[1];
                par[2] = 0;
                linha_sig[n_linha_sig++] = (unsigned char)strtoul(par, NULL, 16);
                p += 2;
            }
            while (*p && *p != ' ' && *p != '\t') p++;
            while (*p == ' ' || *p == '\t') p++;
        }
        n_linha_vram = 0;
        if (!strncmp(p, "vram=", 5)) {   /* a VRAM esperada (opcional): vram=x,y,<hex> */
            p += 5;
            linha_vx = (int)strtol(p, &fim, 10);
            if (*fim == ',') {
                p = fim + 1;
                linha_vy = (int)strtol(p, &fim, 10);
                if (*fim == ',') {
                    p = fim + 1;
                    while (n_linha_vram < 8 && isxdigit((unsigned char)p[0]) && isxdigit((unsigned char)p[1]) &&
                           isxdigit((unsigned char)p[2]) && isxdigit((unsigned char)p[3])) {
                        char b0[3], b1[3];
                        b0[0] = p[0]; b0[1] = p[1]; b0[2] = 0;
                        b1[0] = p[2]; b1[1] = p[3]; b1[2] = 0;
                        linha_vram[n_linha_vram++] =
                            (uint16_t)(strtoul(b0, NULL, 16) | (strtoul(b1, NULL, 16) << 8));
                        p += 4;
                    }
                }
            }
            while (*p && *p != ' ' && *p != '\t') p++;
            while (*p == ' ' || *p == '\t') p++;
        }
        n = strlen(p);
        while (n && (p[n - 1] == '\n' || p[n - 1] == '\r' || p[n - 1] == ' ')) p[--n] = 0;
        if (!n || v[4] <= 0 || v[5] <= 0 || v[4] > 32767 || v[5] > 32767) continue;
        snprintf(caminho, sizeof(caminho), "%s/%s", host->directory, p);
        mais = realloc(pecas, (size_t)(n_pecas + 1) * sizeof(*pecas));
        if (!mais) break;
        pecas = mais;
        memset(&pecas[n_pecas], 0, sizeof(Peca));
        pecas[n_pecas].banco = (u32)banco;
        pecas[n_pecas].quadro = (int)v[1];
        pecas[n_pecas].p.x = (int)v[2];
        pecas[n_pecas].p.y = (int)v[3];
        pecas[n_pecas].p.w = (int)v[4];
        pecas[n_pecas].p.h = (int)v[5];
        pecas[n_pecas].p.banco = (int)v[0];
        memcpy(pecas[n_pecas].sig, linha_sig, (size_t)n_linha_sig);
        pecas[n_pecas].n_sig = n_linha_sig;
        pecas[n_pecas].vx = linha_vx;
        pecas[n_pecas].vy = linha_vy;
        pecas[n_pecas].n_vram = n_linha_vram;
        memcpy(pecas[n_pecas].vram, linha_vram, sizeof(uint16_t) * (size_t)n_linha_vram);
        pecas[n_pecas].p.arquivo = malloc(strlen(caminho) + 1);
        if (!pecas[n_pecas].p.arquivo) break;
        strcpy(pecas[n_pecas].p.arquivo, caminho);
        n_pecas++;
    }
    fclose(f);
    for (i = 0; i < n_pecas; i++) pecas[i].p.peca = 1;
    pecas_por_por = n_pecas > 0;
    SpritesWa_Log("sprites-wa: %d peca(s) inteira(s)", n_pecas);
}

/* O quadro (offset no banco) que o objeto mostra agora; -1 sem objeto. */
static int quadro(s32 endereco)
{
    DisplayObject *o;
    if (!endereco) return -1;
    o = (DisplayObject *)(uintptr_t)(u32)endereco;
    return (int)((u32)o->field_4C.word - (u32)o->field_54.word);
}

/* Se o objeto ainda e mesmo um pedaco de personagem: le do banco dos
 * personagens (0x801AF000 ou 0x801AF800, display_effect_resource_setup.c).
 * Um objeto que o jogo ja reaproveitou para outra coisa nao passa. */
static int do_personagem(s32 endereco)
{
    DisplayObject *o = (DisplayObject *)(uintptr_t)(u32)endereco;
    u32 banco = (u32)o->field_54.word;
    return banco == 0x801AF000u || banco == 0x801AF800u;
}

/* O objeto e um pedaco de personagem de conversa (esta numa grade de apresentacao)? */
static int em_grade(u32 eu)
{
    int r, linha, coluna;
    for (r = 0; r < 3; r++) {
        MenuRecord *m = &gDisplayEffect_aMenuRecords[r];
        if (m->effect_id < 0) continue;
        for (linha = 0; linha < 4; linha++)
            for (coluna = 0; coluna < 3; coluna++)
                if ((u32)(uintptr_t)m->grid[linha][coluna] == eu) return 1;
    }
    return 0;
}

/* Uma conversa esta na tela (alguma grade de apresentacao em uso)? Os botoes do menu nunca sao trocados nela:
 * no primeiro quadro de uma conversa o menu ainda esta na memoria e na VRAM, e o jogo ainda desenha os objetos
 * dele por um instante. */
static int em_conversa(void)
{
    int r, linha, coluna;
    for (r = 0; r < 3; r++) {
        MenuRecord *m = &gDisplayEffect_aMenuRecords[r];
        if (m->effect_id < 0) continue;
        for (linha = 0; linha < 4; linha++)
            for (coluna = 0; coluna < 3; coluna++)
                if (m->grid[linha][coluna]) return 1;   /* um personagem montado na grade */
    }
    return 0;
}

/* O quadro é um deslocamento a partir do banco de origem. Telas diferentes reutilizam endereços,
 * por isso os registros mais específicos também confrontam a assinatura e a VRAM. */
static Peca *achar_peca(DisplayObject *o)
{
    u32 banco = (u32)o->field_54.word;
    int q, i;
    if (!banco) return NULL;
    q = (int)((u32)o->field_4C.word - banco);
    for (i = 0; i < n_pecas; i++) {
        Peca *pk = &pecas[i];
        int k, igual = 1;
        if (pk->banco != banco || pk->quadro != q) continue;
        if (pk->n_sig) {   /* o quadro na memoria tem os bytes do quadro do menu? (numa conversa, outro banco ali) */
            const unsigned char *G32 quadro = (const unsigned char *G32)(uintptr_t)(u32)o->field_4C.word;
            for (k = 0; k < pk->n_sig && igual; k++) igual = quadro[k] == pk->sig[k];
            if (!igual) {
                if (!pk->avisou_sig) {
                    pk->avisou_sig = 1;
                    SpritesWa_Log("sprites-wa: quadro 0x%X no banco do menu, mas de outra coisa (conversa?): nao troca",
                                  pk->quadro);
                }
                continue;
            }
        }
        if (pk->n_vram && pk->vx >= 0 && pk->vy >= 0 && pk->vx + pk->n_vram <= 1024 && pk->vy < 512) {
            /* A folha do menu ainda esta na VRAM? Num quadro de transicao (o menu saindo, uma conversa entrando)
             * o objeto ainda e desenhado, mas a folha ja e outra: o jogo mostraria lixo/nada ali. */
            const uint16_t *vram = SoftGpu_Vram();
            if (vram) {
                const uint16_t *at = vram + (size_t)pk->vy * 1024 + (size_t)pk->vx;
                for (k = 0; k < pk->n_vram && igual; k++) igual = at[k] == pk->vram[k];
                if (!igual) {
                    if (!pk->avisou_vram) {
                        pk->avisou_vram = 1;
                        SpritesWa_Log("sprites-wa: quadro 0x%X: a folha do menu nao esta na VRAM: nao troca", pk->quadro);
                    }
                    continue;
                }
            }
        }
        return pk;
    }
    return NULL;
}

static Pose *achar(int efeito, int c, int o, int b)
{
    /* Alguns bancos apresentam uma camada vazia com endereço próprio.
     * Só os pares validados no disco são equivalentes à camada ausente.
     * A entrada explícita (inclusive uma edição manual) tem prioridade. */
    static const int vazias[][6] = {
        {0, 38, 48, -1, -1, -1},
        {0, 38, 58, -1, -1, -1},
        {5, 38, 48, -1, -1, -1},
        {5, 38, 58, -1, -1, -1},
        {11, 38, 48, -1, -1, -1},
        {11, 38, 58, -1, -1, -1},
        {24, 84, 112, 116, -1, 116},
        {24, 84, 112, 126, -1, 126},
        {24, 84, 112, 136, -1, 136},
        {28, 84, 112, 142, 112, -1},
        {28, 84, 122, 142, 122, -1},
        {28, 84, 132, 142, 132, -1},
        {30, 150, 226, 230, -1, 230},
        {30, 150, 226, 240, -1, 240},
        {30, 150, 226, 250, -1, 250},
        {30, 260, 226, 360, -1, 360},
        {30, 260, 226, 370, -1, 370},
        {30, 260, 226, 380, -1, 380},
        {35, 84, 112, 116, -1, 116},
        {35, 84, 112, 126, -1, 126},
        {35, 84, 112, 136, -1, 136},
        {36, 84, 112, 116, -1, 116},
        {36, 84, 112, 126, -1, 126},
        {36, 84, 112, 136, -1, 136},
        {37, 150, 292, 296, -1, 296},
        {37, 150, 292, 318, -1, 318},
        {37, 150, 292, 340, -1, 340},
        {37, 362, 292, 292, -1, -1},
        {38, 86, 384, 388, -1, 388},
        {38, 86, 384, 398, -1, 398},
        {38, 86, 384, 408, -1, 408},
        {39, 38, 48, -1, -1, -1},
        {39, 38, 58, -1, -1, -1},
        {40, 38, 48, -1, -1, -1},
        {40, 38, 58, -1, -1, -1},
        {41, 38, 48, -1, -1, -1},
        {41, 38, 58, -1, -1, -1},
        {42, 84, 112, 116, -1, 116},
        {42, 84, 112, 126, -1, 126},
        {42, 84, 112, 136, -1, 136},
        {43, 238, 278, 282, -1, 282},
        {43, 238, 278, 292, -1, 292},
        {43, 238, 278, 302, -1, 302},
        {45, 150, 214, 218, -1, 218},
        {45, 150, 214, 228, -1, 228},
        {45, 150, 214, 238, -1, 238},
        {45, 248, 214, 294, -1, 294},
        {45, 248, 214, 304, -1, 304},
        {45, 248, 214, 320, -1, 320},
        {59, 84, 124, 128, -1, 128},
        {59, 84, 124, 138, -1, 138},
        {59, 84, 124, 148, -1, 148},
    };
    Pose *parado = NULL;
    int i, olhos_conhecidos = 0, boca_conhecida = 0;
    for (i = 0; i < n_poses; i++) {
        Pose *p = &poses[i];
        if (p->efeito != efeito || p->corpo != c) continue;
        if (p->olhos == o && p->boca == b) return p;
        if (p->tipo == 'P' && !parado) parado = p;
        if (p->olhos == o) olhos_conhecidos = 1;
        if (p->boca == b) boca_conhecida = 1;
    }
    /* Cada remapeamento deve terminar em uma combinação canônica. Uma referência circular na tabela
     * reentraria em achar() indefinidamente. */
    for (i = 0; i < (int)(sizeof(vazias)/sizeof(vazias[0])); ++i) {
        const int *v = vazias[i];
        if (v[0] == efeito && v[1] == c && v[2] == o && v[3] == b)
            return achar(efeito, c, v[4], v[5]);
    }
    /* O mesmo corpo com olhos ou boca que nenhuma imagem tem (ou sem a camada que as imagens tem,
     * ou com uma que elas nao tem): e outra animacao do personagem, que o jogo usa em outro lugar.
     * Essa fica com o desenho do jogo, em vez de mostrar a imagem de uma pose que nao e ela. */
    if (!parado || !olhos_conhecidos || !boca_conhecida) return NULL;
    /* Se o par exato não existe mas as duas camadas são conhecidas, a fala tem precedência sobre
     * a piscada. Os quadros simultâneos gerados pelo editor vencem na busca exata acima. */
    if (b != parado->boca) {
        for (i = 0; i < n_poses; i++) {
            Pose *p = &poses[i];
            if (p->efeito == efeito && p->corpo == c && p->tipo == 'F' && p->boca == b) return p;
        }
    }
    if (o != parado->olhos) {
        for (i = 0; i < n_poses; i++) {
            Pose *p = &poses[i];
            if (p->efeito == efeito && p->corpo == c && p->tipo == 'B' && p->olhos == o) return p;
        }
    }
    return parado;
}

static int lugar(Prateleira *a, int qual, int w, int h, int *pagina, int *u, int *v)
{
    if (a->pg < pagina_ini(qual)) a->pg = pagina_ini(qual);
    if (a->prat_x + w > 255) {
        a->prat_y += a->prat_h;
        a->prat_x = a->prat_h = 0;
    }
    if (a->prat_y + h > 255) {   /* v + h cabe num byte (256 viraria 0: a imagem sairia de cabeca para baixo, espremida) */
        a->pg++;
        a->prat_x = a->prat_y = a->prat_h = 0;
    }
    if (a->pg >= pagina_fim(qual)) return 0;
    *pagina = a->pg;
    *u = a->prat_x;
    *v = a->prat_y;
    a->prat_x += w;
    if (h > a->prat_h) a->prat_h = h;
    return 1;
}

/* Os extremos UV sao bytes. O renderizador do port mapeia o PNG integral
 * nesta janela e o quadrilatero continua com as dimensoes exatas da pose.
 * A copia de compatibilidade na VRAM precisa usar a mesma janela. */
static int registrar(Pose *p)
{
    const unsigned char *rgba;
    int entrada, W, H, x, y, px;
    uint16_t *banco;
    p->tw = p->w > 255 ? 255 : p->w;
    /* A pose parada avança em blocos de oito. Uma janela proporcional
     * garante limites inteiros ao recortar os dois lados do retrato HD. */
    if (!p->peca && p->w > 255 && p->w <= 512 && !(p->w & 7)) {
        int passo = p->w / 8;
        p->tw = (255 / passo) * passo;
    }
    p->th = p->h > 255 ? 255 : p->h;
    if (!p->peca) p->uso = ++uso_pose;
    if (p->posta) {
        px = pagina_x[p->pagina];
        entrada = TexturePack_BankEntryFor(p->banco_real, px, p->py, 2, 0, 0, p->u, p->v);
        if (entrada && TexturePack_BankEntryKey(entrada) == p->chave) return 1;
        p->posta = 0; /* o pacote soltou: registra de novo */
    }
    {
        int qual = p->peca ? 0 : 1, b = banco_da(qual);
        Prateleira *a = &prat[qual];
        if (!(banco = SoftGpu_Bank(b))) return 0;
        p->slot = -1;
        p->py = PAGINA_Y;
        if (qual && b == BANCO_SELECIONADO) reservar_pose(p);
        else if (!lugar(a, qual, p->tw, p->th, &p->pagina, &p->u, &p->v)) {
            if (qual) soltar_personagens(); else soltar_tudo();
            if (!lugar(a, qual, p->tw, p->th, &p->pagina, &p->u, &p->v)) return 0;
        }
        p->banco_real = b;
    }
    px = pagina_x[p->pagina];
    /* O dono afeta os registros criados em seguida no port. Restaure o valor padrão antes de testar
     * o retorno para não atribuir as próximas imagens de outro componente a este mod. */
    TexturePack_BankSpritesUseOwner(p->slot >= 0 ? DONO_SLOT + p->slot : (p->peca ? DONO_PECA : DONO));
    entrada = TexturePack_AddBankSpriteCrop(p->banco_real, px, p->py, 2, 0, 0, p->u, p->v, p->tw, p->th, p->arquivo, 0, 0, 0, 0);
    TexturePack_BankSpritesUseOwner(0);
    if (!entrada) {
        SpritesWa_Log("sprites-wa: falhou o registro de %s", p->arquivo);
        return 0;
    }
    entrada = TexturePack_BankEntryFor(p->banco_real, px, p->py, 2, 0, 0, p->u, p->v);
    if (!entrada || !TexturePack_BankEntryLevel(entrada, 0, &rgba, &W, &H) || !rgba || W <= 0 || H <= 0) {
        SpritesWa_Log("sprites-wa: nao abriu %s", p->arquivo);

        return 0;
    }
    {   /* cada imagem carregada no banco: o nome (sem a pasta), o tamanho do PNG e onde ficou */
        const char *nome = strrchr(p->arquivo, '/');
        SpritesWa_Log("sprites-wa: carregou %s (%dx%d) no banco %d pagina %d u %d v %d %dx%d", nome ? nome + 1 : p->arquivo,
                      W, H, p->banco_real, p->pagina, p->u, p->v, p->w, p->h);
    }
    /* A entrada conserva o PNG completo para o port. A cópia de 15 bits da janela UV usa o centro
     * de cada texel e reserva o valor zero para transparência. */
    for (y = 0; y < p->th; y++) {
        int sy = (y * 2 + 1) * H / (p->th * 2);
        uint16_t *linha = banco + (size_t)(p->py + p->v + y) * LARGURA_VRAM + px + p->u;
        for (x = 0; x < p->tw; x++) {
            int sx = (x * 2 + 1) * W / (p->tw * 2);
            const unsigned char *c = rgba + ((size_t)sy * W + sx) * 4;
            uint16_t t = 0;
            if (c[3] >= 128) {
                t = (uint16_t)((c[0] >> 3) | ((c[1] >> 3) << 5) | ((c[2] >> 3) << 10));
                if (!t) t = 0x0421; /* preto de verdade, nao o transparente */
            }
            linha[x] = t;
        }
    }
    p->chave = TexturePack_BankEntryKey(entrada);
    p->posta = 1;
    return 1;
}

/* O port conserva no banco até leituras que falham. Só carregar a
 * pose pedida, e repetir uma vez depois de liberar as entradas deste
 * dono e o cache sem usuários. Nunca invalidar a pose pela sessão. */
static int por(Pose *p)
{
    if (p->espera) { p->espera--; return 0; }
    if (registrar(p)) return 1;
    if (p->peca) soltar_tudo(); else soltar_personagens();
    TexturePack_BankImagesForgetSpare();
    if (registrar(p)) return 1;
    p->espera = 15;
    return 0;
}

static void desenhar(DisplayObject *o, Pose *p, GsOT *ot, s32 depth)
{
    POLY_FT4 q;
    u8 *cor = (u8 *)&o->rgb;
    u32 attr = o->attribute;
    int x = (s16)o->xy.s.x, y = (s16)o->xy.s.y;
    int x0 = p->x, x1 = p->x + p->w, y0 = p->y, y1 = p->y + p->h;
    int px = pagina_x[p->pagina], espelho = (attr & 0x800000) != 0, b = p->banco_real;
    /* O espelho inverte tanto o retângulo em torno da origem do objeto quanto os UV abaixo.
     * Inverter apenas a textura deslocaria peças que têm uma margem lateral assimétrica. */
    if (espelho) {
        x0 = -(p->x + p->w);
        x1 = -p->x;
    }
    /* So objetos de tela (flag 8, os personagens da conversa) saem sem giro nem escala: o jogo
     * desenha esses como sprite rapido (DisplayObject_SubmitPacket, modo 1), que ignora field_44 e
     * o pivo. Nao aplicar escala aqui: field_44 nao e zerado ao criar o objeto e pode ter lixo. */
    setPolyFT4(&q);
    q.pad1 = q.pad2 = 0;
    /* Semitransparente: no PS1 so os texels com o bit 15 ligado ficam transparentes, e os desta imagem nao
     * tem (sai opaca, como o original). Num banco 16-31 nem se liga: o caminho da transparencia do jogo perde
     * o bit 10 da pagina e leria a VRAM (lixo na tela). */
    if ((attr & 0x40000000) && b < 16) setSemiTrans(&q, 1);
    q.r0 = cor[0];
    q.g0 = cor[1];
    q.b0 = cor[2];
    q.tpage = (u16)(((b & 15) << 11) | (((b >> 4) & 1) << 10) | (2 << 7) |
                    (b >= 16 ? 0 : ((attr >> 23) & 0x60)) | ((p->py & 0x100) >> 4) | (px >> 6));
    q.clut = 0;
    q.x0 = q.x2 = (short)(x + x0);
    q.x1 = q.x3 = (short)(x + x1);
    q.y0 = q.y1 = (short)(y + y0);
    q.y2 = q.y3 = (short)(y + y1);
    if (espelho) {
        q.u1 = q.u3 = (u8)p->u;
        q.u0 = q.u2 = (u8)(p->u + p->tw);
    } else {
        q.u0 = q.u2 = (u8)p->u;
        q.u1 = q.u3 = (u8)(p->u + p->tw);
    }
    q.v0 = q.v1 = (u8)p->v;
    q.v2 = q.v3 = (u8)(p->v + p->th);
    /* O campo de 320 pontos do diálogo é fixo. No modo panorâmico a GPU
     * do port também aceita pixels nas faixas laterais. Recortar a posição
     * e a UV juntas mantém o registro da pose e das entradas espelhadas. */
    if (!p->peca && (q.x0 < 0 || q.x1 > 320)) {
        const int a = q.x0, z = q.x1, w = z - a;
        const int l = a < 0 ? -a : 0, r = z > 320 ? z - 320 : 0;
        const int sinal = espelho ? -1 : 1;
        if (z <= 0 || a >= 320 || w <= 0) return;
        q.x0 = q.x2 = (short)(a + l);
        q.x1 = q.x3 = (short)(z - r);
        q.u0 = q.u2 = (u8)(q.u0 + sinal * ((p->tw * l + w / 2) / w));
        q.u1 = q.u3 = (u8)(q.u1 - sinal * ((p->tw * r + w / 2) / w));
        if (q.u1 == q.u0) return;
    }
    GsSortPoly(&q, ot, (u16)depth);
}

/* Este hook recebe todos os sprites. Primeiro reconhece as peças de menu, depois as poses
 * de conversa. Sem substituição, o fluxo segue para a chamada original no rótulo jogo. */
static void render(DisplayObject *o, GsOT *ot, s32 depth)
{
    u32 eu = (u32)(uintptr_t)o;
    int r, linha, coluna;
    if (pecas_por_por) {
        /* Todas as pecas de uma vez, na primeira vez que o jogo desenha algo: cada PNG e lido e fica no banco
         * (com dono, o jogo nao solta), e na hora do botao aparecer nao ha mais nada para ler. */
        int i;
        pecas_por_por = 0;
        for (i = 0; i < n_pecas; i++) por(&pecas[i].p);
    }
    if (n_pecas) {
        Peca *pk = achar_peca(o);
        if (!pk) {
            /* diagnostico: cada objeto (banco + quadro) que o mod nao troca, a primeira vez (ate 400) */
            static u32 vistos_b[400];
            static int vistos[400], n_vistos;
            u32 bq = (u32)o->field_54.word;
            int q = (int)((u32)o->field_4C.word - bq), k, ja = 0;
            for (k = 0; k < n_vistos; k++) ja |= vistos[k] == q && vistos_b[k] == bq;
            if (!ja && n_vistos < 400 && (u32)o->field_4C.word >= 0x80000000u && (u32)o->field_4C.word < 0x80200000u) {
                const unsigned char *G32 b = (const unsigned char *G32)(uintptr_t)(u32)o->field_4C.word;
                vistos_b[n_vistos] = bq;
                vistos[n_vistos++] = q;
                SpritesWa_Log("sprites-wa: objeto banco 0x%08X quadro 0x%X sem troca: attr 0x%08X flags 0x%X pos %d,%d "
                              "bytes %02X%02X%02X%02X%02X%02X%02X%02X grade %d", (unsigned)bq, q, (unsigned)o->attribute,
                              (unsigned)o->flags, (s16)o->xy.s.x, (s16)o->xy.s.y, b[0], b[1],
                              b[2], b[3], b[4], b[5], b[6], b[7], em_grade(eu));
            }
        }
        if (pk && em_conversa()) {
            if (pk->p.avisou < 3) {
                pk->p.avisou = 3;
                SpritesWa_Log("sprites-wa: quadro 0x%X numa conversa: nao troca", pk->quadro);
            }
            pk = NULL;
        }
        if (pk && !pk->p.avisou) {   /* diagnostico (uma vez por peca): o que o jogo pede e onde a imagem ficou */
            pk->p.avisou = 1;
            SpritesWa_Log("sprites-wa: peca quadro 0x%X attr 0x%08X flags 0x%X pos %d,%d escala %d -> %s",
                      pk->quadro, (unsigned)o->attribute, (unsigned)o->flags, (s16)o->xy.s.x,
                      (s16)o->xy.s.y, (int)o->field_44.scale.x, pk->p.arquivo);
        }
        if (pk && !(o->attribute & 0x80000000) && (o->flags & DISPLAY_OBJECT_FLAG_SCREEN_SPACE) && !em_grade(eu) &&
            por(&pk->p)) {
            if (pk->p.avisou == 1) {
                pk->p.avisou = 2;
                SpritesWa_Log("sprites-wa:   no banco %d pagina %d u %d v %d %dx%d", pk->p.banco_real, pk->p.pagina,
                          pk->p.u, pk->p.v, pk->p.w, pk->p.h);
            }
            desenhar(o, &pk->p, ot, depth);
            return;
        }
    }
    if (n_poses && !(o->attribute & 0x80000000) && (o->flags & DISPLAY_OBJECT_FLAG_SCREEN_SPACE) &&
        !(o->flags & DISPLAY_OBJECT_FLAG_CLIP_TEST)) {
        for (r = 0; r < 3; r++) {
            MenuRecord *m = &gDisplayEffect_aMenuRecords[r];
            if (m->effect_id < 0) continue;
            for (linha = 0; linha < 4; linha++) {
                for (coluna = 0; coluna < 3; coluna++) {
                    if ((u32)(uintptr_t)m->grid[linha][coluna] != eu) continue;
                    {
                        /* Uma linha agrupa corpo, olhos e boca. Só a coluna do corpo emite o desenho composto.
                         * A validação da pose e de suas camadas deve ser igual nas três chamadas. */
                        s32 g[3] = {(s32)(uintptr_t)m->grid[linha][0], (s32)(uintptr_t)m->grid[linha][1], (s32)(uintptr_t)m->grid[linha][2]};
                        DisplayObject *corpo = (DisplayObject *)(uintptr_t)(u32)g[0];
                        Pose *p;
                        if (!g[0] || !do_personagem(g[0]) || (g[1] && !do_personagem(g[1])) ||
                            (g[2] && !do_personagem(g[2]))) goto jogo;
                        p = achar(m->effect_id, quadro(g[0]), quadro(g[1]), quadro(g[2]));
                        if (!p) goto jogo;
                        if (corpo->field_20.h.rotation_z != 0 && !(corpo->attribute & 0x08000000)) goto jogo;
                        if (!por(p)) goto jogo;
                        if (coluna != 0) return; /* ocultar so com a pose carregada */
                        desenhar(o, p, ot, depth);
                        return;
                    }
                }
            }
        }
    }
jogo:
    original(o, ot, depth);
}

/* Desligar e ligar o mod no jogo recarrega tudo: o personagens.txt e os PNGs
 * (o jogo esquece as imagens que guardou decodificadas, e le de novo do disco
 * na proxima vez que o personagem aparece). Sem reiniciar o jogo. */
void Abertura_Init(const MemoriesModHost *from);
void Abertura_Desligado(void);

/* Para a abertura (abertura.c), que usa o mesmo banco. */
void Personagens_Soltar(void)
{
    soltar_tudo();
}

/* Reaplicar relê os índices do pacote. O reset do jogo em recomecar() só invalida a residência
 * das imagens, preservando as descrições já lidas. */
static void aplicado(int on)
{
    if (!on) Abertura_Desligado();
    soltar_tudo();
    TexturePack_BankImagesForgetSpare();
    if (on) {
        ler_indice();
        ler_pecas();
    }
}

static void recomecar(void)
{
    soltar_tudo();
}

/* Ponto de entrada para os dois arquivos C. Falha no hook de desenho deixa disponíveis as
 * substituições de textura do manifesto, que o port carrega por conta própria. */
int MemoriesModInit(const MemoriesModHost *from, MemoriesMod *mod)
{
    host = from;
    mod->api = 4;
    mod->applied = aplicado;
    mod->reset = recomecar;
    Abertura_Init(from);
    if (!host->hook(host, (void *)DisplayObject_RenderSpriteSheet, (void *)render, (void **)&original)) {
        SpritesWa_Log("sprites-wa: nao consegui ligar o desenho dos personagens");
        return 1; /* o pacote de texturas funciona do mesmo jeito */
    }
    ler_indice();
    ler_pecas();
    return 1;
}
