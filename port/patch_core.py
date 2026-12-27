"""Copies PicoDrive into OUT and adds the recompiled-code hooks."""
import os, shutil, sys

src, out, root = sys.argv[1], sys.argv[2], os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def edit(rel, old, new, count=1):
    path = os.path.join(out, rel)
    text = open(path, encoding='latin-1', newline='').read().replace('\r\n', '\n')
    if text.count(old) != count:
        sys.exit(f'patch_core: {rel}: expected {count} of {old!r}, found {text.count(old)}')
    open(path, 'w', encoding='latin-1', newline='').write(text.replace(old, new))


if not os.path.isdir(out):
    shutil.copytree(src, out, ignore=shutil.ignore_patterns('.git'))
else:
    for rel in ('cpu/fame/famec.c', 'pico/sek.c', 'Makefile', 'platform/common/main.c', 'platform/3ds/plat.c', 'platform/3ds/emu.c',
                'platform/common/emu.c', 'platform/libpicofe/3ds/sndout_3ds.c'):
        shutil.copy(os.path.join(src, rel), os.path.join(out, rel))

# Run a recompiled block when there is one for the current PC, else interpret one instruction.
edit('cpu/fame/famec.c',
     '#define NEXT \\\n    do { \\\n        FETCH_WORD(Opcode); \\\n        JumpTable[Opcode](ctx); \\\n'
     '    } while (ctx->io_cycle_counter > 0);',
     '#include "rec_runtime.h"\n'
     '#define NEXT \\\n    do { \\\n'
     '        u32 rpc = GET_PC; \\\n'
     '        if (rpc < rec_limit && rec_index[rpc >> 1]) { \\\n'
     '            rec_chunks[rec_index[rpc >> 1]](ctx); \\\n'
     '        } else { \\\n'
     '            if (rec_coverage && rpc < rec_rom_size) rec_coverage[rpc >> 1] = 1; \\\n'
     '            FETCH_WORD(Opcode); \\\n'
     '            JumpTable[Opcode](ctx); \\\n'
     '        } \\\n'
     '    } while (ctx->io_cycle_counter > 0);')

with open(os.path.join(out, 'cpu/fame/famec.c'), 'a', newline='\n') as f:
    f.write('\nvoid rec_interp(M68K_CONTEXT *ctx)\n{\n#ifdef FAMEC_NO_GOTOS\n'
            '\tFETCH_WORD(Opcode);\n\tJumpTable[Opcode](ctx);\n#endif\n}\n')

edit('pico/sek.c', '  fm68k_reset(&PicoCpuFM68k);\n',
     '  rec_init(Pico.rom, Pico.romsize);\n  fm68k_reset(&PicoCpuFM68k);\n')
edit('pico/sek.c', '#include "memory.h"\n', '#include "memory.h"\n#include "rec_runtime.h"\n')

# 3DS: boot straight into the game inside the app, keep saves in our own folder, use the
# New 3DS's full clock.
edit('platform/3ds/plat.c', '"sdmc:/3ds/picodrive"', '"sdmc:/3ds/tomandjerry"')
edit('platform/3ds/plat.c', '\tchdir(HOME_DIR);\n', '\tchdir(HOME_DIR);\n\tromfsInit();\n\tosSetSpeedupEnable(true);\n')
edit('platform/3ds/plat.c', '"%s/skin/", HOME_DIR', '"romfs:/skin/"')
edit('platform/3ds/emu.c', '\tdefaultConfig.filter = EOPT_FILTER_BILINEAR;\n',
     '\tdefaultConfig.filter = EOPT_FILTER_BILINEAR;\n\tdefaultConfig.EmuOpt |= EOPT_HIDE_LOG;\n')
edit('platform/common/main.c', '\tplat_init();\n\tmenu_init();\n',
     '#ifdef __3DS__\n\tif (!rom_fname_reload)\n\t\trom_fname_reload = "romfs:/game.md";\n#endif\n\n\tplat_init();\n\tmenu_init();\n')

# Bottom screen art and status, drawn whenever the log console there is hidden.
for f in ('bottom.c', 'bottom.h'):
    shutil.copy(os.path.join(root, 'port/3ds', f), os.path.join(out, 'platform/3ds', f))
