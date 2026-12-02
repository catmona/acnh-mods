"""Runs the IPS trampoline in unicorn over a vanilla main 3.0.3 image (offset = address) with the IPS applied.

    py tools/selftest.py work/main-asm/main.bin

Four cases, fruit-power bit (w8 bit 0) x gate byte: no power -> 0x21f7e18 (plain hit) whatever the gate; power + gate
0 -> 0x21f7f34 (vanilla powered break); power + gate 1 -> 0x21f7dac (the tree's dig-up). Only x9 may change. Also
prints the patched words through capstone.

Then the whole pocketable check 0x1a14730, vanilla and patched, over made-up item and kind tables (kind 0xba not
pocketable, the tree's 0x4c pocketable): the five rock item ids answer 1 when patched (0 vanilla); a tree item, a
bush, a crop and the ids beside the rocks' answer as vanilla does, with no register but x9/x10 differing. Last, a
sweep of all 65536 ids through the patched entry.

Then Plant (test_hole): the game's own calls to the hole path 0x21b3080, with release 1.1's words and with these. A rock
item must never get into the hole path and must reach the clear-ground path 0x21ad160; 1.1 lets it in. Other items go
into the hole path, with the stack moved as its first word does. All 65536 ids too.

Last, the module's lazy-binding path (test_lazy): the module ELF that build.py leaves (OUT/movable-rocks.elf, so run
build.py first; MR_OUT is honoured) is loaded next to a partial map of main (PLT0 page, the rodata check string, the GOT
page), its relocations applied, every import bound to a stub. Case lazy: the five GetNpadStates GOT slots hold main's
real PLT0 (rtld's lazy state, as the dump has them) with a hook that fails the test if PLT0 runs; mr_init must set each
slot to the module's npad_hook<i> and save the module's own import (not PLT0) as the original; 6 ticks through each
slot must reach only that style's stub, never PLT0, and leave slot and original unchanged. Case bound: slots already
holding a fake wrapper outside main's text are chained as they are (log: 0 unbound). Case zero: slots of 0 count as
unbound. Stubbed: the five npad imports (distinct answers, record args), nnosGetSystemTick (returns 1<<63, so
maybe_tick sees "next tick not due" and returns before tick(); calls are counted), the tick frequency, GetCurrentThread,
svc 0x27 (the debug log, captured); the fs/time imports fail the case if called.
Needs unicorn, capstone and pyelftools; reads the image, writes nothing.
"""
import os, struct, sys
from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_INTR
from elftools.elf.elffile import ELFFile
from unicorn.arm64_const import UC_ARM64_REG_X0, UC_ARM64_REG_X30, UC_ARM64_REG_PC, UC_ARM64_REG_SP
import capstone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build import ips_words, FINGERPRINTS, SITE, NO_POWER, DIG_UP, BREAK, GATE, CHECK, HOLE, ROCK_ITEMS, OUT, ROOT, hole_words

LO, HI = 0x21f0000, 0x2200000     # the code around the site and the gaps
MAIN = 0x8000000                  # where the image is mapped (any page-aligned base; the branches are relative)


POCKET_COL = 0x49129b27
HEAP, STACK, RET = 0x20000000, 0x30000000, 0x40000000


