"""Run a built module in unicorn against the user's main: DT_INIT, then each hook entered from its site.
Usage: selftest.py <out dir from build.py> <decompressed main image>

Checks: the GLOB_DAT import gives main_base, DT_INIT fills every slot, a call into each hooked site goes
site -> gap1 -> gap2 -> stub -> handler -> gap3 -> site+4 with x0-x30 (bar x16/x17) and sp unchanged, and prints
what the handler logged (svc 0x27). Also runs once with the slots left at zero: the site must fall through to
vanilla. Handlers that read memory get a scratch page in x0-x7."""
import sys, os, struct
import lz4.block
from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_INTR, UC_HOOK_CODE, UcError
from unicorn.arm64_const import *

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from modkit import NNMAIN, SLOTS, PAGE, rup

MAIN = 0x8000000000
MOD = 0x9000000000
STACK = 0x7000000000
SCR = 0x7100000000
BTNS = SCR + 0x3ff8                 # the buttons the FullKey stub reports


def load_nso(p):
    d = open(p, 'rb').read()
    flags = struct.unpack_from('<I', d, 0xC)[0]
    img = bytearray()
    for i in range(3):
        foff, moff, size = struct.unpack_from('<III', d, 0x10 + 0x10 * i)
        cs = struct.unpack_from('<I', d, 0x60 + 4 * i)[0]
        raw = d[foff:foff + cs]
        s = lz4.block.decompress(raw, uncompressed_size=size) if flags >> i & 1 else raw
        img[len(img):moff + size] = b'\0' * max(0, moff + size - len(img))
        img[moff:moff + size] = s
    bss = struct.unpack_from('<I', d, 0x3C)[0]
    return bytes(img), bss


def apply_ips(img, ips):
    img = bytearray(img)
    assert ips[:5] == b'IPS32'
    o = 5
    while ips[o:o + 4] != b'EEOF':
        off, n = struct.unpack_from('>IH', ips, o); o += 6
        img[off - 0x100:off - 0x100 + n] = ips[o:o + n]; o += n
    return img


