"""Run a built module in unicorn against the user's main: DT_INIT, then the hook entered from its site.
Usage: selftest.py <out dir from build.py> <decompressed main image>

Checks: the GLOB_DAT import gives main_base, DT_INIT fills the slot, a call into the hooked site goes
site -> gap1 -> gap2 -> stub -> handler -> gap3 -> site+4 with what the caller may rely on at a function's entry
(x0-x8, x19-x29, sp, x30) unchanged, and prints what the module logged (svc 0x27). Also runs with the slot left at
zero: the site must fall through to vanilla. Then drives the cWait handler frame by frame against a fake player and
counts the instructions of its idle paths."""
import sys, os, struct
import lz4.block
from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_INTR, UC_HOOK_CODE
from unicorn.arm64_const import *

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from modkit import NNMAIN, SLOTS, PAGE, rup, asm, BUILD_ID
import build

MAIN = 0x8000000000
MOD = 0x9000000000
STACK = 0x7000000000
SCR = 0x7100000000
BTNS = SCR + 0x3ff0                 # the buttons the full key stub reports
BTNS_HH = SCR + 0x3ff8              # the buttons the handheld stub reports
RET = 0x6fff000000
LOGGED = True


def X(i): return getattr(sys.modules['unicorn.arm64_const'], f'UC_ARM64_REG_X{i}')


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
    for o in _recs(ips):
        off, n = struct.unpack_from('>IH', ips, o)
        img[off - 0x100:off - 0x100 + n] = ips[o + 6:o + 6 + n]
    return img


def _recs(ips):
    o = 5
    while ips[o:o + 4] != b'EEOF':
        yield o
        n = struct.unpack('>H', ips[o + 4:o + 6])[0]; o += 6 + n


def main():
    out, mainp = sys.argv[1], sys.argv[2]
    mod, bss = load_nso(os.path.join(out, 'subsdk7'))
    ips = open(os.path.join(out, f'{BUILD_ID}.ips'), 'rb').read()
    mimg = apply_ips(open(mainp, 'rb').read()[:0x5a06000], ips)
    u = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    u.mem_map(MAIN, rup(0x5a06000)); u.mem_write(MAIN, bytes(mimg).ljust(0x5a06000, b'\0')[:0x5a06000])
    msize = rup(len(mod) + bss); u.mem_map(MOD, msize); u.mem_write(MOD, mod)
    u.mem_map(STACK, 0x100000); u.mem_map(SCR, 0x10000)
    u.mem_write(SCR, bytes(range(256)) * 256)
    u.mem_map(RET, PAGE); u.mem_write(RET, b'\x1f\x20\x03\xd5' * 4)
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
    # main functions the handler calls, as stand-ins (their code is never rewritten after a run, since unicorn may
    # keep the old translation: what they return comes from data words). GetNpadStates: full key reports the word at
    # BTNS, handheld the word at BTNS_HH; the flag is set
    def npad(word):
        return asm(f'movz x9, #{word & 0xffff:#x}\nmovk x9, #{word >> 32:#x}, lsl #32\n'
                   'ldr x9, [x9]\nstr x9, [x0, #8]\nmov x0, #1\nret', 0)
    u.mem_write(MAIN + build.PLT_NPAD_FULLKEY, npad(BTNS))
    u.mem_write(MAIN + build.PLT_NPAD_HANDHELD, npad(BTNS_HH))
    u.mem_write(MAIN + build.FLAG_CHECK, asm('mov x0, #1\nret', 0))
    # the player save getter returns a fake record at SCR+0x4000 whose wear struct is SCR+0x5000 (0 + SCR+0x5000)
    u.mem_write(MAIN + build.PLAYER_SAVE, asm(f'movz x0, #0x4000\nmovk x0, #{SCR >> 32:#x}, lsl #32\nret', 0))
    u.mem_write(MAIN + build.GOT_NAMEKEY_VT, struct.pack('<Q', SCR))
    stand_ins = [MAIN + a for a in (build.PLT_NPAD_FULLKEY, build.PLT_NPAD_HANDHELD, build.FLAG_CHECK,
                                    build.PLAYER_SAVE, build.REQUEST_ACTION)]
    # instruction counter for our own path (the stand-ins above are not counted)
    count = [0, False]

    def code(uc, addr, size, ud):
        if count[1] and not any(a <= addr < a + 0x40 for a in stand_ins): count[0] += 1
    u.hook_add(UC_HOOK_CODE, code)

    def call(start, until, regs):
        for i, v in regs.items(): u.reg_write(X(i), v)
        u.reg_write(UC_ARM64_REG_SP, STACK + 0x80000)
        u.reg_write(UC_ARM64_REG_X30, until)
        u.emu_start(start, until, count=2_000_000)

    print('module', hex(msize), 'IPS records', len(list(_recs(ips))))
    # the hook site is the record that is a single b word
    hooksites = []
    for o in _recs(ips):
        off = struct.unpack('>I', ips[o:o + 4])[0] - 0x100; n = struct.unpack('>H', ips[o + 4:o + 6])[0]
        if n == 4 and struct.unpack('<I', ips[o + 6:o + 10])[0] >> 26 == 0b000101: hooksites.append(off)
    assert hooksites == [build.WAIT_UPDATE], hooksites
    s = build.WAIT_UPDATE
    regs0 = {i: 0x1111 * i for i in range(1, 30) if i not in (16, 17, 18)}
    regs0[0] = SCR                  # a "player" whose paused word ([+0x178]) is not zero
    call(MAIN + s, MAIN + s + 4, regs0)
    print(f'vanilla main+{s:#x}: fell through to site+4 (slot zero)')
    u.reg_write(UC_ARM64_REG_SP, STACK + 0x80000)
    u.reg_write(UC_ARM64_REG_X30, RET)
    u.emu_start(MOD + tags[12], RET, count=2_000_000)
    print('DT_INIT log:', logs[-1] if logs else None)
    global LOGGED
    LOGGED = bool(logs)                             # a --no-log build has no svc at all
    assert not logs or logs[-1].endswith(': on'), logs
    slot = struct.unpack('<Q', u.mem_read(MAIN + SLOTS, 8))[0]
    print('slot:', f'mod+{slot - MOD:#x}' if slot else '0'); assert slot
    logs.clear()
    call(MAIN + s, MAIN + s + 4, regs0)
    kept = list(range(0, 9)) + list(range(19, 30))
    bad = [i for i in kept if u.reg_read(X(i)) != regs0[i]]
    sp = u.reg_read(UC_ARM64_REG_SP)
    print(f'hooked main+{s:#x} (paused player): changed among x0-x8, x19-x29: {bad or "none"}, '
          f'sp delta {sp - (STACK + 0x80000):#x}; log: {logs}')
    assert not bad and sp == STACK + 0x80000 - 0xa0 and not logs
    wait_frames(u, call, logs, count, kept)