def check_run(img, words, item, kind):
    """w0 and x0-x28, x30 after 0x1a14730 for one item, over mock tables in the layout the function reads."""
    u = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    u.mem_map(MAIN, 0x6000000)                    # main with its bss
    lo, hi = 0x1a00000, 0x1a20000                 # the check and its gaps
    u.mem_write(MAIN + lo, img[lo:hi])
    for off, w in words:
        if lo <= off < hi:
            u.mem_write(MAIN + off, struct.pack('<I', w))
    for a in (HEAP, STACK, RET):
        u.mem_map(a, 0x20000)
    q = lambda a, *v: u.mem_write(a, struct.pack(f'<{len(v)}Q', *v))
    d = lambda a, *v: u.mem_write(a, struct.pack(f'<{len(v)}I', *v))
    obj, iph, kinds_at, kc, ik, rows, ikh = (HEAP + k * 0x4000 for k in range(7))
    # ItemParam: header {count, row length, fields u16, flag}, one field, then the item's row at index 3.
    d(iph, 8, 0x40, 1, 0)
    row = iph + 0xc + 8 + 3 * 0x40
    d(row, row - iph)                             # a loaded row starts with the distance back to its header
    u.mem_write(obj + 8, struct.pack('<H', item))
    q(obj + 0x10, row)
    d(kc, 8); q(kc + 8, kinds_at); u.mem_write(kinds_at + 3 * 2, struct.pack('<H', kind))
    # ItemKind: list form, a row pointer per kind; the column sits at offset 48 of a row.
    d(ik + 0x1c0, 0xbd); d(ik + 0x1b0, 0xbd); q(ik + 0x1b8, rows)
    d(ikh, 0xbd, 0x40, 1); d(ikh + 0xc, POCKET_COL, 48)
    kr = ikh + 0xc + 8 + 0x40 * kind
    q(rows + 8 * kind, kr); d(kr, kr - ikh)
    u.mem_write(kr + 48, bytes([1 if kind == 0x4c else 0]))
    # main's pointers (GOT slots) and the function's cached column offset
    q(MAIN + 0x4ac00c8, kc); q(MAIN + 0x522a778, ik)
    q(MAIN + 0x4abfeb0, HEAP + 0x1c000); q(MAIN + 0x4abfeb8, HEAP + 0x1d000)
    regs = [UC_ARM64_REG_X0 + i for i in range(29)] + [UC_ARM64_REG_X30]
    for n, r in enumerate(regs):
        u.reg_write(r, 0x1111111100000000 | n << 8)
    u.reg_write(UC_ARM64_REG_X0, obj)
    u.reg_write(UC_ARM64_REG_SP, STACK + 0x10000)
    u.reg_write(UC_ARM64_REG_X30, RET)
    u.emu_start(MAIN + CHECK, RET, count=2000)
    assert u.reg_read(UC_ARM64_REG_PC) == RET, f'item {item}: did not return'
    assert u.reg_read(UC_ARM64_REG_SP) == STACK + 0x10000
    return u.reg_read(UC_ARM64_REG_X0) & 1, [u.reg_read(r) for r in regs]


def test_check(img, words):
    others = [(2799, 0x4c), (1180, 0xba), (1151, 0xba)] + [(i, 0xba) for i in (0, 1141, 1143, 1145, 1148, 14135, 14137)]
    fails = 0
    for item, kind, rock in [(i, 0xba, True) for i in ROCK_ITEMS] + [(i, k, False) for i, k in others]:
        v, vr = check_run(img, [], item, kind)
        p, pr = check_run(img, words, item, kind)
        # x19-x28 are callee-saved: a rock's early return must leave them as they were.
        changed = [n for n in range(19, 29) if pr[n] != 0x1111111100000000 | n << 8]
        if rock:
            ok = v == 0 and p == 1 and not changed
        else:
            changed = [n for n, (a, b_) in enumerate(zip(vr, pr)) if a != b_ and n not in (9, 10)]
            ok = v == (kind == 0x4c) and p == v and not changed
        fails += not ok
        print(f'item {item:5} kind {kind:#x}: vanilla {v}, patched {p}: {"ok" if ok else f"FAIL (x{changed})"}')
    return fails


