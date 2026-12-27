/* Headless PC runner for the libretro build: tests recompiled code against the interpreter and
 * records which instructions the game runs.
 *
 *   harness CORE.dll ROM --frames N [--interp] [--seed S] [--hashes FILE] [--coverage FILE]
 *           [--ram FRAME FILE] [--shot FRAME FILE.ppm]...
 *           [--idle] [--audio FILE.raw]
 */
#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include "libretro.h"

static const uint16_t *fb;
static unsigned fb_w, fb_h;
static size_t fb_pitch;
static unsigned buttons;
static uint64_t audio_hash = 1469598103934665603ull;
static FILE *wav;

static uint64_t hash(uint64_t h, const void *p, size_t n)
{
	const uint8_t *b = p;
	while (n--)
		h = (h ^ *b++) * 1099511628211ull;
	return h;
}

static bool env(unsigned cmd, void *data)
{
	switch (cmd) {
	case RETRO_ENVIRONMENT_SET_PIXEL_FORMAT: return true;
	case RETRO_ENVIRONMENT_GET_SYSTEM_DIRECTORY:
	case RETRO_ENVIRONMENT_GET_SAVE_DIRECTORY: *(const char **)data = "."; return true;
	}
	return false;
}
static void video(const void *data, unsigned w, unsigned h, size_t pitch)
{
	if (data) { fb = data; fb_w = w; fb_h = h; fb_pitch = pitch; }
}
static void sample(int16_t l, int16_t r) { }
static size_t batch(const int16_t *d, size_t frames)
{
	audio_hash = hash(audio_hash, d, frames * 4);
	if (wav) fwrite(d, 4, frames, wav);     /* raw 44.1 kHz stereo */
	return frames;
}
static void poll(void) { }
static int16_t state(unsigned port, unsigned dev, unsigned idx, unsigned id)
{
	return port == 0 && dev == RETRO_DEVICE_JOYPAD && id < 16 ? (buttons >> id) & 1 : 0;
}

/* Scripted input: Start now and then to get through menus, then wandering and button presses. */
static int no_start;		/* stop pressing Start (it pauses a level) */
static unsigned input_for(int frame, unsigned seed)
{
	static unsigned held, rng;
	if (frame == 0) { held = 0; rng = seed * 2654435761u + 1; }
	if (frame % 20 == 0) {
		rng ^= rng << 13; rng ^= rng >> 17; rng ^= rng << 5;
		held = 0;
		if (rng & 3) held |= 1u << ((rng & 8) ? RETRO_DEVICE_ID_JOYPAD_RIGHT : (rng & 16) ? RETRO_DEVICE_ID_JOYPAD_LEFT
						: (rng & 32) ? RETRO_DEVICE_ID_JOYPAD_UP : RETRO_DEVICE_ID_JOYPAD_DOWN);
		if (rng & 0x40) held |= 1u << RETRO_DEVICE_ID_JOYPAD_A;
		if (rng & 0x80) held |= 1u << RETRO_DEVICE_ID_JOYPAD_B;
		if (rng & 0x100) held |= 1u << RETRO_DEVICE_ID_JOYPAD_Y;
	}
	if (frame % 300 < 6 && frame > 120 && !(no_start && frame >= no_start))
		return held | 1u << RETRO_DEVICE_ID_JOYPAD_START;
	return held;
}

static void save_ppm(const char *path)
{
	FILE *f = fopen(path, "wb");
	unsigned x, y;
	if (!f || !fb) return;
	fprintf(f, "P6\n%u %u\n255\n", fb_w, fb_h);
	for (y = 0; y < fb_h; y++) {
		const uint16_t *row = (const uint16_t *)((const char *)fb + y * fb_pitch);
		for (x = 0; x < fb_w; x++) {
			uint16_t c = row[x];
			unsigned char rgb[3] = { (c >> 11) << 3, ((c >> 5) & 63) << 2, (c & 31) << 3 };
			fwrite(rgb, 1, 3, f);
		}
	}
	fclose(f);
}

