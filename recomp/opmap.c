/* Prints, for each of the 65536 opcodes, the name of the FAME handler that runs it. */
#include <stdio.h>
#include "famec.c"

struct name { opcode_func fn; unsigned id; };
#include "opnames.h"    /* static const struct name names[] */

int SekIsIdleReady(void) { return 0; }
int SekIsIdleCode(unsigned short *dst, int bytes) { return 0; }
int SekRegisterIdlePatch(unsigned int pc, int oldop, int newop, void *ctx) { return 0; }

void SekFinishIdleDet(void) { }
M68K_CONTEXT PicoCpuFM68k, PicoCpuFS68k;

int main(void)
{
	unsigned op, i;
	fm68k_init();
	for (op = 0; op < 0x10000; op++) {
		for (i = 0; i < sizeof(names) / sizeof(names[0]); i++)
			if (names[i].fn == JumpTable[op])
				break;
		printf("%04X\n", i < sizeof(names) / sizeof(names[0]) ? names[i].id : 0x4AFC);
	}
	return 0;
}
