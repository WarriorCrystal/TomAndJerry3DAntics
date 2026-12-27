# Third-party software

Nothing below is included in this repository. `setup.ps1` downloads it into `tools/`, and each
item keeps its own licence.

| Software | Used for | Where from |
|---|---|---|
| PicoDrive (with its CPU cores) | video, sound, the Z80, and the 68000 core the recompiler specialises; linked into the build | https://github.com/irixxxx/picodrive |
| devkitARM, libctru, citro3d and libraries | compiling for the 3DS | https://devkitpro.org |
| MSYS2 | private shell for devkitPro | https://www.msys2.org |
| llvm-mingw | PC test build | https://github.com/mstorsjo/llvm-mingw |
| Python, Capstone, Pillow | the recompiler and the artwork step | https://www.python.org |
| makerom (Project_CTR) | making the `.cia` | https://github.com/3DSGuy/Project_CTR |
| bannertool | HOME Menu icon and banner | https://github.com/carstene1ns/3ds-bannertool |
| Azahar (optional) | testing | https://github.com/azahar-emu/azahar |

## PicoDrive licence

`port/patch_core.py` changes PicoDrive's source during the build. PicoDrive's licence, from its
`COPYING` file, applies to it and to any program built with it:

```

 Redistribution and use of this code or any derivative works are permitted
 provided that the following conditions are met:

 * Redistributions may not be sold, nor may they be used in a commercial
 product or activity.

 * Redistributions that are modified from the original source must include the
 complete source code, including the source code for all components used by a
 binary built from the modified sources. However, as a special exception, the
 source code distributed need not include anything that is normally distributed
 (in either source or binary form) with the major components (compiler, kernel,
 and so on) of the operating system on which the executable runs, unless that
 component itself accompanies the executable.

 * Redistributions must reproduce the above copyright notice, this list of
 conditions and the following disclaimer in the documentation and/or other
 materials provided with the distribution.

 THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"
 AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
 IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE
 ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT OWNER OR CONTRIBUTORS BE
 LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR
 CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF
 SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS
 INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN
 CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE)
 ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED OF THE
 POSSIBILITY OF SUCH DAMAGE.
```
