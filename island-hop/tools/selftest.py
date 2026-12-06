"""Runs island hop's code part in unicorn over a vanilla main 3.0.3 image (offset = address), with the IPS and without.

    py island-hop/tools/selftest.py work/main-asm/main.bin

First the image: each site holds the vanilla word patch.py names; each gap is 12 zero bytes inside main's text segment
(before TEXT_END, where Peanuts keeps IPS bytes), right after a ret or b and up to a 16-byte function start; and (with
keystone) each word is its instruction assembled at its address; capstone prints the patched words.

Then a trip, run step by step on two machines, one vanilla and one patched, over made-up game objects: the stages
(A = [0x4ac3a80], B = [0x4ac3a88], previous = [0x4ac3a78], hash at +0x38), the tour pick G = [0x524f200] (date, id),
MysteryTourParam rows and the TourType column, the field holder and its field. Three of the game's own functions run
from their real code: the field release 0x121de28 (free or keep), the island build call at 0x1264cd4 (in the gate
0x1264c00) and the villager pick's same-stage test 0x11028a0 (pick or skip). Stubbed: the stage lookups (0x5bd550 and
a vtable call; they answer "Stage" so the GOT stages are read), the field's detach 0x1158c6c and delete (vtable +8),
the island build 0x1221ef0 (records its arguments). Each step names what both machines must do; only a hop (the tour
changed since the island was built) may differ: patched frees and picks a villager, vanilla keeps and skips. The
release must keep x19-x29 and sp; the build call must reach 0x1221ef0 with x0-x7, x19-x29, sp the same and return
to 0x1264cd8; the villager test must stop with every register but x8/x9 as vanilla has them.
Needs unicorn and capstone (keystone for the word check); reads the image, writes nothing.
"""
import os, struct, sys
from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm64_const import UC_ARM64_REG_X0, UC_ARM64_REG_X29, UC_ARM64_REG_X30, UC_ARM64_REG_PC, UC_ARM64_REG_SP
import capstone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from patch import IPS_WORDS, GAP_CODE, GAPS, TEXT_END, STATE, ips_records

MAIN = 0x8000000                  # where the image is mapped (any page-aligned base; the code is PC-relative)
HEAP, STUBS, STACK, RET = 0x20000000, 0x21000000, 0x30000000, 0x40000000
RANGES = [(0x1101000, 0x1108000), (0x1219000, 0x1226000), (0x1263000, 0x1268000)]   # the code and the gaps
MYST, KAPPEI, HOME = 0x565b4aba, 0xf4460a9e, 0x1e9f2fa3   # MysteryTourIsland, Kappei's island, some other stage
STAGE_HASH = 0x758f7eaf          # what 0x5bd550 answers for a stage scene
BASE_ID = 1                       # [0x524f428]: the first tour id; ids 1-6 have rows 0-5, id 7 has none
MAYDAY_ID = 4                     # row 3: TourType 1
NO_ROW_ID = 7
FIELD, HOLDER = HEAP + 0x6000, HEAP + 0x7000
X = lambda n: UC_ARM64_REG_X0 + n if n < 29 else (UC_ARM64_REG_X29 if n == 29 else UC_ARM64_REG_X30)


