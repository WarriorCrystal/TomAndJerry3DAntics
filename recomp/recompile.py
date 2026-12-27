"""Static recompiler: turns the game's 68000 code into C, one native block per instruction.

Each instruction becomes a copy of PicoDrive FAME's handler for that opcode, with the opcode
known at compile time. Behaviour and cycle counts are therefore those of the interpreter, and
control can pass between the two at any instruction boundary (anything not recompiled is simply
interpreted).

  python recompile.py --rom ROM --fame DIR --opmap FILE --out DIR [--coverage FILE ...]
"""
import argparse, os, re, struct, sys, zlib

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools', 'pylibs'))
import capstone  # noqa: E402

CHUNK = 96        # instructions per C function
PER_FILE = 4000   # instructions per C file


def handlers(path):
    """name -> body text of every OPCODE() in famec_opcodes.h (first definition wins)."""
    text = open(path, encoding='latin-1').read()
    out = {}
    for m in re.finditer(r'^OPCODE\((0x[0-9A-Fa-f]+)\)\s*\n\{(.*?)^\}', text, re.M | re.S):
        out.setdefault(int(m.group(1), 16), m.group(2))
    return out


def prelude(famec_c):
    """famec.c's macros and static helpers, for use by the generated files."""
    text = open(famec_c, encoding='latin-1').read()
    end = text.index('#ifdef FAMEC_NO_GOTOS\n\n#define OPCODE(N_OP)')
    head = text[:end]
    public = ['fm68k_init', 'fm68k_reset', 'fm68k_get_pc', 'fm68k_would_interrupt']
    renames = ''.join(f'#define {n} rec_unused_{n}\n' for n in public)
    head = head.replace('#include "fame.h"', '#include "fame.h"\n' + renames)
    head = re.sub(r'^(void fm68k_|int fm68k_|u32 fm68k_)', r'static __attribute__((unused)) \1', head, flags=re.M)
    return head


class Code:
    def __init__(self, rom):
        self.rom = rom
        self.md = capstone.Cs(capstone.CS_ARCH_M68K, capstone.CS_MODE_BIG_ENDIAN | capstone.CS_MODE_M68K_000)

    def word(self, a):
        return struct.unpack_from('>H', self.rom, a)[0]

    def decode(self, a):
        """(length, [static targets], falls_through) or None if not an instruction."""
        if a & 1 or a < 0x200 or a + 2 > len(self.rom):
            return None
        i = next(self.md.disasm(self.rom[a:a + 12], a, 1), None)
        if i is None or i.mnemonic.startswith('dc.'):
            return None
        op, n = self.word(a), i.size
        targets, falls = [], True
        if (op & 0xF000) == 0x6000:                       # Bcc / BRA / BSR
            d = op & 0xFF
            d = struct.unpack_from('>h', self.rom, a + 2)[0] if d == 0 else d - 256 if d > 127 else d
            targets.append(a + 2 + d)
            falls = (op & 0xFF00) != 0x6000
        elif (op & 0xF0F8) == 0x50C8:                     # DBcc
            targets.append(a + 2 + struct.unpack_from('>h', self.rom, a + 2)[0])
        elif op in (0x4EB9, 0x4EF9):                      # JSR/JMP abs.l
            targets.append(struct.unpack_from('>I', self.rom, a + 2)[0])
        elif op in (0x4EB8, 0x4EF8):                      # JSR/JMP abs.w
            targets.append(struct.unpack_from('>H', self.rom, a + 2)[0])
        elif op in (0x4EBA, 0x4EFA):                      # JSR/JMP d16(PC)
            targets.append(a + 2 + struct.unpack_from('>h', self.rom, a + 2)[0])
        if op in (0x4E73, 0x4E75, 0x4E77) or (op & 0xFFC0) == 0x4EC0:
            falls = False
        return n, targets, falls

    def discover(self, seeds):
        found = {}
        todo = list(seeds)
        while todo:
            a = todo.pop()
            while a not in found:
                d = self.decode(a)
                if d is None:
                    break
                found[a] = d[0]
                todo.extend(d[1])
                if not d[2]:
                    break
                a += d[0]
        return found


def specialise(body, opcode, label):
    body = re.sub(r'\bOpcode\b', f'0x{opcode:04X}u', body)
    return body.replace('RET0()', 'REC_RET0()').replace('RET(', f'REC_RET({label}, ')


