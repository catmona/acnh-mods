"""Builds movable-rocks: src/*.c, src/crt0.s -> ELF -> exefs subsdk8 (NSO), and the install zip.

Needs zig (py -m pip install --user ziglang) and pyelftools. Run from anywhere:
    py tools/build.py            -> out/subsdk8, out/<BUILD_ID>.ips, out/movable-rocks.zip, out/movable-rocks-emulators.zip
    py tools/build.py --main work/main-asm/main.bin   also checks the IPS sites against a vanilla main 3.0.3 image
    py tools/build.py --romfs <dump>/romfs            also writes out/movable-rocks-tables.zip (tools/tables.py)
movable-rocks.zip is laid out as Atmosphere (atmosphere/contents/01006F8002326000/{exefs,romfs} and
atmosphere/exefs_patches/movable-rocks/<BUILD_ID>.ips); Peanuts' mod importer reads that layout too.
movable-rocks-emulators.zip holds one mod folder, movable-rocks/{exefs/subsdk8, exefs/<BUILD_ID>.ips, romfs}, for an
emulator's mods directory of the game (Ryujinx, the yuzu family). Nothing it writes from the sources alone
holds game code or game bytes: the IPS words are our own branches, built here from addresses.
movable-rocks-tables.zip (only with --romfs) holds romfs/Bcsv/{FgMainParam,ItemParam}.bcsv: the user's own tables
with the mod's cells edited, for the ACNH Mod Manager, which merges them with other mods' tables. It is a separate zip
because unzipped onto the SD card a whole table replaces another mod's (Jubbsticks' Additions and ACNH Combined ship
ItemParam.bcsv); the install zips carry no tables and the module makes the same edits in memory when they are missing.

The IPS (main 3.0.3): the shovel's tile check 0x21f7c24 tests the fruit-power bit on a rock at 0x21f7e14
(tbnz w8,#0 -> 0x21f7f34, the powered break). That word becomes a plain b to a three-gap trampoline in unused
padding (tbnz reaches only 32 KB):
  G1  tbnz w8,#0,G1+8 ; b 0x21f7e18 (no power: the plain hit, as before) ; b G2
  G2  adrp x9, GATE ; ldrb w9, [x9, #lo] ; b G3
  G3  cbz w9, G3+8 ; b 0x21f7dac (the tree's powered dig-up, x21 = the rock's tile item) ; b 0x21f7f34
GATE is one byte in main's bss slack that the module sets each tick (own island, alone). x9 is dead in both targets.

The rock items' kind (GardenEditList) isn't pocketable, and 63 other items share it, so the table stays as it is. All
three pocketable checks (0x267e788, 0x267e8b4, 0x267e9e0) call 0x1a14730(x0), the item id at [x0+8]. Its first word
(ldr x8,[x0,#0x10]) becomes a b into seven more gaps: for the five rock item ids return 1, else run that ldr and go on
at 0x1a14734. Only w9/w10 change (scratch at a function's entry). This needs no module, so it also holds with enabled=0.
  C1  ldrh w9,[x0,#8] ; movz w10,#14136 ; b C2
  C2  cmp w9,w10 ; b.eq YES ; b C3
  C3  sub w10,w9,#1142 ; cmp w10,#5 ; b C4
  C4  b.hi NO ; movz w9,#0x35 (bits 0,2,4,5: 1142 1144 1146 1147) ; b C5
  C5  lsr w9,w9,w10 ; tbnz w9,#0,YES ; b NO
  NO  ldr x8,[x0,#0x10] ; b 0x1a14734
  YES mov w0,#1 ; ret

Plant calls 0x21b3080(player, item) first, which looks for a hole in front of the player, and plants on clear ground
(0x21ad160) when that answers 0. The hole path takes the item and can leave the spot empty, so a rock was lost there;
the clear-ground path turns the item into its object before anything is sent and keeps it when it can't. The hole
path's first word (sub sp,sp,#0x180) becomes a b into seven gaps like the check's, with the item id at [x1]: for the
five rock item ids answer 0, else run that sub and go on at 0x21b3084.
"""
import argparse, hashlib, io, os, struct, subprocess, sys, zipfile
from elftools.elf.elffile import ELFFile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tables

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
CHECK = 0x1a14730                            # the shared pocketable check, called by all three wrappers
CHECK_FIRST = 0xf9400808                     # its first word, ldr x8,[x0,#0x10]
CHECK_GAPS = (0x1a0e7b4, 0x1a0f9f4, 0x1a102d4, 0x1a12e34, 0x1a17df4, 0x1a199b4, 0x1a1a5b4)   # C1-C5, NO, YES
HOLE = 0x21b3080                             # plant into a hole: (player, item, flag), 0 = no hole, try clear ground
HOLE_FIRST = 0xd10603ff                      # its first word, sub sp,sp,#0x180
HOLE_GAPS = (0x21b7b44, 0x21ad154, 0x21c04d4, 0x21a56d4, 0x21a3df4, 0x21a2f54, 0x21a24f4)   # in CHECK_GAPS' order
ROCK_ITEMS = (14136, 1142, 1144, 1146, 1147)  # GardenEditStone, B-E (the module's ROCK_ITEM)
GATE = 0x5a05f80                             # main bss slack 0x5a05a18-0x5a06000; outfit-swap's SLOTS use 0x5a05c00-0x5a05c08
# The update guard: a fingerprint (FNV-1a 32 of the first five instruction words, the span the community's Skyline
# plugins check before hooking, e.g. Rafacasari/additions-patches) of each piece of main the mod depends on. The
# module checks them at start and stays off on any mismatch, so a game update or another mod's patch there leaves the
# game as it is. Fingerprints, not the words, so no game code is kept here. --main checks them against a vanilla image.
FINGERPRINTS = (
    (0x24830c0, 0x5eaca8ce),   # the player data lookup the module calls
    (0x113c9b0, 0x538edbea),   # the only DigItem reader
    (0x1968da0, 0x534b9809),   # the menu icon cache build
    (0x19f43a0, 0x8aa5b195),   # the menu icon read
    (NO_POWER, 0xd3eea2ae),    # the plain hit the trampoline falls back to
    (DIG_UP, 0xc5f73e0f),      # the tree's powered dig-up it branches to
    (BREAK, 0x760b6cf3),       # the powered break
    (0x1a14734, 0xb92a766e),   # the pocketable check after its first word
    (0x21b3084, 0x9439f24f),   # planting into a hole after its first word
)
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