def wait_frames(u, call, logs, count, kept):
    """The cWait hook against a fake local player (index 0, as main's bss holds), a fake wear struct at SCR+0x5000 and
    a RequestAction stand-in that captures (id, 0x80 bytes of data) at CAP: Down held fires once around frame
    HOLD_FRAMES (and skips that vanilla frame); put on, take off only the suit it put on (anything else in the suit
    slot stays), a stale claim; full key or handheld; a remote or paused player never fires. Counts the instructions
    of the idle paths."""
    P = 0x7200000000
    CAP = SCR + 0x7000
    u.mem_map(P, 0x4000)
    u.mem_write(SCR + 0x4000 + build.REC_WEAR, struct.pack('<QQ', 0, SCR + 0x5000))
    u.mem_write(MAIN + build.REQUEST_ACTION, asm(
        f'movz x9, #{CAP & 0xffff:#x}\nmovk x9, #{CAP >> 32:#x}, lsl #32\nstr x1, [x9], #8\nmov x10, #0x80\n'
        'cp:\nldrb w11, [x2], #1\nstrb w11, [x9], #1\nsubs x10, x10, #1\nb.ne cp\nret', 0))
    SUIT = SCR + 0x5000 + build.WEAR_SUIT
    HDR = bytes(range(0xa0, 0xc0))
    E, H, WS = build.EMPTY, build.HOLD_FRAMES, build.WETSUIT
    s = build.WAIT_UPDATE

    def suit(v): u.mem_write(SUIT, struct.pack('<Q', v))

    def btn(fk=0, hh=0): u.mem_write(BTNS, struct.pack('<Q', fk)); u.mem_write(BTNS_HH, struct.pack('<Q', hh))

    def frame(idx=0, paused=0):
        """One cWait update; returns (skipped, instructions, regs kept)."""
        u.mem_write(P + build.PL_INDEX, bytes([idx])); u.mem_write(P + build.PL_PAUSED, struct.pack('<I', paused))
        regs = {i: 0x1111 * i for i in range(1, 30) if i not in (16, 17, 18)}
        regs[0] = P
        count[0], count[1] = 0, True
        call(MAIN + s, MAIN + s + 4, regs)
        count[1] = False
        ok = all(u.reg_read(X(i)) == regs[i] for i in kept)
        return u.reg_read(UC_ARM64_REG_SP) == STACK + 0x80000, count[0], ok

    def said(*lines): return logs == (list(lines) if LOGGED else [])

    def run(n, **kw):
        """n frames; returns [(frame, skipped)] for frames that logged or skipped vanilla."""
        logs.clear(); u.mem_write(CAP, b'\0' * 0x88); fired = []
        for f in range(1, n + 1):
            k = len(logs)
            skipped, _, ok = frame(**kw)
            assert ok, f'frame {f}: a kept register changed'
            if len(logs) > k or skipped: fired.append((f, skipped))
        return fired

    def req():
        d = bytes(u.mem_read(CAP, 0x88))
        aid, d = struct.unpack_from('<Q', d)[0], d[8:]
        n = d[build.OD_COUNT]
        items = [(struct.unpack_from('<Q', d, build.OD_ITEM0 + 9 * i)[0], d[build.OD_SLOT0 + 9 * i]) for i in range(n)]
        return aid, items, struct.unpack_from('<Q', d, build.OD_FEATURED)[0], d[build.OD_FLAGS], d[:0x20]

    def hold(fk=build.BTN_DOWN, hh=0):
        btn(); run(2); btn(fk, hh)
        return run(H + 5)

    u.mem_write(P, b'\0' * 0x4000); u.mem_write(P + build.PL_ACTION_HDR, HDR)
    suit(E); btn()
    assert not run(3), logs                        # no per-frame log
    # put on (full key)
    f = hold(); r = req()
    print('put on: fired', f, logs); print('  request', r[:4])
    assert len(f) == 1 and f[0][1] and H - 1 <= f[0][0] <= H + 1 and said(build.TAG + 'on')
    assert r[0] == build.ACT_OUTFIT and r[1] == [(WS, build.SUIT_SLOT)] and r[2] == WS and r[3] == 6 and r[4] == HDR
    # the game wears it (flag bits above the id may differ); take off sends only the suit slot (handheld this time)
    suit(WS | 0x1000000)
    f = hold(fk=0, hh=build.BTN_DOWN); r = req()
    print('take off (handheld): fired', f, logs); print('  request', r[:4])
    assert len(f) == 1 and f[0][1] and r[1] == [(E, build.SUIT_SLOT)] and r[2] == E and said(build.TAG + 'off')
    # not ours (no claim, e.g. a suit or one-piece worn from the pockets): nothing sent, the vanilla frame runs
    suit(0x32ab)
    f = hold(); r = req()
    print('not ours: fired', f, logs)
    assert r[0] == 0 and said(build.TAG + 'not ours, left on') and (len(f) == 1 and not f[0][1] and H - 1 <= f[0][0] <= H + 1 if LOGGED else f == [])
    # another item put over ours: the periodic check drops the claim before any hold
    suit(E); hold(); suit(WS); run(build.CHECK_EVERY * 2); suit(0x2b00); run(build.CHECK_EVERY * 2)
    suit(WS); f = hold(); r = req(); print('other item over ours, then a wet suit:', f, r[0]); assert r[0] == 0
    # stale: our suit came off some other way (seen empty after seen worn); the same suit worn again later from the
    # pockets is not taken off
    suit(E); hold(); suit(WS); run(build.CHECK_EVERY * 2); suit(E); run(build.CHECK_EVERY * 2)
    suit(WS); f = hold(); r = req(); print('stale, then a pocket wet suit:', f, r[0]); assert r[0] == 0
    # remote and paused players
    btn(); run(2); btn(build.BTN_DOWN)
    f = run(H + 5, idx=1); print('remote player: fired', f); assert not f
    f = run(H + 5, paused=1); print('paused: fired', f); assert not f
    # a hold cut short when the player left the idle state: Down released meanwhile, the first idle frame back reads
    # the other style while Down's kept value is stale. Nothing fires, and the next hold needs its full length
    for lead in (2, 3):                             # both styles first
        for n in (H - 3, H - 2):                    # one count short of firing
            btn(); run(lead); btn(build.BTN_DOWN); assert not run(n)
            btn(); f = run(4); assert not f, (lead, n, f)
    print('cut-short holds, released while away: none fired')
    btn(build.BTN_DOWN); f = run(H + 5); print('  next hold fired', f); assert [x for x, _ in f] in (([H - 1], [H], [H + 1]) if LOGGED else ([],))
    btn(); run(2)
    # instruction counts of the idle frame (no hold, nothing claimed), from the site's first word to site+4,
    # GetNpadStates itself not counted
    suit(E); btn(); run(2)                          # the last hold above left nothing claimed
    counts = sorted({frame()[1] for _ in range(4)})
    print(f'idle frame: {counts} instructions (full key or handheld frame)')
    # the mod's suit on: 7 frames like idle, every 8th reads the suit slot
    hold(); btn(); suit(WS)
    claimed = sorted({frame()[1] for _ in range(build.CHECK_EVERY)})
    print(f'mod suit on: {claimed} instructions (the larger one every {build.CHECK_EVERY}th frame)')
    paused = frame(paused=1)[1]; remote = frame(idx=1)[1]
    print(f'paused player: {paused}, remote player: {remote} instructions')
    print('cWait checks pass')
    print(f'IDLE {max(counts)}')


if __name__ == '__main__':
    main()