class Machine:
    def __init__(self, img, patched):
        self.patched = patched
        u = self.u = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
        u.mem_map(MAIN, 0x6000000)                    # main with its bss
        for lo, hi in RANGES:
            u.mem_write(MAIN + lo, img[lo:hi])
        if patched:
            for off, d in ips_records():
                u.mem_write(MAIN + off, d)
        for a in (HEAP, STUBS, STACK, RET):
            u.mem_map(a, 0x10000)
        q = self.q
        # the scene manager: +0x330 non-zero, so the stage comes from a lookup (stubbed to say "Stage", hence the GOT)
        q(MAIN + 0x4ab2720, HEAP); q(HEAP, HEAP + 0x100); q(HEAP + 0x430, 1)
        q(MAIN + 0x4ab2640, HEAP + 0x10); q(HEAP + 0x10, HEAP + 0x200); q(HEAP + 0x200, HEAP + 0x300)
        q(HEAP + 0x318, STUBS)                        # the lookup's vtable call
        q(HEAP + 0x400, HEAP + 0x500)
        self.prev, self.sa, self.sb = HEAP + 0x1000, HEAP + 0x1100, HEAP + 0x1200
        q(MAIN + 0x4ac3a78, self.prev); q(MAIN + 0x4ac3a80, self.sa); q(MAIN + 0x4ac3a88, self.sb)
        # G
        self.g = HEAP + 0x2000
        q(MAIN + 0x4ab4928, MAIN + 0x524f200); q(MAIN + 0x524f200, self.g)
        # MysteryTourParam: ids BASE_ID.. -> row pointers; a row starts with its distance back to the header
        self.d(MAIN + 0x524f408, 8); u.mem_write(MAIN + 0x524f428, struct.pack('<H', BASE_ID))
        arr, hdr = HEAP + 0x3000, HEAP + 0x4000
        q(MAIN + 0x524f410, arr)
        self.d(hdr, 8, 0x20); u.mem_write(hdr + 8, struct.pack('<HB', 1, 0))
        rows = hdr + 0xc + 8
        for r in range(6):
            q(arr + 8 * r, rows + 0x20 * r); self.d(rows + 0x20 * r, rows + 0x20 * r - hdr)
        # TourType column: {n, u16 *}; row 3 is a May Day tour
        tt = HEAP + 0x5000
        q(MAIN + 0x4ac0e98, tt); self.d(tt, 8); q(tt + 8, tt + 0x100)
        u.mem_write(tt + 0x100, struct.pack('<8H', 0, 0, 0, 1, 0, 0, 0, 0))
        # the field: vtable +8 is the delete
        q(FIELD, FIELD + 0x100); q(FIELD + 0x108, STUBS + 0x10)
        self.calls = []
        stubs = {STUBS: self.st_lookup, MAIN + 0x5bd550: self.st_hash, MAIN + 0x1158c6c: self.st_detach,
                 STUBS + 0x10: self.st_delete, MAIN + 0x1221ef0: self.st_build}
        for a, f in stubs.items():
            u.hook_add(UC_HOOK_CODE, self.ret_after(f), begin=a, end=a)
        self.stop_at = {}
        for a, name in ((MAIN + 0x11028e0, 'pick'), (MAIN + 0x1106d5c, 'skip')):
            u.hook_add(UC_HOOK_CODE, self.stopper(name), begin=a, end=a)
        self.ran = set()                              # gap words run, over the whole trip
        for g in GAPS:
            u.hook_add(UC_HOOK_CODE, lambda u, a, size, _: self.ran.add(a - MAIN), begin=MAIN + g, end=MAIN + g + 11)

    def q(self, a, *v): self.u.mem_write(a, struct.pack(f'<{len(v)}Q', *v))
    def d(self, a, *v): self.u.mem_write(a, struct.pack(f'<{len(v)}I', *v))
    def r(self, n): return self.u.reg_read(X(n))
    def rq(self, a): return struct.unpack('<Q', self.u.mem_read(a, 8))[0]

    def ret_after(self, f):
        def cb(u, addr, size, _):
            f()
            u.reg_write(UC_ARM64_REG_PC, u.reg_read(UC_ARM64_REG_X30))
        return cb

    def stopper(self, name):
        def cb(u, addr, size, _):
            self.stopped = name
            u.emu_stop()
        return cb

    def st_lookup(self): self.u.reg_write(X(0), HEAP + 0x400)
    def st_hash(self): self.u.reg_write(X(0), STAGE_HASH)
    def st_detach(self): self.calls.append(('detach', self.r(0)))
    def st_delete(self): self.calls.append(('delete', self.r(0)))
    def st_build(self): self.calls.append(('build', self.r(0), self.r(1), self.r(30)))

    def regs(self, seed):
        for n in range(31):
            self.u.reg_write(X(n), 0x1111111100000000 | seed << 16 | n << 8)
        self.u.reg_write(UC_ARM64_REG_SP, STACK + 0x8000)

    def set_g(self, date, tid):
        self.q(self.g, date); self.u.mem_write(self.g + 8, struct.pack('<H', tid))

    def stages(self, a=None, b=None, prev=None):
        for obj, h in ((self.sa, a), (self.sb, b), (self.prev, prev)):
            if h is not None: self.d(obj + 0x38, h)

    def flag(self): return self.u.mem_read(MAIN + STATE + 0x10, 1)[0]
    def state(self): return struct.unpack('<QQ', self.u.mem_read(MAIN + STATE, 16))

    def release(self, flag_bit=0):
        """0x121de28 on the holder: 'free', 'keep' or 'clear' (flag bit 0: pointer cleared, nothing called)."""
        self.q(HOLDER + 0x1d0, FIELD); self.u.mem_write(FIELD + 8, bytes([flag_bit]))
        self.regs(1); self.u.reg_write(X(0), HOLDER); self.u.reg_write(X(30), RET)
        keep = [self.r(n) for n in range(19, 30)]
        self.calls = []
        self.u.emu_start(MAIN + 0x121de28, RET, count=5000)
        bad = []
        if self.u.reg_read(UC_ARM64_REG_PC) != RET: bad.append(f'did not return (pc {self.u.reg_read(UC_ARM64_REG_PC):#x})')
        if [self.r(n) for n in range(19, 30)] != keep: bad.append('x19-x29 changed')
        if self.u.reg_read(UC_ARM64_REG_SP) != STACK + 0x8000: bad.append('sp changed')
        f = self.rq(HOLDER + 0x1d0)
        if f == FIELD and not self.calls: return 'keep', bad
        if f == 0 and self.calls == [('detach', FIELD), ('delete', FIELD)]: return 'free', bad
        if f == 0 and not self.calls: return 'clear', bad
        return f'odd (field {f:#x}, calls {self.calls})', bad

    def build(self):
        """The gate's build call: 'build' if 0x1221ef0 got the gate's arguments and came back to 0x1264cd8."""
        self.regs(2)
        before = [self.r(n) for n in list(range(8)) + list(range(19, 30))]
        self.calls = []
        self.u.emu_start(MAIN + 0x1264cd4, MAIN + 0x1264cd8, count=100)
        bad = []
        if [self.r(n) for n in list(range(8)) + list(range(19, 30))] != before: bad.append('x0-x7/x19-x29 changed')
        if self.u.reg_read(UC_ARM64_REG_SP) != STACK + 0x8000: bad.append('sp changed')
        if self.calls != [('build', before[0], before[1], MAIN + 0x1264cd8)]: bad.append(f'calls {self.calls}')
        return ('build' if not bad else 'no build'), bad

    def villager(self):
        """0x11028a0 (after the TourType test): 'pick' (0x11028e0) or 'skip' (0x1106d5c), and the registers there."""
        self.regs(3)
        self.stopped = None
        self.u.emu_start(MAIN + 0x11028a0, RET, count=100)
        return self.stopped, [self.r(n) for n in range(31) if n not in (8, 9)] + [self.u.reg_read(UC_ARM64_REG_SP)]