def b_cond(pc, t, cond):
    d = (t - pc) >> 2
    assert -(1 << 18) <= d < (1 << 18)
    return 0x54000000 | ((d & 0x7ffff) << 5) | cond


def movz_w(rd, v):
    return 0x52800000 | (v << 5) | rd


def rock_words(site, first_word, gaps, load, answer):
    """A function's site, then its gaps in order: answer for the five rock item ids, else go on as before.
    load: the word that puts the item id in w9."""
    c1, c2, c3, c4, c5, no, yes = gaps
    first = ROCK_ITEMS[1]
    mask = sum(1 << (i - first) for i in ROCK_ITEMS[1:])
    span = max(ROCK_ITEMS[1:]) - first
    eq, hi = 0, 8
    gaps = [
        (c1, [load, movz_w(10, ROCK_ITEMS[0]), b(c1 + 8, c2)]),
        (c2, [0x6b0a013f, b_cond(c2 + 4, yes, eq), b(c2 + 8, c3)]),                     # cmp w9,w10
        (c3, [0x5100012a | (first << 10), 0x7100015f | (span << 10), b(c3 + 8, c4)]),   # sub w10,w9,# ; cmp w10,#
        (c4, [b_cond(c4, no, hi), movz_w(9, mask), b(c4 + 8, c5)]),
        (c5, [0x1aca2529, tbnz0(c5 + 4, yes, 9), b(c5 + 8, no)]),                       # lsr w9,w9,w10
        (no, [first_word, b(no + 4, site + 4)]),
        (yes, [movz_w(0, answer), 0xd65f03c0]),                                              # ret
    ]
    return [(site, b(site, c1))] + [(g + 4 * i, w) for g, ws in gaps for i, w in enumerate(ws)]


def check_words():
    return rock_words(CHECK, CHECK_FIRST, CHECK_GAPS, 0x79401009, 1)   # ldrh w9,[x0,#8]


def hole_words():
    return rock_words(HOLE, HOLE_FIRST, HOLE_GAPS, 0x79400029, 0)      # ldrh w9,[x1]


def ips_words():
    """[(main offset, word)]: the shovel's site and its three gaps, then the pocketable check's and the hole path's."""
    g1, g2, g3 = GAPS
    return [(SITE, b(SITE, g1)),
            (g1, tbnz0(g1, g1 + 8)), (g1 + 4, b(g1 + 4, NO_POWER)), (g1 + 8, b(g1 + 8, g2)),
            (g2, adrp(g2, GATE)), (g2 + 4, ldrb_w(9, 9, GATE & 0xfff)), (g2 + 8, b(g2 + 8, g3)),
            (g3, cbz_w(g3, g3 + 8)), (g3 + 4, b(g3 + 4, DIG_UP)), (g3 + 8, b(g3 + 8, BREAK))] + check_words() + hole_words()


