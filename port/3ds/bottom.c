/* Bottom screen: the game's title artwork. During a level it shows the game's HUD, enlarged: the
 * game draws that in the video chip's window plane (the bottom 32 lines), so the pieces are copied
 * straight from video memory and the top screen leaves those lines out.
 * Drawn by the CPU into the bottom framebuffer (RGB565, single-buffered, shared with the hidden
 * log console) and only when something on it changes. */
#include <3ds.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <pico/pico_int.h>
#include "bottom.h"

#define BW 320
#define BH 240

static uint8_t *bg;                    /* 320x240 RGB, made at build time from the ROM's title screen */
static uint8_t *cv;                    /* 320x240 RGB canvas */
static int started;

#define SW 256                          /* the HUD strip: window plane rows 24-27 */
#define SH 32
static uint16_t strip[SW * SH], old_strip[SW * SH];     /* 0 = see-through, else 0x8000 | BGR333 */
static int old_hud = -1;

/* ------------------------------------------------------------------ canvas */
static inline void blend(int x, int y, int r, int g, int b, int a) {
    if ((unsigned)x >= BW || (unsigned)y >= BH || a <= 0) return;
    uint8_t *p = cv + (y * BW + x) * 3;
    if (a >= 255) { p[0] = (uint8_t)r; p[1] = (uint8_t)g; p[2] = (uint8_t)b; return; }
    p[0] = (uint8_t)(p[0] + ((r - p[0]) * a) / 255);
    p[1] = (uint8_t)(p[1] + ((g - p[1]) * a) / 255);
    p[2] = (uint8_t)(p[2] + ((b - p[2]) * a) / 255);
}

static void rect(int x0, int y0, int w, int h, int r, int g, int b, int a) {
    for (int y = y0; y < y0 + h; y++)
        for (int x = x0; x < x0 + w; x++) blend(x, y, r, g, b, a);
}

/* ------------------------------------------------------------------ the game's HUD */
int tj_hud_active(void) {
    /* 256-wide mode with the window plane covering lines 192 and down: only levels do that */
    return Pico.video.reg[18] == 0x98 && Pico.video.reg[17] == 0 && !(Pico.video.reg[12] & 1);
}

/* The game only paints the weapon and cookie counters when something is picked up (or thrown), so
 * ammunition held before that would not show. Their cells are filled in here from the game's own
 * counts instead, with the same tiles the game would use. */
static unsigned ram8(unsigned a) { return ((const uint8_t *)PicoMem.ram)[(a & 0xffff) ^ 1]; }
static unsigned ram16(unsigned a) { return *(const uint16_t *)((const uint8_t *)PicoMem.ram + (a & 0xfffe)); }

/* a tile from one of the HUD's tables in the ROM, as a name table entry */
static unsigned hud_tile(unsigned table) {
    return (uint16_t)(*(const uint16_t *)(Pico.rom + table) + ram16(0xe88e));
}

/* weapon icon (two cells) and BCD count (two cells), from column col */
static void weapon(uint16_t *row, int col, unsigned count) {
    unsigned stage = ram16(0xfc1c) & 0xff, type = stage > 2 ? stage + 1 : stage;
    unsigned hi = count >> 4, lo = count & 15;
    for (int i = 0; i < 4; i++) row[col + i] = hud_tile(0xf5dc);            /* blank */
    if (!count || hi > 9 || lo > 9 || stage > 7)
        return;
    row[col] = hud_tile(0xf5b2 + 4 * type);
    row[col + 1] = hud_tile(0xf5b2 + 4 * type + 2);
    if (hi) {
        row[col + 2] = hud_tile(0xf5dc + 2 * (hi + 1));
        row[col + 3] = hud_tile(0xf5dc + 2 * (lo + 1));
    } else
        row[col + 2] = hud_tile(0xf5dc + 2 * (lo + 1));
}

static void counters(uint16_t *row) {
    int tom = ram8(0xfc18) != 0;                 /* Tom is playing; else the only player is Jerry */
    if (tom)
        weapon(row, 5, ram8(0xcd4a));
    if (!tom)
        weapon(row, 23, ram8(0xcd4a));
    else if (ram8(0xfc1a))                       /* two players */
        weapon(row, 23, ram8(0xce0c));
    unsigned cookies = ram8(0xfc2b);
    if (cookies <= 4) {
        row[15] = hud_tile(0xf596 + 4 * cookies);
        row[16] = hud_tile(0xf596 + 4 * cookies + 2);
    }
}

