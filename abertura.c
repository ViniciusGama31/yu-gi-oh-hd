/* Sprites do WA_MRG -- a abertura com o seu video (autor: PauloH-Gudang).
 *
 * O jogo toca a abertura com Movie_Play(0) e, enquanto D_8009B318 tem 0x80,
 * Graphics_BeginFrame chama func_800359B0 a cada quadro em vez de desenhar
 * a tabela de ordem (graphics_frame.c). As duas sao trocadas aqui: se o mod
 * tem textures\videos\MOVIE.video.txt (o montar.bat faz a partir do seu
 * MOVIE.mp4), em vez do MOVIE.STR do disco tocamos esse video:
 *
 *   - o video e MPEG-1 de ate 640x480 (pl_mpeg.h, MIT, decodifica aqui dentro),
 *     gravado como texto base64 e lido aos poucos com fgets;
 *   - cada quadro vai para um banco do software GPU (ate 640x480 texels, 15
 *     bits) e e desenhado do maior tamanho que cabe na tela, sem distorcer
 *     (com as margens do widescreen quando ligado), sobre fundo preto;
 *   - o som (MOVIE.audio.txt, 16 bits estereo, base64) toca pelos sons de mod
 *     do jogo, no volume dos efeitos;
 *   - START pula; no fim, o jogo segue como no fim do filme original.
 *
 * Sem os arquivos, ou com a opcao "abertura" desligada, o jogo toca o seu. */
#include "types.h"
#include "psyq/libgte.h"
#include "psyq/libgpu.h"
#include "psyq/libgs.h"
#include "game/graphics_frame_buffer.h"
#include "pc/mods/modapi.h"
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* A implementação de PL_MPEG entra em uma única unidade de compilação. O host abre os recursos
 * e carregar() alimenta o decodificador, inclusive em instalações sem acesso direto aos arquivos. */
#define PLM_NO_STDIO
#define PL_MPEG_IMPLEMENTATION
#include "pl_mpeg.h"

void Movie_Play(s32 index);
void func_800359B0(void);
void File_WaitForTransfers(void);
uint16_t *SoftGpu_Bank(int bank);
int SoftGpu_Widescreen(void);
extern u8 D_8009B318;
extern volatile u32 D_8009B0F4_abs;
extern u16 gInput_wPad1Pressed[];
extern u8 D_8009B142, D_8009B143, D_8009B144; /* a cor com que a tela e limpa a cada quadro (b, g, r) */
extern GraphicsFrameBuffer *G32 gGraphics_pActiveFrameBuffer;
void Personagens_Soltar(void);

int SpritesWa_Banco(void);   /* personagens_hd.c: 27 na versao nova do jogo, 12 na antiga */
void SpritesWa_Log(const char *fmt, ...);   /* personagens_hd.c: o log do jogo e o log.txt */
#define BANCO SpritesWa_Banco()
#define LARGURA_VRAM 1024
#define VX 0x100          /* x no banco: 0x100-0x37F (640), livre do 3D Monsters */
#define VW 640           /* o maior video: 640x480 */
#define VH 480
#define CIMA 240          /* linhas 0-239 em y 0, as outras em y 256 */
#define START 0x800
#define VIDEO "textures/videos/MOVIE.video.txt"
#define AUDIO "textures/videos/MOVIE.audio.txt"

static const MemoriesModHost *host;
static void (*play_original)(s32);
static void (*passo_original)(void);
static int ativo, quadros, som = -1, w, h;
static int tela_x, tela_y, tela_w, tela_h;   /* onde o video fica na tela (unidades de 320x240) */
static FILE *arquivo;
static plm_buffer_t *buffer;
static plm_video_t *video;
static uint64_t inicio;
static double fps;

/* --- base64 ------------------------------------------------------------ */
static int b64(int c)
{
    if (c >= 'A' && c <= 'Z') return c - 'A';
    if (c >= 'a' && c <= 'z') return c - 'a' + 26;
    if (c >= '0' && c <= '9') return c - '0' + 52;
    if (c == '+') return 62;
    if (c == '/') return 63;
    return -1;
}

/* Uma linha de base64 em bytes; devolve quantos. */
/* videos.py codifica blocos independentes. O acumulador recomeça em cada linha, portanto uma
 * quebra no meio de um quarteto base64 perderia bits entre duas chamadas. */
