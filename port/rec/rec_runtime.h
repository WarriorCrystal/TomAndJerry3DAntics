/* Glue between PicoDrive's FAME 68000 core and the recompiled blocks. */
#ifndef REC_RUNTIME_H
#define REC_RUNTIME_H

#include "fame.h"

typedef void (*rec_fn)(M68K_CONTEXT *ctx);

extern const unsigned rec_rom_size, rec_rom_crc;
extern const rec_fn rec_chunks[];
extern const unsigned short rec_index[];

extern unsigned rec_limit;              /* 0 until the right ROM is loaded */
extern int rec_disable;                 /* set to run the interpreter only */
extern unsigned char *rec_coverage;     /* one byte per ROM word, if not NULL */

void rec_interp(M68K_CONTEXT *ctx);   /* interpret the one instruction at PC */
void rec_init(const unsigned char *rom_swapped, unsigned size);

#endif