def ips32(words):
    out = b'IPS32'
    for off, w in sorted(words):
        out += struct.pack('>IH', off + 0x100, 4) + struct.pack('<I', w)   # +0x100: offsets count the NSO header
    return out + b'EEOF'


def fnv20(img, o):
    h = 0x811c9dc5
    for x in img[o:o + 20]:
        h = ((h ^ x) * 0x01000193) & 0xffffffff
    return h


def ips_header(words):
    rows = ',\n'.join(f'    {{{o:#x}, {w:#010x}}}' for o, w in words)
    fps = ',\n'.join(f'    {{{o:#x}, {h:#010x}}}' for o, h in FINGERPRINTS)
    return (f'// written by tools/build.py: the IPS words (main offset, word), the gate byte and the code fingerprints\n'
            f'#define IPS_N {len(words)}\n#define GATE_OFF {GATE:#x}\n'
            f'static const struct {{ u32 off, word; }} IPS_W[IPS_N] = {{\n{rows}\n}};\n'
            f'#define FP_N {len(FINGERPRINTS)}\n'
            f'static const struct {{ u32 off, fnv; }} FP_W[FP_N] = {{\n{fps}\n}};\n')


def check_main(path):
    """Vanilla 3.0.3: the sites hold the expected words and every gap word is zero."""
    img = open(path, 'rb').read()
    rd = lambda o: struct.unpack_from('<I', img, o)[0]
    if rd(SITE) != VANILLA_SITE:
        sys.exit(f'{path}: site {SITE:#x} holds {rd(SITE):#010x}, expected {VANILLA_SITE:#010x}')
    if rd(CHECK) != CHECK_FIRST:
        sys.exit(f'{path}: check {CHECK:#x} holds {rd(CHECK):#010x}, expected {CHECK_FIRST:#010x}')
    if rd(HOLE) != HOLE_FIRST:
        sys.exit(f'{path}: hole path {HOLE:#x} holds {rd(HOLE):#010x}, expected {HOLE_FIRST:#010x}')
    gap_words = [o for o, _ in ips_words() if o not in (SITE, CHECK, HOLE)]
    bad = [hex(o) for o in gap_words if rd(o)]
    if bad:
        sys.exit(f'{path}: gap words not zero: {", ".join(bad)}')
    bad = [f'{o:#x} ({fnv20(img, o):#010x})' for o, h in FINGERPRINTS if fnv20(img, o) != h]
    if bad:
        sys.exit(f'{path}: fingerprints differ at {", ".join(bad)}')
    print(f'main checked: site {VANILLA_SITE:#010x}, check {CHECK_FIRST:#010x}, hole path {HOLE_FIRST:#010x}, {len(gap_words)} gap words zero, '
          f'{len(FINGERPRINTS)} fingerprints')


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
    ap.add_argument('--romfs', help="a 3.0.3 romfs dump (the folder holding Bcsv/): also write movable-rocks-tables.zip")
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
    layouts = {   # Atmosphere and Peanuts; emulators (one mod folder for the game's mods directory)
        'movable-rocks.zip': ((f'{base}/exefs/subsdk8', nso), (f'{base}/romfs/movable-rocks.ini', ini),
                              (f'atmosphere/exefs_patches/movable-rocks/{BUILD_ID}.ips', ips)),
        'movable-rocks-emulators.zip': (('movable-rocks/exefs/subsdk8', nso), (f'movable-rocks/exefs/{BUILD_ID}.ips', ips),
                                        ('movable-rocks/romfs/movable-rocks.ini', ini)),
    }
    if a.romfs:
        edited, line = tables.apply(a.romfs)
        print(line)
        layouts['movable-rocks-tables.zip'] = tuple((f'romfs/{rel}', data) for rel, data in edited.items())
    for zname, files in layouts.items():
        zp = os.path.join(OUT, zname)
        with zipfile.ZipFile(zp, 'w', zipfile.ZIP_DEFLATED) as z:
            for name, data in files:
                zi = zipfile.ZipInfo(name, date_time=(2020, 1, 1, 0, 0, 0))   # fixed time: the same sources give the same zip
                zi.compress_type = zipfile.ZIP_DEFLATED
                zi.external_attr = 0o644 << 16
                z.writestr(zi, data)
        print(f'wrote {zp}: ' + ', '.join(f'{n} {len(d)}' for n, d in files))


if __name__ == '__main__':
    main()