static void read_strip(void) {
    const uint16_t *vram = PicoMem.vram, *cram = PicoMem.cram;
    unsigned nt = (Pico.video.reg[3] & 0x3e) << 9;       /* word address */
    uint16_t second[32];                                /* the row with the counters */
    for (int col = 0; col < 32; col++)
        second[col] = vram[(nt + 25 * 32 + col) & 0x7fff];
    counters(second);
    for (int row = 0; row < 4; row++)
        for (int col = 0; col < 32; col++) {
            unsigned e = row == 1 ? second[col] : vram[(nt + (24 + row) * 32 + col) & 0x7fff];
            const uint16_t *tile = vram + (e & 0x7ff) * 16, *pal = cram + ((e >> 13) & 3) * 16;
            for (int y = 0; y < 8; y++) {
                const uint16_t *line = tile + (e & 0x1000 ? 7 - y : y) * 2;
                uint32_t bits = (uint32_t)line[0] << 16 | line[1];
                uint16_t *d = strip + (row * 8 + y) * SW + col * 8;
                for (int x = 0; x < 8; x++) {
                    int p = (bits >> (28 - 4 * (e & 0x800 ? 7 - x : x))) & 15;
                    unsigned c = pal[p];
                    int bgr = (c >> 1 & 7) | (c >> 5 & 7) << 3 | (c >> 9 & 7) << 6;
                    d[x] = p && bgr ? 0x8000 | bgr : 0;
                }
            }
        }
}

/* The box around what is drawn inside a region of the strip; 0 if nothing is. */
static int bounds(int x, int y, int w, int h, int *bx, int *bw) {
    int lo = x + w, hi = x - 1;
    for (int j = y; j < y + h; j++)
        for (int i = x; i < x + w; i++)
            if (strip[j * SW + i]) { if (i < lo) lo = i; if (i > hi) hi = i; }
    *bx = lo; *bw = hi - lo + 1;
    return hi >= lo;
}

static void piece(int sx, int sy, int w, int h, int dx, int dy, int scale) {
    for (int j = 0; j < h; j++)
        for (int i = 0; i < w; i++) {
            unsigned c = strip[(sy + j) * SW + sx + i];
            if (c)
                rect(dx + i * scale, dy + j * scale, scale, scale,
                     (c & 7) * 36, (c >> 3 & 7) * 36, (c >> 6 & 7) * 36, 255);
        }
}

/* a piece of a region, centred on cx by what is visible in it */
static void centred(int sx, int sy, int w, int h, int cx, int dy, int scale) {
    int bx, bw;
    if (bounds(sx, sy, w, h, &bx, &bw))
        piece(bx, sy, bw, h, cx - bw * scale / 2, dy, scale);
}

/* a wooden board like the frame around the game's own HUD */
static void board(int x, int y, int w, int h) {
    rect(x + 2, y, w - 4, h, 72, 24, 8, 255);
    rect(x, y + 2, w, h - 4, 72, 24, 8, 255);
    rect(x + 2, y + 2, w - 4, h - 4, 216, 108, 72, 255);
    rect(x + 4, y + 4, w - 8, h - 8, 180, 72, 36, 255);
    rect(x + 7, y + 7, w - 14, h - 14, 72, 24, 8, 255);
    rect(x + 8, y + 8, w - 16, h - 16, 14, 8, 6, 255);
    rect(x + 12, y + 1, w / 4, 1, 252, 216, 108, 255);
    rect(x + w - 12 - w / 5, y + h - 2, w / 5, 1, 252, 216, 108, 255);
}

/* an energy bar over its empty track */
static void energy(int sx, int cx, int y, int scale) {
    int x = cx - 20 * scale;
    rect(x - 2, y - 2, 40 * scale + 4, 3 * scale + 4, 72, 48, 36, 255);
    rect(x, y, 40 * scale, 3 * scale, 30, 18, 14, 255);
    piece(sx, 19, 40, 3, x, y, scale);
}

