#include "rec_runtime.h"

#ifdef _WIN32
#define EXPORT __declspec(dllexport)     /* the PC test harness sets these */
#else
#define EXPORT
#endif

EXPORT unsigned rec_limit;
EXPORT int rec_disable;
EXPORT unsigned char *rec_coverage;

/* The loaded ROM is stored with its bytes swapped in pairs; check it is the one we compiled. */
void rec_init(const unsigned char *rom, unsigned size)
{
	unsigned crc = 0xFFFFFFFFu, i;
	int k;

	rec_limit = 0;
	if (!rom || size < rec_rom_size)
		return;
	for (i = 0; i < rec_rom_size; i++) {
		crc ^= rom[i ^ 1];
		for (k = 0; k < 8; k++)
			crc = (crc >> 1) ^ (0xEDB88320u & (0u - (crc & 1)));
	}
	if (~crc == rec_rom_crc && !rec_disable)
		rec_limit = rec_rom_size;
}
