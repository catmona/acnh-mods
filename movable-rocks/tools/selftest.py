"""Runs the IPS trampoline in unicorn over a vanilla main 3.0.3 image (offset = address) with the IPS applied.

    py tools/selftest.py work/main-asm/main.bin

Four cases, fruit-power bit (w8 bit 0) x gate byte: no power -> 0x21f7e18 (plain hit) whatever the gate; power + gate
0 -> 0x21f7f34 (vanilla powered break); power + gate 1 -> 0x21f7dac (the tree's dig-up). Only x9 may change. Also
prints the patched words through capstone. Needs unicorn and capstone; reads the image, writes nothing.
"""
import os, struct, sys
from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm64_const import UC_ARM64_REG_X0, UC_ARM64_REG_PC
import capstone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build import ips_words, SITE, NO_POWER, DIG_UP, BREAK, GATE

LO, HI = 0x21f0000, 0x2200000     # the code around the site and the gaps
MAIN = 0x8000000                  # where the image is mapped (any page-aligned base; the branches are relative)


def main():
    img = open(sys.argv[1], 'rb')
    img.seek(LO)
    code = bytearray(img.read(HI - LO))
    words = ips_words()
    for off, w in words:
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
    print('selftest', 'passed' if not fails else f'FAILED ({fails})')
    sys.exit(1 if fails else 0)


if __name__ == '__main__':
    main()