static void draw_hud(void) {
    int bx, bw;
    int tom = bounds(16, 8, 24, 16, &bx, &bw);              /* whose faces are there: Tom's, */
    int jerry = bounds(224, 8, 16, 16, &bx, &bw);           /* Jerry's, or both with two players */
    int two = tom && jerry;
    for (int i = 0; i < BW * BH * 3; i++)         /* the artwork, dimmed */
        cv[i] = bg[i] * 2 / 7;

    /* Each character's side is two lines: the weapon carried and how many shots are left (only
     * there while armed), over the fish or cheese collected. Between the time and the lives the
     * game counts cookies. */
    board(8, 8, 304, 76);                                  /* time, cookies and lives */
    centred(72, 8, 48, 8, 84, 30, 4);
    centred(120, 8, 16, 8, 180, 34, 3);
    centred(140, 8, 36, 8, 252, 30, 4);

    if (!two) {
        board(8, 92, 304, 140);
        if (jerry) {                                        /* levels Jerry plays alone */
            centred(224, 8, 16, 16, 80, 110, 5);
            centred(184, 8, 40, 16, 212, 110, 5);
            energy(137, 160, 204, 5);
        } else {
            centred(16, 8, 24, 16, 80, 110, 5);             /* face */
            centred(40, 8, 32, 16, 212, 110, 5);            /* weapon and what has been collected */
            energy(80, 160, 204, 5);
        }
    } else {
        board(8, 92, 148, 140);
        board(164, 92, 148, 140);
        centred(16, 8, 24, 16, 82, 104, 3);
        centred(40, 8, 32, 16, 82, 160, 3);
        energy(80, 82, 217, 2);
        centred(224, 8, 16, 16, 238, 104, 3);
        centred(184, 8, 40, 16, 238, 160, 3);
        energy(137, 238, 217, 2);
    }
}

/* ------------------------------------------------------------------ draw */
static void present(void) {
    u16 *fb = (u16 *)gfxGetFramebuffer(GFX_BOTTOM, GFX_LEFT, NULL, NULL);   /* 240 x 320, rotated */
    for (int x = 0; x < BW; x++) {
        u16 *col = fb + x * BH;
        for (int y = 0; y < BH; y++) {
            const uint8_t *p = cv + (y * BW + x) * 3;
            col[BH - 1 - y] = (u16)((p[0] >> 3) << 11 | (p[1] >> 2) << 5 | p[2] >> 3);
        }
    }
    GSPGPU_FlushDataCache(fb, BW * BH * 2);
}

static void draw(int hud) {
    memcpy(cv, bg, BW * BH * 3);
    if (hud)
        draw_hud();
    present();
}

/* ------------------------------------------------------------------ public */
static void start(void) {
    started = 1;
    bg = malloc(BW * BH * 3);
    cv = malloc(BW * BH * 3);
    FILE *f = fopen("romfs:/bottom.rgb", "rb");
    if (!f || !bg || !cv || fread(bg, 3, BW * BH, f) != BW * BH) { free(bg); bg = NULL; }
    if (f) fclose(f);
}

void bottom_update(int force) {
    static uint64_t last;
    uint64_t now_ms = osGetTime();
    if (!force && now_ms - last < 66) return;                     /* often enough for the HUD */
    last = now_ms;
    if (!started) start();
    if (!bg || !cv) return;
    int hud = tj_hud_active();
    if (hud)
        read_strip();
    if (!force && hud == old_hud && !(hud && memcmp(strip, old_strip, sizeof strip)))
        return;
    old_hud = hud;
    memcpy(old_strip, strip, sizeof strip);
    draw(hud);
}

/* ------------------------------------------------------------------ scripted input */
/* For testing in an emulator: if autoplay.txt exists beside the saves, its lines
 * "frame buttons frames" (buttons as PicoDrive's pad bits) are played instead of the pad. */
void tj_autoplay(void) {
    static struct { int at, keys, len; } step[64];
    static int count = -1, frame;
    if (count < 0) {
        FILE *f = fopen("sdmc:/3ds/tomandjerry/autoplay.txt", "r");
        count = 0;
        while (f && count < 64 && fscanf(f, "%d %d %d", &step[count].at, &step[count].keys, &step[count].len) == 3)
            count++;
        if (f) fclose(f);
    }
    if (!count) return;
    for (int i = 0; i < count; i++)
        if (frame >= step[i].at && frame < step[i].at + step[i].len)
            PicoIn.pad[0] |= step[i].keys;
    frame++;
}