def sweep_ids(img, words):
    """All 65536 item ids from the check's first word: exactly the rock ids return 1; every other id reaches the
    second instruction with x8 loaded as vanilla's first word loads it."""
    u = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    lo, hi = 0x1a00000, 0x1a20000
    u.mem_map(MAIN + lo, hi - lo)
    u.mem_write(MAIN + lo, img[lo:hi])
    for off, w in words:
        if lo <= off < hi:
            u.mem_write(MAIN + off, struct.pack('<I', w))
    u.mem_map(HEAP, 0x1000); u.mem_map(RET, 0x1000)
    u.mem_write(HEAP + 0x10, struct.pack('<Q', 0xabcdef00))
    stop = []

    def hook(uc, addr, size, _):
        if addr in (MAIN + CHECK + 4, RET):
            stop.append(addr); uc.emu_stop()
    u.hook_add(UC_HOOK_CODE, hook)
    yes, bad = [], []
    for item in range(0x10000):
        u.mem_write(HEAP + 8, struct.pack('<H', item))
        u.reg_write(UC_ARM64_REG_X0, HEAP); u.reg_write(UC_ARM64_REG_X0 + 8, 0); u.reg_write(UC_ARM64_REG_X30, RET)
        stop.clear()
        u.emu_start(MAIN + CHECK, MAIN + hi, count=40)
        if stop and stop[0] == RET and u.reg_read(UC_ARM64_REG_X0) == 1:
            yes.append(item)
        elif not (stop and u.reg_read(UC_ARM64_REG_X0) == HEAP and u.reg_read(UC_ARM64_REG_X0 + 8) == 0xabcdef00):
            bad.append(item)
    ok = sorted(yes) == sorted(ROCK_ITEMS) and not bad
    print(f'all 65536 ids: answer 1 early for {sorted(yes)}, {len(bad)} wrong: {"ok" if ok else "FAIL"}')
    return not ok


HOLE_CALLS = (0x21b2640, 0x21b266c, 0x21b26e8)   # Plant's calls to the hole path
CLEAR = 0x21ad160                                # planting on clear ground


def test_hole(img, words):
    old = [w for w in words if w not in hole_words()]
    lo, hi = 0x21a0000, 0x21d0000
    player, item_at, sp = HEAP + 0x8000, HEAP + 0x4000, STACK + 0x10000

    def run(ws):
        u = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
        u.mem_map(MAIN + lo, hi - lo)
        u.mem_write(MAIN + lo, img[lo:hi])
        for off, w in ws:
            if lo <= off < hi:
                u.mem_write(MAIN + off, struct.pack('<I', w))
        u.mem_map(HEAP, 0x20000); u.mem_map(STACK, 0x20000); u.mem_map(RET, 0x1000)
        u.mem_map(MAIN + 0x241b000, 0x1000)
        for f in (0x241b3b0, 0x241bdc4):         # the player's position and facing: any non-null pointer (ret)
            u.mem_write(MAIN + f, struct.pack('<I', 0xd65f03c0))
        end = []

        def hook(uc, addr, size, _):
            if addr - MAIN in (HOLE + 4, CLEAR):
                end.append(addr - MAIN); uc.emu_stop()
        u.hook_add(UC_HOOK_CODE, hook)

        def go(pc, item):
            for n in range(31):
                u.reg_write(UC_ARM64_REG_X30 if n == 30 else UC_ARM64_REG_X0 + n, player)
            # x20 the item, x21 the player, w23 "try a hole first", as the dispatcher 0x21b2214 holds them at its calls
            u.reg_write(UC_ARM64_REG_X0 + 1, item_at); u.reg_write(UC_ARM64_REG_X0 + 20, item_at)
            u.reg_write(UC_ARM64_REG_X0 + 23, 1); u.reg_write(UC_ARM64_REG_X30, RET)
            u.mem_write(item_at, struct.pack('<H', item))
            u.reg_write(UC_ARM64_REG_SP, sp)
            end.clear()
            try:
                u.emu_start(MAIN + pc, RET, count=200)
            except Exception as e:
                print(f'  {pc:#x} item {item}: {e} at {u.reg_read(UC_ARM64_REG_PC) - MAIN:#x}')
            return (end[0] if end else None, u.reg_read(UC_ARM64_REG_X0), u.reg_read(UC_ARM64_REG_X0 + 1),
                    u.reg_read(UC_ARM64_REG_SP))
        return go
    fails = 0
    for name, ws, want in (('1.1', old, HOLE + 4), ('now', words, CLEAR)):
        go = run(ws)
        for call in HOLE_CALLS:
            ends = {go(call, i)[0] for i in ROCK_ITEMS}
            ok = ends == {want} and go(call, 2799)[0] == HOLE + 4
            fails += not ok
            print(f'plant call {call:#x}, {name}: rocks reach {sorted(hex(e or 0) for e in ends)}, want {want:#x}; '
                  f'a tree item goes into the hole path: {"ok" if ok else "FAIL"}')
    go, out, bad = run(words), [], []
    for item in range(0x10000):                  # from the hole path's first word
        at, x0, x1, s = go(HOLE, item)
        if at is None and x0 == 0 and s == sp:
            out.append(item)
        elif (at, x0, x1, s) != (HOLE + 4, player, item_at, sp - 0x180):
            bad.append(item)
    ok = sorted(out) == sorted(ROCK_ITEMS) and not bad
    print(f'all 65536 ids: kept out of holes {sorted(out)}, {len(bad)} wrong: {"ok" if ok else "FAIL"}')
    return fails + (not ok)


