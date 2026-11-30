"""Builds movable-rocks: src/*.c, src/crt0.s -> ELF -> exefs subsdk8 (NSO), and the install zip.

Needs zig (py -m pip install --user ziglang) and pyelftools. Run from anywhere:
    py tools/build.py            -> out/subsdk8, out/<BUILD_ID>.ips, out/movable-rocks.zip
    py tools/build.py --main work/main-asm/main.bin   also checks the IPS sites against a vanilla main 3.0.3 image
The zip is laid out as Atmosphere (atmosphere/contents/01006F8002326000/{exefs,romfs} and
atmosphere/exefs_patches/movable-rocks/<BUILD_ID>.ips); Peanuts' mod importer reads that layout too. Nothing it writes
holds game code or game bytes: the IPS words are our own branches, built here from addresses.

The IPS (main 3.0.3): the shovel's tile check 0x21f7c24 tests the fruit-power bit on a rock at 0x21f7e14
(tbnz w8,#0 -> 0x21f7f34, the powered break). That word becomes a plain b to a three-gap trampoline in unused
padding (tbnz reaches only 32 KB):
  G1  tbnz w8,#0,G1+8 ; b 0x21f7e18 (no power: the plain hit, as before) ; b G2
  G2  adrp x9, GATE ; ldrb w9, [x9, #lo] ; b G3
  G3  cbz w9, G3+8 ; b 0x21f7dac (the tree's powered dig-up, x21 = the rock's tile item) ; b 0x21f7f34
GATE is one byte in main's bss slack that the module sets each tick (own island, alone). x9 is dead in both targets.
"""
import argparse, hashlib, io, os, struct, subprocess, sys, zipfile
from elftools.elf.elffile import ELFFile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SRC = os.path.join(ROOT, 'src')
OUT = os.environ.get('MR_OUT') or os.path.join(ROOT, 'out')   # MR_OUT: build elsewhere, e.g. while a test uses out/
TITLE = '01006F8002326000'
ZIG = [sys.executable, '-m', 'ziglang']
FIX_RO, FIX_DATA = 0x4000, 0x8000           # ro and data start (link.ld aligns each segment to 16 KB)
DATA_FILE, DATA_MEM = 0x1000, 0x4000         # data bytes in the file, data + bss in memory
BUILD_ID = 'ff1d1c05670db6021c85b624a710b963'   # ACNH 3.0.3 main
SITE, NO_POWER, DIG_UP, BREAK = 0x21f7e14, 0x21f7e18, 0x21f7dac, 0x21f7f34
GAPS = (0x21f91b4, 0x21f63f4, 0x21fa4d4)     # 3 words each: ret + zero padding + next prologue, no refs (checks 1-2)
GATE = 0x5a05f80                             # main bss slack 0x5a05a18-0x5a06000; outfit-swap's SLOTS use 0x5a05c00-0x5a05c08
CFLAGS = ['-target', 'aarch64-freestanding-none', '-mcpu=cortex_a57', '-ffixed-x18', '-fPIC', '-Os', '-ffreestanding',
          '-fno-builtin', '-fvisibility=hidden', '-fno-stack-protector', '-mno-outline-atomics', '-fno-exceptions',
          '-fno-asynchronous-unwind-tables', '-fno-unwind-tables', '-Wall', '-Werror', '-Wno-unused-function', '-Wno-unused-command-line-argument']


def b(pc, t):
    d = (t - pc) >> 2
    assert -(1 << 25) <= d < (1 << 25)
    return 0x14000000 | (d & 0x3ffffff)


def tbnz0(pc, t, rt=8):
    d = (t - pc) >> 2
    assert -(1 << 13) <= d < (1 << 13)
    return 0x37000000 | ((d & 0x3fff) << 5) | rt


def cbz_w(pc, t, rt=9):
    d = (t - pc) >> 2
    assert -(1 << 18) <= d < (1 << 18)
    return 0x34000000 | ((d & 0x7ffff) << 5) | rt


def adrp(pc, t, rd=9):
    imm = ((t & ~0xfff) - (pc & ~0xfff)) >> 12
    return 0x90000000 | ((imm & 3) << 29) | (((imm >> 2) & 0x7ffff) << 5) | rd