#define SYM(name) __typeof__(&name) p_##name = (void *)GetProcAddress(dll, #name); \
	if (!p_##name) { fprintf(stderr, "missing %s\n", #name); return 1; }

int main(int argc, char **argv)
{
	int frames = 600, interp = 0, idle = 0, i, n, nshots = 0;
	unsigned seed = 1;
	const char *hashes = NULL, *coverage = NULL, *ramfile = NULL;
	int ramframe = -1, vframe = -1;
	const char *vfile = NULL, *keys = NULL, *poke = NULL;
	struct { int frame; const char *path; } shots[64];
	HMODULE dll;

	if (argc < 3) return 2;
	for (i = 3; i < argc; i++) {
		if (!strcmp(argv[i], "--frames")) frames = atoi(argv[++i]);
		else if (!strcmp(argv[i], "--seed")) seed = atoi(argv[++i]);
		else if (!strcmp(argv[i], "--interp")) interp = 1;
		else if (!strcmp(argv[i], "--hashes")) hashes = argv[++i];
		else if (!strcmp(argv[i], "--ram")) { ramframe = atoi(argv[++i]); ramfile = argv[++i]; }
		else if (!strcmp(argv[i], "--video")) { vframe = atoi(argv[++i]); vfile = argv[++i]; }
		else if (!strcmp(argv[i], "--keys")) keys = argv[++i];       /* frame:mask,... each held 8 frames */
		else if (!strcmp(argv[i], "--poke")) poke = argv[++i];       /* from:to:hexaddr:hexword,... */
		else if (!strcmp(argv[i], "--no-start-after")) no_start = atoi(argv[++i]);
		else if (!strcmp(argv[i], "--audio")) wav = fopen(argv[++i], "wb");
		else if (!strcmp(argv[i], "--idle")) idle = 1;
		else if (!strcmp(argv[i], "--coverage")) coverage = argv[++i];
		else if (!strcmp(argv[i], "--shot")) { shots[nshots].frame = atoi(argv[++i]); shots[nshots++].path = argv[++i]; }
	}
	dll = LoadLibraryA(argv[1]);
	if (!dll) { fprintf(stderr, "cannot load %s\n", argv[1]); return 1; }
	SYM(retro_set_environment) SYM(retro_set_video_refresh) SYM(retro_set_audio_sample)
	SYM(retro_set_audio_sample_batch) SYM(retro_set_input_poll) SYM(retro_set_input_state)
	SYM(retro_init) SYM(retro_load_game) SYM(retro_run) SYM(retro_get_memory_data) SYM(retro_get_memory_size)

	int *disable = (int *)GetProcAddress(dll, "rec_disable");
	unsigned char **cov = (unsigned char **)GetProcAddress(dll, "rec_coverage");
	unsigned *limit = (unsigned *)GetProcAddress(dll, "rec_limit");
	static unsigned char seen[1 << 21];
	if (disable) *disable = interp;
	if (cov && coverage) *cov = seen;

	p_retro_set_environment(env);
	p_retro_set_video_refresh(video);
	p_retro_set_audio_sample(sample);
	p_retro_set_audio_sample_batch(batch);
	p_retro_set_input_poll(poll);
	p_retro_set_input_state(state);
	p_retro_init();

	struct retro_game_info game = { argv[2], NULL, 0, NULL };
	if (!p_retro_load_game(&game)) { fprintf(stderr, "cannot load ROM\n"); return 1; }
	fprintf(stderr, "recompiled code %s\n", limit && *limit ? "active" : "inactive");

	FILE *hf = hashes ? fopen(hashes, "w") : NULL;
	LARGE_INTEGER t0, t1, freq;
	QueryPerformanceCounter(&t0);
	for (n = 0; n < frames; n++) {
		buttons = idle ? 0 : input_for(n, seed);
		if (keys) {
			const char *k = keys;
			int at; unsigned mask; int len;
			buttons = 0;
			while (sscanf(k, "%d:%u%n", &at, &mask, &len) == 2) {
				if (n >= at && n < at + 8) buttons = mask;
				k += len;
				if (*k == ',') k++;
			}
		}
		if (poke) {
			const char *k = poke;
			int from, to, len; unsigned addr, val;
			unsigned char *ram = p_retro_get_memory_data(RETRO_MEMORY_SYSTEM_RAM);
			while (sscanf(k, "%d:%d:%x:%x%n", &from, &to, &addr, &val, &len) == 4) {
				if (n >= from && n <= to)	/* 68000 words are stored host-endian */
					*(uint16_t *)(ram + (addr & 0xfffe)) = val;
				k += len;
				if (*k == ',') k++;
			}
		}
		p_retro_run();
		if (hf) {
			uint64_t h = hash(1469598103934665603ull, p_retro_get_memory_data(RETRO_MEMORY_SYSTEM_RAM),
					p_retro_get_memory_size(RETRO_MEMORY_SYSTEM_RAM));
			uint64_t v = 1469598103934665603ull;
			unsigned y;
			for (y = 0; fb && y < fb_h; y++)
				v = hash(v, (const char *)fb + y * fb_pitch, fb_w * 2);
			fprintf(hf, "%d %016llx %016llx %016llx\n", n, (unsigned long long)h,
					(unsigned long long)v, (unsigned long long)audio_hash);
		}
		if (n == ramframe) {
			FILE *f = fopen(ramfile, "wb");
			fwrite(p_retro_get_memory_data(RETRO_MEMORY_SYSTEM_RAM), 1,
					p_retro_get_memory_size(RETRO_MEMORY_SYSTEM_RAM), f);
			fclose(f);
		}
		if (n == vframe) {
			void (*video_state)(unsigned char **, unsigned short **, unsigned short **, unsigned short **) =
					(void *)GetProcAddress(dll, "rec_video");
			unsigned char *regs; unsigned short *vram, *cram, *vsram;
			FILE *f = fopen(vfile, "wb");
			video_state(&regs, &vram, &cram, &vsram);
			fwrite(regs, 1, 32, f); fwrite(vram, 1, 0x10000, f); fwrite(cram, 1, 128, f); fwrite(vsram, 1, 80, f);
			fclose(f);
		}
		for (i = 0; i < nshots; i++)
			if (shots[i].frame == n) save_ppm(shots[i].path);
	}
	QueryPerformanceCounter(&t1);
	QueryPerformanceFrequency(&freq);
	fprintf(stderr, "%d frames, %.0f fps\n", frames,
			frames * (double)freq.QuadPart / (double)(t1.QuadPart - t0.QuadPart));
	if (hf) fclose(hf);
	if (coverage) {
		FILE *f = fopen(coverage, "w");
		unsigned a;
		for (a = 0; a < sizeof(seen); a++)
			if (seen[a]) fprintf(f, "%06X\n", a * 2);
		fclose(f);
	}
	return 0;
}