static size_t linha_bytes(const char *s, uint8_t *out)
{
    size_t n = 0;
    unsigned acc = 0;
    int bits = 0, v;
    for (; *s; s++) {
        if ((v = b64((unsigned char)*s)) < 0) continue;
        acc = (acc << 6) | (unsigned)v;
        bits += 6;
        if (bits >= 8) {
            bits -= 8;
            out[n++] = (uint8_t)(acc >> bits);
        }
    }
    return n;
}

/* O fim do arquivo de entrada pode preceder o último quadro. Sinalize o fim ao buffer e deixe
 * passo() drenar o vídeo antes de devolver o controle ao jogo. */
/* --- o video, lido aos poucos ------------------------------------------ */
static void carregar(plm_buffer_t *self, void *user)
{
    char linha[256];
    uint8_t bytes[256];
    int i;
    (void)user;
    if (!arquivo) {
        plm_buffer_signal_end(self);
        return;
    }
    for (i = 0; i < 1024; i++) { /* ~58 KB por vez */
        if (!fgets(linha, sizeof(linha), arquivo)) {
            fclose(arquivo);
            arquivo = NULL;
            plm_buffer_signal_end(self);
            return;
        }
        if (linha[0] == '#') continue;
        plm_buffer_write(self, bytes, linha_bytes(linha, bytes));
    }
}

/* --- o som, inteiro na memoria ----------------------------------------- */
static void abrir_som(void)
{
    char linha[256];
    uint8_t bytes[256];
    uint8_t *pcm = NULL;
    size_t usado = 0, cap = 0;
    unsigned rate = 22050;
    FILE *f;
    som = -1;
    if (host->api < 12 || !host->sound_add || !(f = host->open_asset(host, AUDIO))) return;
    while (fgets(linha, sizeof(linha), f)) {
        size_t n;
        if (linha[0] == '#') {
            char *r = strstr(linha, "rate=");
            if (r) rate = (unsigned)strtol(r + 5, NULL, 10);
            continue;
        }
        n = linha_bytes(linha, bytes);
        if (usado + n > cap) {
            uint8_t *mais;
            cap = cap ? cap * 2 : (1u << 20);
            if (!(mais = realloc(pcm, cap))) {
                free(pcm);
                fclose(f);
                return;
            }
            pcm = mais;
        }
        memcpy(pcm + usado, bytes, n);
        usado += n;
    }
    fclose(f);
    /* Uma amostra estéreo ocupa quatro bytes (dois canais de 16 bits). A API recebe pares de amostras. */
    if (usado >= 4) som = host->sound_add(host, (const int16_t *)pcm, usado / 4, 2, rate);
    free(pcm); /* sound_add copia */
}

static void fechar(void)
{
    if (video) plm_video_destroy(video); /* leva o buffer junto */
    video = NULL;
    buffer = NULL;
    if (arquivo) fclose(arquivo);
    arquivo = NULL;
    if (som >= 0 && host->api >= 12 && host->sound_free) host->sound_free(host, som);
    som = -1;
}

/* --- desenhar ---------------------------------------------------------- */
/* O salto entre as duas páginas deve coincidir com o V local usado em quadrado().
 * As linhas 240 a 255 ficam fora das duas faixas desenhadas. */
static uint16_t *texel(uint16_t *banco, int x, int y)
{
    int by = y < CIMA ? y : 256 + (y - CIMA);
    return banco + (size_t)by * LARGURA_VRAM + VX + x;
}

static int lim(int v)
{
    return v < 0 ? 0 : v > 255 ? 255 : v;
}

