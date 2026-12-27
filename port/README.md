# Technical notes

## Layout

| Path | What |
|---|---|
| `../recomp/recompile.py` | the recompiler: ROM in, C out |
| `../recomp/opmap.c` | lists which of the core's handlers serves each opcode |
| `patch_core.py` | copies PicoDrive and adds the hooks and 3DS changes |
| `rec/` | runtime for the recompiled code |
| `3ds/` | lower screen (`bottom.c`) and `.cia` description (`app.rsf`) |
| `assets.py` | icon, banner, banner sound and lower-screen art, from your copy |
| `harness.c` | headless PC test runner |
| `emu_shot.ps1` | screenshots a build running in Azahar |

## Recompiler

Every instruction found becomes a copy of PicoDrive FAME's handler for its opcode, with the opcode
known at compile time, grouped 96 to a C function. Behaviour and cycle counts are therefore the
interpreter's, and control can pass between the two at any instruction. The runtime checks the
ROM's CRC and interprets everything if it is not the ROM that was compiled.

Short `BRA`, `BNE` and `BEQ` are left to the interpreter, because PicoDrive's idle-loop detection
rewrites them in the loaded ROM.

Code is found by following branches from the vectors and from the addresses recorded while the game
runs (`coverage/`, made by `build.sh cover`).

## Lower screen

The game draws its HUD in the video chip's window plane, lines 192-223; only levels set the window
up that way. `bottom.c` copies the pieces straight from video memory and draws them enlarged, and
the top screen is cropped to the 192 lines above.

## PC test runner

`.\build.ps1 -Target pc` makes `build\harness.exe` and a libretro build of the core.

| Option | Meaning |
|---|---|
| `--frames N` | how long to run |
| `--keys frame:mask,...` | press buttons (libretro pad bits), each held 8 frames |
| `--shot F file.ppm` | screenshot at frame F |
| `--interp` | interpret everything |
| `--hashes file` | per-frame hashes of RAM, picture and sound |
| `--poke from:to:addr:word,...` | write a word of game RAM in a range of frames |
| `--coverage file` | record which code runs |

To check the recompiled code, run the same options with and without `--interp` and compare the two
`--hashes` files: they should be identical.

The stage number is the word at `FFFC1C` (0-7), so `--poke 800:1300:fffc1c:3` loads the fourth
level. Jerry plays stages 2, 3, 5 and 6 alone.

## Emulator

`.\setup.ps1 -Emulator` fetches Azahar, and `port\emu_shot.ps1 -File out\TomAndJerry.3dsx -At 10,30`
takes screenshots of it. A file `sdmc:/3ds/tomandjerry/autoplay.txt` with lines of
`frame buttons length` (PicoDrive pad bits) plays those presses.
