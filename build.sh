#!/usr/bin/env bash
# Builds the port. Run through build.ps1 (it uses the private MSYS2 in tools/).
#   build.sh all     everything: PC test build, record coverage (first time), 3DS build
#   build.sh pc      PC test build (libretro core + harness)
#   build.sh cover   play the PC build with scripted input, recording the code the game runs
#   build.sh 3ds     3DS build
set -e
ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"
ROM=original/game.md       # your own copy, put there by build.ps1 -Rom
[ -f "$ROM" ] || { echo "no ROM: run build.ps1 -Rom path/to/game.md"; exit 1; }
CORE=tools/picodrive
FAME=$CORE/cpu/fame
MINGW="$ROOT/tools/llvm-mingw/bin"
PY="$ROOT/tools/python/python.exe"
CC_PC="$MINGW/x86_64-w64-mingw32-clang.exe"
export DEVKITPRO=/opt/devkitpro DEVKITARM=/opt/devkitpro/devkitARM
mkdir -p build/shim

opmap() {
	[ -f build/opmap.txt ] && return
	{
		echo 'static const struct name names[] = {'
		printf '#include "famec_opcodes.h"\n' | "$CC_PC" -E -P -I $FAME '-DOPCODE(x)=OPNAME(x)' -x c - |
			grep -oE 'OPNAME\(0x[0-9A-Fa-f]+\)' | sed 's/OPNAME/OPCODE/' | sort -u |
			sed -E 's/OPCODE\((0x[0-9A-Fa-f]+)\)/{ OP_\1, \1 },/'
		echo '};'
	} > build/opnames.h
	"$CC_PC" -O0 -w -DPICODRIVE_HACK -I $CORE -I $FAME -I build recomp/opmap.c -o build/opmap.exe
	build/opmap.exe > build/opmap.txt
}

generate() {  # output-core-directory
	opmap
	mkdir -p build/gen
	local cov
	shopt -s nullglob
	cov=(coverage/*.txt)
	shopt -u nullglob
	"$PY" recomp/recompile.py --rom "$ROM" --fame $FAME --opmap build/opmap.txt --out build/gen \
		--coverage "${cov[@]}"
	if [ ! -d "$1" ]; then
		cp -r $CORE "$1"
		rm -rf "$1/.git"
	fi
	rm -rf "$1/rec"
	mkdir -p "$1/rec"
	cp build/gen/* port/rec/* "$1/rec/"
	"$PY" port/patch_core.py $CORE "$1"
}

package() {
	local A=build/assets
	mkdir -p $A/romfs out
	cp "$ROM" $A/romfs/game.md
	cp -r build/3ds/skin $A/romfs/
	[ -x build/harness.exe ] || "$ROOT/build.sh" pc
	build/harness.exe build/pc/picodrive_libretro.dll "$ROM" --idle --frames 900 \
		--shot 700 $A/title.ppm --audio $A/title.raw >/dev/null 2>&1
	# video memory of the title screen and of the first level's intro card, for the icon and banner
	build/harness.exe build/pc/picodrive_libretro.dll "$ROM" --frames 981 --keys "750:8" \
		--video 980 $A/title.vdp >/dev/null 2>&1
	build/harness.exe build/pc/picodrive_libretro.dll "$ROM" --frames 1121 --keys "750:8,950:8" \
		--video 1120 $A/card.vdp >/dev/null 2>&1
	"$PY" port/assets.py $A/title.ppm $A/title.raw $A $A/title.vdp $A/card.vdp
	tools/bannertool.exe makebanner -i $A/banner.png -a $A/banner.wav -o $A/banner.bnr >/dev/null
	tools/bannertool.exe makesmdh -s "Tom and Jerry" -l "Tom and Jerry: Frantic Antics!" -p "Hi Tech Expressions" \
		-i $A/icon.png -o $A/icon.icn >/dev/null
	cp build/3ds/PicoDrive.elf $A/game.elf
	3dsxtool $A/game.elf out/TomAndJerry.3dsx --smdh=$A/icon.icn --romfs=$A/romfs
	( cd $A && ../../tools/makerom.exe -f cia -o ../../out/TomAndJerry.cia -target t -exefslogo \
		-rsf ../../port/3ds/app.rsf -elf game.elf -icon icon.icn -banner banner.bnr )
	ls -l out
}

case "$1" in
all)
	if ! compgen -G 'coverage/*.txt' >/dev/null; then
		"$ROOT/build.sh" pc
		"$ROOT/build.sh" cover
	fi
	[ -x build/harness.exe ] || "$ROOT/build.sh" pc
	"$ROOT/build.sh" 3ds
	;;
pc)
	generate build/pc
	( cd build/pc && PATH="$MINGW:$PATH" make -f Makefile.libretro platform=win \
		CC=x86_64-w64-mingw32-clang CXX=x86_64-w64-mingw32-clang++ GIT_REVISION=port -j16 ) > build/pc.log 2>&1 ||
		{ grep -m20 -E 'error|undefined' build/pc.log; exit 1; }
	"$CC_PC" -O2 -I $CORE/platform/libretro/libretro-common/include port/harness.c -o build/harness.exe
	;;
cover)
	mkdir -p coverage
	for seed in 1 2 3 4 5 6 7 8; do
		build/harness.exe build/pc/picodrive_libretro.dll "$ROM" --frames 30000 --seed $seed --interp \
			--coverage coverage/seed$seed.txt &
	done
	wait
	# every level: write the stage number (FFFC1C) while the menus run; odd seeds are also
	# invincible with the clock frozen (the game's own cheat flags), to get further in
	for stage in 0 1 2 3 4 5 6 7; do
		for seed in 1 2 3 4; do
			poke="800:1300:fffc1c:$stage"
			[ $((seed % 2)) = 1 ] && poke="$poke,1300:99999:ffc3be:00ff,1300:99999:ffc3c0:ff00"
			build/harness.exe build/pc/picodrive_libretro.dll "$ROM" --frames 30000 --seed $seed --interp \
				--poke "$poke" --no-start-after 1300 --coverage coverage/stage${stage}_$seed.txt &
		done
		wait
	done
	;;
3ds)
	cp $DEVKITARM/bin/arm-none-eabi-readelf.exe build/shim/readelf.exe
	export PATH="$ROOT/build/shim:$DEVKITARM/bin:$DEVKITPRO/tools/bin:/usr/bin"
	generate build/3ds
	cd build/3ds
	[ -f config.mak ] || ./configure --platform=3ds > ../3ds.log 2>&1
	make -j16 use_cyclone=0 use_fame=1 >> ../3ds.log 2>&1 || { grep -m20 -E 'error|undefined' ../3ds.log; exit 1; }
	cd "$ROOT"
	package
	;;
*)
	echo "usage: build.sh all|pc|cover|3ds"
	exit 2
	;;
esac