NPAD_STYLES = ('JoyDual', 'FullKey', 'JoyLeft', 'JoyRight', 'Handheld')
PLT_STUB = 0x3f05550              # main's PLT stub for the FullKey GetNpadStates (reads GOT_NPAD0 + 8)
TICK_STUBS = ('nnosGetSystemTick', 'nnosGetSystemTickFrequency', '_ZN2nn2os16GetCurrentThreadEv')


def mr_consts():
    """OFF_EXPORT, OFF_CHECKSTR, MAIN_TEXT_END, GOT_NPAD0 as src/mr.c defines them."""
    import re
    src = open(os.path.join(ROOT, 'src', 'mr.c')).read()
    return {n: int(re.search(rf'#define {n}\s+(0x[0-9a-f]+)', src).group(1), 16)
            for n in ('OFF_EXPORT', 'OFF_CHECKSTR', 'MAIN_TEXT_END', 'GOT_NPAD0')}


def find_plt0(img):
    """Main's PLT0: the stp x16,x30,[sp,#-16]! (0xa9bf7bf0) 0x20 bytes before the run of 16-byte stubs holding PLT_STUB."""
    md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)
    p = PLT_STUB
    while [i.mnemonic for i in md.disasm(img[p - 16:p], p - 16)] == ['adrp', 'ldr', 'add', 'br']:
        p -= 16
    p -= 0x20
    assert struct.unpack_from('<I', img, p)[0] == 0xa9bf7bf0, f'no PLT0 at {p:#x}'
    return p