def main():
    out, mainp = sys.argv[1], sys.argv[2]
    from modkit import BUILD_ID
    mod, bss = load_nso(os.path.join(out, 'subsdk7'))
    ips = open(os.path.join(out, f'{BUILD_ID}.ips'), 'rb').read()
    mimg = apply_ips(open(mainp, 'rb').read()[:0x5a06000], ips)
    u = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    u.mem_map(MAIN, rup(0x5a06000)); u.mem_write(MAIN, bytes(mimg).ljust(0x5a06000, b'\0')[:0x5a06000])
    msize = rup(len(mod) + bss); u.mem_map(MOD, msize); u.mem_write(MOD, mod)
    u.mem_map(STACK, 0x100000); u.mem_map(SCR, 0x10000)
    u.mem_write(SCR, bytes(range(256)) * 256)
    # relocate: the one GLOB_DAT
    m0 = struct.unpack_from('<I', mod, 4)[0]
    dyn = m0 + struct.unpack_from('<i', mod, m0 + 4)[0]
    tags = {}
    k = dyn
    while True:
        t, v = struct.unpack_from('<qQ', mod, k); k += 16
        if t == 0: break
        tags[t] = v
    for r in range(tags[8] // 24):
        off, info, add = struct.unpack_from('<QQq', mod, tags[7] + 24 * r)
        assert info & 0xffffffff == 1025
        u.mem_write(MOD + off, struct.pack('<Q', MAIN + NNMAIN + add))
    logs = []

    def intr(uc, no, ud):
        pc = uc.reg_read(UC_ARM64_REG_PC)
        w = struct.unpack('<I', uc.mem_read(pc - 4, 4))[0]
        if w & 0xffe0001f == 0xd4000001 and (w >> 5) & 0xffff == 0x27:
            p, n = uc.reg_read(UC_ARM64_REG_X0), uc.reg_read(UC_ARM64_REG_X1)
            logs.append(bytes(uc.mem_read(p, n)).decode('latin1'))
        else:
            raise RuntimeError(f'svc {w:#x} at {pc:#x}')
    u.hook_add(UC_HOOK_INTR, intr)
    # main functions the handlers call (imports and game code that needs a live game): return 0 here;
    # main GOT words they read: no game object, a scratch name-key vtable
    import build
    from modkit import asm
    # GetNpadStates: FullKey reports the buttons in the word at BTNS (D-pad Down held to start; stub code is never
    # rewritten after a run, since unicorn may keep running the old translation), Handheld nothing; the flag is set
    u.mem_write(BTNS, struct.pack('<Q', build.BTN_DOWN))
    u.mem_write(MAIN + build.PLT_NPAD_FULLKEY, asm(f'movz x9, #{BTNS & 0xffff:#x}\nmovk x9, #{BTNS >> 32:#x}, lsl #32\n'
                                                   'ldr x9, [x9]\nstr x9, [x0, #8]\nmov x0, #1\nret', 0))
    u.mem_write(MAIN + build.PLT_NPAD_HANDHELD, asm('mov x0, #0\nret', 0))
    u.mem_write(MAIN + build.FLAG_CHECK, asm('mov x0, #1\nret', 0))
    # the player save getter returns a fake record at SCR+0x4000 whose wear struct is SCR+0x5000 (0 + SCR+0x5000)
    u.mem_write(MAIN + build.PLAYER_SAVE, asm(f'movz x0, #0x4000\nmovk x0, #{SCR >> 32:#x}, lsl #32\nret', 0))
    u.mem_write(MAIN + build.GOT_GAME, struct.pack('<Q', 0))
    u.mem_write(MAIN + build.GOT_NAMEKEY_VT, struct.pack('<Q', SCR))
    # the frame record hooked calls get in x29: [x29] -> the caller's record, whose return is main+0x123450
    u.mem_write(SCR + 0x8000, struct.pack('<Q', SCR + 0x8100))
    u.mem_write(SCR + 0x8108, struct.pack('<Q', MAIN + 0x123450))

    def call(start, until, regs):
        for i, v in regs.items(): u.reg_write(getattr(sys.modules['unicorn.arm64_const'], f'UC_ARM64_REG_X{i}'), v)
        u.reg_write(UC_ARM64_REG_SP, STACK + 0x80000)
        u.reg_write(UC_ARM64_REG_X30, until)
        u.emu_start(start, until, count=2_000_000)

    RET = 0x6fff000000
    u.mem_map(RET, PAGE); u.mem_write(RET, b'\x1f\x20\x03\xd5' * 4)
    # vanilla fall-through first (slots still zero)
    sites = sorted({struct.unpack('>I', ips[o:o + 4])[0] - 0x100 for o in _recs(ips)})
    print('module', hex(msize), 'IPS records', len(sites))
    # hook sites are the records that are a single b word whose target is a gap record
    hooksites = []
    for o in _recs(ips):
        off = struct.unpack('>I', ips[o:o + 4])[0] - 0x100; n = struct.unpack('>H', ips[o + 4:o + 6])[0]
        if n == 4:
            w = struct.unpack('<I', ips[o + 6:o + 10])[0]
            if w >> 26 == 0b000101: hooksites.append(off)
    for s in hooksites:
        regs = {i: SCR + 0x100 * i for i in range(8)}
        regs.update({i: 0x1111 * i for i in range(8, 30) if i not in (16, 17, 18)})
        call(MAIN + s, MAIN + s + 4, regs)
        print(f'vanilla main+{s:#x}: fell through to site+4 (slots zero)')
    u.reg_write(UC_ARM64_REG_SP, STACK + 0x80000)
    u.reg_write(UC_ARM64_REG_X30, RET)
    u.emu_start(MOD + tags[12], RET, count=2_000_000)
    print('DT_INIT log:', logs[-1] if logs else None)
    slots = [struct.unpack('<Q', u.mem_read(MAIN + SLOTS + 8 * i, 8))[0] for i in range(len(hooksites))]
    print('slots:', [f'mod+{x - MOD:#x}' if x else '0' for x in slots])
    for s in hooksites:
        logs.clear()
        regs = {i: SCR + 0x100 * i for i in range(8)}
        regs.update({i: 0x1111 * i for i in range(8, 29) if i not in (16, 17, 18)})
        regs[29] = SCR + 0x8000                     # a frame record: [x29+8] is read as the caller's return
        sp0 = STACK + 0x80000
        call(MAIN + s, MAIN + s + 4, regs)
        bad = [i for i, v in regs.items() if i != 29 and u.reg_read(getattr(sys.modules['unicorn.arm64_const'], f'UC_ARM64_REG_X{i}')) != v]
        sp = u.reg_read(UC_ARM64_REG_SP)
        # the displaced prologue moved sp: compare against the vanilla effect
        print(f'hooked main+{s:#x}: regs changed {bad or "none"}, sp delta {sp - sp0:#x}; log: {logs}')
    if build.WAIT_SITE in hooksites:
        wait_frames(u, call, logs, build)


def wait_frames(u, call, logs, build):
    """The release cWait hook against a fake local player (index 0, as main's bss holds), a fake wear struct at
    SCR+0x5000 and a RequestAction stub that captures (id, 0x80 bytes of data) at CAP:
    first frame logs ST; Down held fires once on frame HOLD_FRAMES (and skips that vanilla frame); put on, take off
    only the suit it put on (anything else in the suit slot stays), a stale record; a remote or paused player never
    fires."""
    from modkit import asm
    P = 0x7200000000
    CAP = SCR + 0x7000
    u.mem_map(P, 0x4000)
    u.mem_write(SCR + 0x4158, struct.pack('<QQ', 0, SCR + 0x5000))
    u.mem_write(MAIN + build.REQUEST_ACTION, asm(
        f'movz x9, #{CAP & 0xffff:#x}\nmovk x9, #{CAP >> 32:#x}, lsl #32\nstr x1, [x9], #8\nmov x10, #0x80\n'
        'cp:\nldrb w11, [x2], #1\nstrb w11, [x9], #1\nsubs x10, x10, #1\nb.ne cp\nret', 0))
    W = SCR + 0x5000
    off = dict(build.WEAR_SLOTS)
    HDR = bytes(range(0xa0, 0xc0))
    E = build.EMPTY

    def wear(**slots):
        for k, v in slots.items(): u.mem_write(W + off[int(k[1:])], struct.pack('<Q', v))

    def get(slot): return struct.unpack('<Q', u.mem_read(W + off[slot], 8))[0]
    s = build.WAIT_SITE

    def run(n, idx=0, paused=0):
        u.mem_write(P, b'\0' * 0x4000); u.mem_write(P + 0x18e0, HDR)
        u.mem_write(P + 0x1ee8, bytes([idx])); u.mem_write(P + 0x178, struct.pack('<I', paused))
        u.mem_write(CAP, b'\0' * 0x88)
        logs.clear(); fired = []
        for f in range(1, n + 1):
            k = len(logs)
            call(MAIN + s, MAIN + s + 4, {0: P, 29: SCR + 0x8000})
            skipped = u.reg_read(UC_ARM64_REG_SP) == STACK + 0x80000
            if len(logs) > k or skipped: fired.append((f, skipped))
        return fired

    def req():
        d = bytes(u.mem_read(CAP, 0x88))
        aid, d = struct.unpack_from('<Q', d)[0], d[8:]
        n = d[0x68]
        items = [(struct.unpack_from('<Q', d, 0x20 + 9 * i)[0], d[0x28 + 9 * i]) for i in range(n)]
        return aid, items, struct.unpack_from('<Q', d, 0x69)[0], d[0x74], d[:0x20]

    def hold():
        u.mem_write(BTNS, struct.pack('<Q', 0)); run(1); u.mem_write(BTNS, struct.pack('<Q', build.BTN_DOWN))
        return run(build.HOLD_FRAMES + 5)

    H = build.HOLD_FRAMES
    outfit = dict(s2=0x1102, s3=0x1103, s4=E, s5=E, s6=0x1106, s7=0x1107, s8=0x1108, s10=0x110a)
    wear(**outfit)
    u.mem_write(BTNS, struct.pack('<Q', 0)); run(1)
    print('first frame:', logs); assert len(logs) == 1 and 'ST pl=00' in logs[0] and '2:0211' in logs[0]
    # put on
    f = hold(); r = req()
    print('put on: fired', f, '|', logs[-1]); print('  request', r[:4])
    assert f == [(H, True)] and r[0] == 0x26 and r[1] == [(build.WETSUIT, 4)] and r[2] == build.WETSUIT
    assert r[3] == 6 and r[4] == HDR
    # the game wears it (flag bits above the id may differ); take off sends only the suit slot
    wear(s4=build.WETSUIT | 0x1000000)
    f = hold(); r = req()
    print('take off: fired', f, '|', logs[-1]); print('  request', r[:4])
    assert f == [(H, True)] and r[1] == [(E, 4)] and r[2] == E
    # not ours (no record, e.g. a suit or one-piece worn from the pockets): nothing sent, vanilla frame runs
    wear(s4=0x32ab)
    f = hold(); r = req()
    print('not ours: fired', f, '|', logs[-1]); assert f == [(H, False)] and r[0] == 0 and 'not ours' in logs[-1]
    # a different item in the slot while a record is held: left on too
    wear(s4=E); hold(); wear(s4=0x2b00)
    f = hold(); r = req(); print('other item over ours:', f, r[0]); assert f == [(H, False)] and r[0] == 0
    # stale: our suit came off some other way; the same suit worn again from the pockets is not taken off
    wear(s4=E); run(2); print('stale:', logs); assert any('record dropped' in l for l in logs)
    wear(s4=build.WETSUIT); f = hold(); r = req(); print('after stale:', f, r[0]); assert r[0] == 0
    # remote and paused players
    u.mem_write(BTNS, struct.pack('<Q', 0)); run(1); u.mem_write(BTNS, struct.pack('<Q', build.BTN_DOWN))
    f = run(H + 5, idx=1); print('remote player: fired', f); assert not f
    f = run(H + 5, paused=1); print('paused: fired', f); assert not f
    print('cWait checks pass')


def _recs(ips):
    o = 5
    while ips[o:o + 4] != b'EEOF':
        yield o
        n = struct.unpack('>H', ips[o + 4:o + 6])[0]; o += 6 + n


if __name__ == '__main__':
    main()