def check_image(img):
    bad = []
    for a, new, old in IPS_WORDS:
        if img[a:a + 4] != struct.pack('<I', old):
            bad.append(f'main+{a:#x} is {img[a:a+4][::-1].hex()}, not the vanilla {old:08x}')
    for a, _, _ in IPS_WORDS + GAP_CODE:
        if a + 4 > TEXT_END: bad.append(f'main+{a:#x} is past the text segment (Peanuts drops it)')
    for g in GAPS:
        prev = struct.unpack_from('<I', img, g - 4)[0]
        if img[g:g + 12] != bytes(12): bad.append(f'gap main+{g:#x} is not 12 zero bytes')
        elif not (prev == 0xd65f03c0 or prev >> 26 == 0b000101): bad.append(f'gap main+{g:#x} does not follow a ret or b')
        elif (g + 12) % 16 or not any(img[g + 12:g + 16]): bad.append(f'gap main+{g:#x} is not padding up to a function')
    try:
        from keystone import Ks, KS_ARCH_ARM64, KS_MODE_LITTLE_ENDIAN
        ks = Ks(KS_ARCH_ARM64, KS_MODE_LITTLE_ENDIAN)
        for a, w, src in GAP_CODE:
            enc = bytes(ks.asm(src, a)[0])
            if enc != struct.pack('<I', w): bad.append(f'{a:#x}: {w:08x} is not "{src}" ({enc[::-1].hex()})')
        n = len(GAP_CODE)
    except ImportError:
        n = 0
    cs = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)
    for a, new, old in IPS_WORDS:
        i = next(cs.disasm(struct.pack('<I', new), a))
        print(f'  main+{a:#x}: {old:08x} -> {new:08x}  {i.mnemonic} {i.op_str}')
    print(f'  {len(GAP_CODE)} words in {len(GAPS)} gaps, main+{min(GAPS):#x}-{max(GAPS) + 12:#x}'
          + (f', all {n} match keystone' if n else ' (no keystone: not re-assembled)'))
    return bad


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    img = open(sys.argv[1], 'rb').read()
    print('image:')
    bad = check_image(img)
    for b in bad: print('  FAIL ' + b)
    van, pat = Machine(img, False), Machine(img, True)
    T1, T2, T3, T4, T5 = 0x5e8a1b00, 0x5e8a2c00, 0x5e8a3d00, 0x5e8a4e00, 0x5e8a5f00
    # (step, action, setup, vanilla result, patched result, patched hop flag after (None: not checked))
    steps = [
        ('home -> mystery', 'release', dict(a=HOME, b=MYST, g=(T1, 2)), 'free', 'free', None),
        ('island built', 'build', {}, 'build', 'build', None),
        ('villager on arrival', 'villager', dict(prev=HOME, a=MYST), 'pick', 'pick', None),
        ('faint reload (same tour)', 'release', dict(a=MYST, b=MYST), 'keep', 'keep', 0),
        ('villager after the faint', 'villager', dict(prev=MYST, a=MYST), 'skip', 'skip', 0),
        ('hop (new tour)', 'release', dict(g=(T2, 3)), 'keep', 'free', 1),
        ('hop island built', 'build', {}, 'build', 'build', 1),
        ('villager after the hop', 'villager', {}, 'skip', 'pick', 0),
        ('faint after the hop', 'release', {}, 'keep', 'keep', 0),
        ('villager after that faint', 'villager', {}, 'skip', 'skip', 0),
        ('hop, same id, new date', 'release', dict(g=(T3, 3)), 'keep', 'free', 1),
        ('its island built', 'build', {}, 'build', 'build', 1),
        ('its villager', 'villager', {}, 'skip', 'pick', 0),
        ('hop to a May Day tour', 'release', dict(g=(T4, MAYDAY_ID)), 'free', 'free', 1),
        ('May Day island built', 'build', {}, 'build', 'build', 1),
        ('May Day reload (same tour)', 'release', {}, 'free', 'free', 0),
        ('May Day island built again', 'build', {}, 'build', 'build', 0),
        ('hop to a tour with no row', 'release', dict(g=(T5, NO_ROW_ID)), 'keep', 'free', 1),
        ('no-row island built', 'build', {}, 'build', 'build', 1),
        ('mystery -> home (flag left set)', 'release', dict(b=HOME), 'free', 'free', 0),
        ('no-row reload after a build', 'release', dict(b=MYST), 'keep', 'keep', 0),
        ('mystery -> home', 'release', dict(b=HOME), 'free', 'free', 0),
        ('home -> home', 'release', dict(a=HOME, b=HOME), 'free', 'free', 0),
        ('kappei -> kappei', 'release', dict(a=KAPPEI, b=KAPPEI), 'keep', 'keep', 0),
        ('kappei -> home', 'release', dict(b=HOME), 'free', 'free', 0),
        ('villager kappei -> kappei', 'villager', dict(prev=KAPPEI, a=KAPPEI), 'skip', 'skip', 0),
        ('villager mystery -> kappei', 'villager', dict(prev=MYST, a=KAPPEI), 'pick', 'pick', 0),
        ('home -> mystery again', 'release', dict(a=HOME, b=MYST, g=(T1, 2)), 'free', 'free', 0),
        ('field flag bit 0 (mystery -> mystery, new tour)', 'release_flag', dict(a=MYST, b=MYST, g=(T2, 5)),
         'clear', 'clear', 0),
    ]
    ok = 0
    for name, action, setup, want_v, want_p, want_flag in steps:
        out = []
        for m in (van, pat):
            if 'g' in setup: m.set_g(*setup['g'])
            m.stages(setup.get('a'), setup.get('b'), setup.get('prev'))
            if action == 'release': out.append(m.release())
            elif action == 'release_flag': out.append(m.release(1))
            elif action == 'build': out.append(m.build())
            else: out.append(m.villager())
        (rv, bv), (rp, bp) = out
        errs = []
        if rv != want_v: errs.append(f'vanilla {rv}, expected {want_v}')
        if rp != want_p: errs.append(f'patched {rp}, expected {want_p}')
        if action == 'villager':
            if bv != bp and rv == rp: errs.append('registers differ from vanilla')
        else:
            errs += [f'vanilla: {b}' for b in bv] + [f'patched: {b}' for b in bp]
        if action == 'build':
            date, tid = pat.state()
            g = struct.unpack('<QH', pat.u.mem_read(pat.g, 10))
            if (date, tid) != g: errs.append(f'state {date:#x}/{tid} is not G {g[0]:#x}/{g[1]}')
        if want_flag is not None and pat.flag() != want_flag: errs.append(f'hop flag {pat.flag()}, expected {want_flag}')
        ok += not errs
        diff = ' (differs from vanilla: a hop)' if want_v != want_p else ''
        print(f'  {"ok  " if not errs else "FAIL"} {name}: {rp}{diff}' + ''.join(f'; {e}' for e in errs))
    total = len(steps)
    unrun = sorted({a for a, _, _ in GAP_CODE} - pat.ran)
    stray = sorted(pat.ran - {a for a, _, _ in GAP_CODE})
    print(f'  gap words run: {len(GAP_CODE) - len(unrun)}/{len(GAP_CODE)}'
          + (f'; never run: {", ".join(f"{a:#x}" for a in unrun)}' if unrun else '')
          + (f'; FAIL ran a gap word that is not ours: {", ".join(f"{a:#x}" for a in stray)}' if stray else ''))
    if van.ran: print(f'  FAIL vanilla ran gap words: {sorted(van.ran)}')
    good = ok == total and not bad and not unrun and not stray and not van.ran
    print(f'trip: {ok}/{total} steps pass; image: {"ok" if not bad else f"{len(bad)} problems"}')
    sys.exit(0 if good else 1)


if __name__ == '__main__':
    main()