def emit_chunk(out, name, addrs, code, lengths, opmap, bodies):
    out.append(f'void {name}(M68K_CONTEXT *ctx)\n{{\nrec_dispatch:\n  switch (GET_PC) {{')
    for a in addrs:
        out.append(f'    case 0x{a:06X}: goto L_{a:06X};')
    out.append('    default: return;\n  }')
    for i, a in enumerate(addrs):
        op = code.word(a)
        nxt = a + lengths[a]
        if (op >> 8) in (0x60, 0x66, 0x67) and op & 0xFF not in (0x00, 0xFF):
            # PicoDrive rewrites short wait-loop branches in the loaded ROM to skip idle time,
            # so these run whatever opcode is there now.
            out.append(f'L_{a:06X}:\n  {{ PC = (u16 *)(BasePC + 0x{a:06X});\n  rec_interp(ctx);')
        else:
            out.append(f'L_{a:06X}:\n  {{ PC = (u16 *)(BasePC + 0x{a + 2:06X});')
            out.append(specialise(bodies[opmap[op]], op, f'N_{a:06X}'))
        out.append(f'  }}\nN_{a:06X}: __attribute__((unused));\n  if (ctx->io_cycle_counter <= 0) return;')
        out.append(f'  if (PC != (u16 *)(BasePC + 0x{nxt:06X})) goto rec_dispatch;')
        if i + 1 >= len(addrs) or addrs[i + 1] != nxt:
            out.append('  return;')
    out.append('}\n')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--rom', required=True)
    ap.add_argument('--fame', required=True)
    ap.add_argument('--opmap', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--coverage', nargs='*', default=[])
    args = ap.parse_args()

    rom = open(args.rom, 'rb').read()
    code = Code(rom)
    bodies = handlers(os.path.join(args.fame, 'famec_opcodes.h'))
    opmap = [int(x, 16) for x in open(args.opmap).read().split()]
    illegal = opmap[0x4AFC]

    seeds = [v for v in struct.unpack_from('>63I', rom, 4) if 0x200 <= v < len(rom)]
    covered = set()
    for path in args.coverage:
        if os.path.exists(path):
            covered.update(int(x, 16) for x in open(path).read().split())
    lengths = code.discover(seeds + sorted(covered))

    # Instructions that would overlap a covered one are misreadings of data: drop them.
    real = {a: lengths[a] for a in covered if a in lengths}
    inside = {b for a, n in real.items() for b in range(a + 2, a + n, 2)}
    addrs = sorted(a for a in lengths if a not in inside and opmap[code.word(a)] != illegal
                   and opmap[code.word(a)] in bodies)

    chunks, cur = [], []
    for a in addrs:
        if cur and (len(cur) >= CHUNK or a - (cur[-1] + lengths[cur[-1]]) > 16):
            chunks.append(cur)
            cur = []
        cur.append(a)
    if cur:
        chunks.append(cur)

    os.makedirs(args.out, exist_ok=True)
    for f in os.listdir(args.out):
        if f.startswith('rec_'):
            os.remove(os.path.join(args.out, f))
    open(os.path.join(args.out, 'rec_prelude.h'), 'w', encoding='latin-1').write(
        prelude(os.path.join(args.fame, 'famec.c')))

    common = ('#include "rec_prelude.h"\n'
              '#include "rec_runtime.h"\n'
              '#undef Opcode\n'
              '#define NOT_POLLING ctx->not_polling = 1;\n'
              '#define REC_RET(L, A) { ctx->io_cycle_counter -= (A); goto L; }\n'
              '#define REC_RET0() { ctx->io_cycle_counter = -6; return; }\n'
              '#pragma GCC diagnostic ignored "-Wunused-variable"\n'
              '#pragma GCC diagnostic ignored "-Wunused-but-set-variable"\n')
    files, out, count = 0, [common], 0
    for i, c in enumerate(chunks):
        emit_chunk(out, f'rec_c{i}', c, code, lengths, opmap, bodies)
        count += len(c)
        if count >= PER_FILE or i + 1 == len(chunks):
            open(os.path.join(args.out, f'rec_{files:02d}.c'), 'w', encoding='latin-1').write('\n'.join(out))
            files, out, count = files + 1, [common], 0

    index = [0] * (len(rom) // 2)
    for i, c in enumerate(chunks):
        for a in c:
            index[a // 2] = i + 1
    with open(os.path.join(args.out, 'rec_table.c'), 'w') as t:
        t.write('#include "fame.h"\n#include "rec_runtime.h"\n')
        t.write(''.join(f'void rec_c{i}(M68K_CONTEXT *ctx);\n' for i in range(len(chunks))))
        t.write(f'const unsigned rec_rom_size = {len(rom)};\n')
        t.write(f'const unsigned rec_rom_crc = 0x{zlib.crc32(rom):08X}u;\n')
        t.write('const rec_fn rec_chunks[] = {\n  0,\n')
        t.write(''.join(f'  rec_c{i},\n' for i in range(len(chunks))) + '};\n')
        t.write(f'const unsigned short rec_index[{len(index)}] = {{\n')
        for k in range(0, len(index), 32):
            t.write(','.join(map(str, index[k:k + 32])) + ',\n')
        t.write('};\n')
    missed = len([a for a in covered if 0x200 <= a < len(rom) and not index[a // 2]])
    print(f'{len(addrs)} instructions in {len(chunks)} blocks, {files} files; '
          f'{len(covered)} seen running, {missed} of those not recompiled')


if __name__ == '__main__':
    main()
