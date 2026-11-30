"""Runs the IPS trampoline in unicorn over a vanilla main 3.0.3 image (offset = address) with the IPS applied.

    py tools/selftest.py work/main-asm/main.bin

Four cases, fruit-power bit (w8 bit 0) x gate byte: no power -> 0x21f7e18 (plain hit) whatever the gate; power + gate
0 -> 0x21f7f34 (vanilla powered break); power + gate 1 -> 0x21f7dac (the tree's dig-up). Only x9 may change. Also
prints the patched words through capstone.

Then the whole pocketable check 0x1a14730, vanilla and patched, over made-up item and kind tables (kind 0xba not
pocketable, the tree's 0x4c pocketable): the five rock item ids answer 1 when patched (0 vanilla); a tree item, a
bush, a crop and the ids beside the rocks' answer as vanilla does, with no register but x9/x10 differing. Last, a
sweep of all 65536 ids through the patched entry. Needs unicorn and capstone; reads the image, writes nothing.
"""
import os, struct, sys
from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm64_const import UC_ARM64_REG_X0, UC_ARM64_REG_X30, UC_ARM64_REG_PC, UC_ARM64_REG_SP
import capstone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build import ips_words, SITE, NO_POWER, DIG_UP, BREAK, GATE, CHECK, ROCK_ITEMS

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
    fails += test_check(whole, words) + sweep_ids(whole, words)
    print('selftest', 'passed' if not fails else f'FAILED ({fails})')
    sys.exit(1 if fails else 0)


if __name__ == '__main__':
    main()