def ldrb_w(rt, rn, off):
    assert 0 <= off < 0x1000
    return 0x39400000 | (off << 10) | (rn << 5) | rt


VANILLA_SITE = tbnz0(SITE, BREAK)


def ips_words():
    """[(main offset, word)]: the site, then the three gaps in order."""
    g1, g2, g3 = GAPS
    return [(SITE, b(SITE, g1)),
            (g1, tbnz0(g1, g1 + 8)), (g1 + 4, b(g1 + 4, NO_POWER)), (g1 + 8, b(g1 + 8, g2)),
            (g2, adrp(g2, GATE)), (g2 + 4, ldrb_w(9, 9, GATE & 0xfff)), (g2 + 8, b(g2 + 8, g3)),
            (g3, cbz_w(g3, g3 + 8)), (g3 + 4, b(g3 + 4, DIG_UP)), (g3 + 8, b(g3 + 8, BREAK))]


def ips32(words):
    out = b'IPS32'
    for off, w in sorted(words):
        out += struct.pack('>IH', off + 0x100, 4) + struct.pack('<I', w)   # +0x100: offsets count the NSO header
    return out + b'EEOF'


def ips_header(words):
    rows = ',\n'.join(f'    {{{o:#x}, {w:#010x}}}' for o, w in words)
    return (f'// written by tools/build.py: the IPS words (main offset, word) and the gate byte\n'
            f'#define IPS_N {len(words)}\n#define GATE_OFF {GATE:#x}\n'
            f'static const struct {{ u32 off, word; }} IPS_W[IPS_N] = {{\n{rows}\n}};\n')


def check_main(path):
    """Vanilla 3.0.3: the site holds the expected tbnz and every gap word is zero."""
    img = open(path, 'rb').read()
    rd = lambda o: struct.unpack_from('<I', img, o)[0]
    if rd(SITE) != VANILLA_SITE:
        sys.exit(f'{path}: site {SITE:#x} holds {rd(SITE):#010x}, expected {VANILLA_SITE:#010x}')
    bad = [hex(o) for o, _ in ips_words()[1:] if rd(o)]
    if bad:
        sys.exit(f'{path}: gap words not zero: {", ".join(bad)}')
    print(f'main checked: site {VANILLA_SITE:#010x}, {len(ips_words()) - 1} gap words zero')


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        sys.exit(f'failed: {" ".join(cmd)}\n{r.stdout}{r.stderr}')


def build_elf():
    os.makedirs(OUT, exist_ok=True)
    objs = []
    for f in sorted(os.listdir(SRC)):
        if f.endswith(('.c', '.s')):
            o = os.path.join(OUT, f + '.o')
            run(ZIG + ['cc'] + CFLAGS + ['-I', OUT, '-c', os.path.join(SRC, f), '-o', o])
            objs.append(o)
    elf = os.path.join(OUT, 'movable-rocks.elf')
    run(ZIG + ['ld.lld', '-shared', '-init', 'mr_init', '--hash-style=sysv', '-z', 'norelro',
               '-z', 'max-page-size=0x4000', '--no-undefined-version', '-Bsymbolic', '--build-id=sha1',
               '-T', os.path.join(SRC, 'link.ld'), '-o', elf] + objs)
    return elf