edit('Makefile', 'platform/3ds/emu.o ', 'platform/3ds/emu.o platform/3ds/bottom.o ')
edit('platform/3ds/plat.c', '#include "plat_3ds.h"\n', '#include "plat_3ds.h"\n#include "bottom.h"\n')
edit('platform/3ds/plat.c', '\tupdate_log_visibility(!!(currentConfig.EmuOpt & EOPT_HIDE_LOG));\n',
     '\tstatic int was_hidden;\n\tupdate_log_visibility(!!(currentConfig.EmuOpt & EOPT_HIDE_LOG));\n'
     '\tif (log_hidden_buf != NULL)\n\t\tbottom_update(!was_hidden);\n\twas_hidden = log_hidden_buf != NULL;\n')

# During a level the HUD is on the bottom screen: show the 192 lines above it on the whole top
# screen (1.25x both ways). Status messages are drawn at the bottom, so show all while one is up.
edit('platform/3ds/plat.c', '\tset_quad(vbuf, 0, 0, SCREEN_W, SCREEN_H, 0.0f, (float)(th - h8 + h) / th,\n'
     '\t\t(float)w / tw, (float)(th - h8) / th);\n',
     '\tint bottom = h;\n'
     '\tif (src != menu_buf && h == 224 && log_hidden_buf != NULL && tj_hud_active()\n'
     '\t\t\t&& plat_get_ticks_ms() >= tj_notice_until)\n'
     '\t\tbottom = 192;\n'
     '\tset_quad(vbuf, 0, 0, SCREEN_W, SCREEN_H, 0.0f, (float)(th - h8 + h) / th,\n'
     '\t\t(float)w / tw, (float)(th - h8 + h - bottom) / th);\n')
edit('platform/3ds/plat.c', '// draw a w x h RGB565 image', 'unsigned int tj_notice_until;\n\n// draw a w x h RGB565 image')
edit('platform/common/emu.c', '\tnotice_msg_time = plat_get_ticks_ms();\n',
     '\tnotice_msg_time = plat_get_ticks_ms();\n#ifdef __3DS__\n\t{ extern unsigned int tj_notice_until; tj_notice_until = notice_msg_time + 2000; }\n#endif\n')

edit('platform/common/emu.c', '\t// volume is treated in special way and triggered every frame\n',
     '#ifdef __3DS__\n\t{ extern void tj_autoplay(void); tj_autoplay(); }\n#endif\n'
     '\t// volume is treated in special way and triggered every frame\n')

# Closing from the HOME Menu: by then the screen and the sound chip are no longer ours, so waiting
# for a refresh, the GPU or a sound buffer never returns and the console stays on "Closing
# software". Skip the drawing and the waits once the system has asked us to close.
edit('platform/3ds/plat.c', 'static void gx_wait(void)\n{\n\tgxCmdQueueWait(',
     'static void gx_wait(void)\n{\n\tif (!aptShouldClose())\n\t\tgxCmdQueueWait(')
edit('platform/3ds/plat.c', '\tif (!inited || w <= 0 || h <= 0)', '\tif (!inited || aptShouldClose() || w <= 0 || h <= 0)')
edit('platform/3ds/plat.c', 'void plat_video_wait_vsync(void)\n{\n\tgspWaitForVBlank();',
     'void plat_video_wait_vsync(void)\n{\n\tif (!aptShouldClose())\n\t\tgspWaitForVBlank();')
edit('platform/3ds/plat.c', 'for (i = 0; i < 2; i++) {\n\t\tu16 w, h;',
     'for (i = 0; i < 2 && !aptShouldClose(); i++) {\n\t\tu16 w, h;')
edit('platform/libpicofe/3ds/sndout_3ds.c', '#include <3ds/ndsp/channel.h>\n',
     '#include <3ds/ndsp/channel.h>\n#include <3ds/services/apt.h>\n')
edit('platform/libpicofe/3ds/sndout_3ds.c', 'while (sndout_3ds_busy())', 'while (!aptShouldClose() && sndout_3ds_busy())')

# Build the glue and the generated files along with the core.
gen = ' '.join(f'rec/{f[:-2]}.o' for f in sorted(os.listdir(os.path.join(out, 'rec'))) if f.endswith('.c'))
with open(os.path.join(out, 'Makefile'), 'a', newline='\n') as m:
    m.write(f'\n# recompiled game code\nCFLAGS += -I rec -I cpu/fame\nOBJS += {gen}\n$(TARGET): {gen}\n')
