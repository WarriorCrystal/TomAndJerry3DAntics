# Tom and Jerry 3D Antics

An unofficial port of the Sega Genesis game **Tom and Jerry: Frantic Antics!** (USA; developed by
Beam Software, published by Hi Tech Expressions, 1994) to the **Nintendo 3DS**. The game's own
program runs as native code on the console, with its HUD moved to the lower screen.

This repository contains **no game code, data, artwork or music**, and no ready-made `.cia`. It is a
**build-it-yourself, bring-your-own-files** project: it contains the tools that build an installable
`.cia` from **your own copy** of the game, on your own computer.

"3D" refers to the 3DS. This is the original 2D game, without stereoscopic depth.

## Which consoles

Tested on a **New Nintendo 3DS**, where it uses the faster 804 MHz mode. The original 3DS, 3DS XL
and 2DS are untested the build should work properly but it has not been tested.

## What works

- The whole game program, unchanged.
- Picture and sound, through PicoDrive.
- The **lower screen**: during a level, the game's own time, lives, faces, fish or cheese count,
  weapon and ammo count, cookie counter and energy bars, enlarged. It follows the layout for Tom, for Jerry alone and for two players. Outside
  levels it shows the title art.
- The **top screen** shows the level on its whole height, scaled evenly, without the old HUD strip.
- The HOME Menu icon, banner and banner music, made from your copy during the build.
- Save states and the emulator menu.

Known limits:

- All eight levels load and match the original in automated runs, but not every level, boss or
  ending has been played through by hand. Reports and pull requests are welcome.
- After saving or loading a state, the top screen shows the original picture (HUD included) for two
  seconds, so the message can be read.
- Two players: the lower screen has a layout for it, but a 3DS has only one set of controls.
  Binding buttons to the second player in the emulator menu has not been tested.
- Only the USA release has been tested.

## How it works

- A **static recompiler** (`recomp/`) translates the game's Motorola 68000 code into C: PicoDrive's
  own instruction handlers, specialised for each address. That C is compiled for the 3DS.
- Anything it has not found is interpreted, so a gap costs speed, not correctness.
- **PicoDrive** provides the video chip, the sound chips and the Z80.
- A small layer (`port/`) hooks the two together and adds the lower screen and the packaging.
- Your ROM is packed into the `.cia`, so it is not needed on the console separately.

The technical details and testing aids are in [port/README.md](port/README.md).

## Building the .cia

### You need

- **Your own ROM** of the USA release, dumped from your own cartridge; nothing here helps you obtain
  the game. SHA-1 `09DD23AB18DCAF4E21754992A898504188BD76F2`.
- **Windows 10 or later** and [Git](https://git-scm.com/download/win).
- An internet connection and a few GB of free disk space.
- This folder in a path **without spaces**.

Everything else (devkitARM, libctru, citro3d, PicoDrive, a PC compiler, Python, makerom,
bannertool) is downloaded into `tools\` by the build. Nothing is installed system-wide, and the PATH
and registry are left alone.

### Steps

1. Clone or download this repository.
2. In it, run:

   ```powershell
   powershell -ExecutionPolicy Bypass -File .\build.ps1 -Rom "path\to\your\game.md"
   ```

   The script does everything else:
   - fetches the tools (first run only);
   - plays the game by itself on the PC for a few minutes, to record which code it runs (first run
     only);
   - recompiles that code and builds the 3DS program;
   - makes the icon, banner and lower-screen art from your copy;
   - packages `out\TomAndJerry.cia` and `out\TomAndJerry.3dsx`.

The first run takes a while, mostly for the downloads. Later runs only need `.\build.ps1`.

Everything the build produces (`build\`, `out\`, `coverage\`, `original\`) is made from the game.
**Keep it to yourself; do not share it.** To remove everything, delete those folders and `tools\`.

## Installing

You need a 3DS with custom firmware (for example [Luma3DS](https://github.com/LumaTeam/Luma3DS))
and **FBI**.

1. Copy `TomAndJerry.cia` to the SD card, for example into `/cias/`.
2. In FBI, open the SD card, select the file and install it.
3. **For sound**, the console needs its DSP firmware dump at `sdmc:/3ds/dspfirm.cdc`. Make it once
   with the DSP1 homebrew. Without it the game runs silently.

`TomAndJerry.3dsx` can be run from the Homebrew Launcher instead. Saves go to
`sdmc:/3ds/tomandjerry/`.

## Controls

| 3DS | Genesis |
|-----|---------|
| Y / B / A | A / B / C |
| START | Start |
| D-pad, Circle Pad | D-pad |
| Tap the lower screen | emulator menu (save states, options) |
| ZL / ZR | save / load state |

## Development

`.\build.ps1 -Target pc` builds a headless PC runner that follows scripted button presses, saves
screenshots, loads any level and compares the recompiled code against the interpreter. See
[port/README.md](port/README.md).

## Credits

- [PicoDrive](https://github.com/irixxxx/picodrive): the Genesis hardware and the 68000 core the
  recompiler builds on.
- [devkitPro](https://devkitpro.org/): devkitARM, libctru and citro3d.
- makerom ([Project_CTR](https://github.com/3DSGuy/Project_CTR)) and
  [bannertool](https://github.com/carstene1ns/3ds-bannertool), for the `.cia`.
- [Azahar](https://azahar-emu.org/), for testing.
- FBI, for installing it.

## Legal

This is an unofficial fan project. It is **not affiliated with, endorsed by, or connected to**
Turner Entertainment, Warner Bros., Hi Tech Expressions, Beam Software, Sega or Nintendo.

Tom and Jerry is a trademark of its owners. Nintendo 3DS is a trademark of Nintendo. All other
trademarks belong to their owners.

This repository contains no part of the game. You must own a legitimate copy and supply it yourself.
Do not ask for, or share, ROMs or built `.cia` files.

The code in this repository is released under the [MIT License](LICENSE). The license does not
extend to the game or to anything the tools produce from it. The build downloads and links
PicoDrive, whose licence **forbids commercial use**, so what you build is for personal,
non-commercial use only; see [THIRD-PARTY.md](THIRD-PARTY.md).