def elf_to_nso(elf_path):
    e = ELFFile(open(elf_path, 'rb'))
    loads = [s for s in e.iter_segments() if s['p_type'] == 'PT_LOAD']
    if len(loads) != 3:
        sys.exit(f'expected 3 PT_LOAD segments (text, ro, data), got {len(loads)}')
    raw = open(elf_path, 'rb').read()
    segs = []
    for s in loads:
        assert s['p_vaddr'] % 0x4000 == 0, hex(s['p_vaddr'])
        segs.append((s['p_vaddr'], raw[s['p_offset']:s['p_offset'] + s['p_filesz']], s['p_memsz']))
    (t_addr, t, _), (r_addr, r, _), (d_addr, d, d_mem) = segs
    assert t_addr == 0 and t_addr + len(t) <= r_addr and r_addr + len(r) <= d_addr
    # Fixed layout: every build has the same segment sizes, so Peanuts' cross-module plan (xmod) and with it main's
    # rewrite key stay the same and only subsdk8 is rewritten when the module changes (saves about 2 min a test round).
    # text and ro fill their 16 KB page with zeros; data is padded to DATA_FILE and data + bss always take DATA_MEM.
    if (r_addr, d_addr) != (FIX_RO, FIX_DATA) or len(d) > DATA_FILE or d_mem > DATA_MEM:
        sys.exit(f'module outgrew the fixed layout: ro {r_addr:#x} data {d_addr:#x} file {len(d):#x} mem {d_mem:#x}; '
                 f'raise FIX_* / DATA_* (one full rebuild of main on Peanuts follows)')
    t = t.ljust(r_addr - t_addr, b'\0')
    r = r.ljust(d_addr - r_addr, b'\0')
    d = d.ljust(DATA_FILE, b'\0')
    d_mem = DATA_MEM
    # No imports may be left unresolved by design except the ones the game provides; list them for the log.
    dynsym = e.get_section_by_name('.dynsym')
    imports = [s.name for s in dynsym.iter_symbols() if s['st_shndx'] == 'SHN_UNDEF' and s.name]
    bss = d_mem - len(d)
    dynstr = e.get_section_by_name('.dynstr')
    build_id = hashlib.sha256(t + r + d).digest()[:0x20]

    hdr = bytearray(0x100)
    hdr[0:4] = b'NSO0'
    struct.pack_into('<I', hdr, 0xc, 0)                       # flags: uncompressed, no hash checks
    foff = 0x100
    struct.pack_into('<III', hdr, 0x10, foff, t_addr, len(t))
    struct.pack_into('<III', hdr, 0x20, foff + len(t), r_addr, len(r))
    struct.pack_into('<III', hdr, 0x30, foff + len(t) + len(r), d_addr, len(d))
    struct.pack_into('<I', hdr, 0x3c, bss)
    hdr[0x40:0x60] = build_id
    struct.pack_into('<III', hdr, 0x60, len(t), len(r), len(d))
    struct.pack_into('<IIIIII', hdr, 0x88, 0, 0,
                     dynstr['sh_addr'] - r_addr, dynstr['sh_size'], dynsym['sh_addr'] - r_addr, dynsym['sh_size'])
    for i, seg in enumerate((t, r, d)):
        hdr[0xa0 + 0x20 * i:0xc0 + 0x20 * i] = hashlib.sha256(seg).digest()
    nso = bytes(hdr) + t + r + d
    print(f'text {len(t):#x} ro {len(r):#x} at {r_addr:#x} data {len(d):#x} at {d_addr:#x} bss {bss:#x}; imports: {", ".join(imports)}')
    return nso


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--main', help='vanilla main 3.0.3 image (offset = address) to check the IPS sites against')
    a = ap.parse_args()
    words = ips_words()
    if a.main:
        check_main(a.main)
    os.makedirs(OUT, exist_ok=True)
    open(os.path.join(OUT, 'mr_ips.h'), 'w', newline='\n').write(ips_header(words))
    ips = ips32(words)
    open(os.path.join(OUT, f'{BUILD_ID}.ips'), 'wb').write(ips)
    elf = build_elf()
    nso = elf_to_nso(elf)
    open(os.path.join(OUT, 'subsdk8'), 'wb').write(nso)
    ini = open(os.path.join(ROOT, 'movable-rocks.ini'), 'rb').read()
    base = f'atmosphere/contents/{TITLE}'
    zp = os.path.join(OUT, 'movable-rocks.zip')
    with zipfile.ZipFile(zp, 'w', zipfile.ZIP_DEFLATED) as z:
        for name, data in ((f'{base}/exefs/subsdk8', nso), (f'{base}/romfs/movable-rocks.ini', ini),
                           (f'atmosphere/exefs_patches/movable-rocks/{BUILD_ID}.ips', ips)):
            zi = zipfile.ZipInfo(name, date_time=(2020, 1, 1, 0, 0, 0))   # fixed time: the same sources give the same zip
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = 0o644 << 16
            z.writestr(zi, data)
    print(f'wrote {zp} ({len(nso)} byte subsdk8, {len(ips)} byte IPS, {len(words)} words)')


if __name__ == '__main__':
    main()