def movz(v, sh=0):
    return 0xd2800000 | (sh // 16 << 21) | (v << 5)


def lazy_case(img, elf, k, plt0, slots_init, name, corrupt=None):
    """One run of mr_init over the slot values slots_init(PLT0 address, fake wrapper addresses), then the ticks.
    corrupt: a main offset whose byte is changed first (a game update or another mod's patch): mr_init must stay off."""
    base, mod, stubs, fake = 0x80000000, 0x10000000, 0x50000000, 0x60000000
    u = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    for a, n in ((mod, 0x10000), (stubs, 0x1000), (fake, 0x1000), (STACK, 0x20000), (RET, 0x1000)):
        u.mem_map(a, n)
    # main: only the pages mr_init touches: PLT0's page with the real code, the check string's page, the GOT's page,
    # the pages of the code it fingerprints (real bytes)
    pages = {plt0 & ~0xfff, k['OFF_CHECKSTR'] & ~0xfff, k['GOT_NPAD0'] & ~0xfff}
    code_pages = {(o + d) & ~0xfff for o, _ in FINGERPRINTS for d in (0, 19)}
    for off in sorted(pages | code_pages):
        u.mem_map(base + off, 0x1000)
    for off in sorted(code_pages | {plt0 & ~0xfff}):
        u.mem_write(base + off, img[off:off + 0x1000])
    u.mem_write(base + k['OFF_CHECKSTR'], img[k['OFF_CHECKSTR']:k['OFF_CHECKSTR'] + 17])
    if corrupt is not None:
        u.mem_write(base + corrupt, bytes([img[corrupt] ^ 0xff]))
    for seg in elf.iter_segments():                       # the module, then its relocations
        if seg['p_type'] == 'PT_LOAD':
            u.mem_write(mod + seg['p_vaddr'], seg.data())
    imports = {}
    for sec in elf.iter_sections():
        if sec['sh_type'] == 'SHT_RELA':
            for r in sec.iter_relocations():
                if r['r_info_type'] == 1027:                          # R_AARCH64_RELATIVE
                    u.mem_write(mod + r['r_offset'], struct.pack('<Q', mod + r['r_addend']))
                else:                                                 # ABS64 257, GLOB_DAT 1025, JUMP_SLOT 1026
                    nm = elf.get_section(sec['sh_link']).get_symbol(r['r_info_sym']).name
                    imports.setdefault(nm, []).append((r['r_offset'], r['r_addend']))
    npad = [next(x for x in imports if x.startswith('_ZN2nn3hid13GetNpadStates') and st in x) for st in NPAD_STYLES]
    assert len(set(npad)) == 5, npad
    where = {}
    for n, nm in enumerate(sorted(imports)):
        a = stubs + 0x10 * n
        where[nm] = a
        if nm in npad: w = [movz(0x1000 + npad.index(nm))]              # the style's answer
        elif nm == 'nnosGetSystemTick': w = [movz(0x8000, 48)]          # (s64)(now - next) < 0: maybe_tick returns early
        elif nm == 'nnosGetSystemTickFrequency': w = [movz(0x4b00), 0xf2a00240]   # 19200000
        else: w = [movz(0x77)]                                          # GetCurrentThread; fs/time fail if called
        u.mem_write(a, b''.join(struct.pack('<I', x) for x in w + [0xd65f03c0]))
    for nm, rs in imports.items():
        a = base + k['OFF_EXPORT'] if nm == 'nndetailRoGetRoDataStart' else where[nm]
        for off, add in rs:
            u.mem_write(mod + off, struct.pack('<Q', a + add))
    fake_at = [fake + 0x10 * i for i in range(5)]
    for i, a in enumerate(fake_at):                                     # a mod's wrapper: returns 0x2000 + i
        u.mem_write(a, struct.pack('<II', movz(0x2000 + i), 0xd65f03c0))
    got = base + k['GOT_NPAD0']
    init = slots_init(base + plt0, fake_at)
    u.mem_write(got, struct.pack('<5Q', *init))
    sym = {s.name: s['st_value'] + (mod if s['st_shndx'] != 'SHN_UNDEF' else 0)
           for s in elf.get_section_by_name('.symtab').iter_symbols()}
    calls, log, bad, ran_plt0, ran_fake = [], [], [], [], []
    stub_at = {a: nm for nm, a in where.items()}

    def on_stub(uc, addr, size, _):
        nm = stub_at.get(addr)
        if nm is None: return                                           # mid-stub word
        calls.append((nm, [uc.reg_read(UC_ARM64_REG_X0 + i) for i in range(3)]))
        if nm not in npad and nm not in TICK_STUBS: bad.append(nm)
    u.hook_add(UC_HOOK_CODE, on_stub, stubs, stubs + 0xfff)
    u.hook_add(UC_HOOK_CODE, lambda uc, a, s, _: ran_plt0.append(a) if base + plt0 <= a < base + plt0 + 0x20 else None, base + plt0, base + plt0 + 0x1f)
    u.hook_add(UC_HOOK_CODE, lambda uc, a, s, _: ran_fake.append(a) if fake <= a < fake + 0x50 else None, fake, fake + 0x4f)
    u.hook_add(UC_HOOK_INTR, lambda uc, n, _: log.append(bytes(uc.mem_read(
        uc.reg_read(UC_ARM64_REG_X0), uc.reg_read(UC_ARM64_REG_X0 + 1))).decode()))

    def call(addr, *args):
        for i in range(29): u.reg_write(UC_ARM64_REG_X0 + i, 0)
        for i, a in enumerate(args): u.reg_write(UC_ARM64_REG_X0 + i, a)
        u.reg_write(UC_ARM64_REG_SP, STACK + 0x10000)
        u.reg_write(UC_ARM64_REG_X30, RET)
        u.emu_start(addr, RET, count=5000)
        assert u.reg_read(UC_ARM64_REG_PC) == RET, f'{name}: {addr:#x} did not return'
        return u.reg_read(UC_ARM64_REG_X0)

    call(sym['mr_init'])
    fails = 0

    def chk(what, ok):
        nonlocal fails
        fails += not ok
        print(f'  {what}: {"ok" if ok else "FAIL"}')
    if corrupt is not None:
        print(f'{name}: main+{corrupt:#x} changed')
        chk('mr_init stays off: slots untouched, "game code not as expected" logged',
            list(struct.unpack('<5Q', bytes(u.mem_read(got, 40)))) == init
            and any(f'game code not as expected at main+{corrupt - 16:#x}' in l for l in log))
        return fails
    rd = lambda a: list(struct.unpack('<5Q', bytes(u.mem_read(a, 40))))
    hooks = [sym[f'npad_hook{i}'] for i in range(5)]
    slots = lambda: rd(got)
    orig = lambda: rd(sym['g_npad_orig_n'])
    imp = name != 'bound'                                               # the originals are the module's own imports
    wantorig = [where[nm] for nm in npad] if imp else fake_at
    unb = 5 if imp else 0
    print(f'{name}: slots before {[hex(x - base) if x >= base else hex(x) for x in init]} (main offsets; PLT0 {plt0:#x})')
    chk('mr_init: each slot now holds its npad_hook<i>', slots() == hooks)
    chk('g_npad_orig_n[i] = ' + ('the module import of that style' if imp else 'the bound value, chained as it is'),
        orig() == wantorig)
    chk('no original is PLT0', all(o != base + plt0 for o in orig()))
    chk(f'log: npad slots unbound {unb} of 5', any(f'npad slots unbound {unb:#x} of 0x5' in l for l in log))
    before = orig()
    calls.clear()
    results_ok = True
    exp = []
    for rnd in range(6):
        for i in range(5):
            args = [0xaa00 + i, rnd, 0xbb00 + i]
            r = call(slots()[i], *args)
            results_ok &= r == (0x1000 + i if imp else 0x2000 + i)
            exp += ([(npad[i], args)] if imp else []) + [('nnosGetSystemTick', None)]
    names_ok = [n for n, _ in calls] == [n for n, _ in exp]
    args_ok = all(a == e for (n, a), (_, e) in zip(calls, exp) if e)
    chk('6 ticks x 5 slots: each call reached its own original (x0..x2 kept, result passed back), then the tick stub, '
        'nothing else' if imp else '6 ticks x 5 slots: each call ran the fake wrapper (result passed back), then the '
        'tick stub, no import stub', results_ok and names_ok and args_ok and not bad)
    chk('slots still hold the hooks, g_npad_orig_n unchanged', slots() == hooks and orig() == before)
    chk('PLT0 never executed', not ran_plt0)
    if not imp: chk('the fake wrapper ran 30 times (2 instructions each)', len(ran_fake) == 60)
    return fails


def test_lazy(img):
    elf_path = os.path.join(OUT, 'movable-rocks.elf')
    if not os.path.exists(elf_path):
        print(f'FAIL: {elf_path} missing: run tools/build.py first')
        return 1
    elf = ELFFile(open(elf_path, 'rb'))
    k = mr_consts()
    plt0 = find_plt0(img)
    gots = struct.unpack_from('<5Q', img, k['GOT_NPAD0'])
    print(f'lazy binding (module {elf_path}): main PLT0 {plt0:#x}, the dump holds {[hex(x) for x in gots]} in the five slots')
    fails = 0
    if set(gots) != {plt0}:
        print('FAIL: the five npad GOT slots of the dump are not all PLT0')
        fails += 1
    fails += lazy_case(img, elf, k, plt0, lambda p, f: [p] * 5, 'lazy')
    fails += lazy_case(img, elf, k, plt0, lambda p, f: list(f), 'bound')
    fails += lazy_case(img, elf, k, plt0, lambda p, f: [0] * 5, 'zero')
    for off, _ in FINGERPRINTS:
        fails += lazy_case(img, elf, k, plt0, lambda p, f: [p] * 5, 'update guard', corrupt=off + 16)
    return fails


def main():
    img = open(sys.argv[1], 'rb')
    img.seek(LO)
    code = bytearray(img.read(HI - LO))
    words = ips_words()
    for off, w in words:
        if not LO <= off < HI:
            continue
        struct.pack_into('<I', code, off - LO, w)
    md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)
    for off, w in words:
        i = next(md.disasm(struct.pack('<I', w), MAIN + off))
        print(f'  {off:#x}: {w:08x}  {i.mnemonic} {i.op_str.replace(hex(MAIN), "main")}')
    ends = {NO_POWER: 'plain hit', BREAK: 'powered break', DIG_UP: 'dig-up'}
    want = {(0, 0): NO_POWER, (0, 1): NO_POWER, (1, 0): BREAK, (1, 1): DIG_UP}
    regs = [UC_ARM64_REG_X0 + i for i in range(29)]
    fails = 0
    for (power, gate), expect in want.items():
        u = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
        u.mem_map(MAIN + LO, HI - LO)
        u.mem_write(MAIN + LO, bytes(code))
        u.mem_map(MAIN + (GATE & ~0xfff), 0x1000)
        u.mem_write(MAIN + GATE, bytes([gate]))
        for n, r in enumerate(regs):
            u.reg_write(r, 0x1111111100000000 | n << 8 | 0x2)   # bit 0 clear in all but w8
        u.reg_write(UC_ARM64_REG_X0 + 8, 0xa0 | power)
        before = [u.reg_read(r) for r in regs]
        stop = []

        def hook(uc, addr, size, _):
            if addr - MAIN in ends:
                stop.append(addr - MAIN); uc.emu_stop()
        u.hook_add(UC_HOOK_CODE, hook)
        u.emu_start(MAIN + SITE, MAIN + HI, count=20)
        after = [u.reg_read(r) for r in regs]
        changed = [f'x{n}' for n, (a, b_) in enumerate(zip(before, after)) if a != b_]
        end = stop[0] if stop else u.reg_read(UC_ARM64_REG_PC) - MAIN
        ok = end == expect and set(changed) <= {'x9'}
        fails += not ok
        print(f'power {power} gate {gate}: ends {end:#x} ({ends.get(end, "?")}), changed {changed or "none"}: '
              f'{"ok" if ok else f"FAIL, want {expect:#x}"}')
    img.seek(0)
    whole = img.read()
    fails += test_check(whole, words) + sweep_ids(whole, words) + test_hole(whole, words) + test_lazy(whole)
    print('selftest', 'passed' if not fails else f'FAILED ({fails})')
    sys.exit(1 if fails else 0)


if __name__ == '__main__':
    main()