/* YCbCr (BT.601) para os 15 bits do banco, no canto (0, 0) da area. */
static void copiar(plm_frame_t *q)
{
    uint16_t *banco = SoftGpu_Bank(BANCO);
    int x, y, ox = 0, oy = 0;
    if (!banco) return;
    /* A largura do plano inclui o alinhamento interno de PL_MPEG. O quadro visível usa w por h
     * e cada amostra de cor cobre um bloco de 2 por 2 pixels de luminância. */
    for (y = 0; y < h; y++) {
        const uint8_t *py = q->y.data + (size_t)y * q->y.width;
        const uint8_t *pr = q->cr.data + (size_t)(y >> 1) * q->cr.width;
        const uint8_t *pb = q->cb.data + (size_t)(y >> 1) * q->cb.width;
        uint16_t *d = texel(banco, ox, oy + y);
        for (x = 0; x < w; x++) {
            int yy = (py[x] - 16) * 76309, cr = pr[x >> 1] - 128, cb = pb[x >> 1] - 128;
            int r = lim((yy + 104597 * cr) >> 16);
            int g = lim((yy - 25675 * cb - 53279 * cr) >> 16);
            int b = lim((yy + 132201 * cb) >> 16);
            uint16_t t = (uint16_t)((r >> 3) | ((g >> 3) << 5) | ((b >> 3) << 10));
            d[x] = t ? t : 0x8000; /* preto opaco (o quadrado nao e semitransparente) */
        }
    }
}

static void limpar_banco(void)
{
    uint16_t *banco = SoftGpu_Bank(BANCO);
    int y;
    if (!banco) return;
    for (y = 0; y < VH; y++) {
        uint16_t *d = texel(banco, 0, y);
        int x;
        for (x = 0; x < VW; x++) d[x] = 0x8000;
    }
}

/* Projete as duas bordas a partir da dimensão total. Somar larguras arredondadas de cada
 * faixa deixaria frestas entre polígonos nas resoluções em que a escala é fracionária. */
static void quadrado(GsOT *ot, int tx, int ty, int tw, int th)
{
    POLY_FT4 q;
    int px = VX + tx, py = ty < CIMA ? 0 : 256, v = ty < CIMA ? ty : ty - CIMA;
    int sx = tela_x + tx * tela_w / w, sy = tela_y + ty * tela_h / h;
    int ex = tela_x + (tx + tw) * tela_w / w, ey = tela_y + (ty + th) * tela_h / h;
    setPolyFT4(&q);
    q.pad1 = q.pad2 = 0;
    q.r0 = q.g0 = q.b0 = 0x80;
    q.tpage = (u16)(((BANCO & 15) << 11) | (((BANCO >> 4) & 1) << 10) | (2 << 7) | ((py & 0x100) >> 4) | (px >> 6));
    q.clut = 0;
    q.x0 = q.x2 = (short)sx;
    q.x1 = q.x3 = (short)ex;
    q.y0 = q.y1 = (short)sy;
    q.y2 = q.y3 = (short)ey;
    q.u0 = q.u2 = 0;
    q.u1 = q.u3 = (u8)tw;
    q.v0 = q.v1 = (u8)v;
    q.v2 = q.v3 = (u8)(v + th);
    GsSortPoly(&q, ot, 1);
}

static void desenhar(void)
{
    GsOT *ot = &gGraphics_pActiveFrameBuffer->ordering_tables[0];
    GsBOXF fundo;
    int tx;
    GsClearOt(0, 0, ot);
    for (tx = 0; tx < w; tx += 128) {
        int tw = w - tx < 128 ? w - tx : 128;
        quadrado(ot, tx, 0, tw, h < CIMA ? h : CIMA);
        if (h > CIMA) quadrado(ot, tx, CIMA, tw, h - CIMA);
    }
    fundo.attribute = 0;   /* preto em tudo, com as margens do widescreen */
    fundo.x = -64;
    fundo.y = 0;
    fundo.w = 320 + 128;
    fundo.h = 240;
    fundo.r = fundo.g = fundo.b = 0;
    GsSortBoxFill(&fundo, ot, 2);
    GsDrawOt(ot);
}

/* --- o fluxo do jogo ---------------------------------------------------- */
/* Fim natural, salto e desativação convergem aqui. Os dois indicadores também pertencem ao jogo
 * e precisam voltar ao estado que permite à interface avançar. */
static void terminar(void)
{
    ativo = 0;
    fechar();
    D_8009B142 = D_8009B143 = D_8009B144 = 0xFF; /* como o jogo deixa ao abrir o filme */
    D_8009B0F4_abs &= 0xFDFFFFFF;
    D_8009B318 &= 0x7F;
}

