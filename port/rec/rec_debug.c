/* PC test build only: lets the harness look at the video chip. */
#ifdef _WIN32
#include "../pico/pico_int.h"
__declspec(dllexport) void rec_video(unsigned char **regs, unsigned short **vram, unsigned short **cram,
		unsigned short **vsram)
{
	*regs = Pico.video.reg;
	*vram = PicoMem.vram;
	*cram = PicoMem.cram;
	*vsram = PicoMem.vsram;
}
#endif