/* Intercepte só a abertura. Até validar o cabeçalho ainda é possível encaminhar a solicitação
 * original sem liberar as texturas que já ocupam o banco. */
static void play(s32 index)
{
    plm_frame_t *q;
    if (index != 0 || !host->setting(host, "abertura", 1) || !SoftGpu_Bank(BANCO) ||
        !(arquivo = host->open_asset(host, VIDEO))) {
        play_original(index);
        return;
    }
    File_WaitForTransfers();
    buffer = plm_buffer_create_with_capacity(PLM_BUFFER_DEFAULT_SIZE);
    plm_buffer_set_load_callback(buffer, carregar, NULL);
    /* O segundo argumento transfere a posse do buffer ao decodificador. fechar() destrói ambos. */
    video = plm_video_create_with_buffer(buffer, 1);
    if (!video || !plm_video_has_header(video)) {
        SpritesWa_Log("sprites-wa: %s nao e um video MPEG-1; tocando o original", VIDEO);
        fechar();
        play_original(index);
        return;
    }
    w = plm_video_get_width(video);
    h = plm_video_get_height(video);
    fps = plm_video_get_framerate(video);
    if (w > VW) w = VW;
    if (h > VH) h = VH;
    if (fps <= 0) fps = 30;
    {   /* o maior que cabe na tela (com as margens do widescreen, se ligado), sem distorcer */
        int largura = SoftGpu_Widescreen() ? 320 * 4 / 3 : 320;
        tela_w = largura;
        tela_h = h * largura / w;
        if (tela_h > 240) {
            tela_h = 240;
            tela_w = w * 240 / h;
        }
        tela_x = 160 - tela_w / 2;
        tela_y = 120 - tela_h / 2;
    }
    Personagens_Soltar(); /* a parte de baixo usa o lugar das imagens dos personagens */
    limpar_banco();
    if ((q = plm_video_decode(video))) copiar(q);
    abrir_som();
    D_8009B318 = 0x80;
    D_8009B0F4_abs |= 0x2000000;
    ativo = 1;
    quadros = 1;
    inicio = 0;
    SpritesWa_Log("sprites-wa: abertura do mod, %dx%d a %d fps%s (banco %d)", w, h, (int)fps,
              som >= 0 ? ", com som" : "", BANCO);
}

/* O relógio começa no primeiro passo que pode tocar áudio. Um quadro do jogo pode avançar
 * vários quadros MPEG, mas a quantidade de decodificações por passo é limitada. */
static void passo(void)
{
    uint64_t agora;
    int alvo, n;
    if (!ativo) {
        passo_original();
        return;
    }
    /* O jogo limpa a tela de branco durante o filme (main_run_frontend_loop.c poe 0xFF
     * depois do Movie_Play); o filme original cobre tudo, o nosso pode nao cobrir as
     * bordas do widescreen: limpa de preto. */
    D_8009B142 = D_8009B143 = D_8009B144 = 0;
    agora = host->now_us(host);
    if (!inicio) {
        inicio = agora;
        if (som >= 0) host->sound_play(host, som, 255, 0);
    }
    alvo = (int)((double)(agora - inicio) * fps / 1000000.0) + 1;
    for (n = 0; quadros < alvo && n < 4; n++) { /* atrasado: pula ate 3 quadros de uma vez */
        plm_frame_t *q = plm_video_decode(video);
        if (!q) {
            terminar();
            return;
        }
        quadros++;
        if (quadros >= alvo || n == 3) copiar(q);
    }
    desenhar();
    if (quadros > 10 && (gInput_wPad1Pressed[0] & START)) terminar();
}

/* Os hooks têm responsabilidades distintas. play() inicia a sessão e passo() recebe as chamadas
 * por quadro, inclusive durante filmes do jogo que precisam seguir o caminho original. */
void Abertura_Init(const MemoriesModHost *from)
{
    host = from;
    if (!host->hook(host, (void *)Movie_Play, (void *)play, (void **)&play_original) ||
        !host->hook(host, (void *)func_800359B0, (void *)passo, (void **)&passo_original))
        SpritesWa_Log("sprites-wa: nao consegui ligar a abertura");
}

/* O mod desligado no meio do video: o jogo volta a andar. */
void Abertura_Desligado(void)
{
    if (ativo) terminar();
}
