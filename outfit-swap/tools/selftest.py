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
from modkit import NNMAIN, SLOTS, PAGE, rup, asm, BUILD_ID, mov_imm
import build

MAIN = 0x8000000000
MOD = 0x9000000000
STACK = 0x7000000000
SCR = 0x7100000000
STUB = 0x7300000000                 # the stand-ins for main functions (main's own address holds a jump here)
BTNS = SCR + 0x3ff0                 # the buttons the full key stand-in reports
BTNS_HH = SCR + 0x3ff8              # the buttons the handheld stand-in reports
BTNS_JD = SCR + 0x3fe8              # the buttons the JoyDual stand-in reports
STY_0 = SCR + 0x3fe0                # the style set GetNpadStyleSet reports for npad 0
STY_HH = SCR + 0x3fd8               # the style set GetNpadStyleSet reports for npad 0x20
RECP = SCR + 0x3fd0                 # what the player save getter returns
PDP = SCR + 0x3fc8                  # what the player data getter returns
ADD_RET, SET_RET, LOCK_RET = SCR + 0x3fc0, SCR + 0x3fb8, SCR + 0x3fb0    # what the pocket add / set and the lock return
PD = 0x7400000000                   # the fake player data: holder at PD + HOLDER, pockets at PD + 0x1000
LOCKO, UNLO, NOTEO = PD + 0x2100, PD + 0x2200, PD + 0x2300    # the gate's lock / unlock / notify objects
SAVE_ROOT_VAL = 0x5a5a_0000_1234    # main's save root pointer (only passed through)
RET = 0x6fff000000
LOGGED = True
# what a stand-in does after its own work: fault on a misaligned sp, then clobber every register a callee may
# (x1-x17, v0-v7, v16-v31; x0 is the result) and return
CLOB = ('mov x9, sp\ntst x9, #0xf\nb.eq aligned\nmovz x9, #0\nldr x9, [x9]\naligned:\n'
        + ''.join(f'movz x{i}, #{0xc000 + i:#x}\n' for i in range(1, 18))
        + ''.join(f'movi v{i}.16b, #{0x40 + i:#x}\n' for i in [*range(8), *range(16, 32)]) + 'ret')
SIMD_KEPT = range(8, 16)            # d8-d15: a callee keeps their low 64 bits


def X(i): return getattr(sys.modules['unicorn.arm64_const'], f'UC_ARM64_REG_X{i}')


def D(i): return getattr(sys.modules['unicorn.arm64_const'], f'UC_ARM64_REG_D{i}')


def ld(reg, a):
    """reg = the u64 at address a."""
    return f'{mov_imm(reg, a)}\nldr {reg}, [{reg}]\n'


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
    # main functions the handler calls, as stand-ins. Main's address holds a 16-byte jump (ldr x16, #8; br x16; the
    # target), since the PLT entries are 0x10 apart. Their code is written once (unicorn may keep an old translation):
    # what they return comes from data words. GetNpadStyleSet reports STY_0 / STY_HH; GetNpadStates full key reports
    # BTNS, handheld BTNS_HH, JoyDual BTNS_JD; the save getter returns RECP, the player data getter PDP, the pocket add
    # and set ADD_RET / SET_RET; RequestAction captures (id, 0x80 bytes of data) at CAP. The gate's three vtable
    # functions (lock returns LOCK_RET) are stand-ins too. Each one ends in CLOB; a code hook at each entry records the
    # call and its arguments in `calls`
    u.mem_map(STUB, 0x10000)
    CAP = SCR + 0x7000
    npad = lambda w: f'{ld("x9", w)}str x9, [x0, #8]\nmov x0, #1\n'
    bodies = {
        build.PLT_NPAD_STYLESET: f'ldr w9, [x0]\ncbz w9, id0\n{ld("x0", STY_HH)}b sty\nid0:\n{ld("x0", STY_0)}sty:\n',
        build.PLT_NPAD_JOYDUAL: npad(BTNS_JD), build.PLT_NPAD_FULLKEY: npad(BTNS),
        build.PLT_NPAD_HANDHELD: npad(BTNS_HH), build.PLAYER_SAVE: ld('x0', RECP),
        build.PLAYER_DATA: ld('x0', PDP), build.POCKET_ADD: ld('x0', ADD_RET), build.POCKET_SET: ld('x0', SET_RET),
        build.REQUEST_ACTION: f'{mov_imm("x9", CAP)}\nstr x1, [x9], #8\nmov x10, #0x80\n'
                              'cp:\nldrb w11, [x2], #1\nstrb w11, [x9], #1\nsubs x10, x10, #1\nb.ne cp\n'}
    for k, (at, body) in enumerate(bodies.items()):
        tgt = STUB + 0x400 * k
        u.mem_write(tgt, asm(body + CLOB, tgt))
        u.mem_write(MAIN + at, struct.pack('<IIQ', 0x58000050, 0xd61f0200, tgt))
    calls = []
    rd = lambda a, n: int.from_bytes(u.mem_read(a, n), 'little')
    xr = lambda i: u.reg_read(X(i))
    record = {
        build.PLAYER_DATA: lambda: ('pd', xr(0), rd(xr(1), 1), xr(2)),
        build.POCKET_SET: lambda: ('set', xr(0), xr(1) & 0xffffffff, rd(xr(2), 8), xr(3)),
        build.POCKET_ADD: lambda: ('add', xr(0), rd(xr(1), 8), rd(xr(2), 1), rd(xr(3), 4), xr(4))}
    for k, at in enumerate(bodies):
        if at in record:
            tgt = STUB + 0x400 * k
            u.hook_add(UC_HOOK_CODE, lambda uc, a, sz, f: calls.append(f()), record[at], tgt, tgt)
    # the gate: g = [h + 0x98] with the lock (vt0), unlock (vt0) and notify (vt[4]) objects; each object's vtable
    # sits 0x40 after it
    u.mem_map(PD, 0x20000)
    gate = {LOCKO: ('lock', build.G_LOCK, 0, ld('x0', LOCK_RET)), UNLO: ('unlock', build.G_UNLOCK, 0, 'mov x0, #0\n'),
            NOTEO: ('note', build.G_NOTE, 0x20, 'mov x0, #0\n')}
    G = PD + 0x2000
    for k, (obj, (name, gofs, vofs, body)) in enumerate(gate.items()):
        tgt = STUB + 0x8000 + 0x400 * k
        u.mem_write(tgt, asm(body + CLOB, tgt))
        u.mem_write(G + gofs, struct.pack('<Q', obj)); u.mem_write(obj, struct.pack('<Q', obj + 0x40))
        u.mem_write(obj + 0x40 + vofs, struct.pack('<Q', tgt))
        rec = (lambda n, o: lambda: (n, xr(0), *struct.unpack('<QQQ', u.mem_read(xr(1), 24)))
               if n == 'note' else (n, xr(0)))(name, obj)
        u.hook_add(UC_HOOK_CODE, lambda uc, a, sz, f: calls.append(f()), rec, tgt, tgt)
    h = PD + build.HOLDER
    u.mem_write(h + 8, struct.pack('<Q', 1))
    u.mem_write(h + build.H_POCKETS, struct.pack('<QQ', PD, 0x1000))
    u.mem_write(h + build.H_GATE, struct.pack('<Q', G))
    # the global holder [[main + GLOBAL_HOLDER] + 0x20], used when [h + 8] == 0: pockets at PD + 0x5000, no gate
    u.mem_write(MAIN + build.GLOBAL_HOLDER, struct.pack('<Q', PD + 0x3000))
    u.mem_write(PD + 0x3000 + 0x20, struct.pack('<Q', PD + 0x4000))
    u.mem_write(PD + 0x4000 + 8, struct.pack('<Q', 1))
    u.mem_write(PD + 0x4000 + build.H_POCKETS, struct.pack('<QQ', PD, 0x5000))
    u.mem_write(MAIN + build.SAVE_ROOT, struct.pack('<Q', SAVE_ROOT_VAL))
    for a, v in ((PDP, PD), (ADD_RET, 1), (SET_RET, 1), (LOCK_RET, 1)): u.mem_write(a, struct.pack('<Q', v))
    u.mem_write(STY_0, struct.pack('<Q', 1 << build.STYLE_FULLKEY))
    u.mem_write(STY_HH, struct.pack('<Q', 1 << build.STYLE_HANDHELD))
    u.mem_write(BTNS_JD, struct.pack('<Q', 0))
    # the player save getter returns a fake record at SCR+0x4000 whose wear struct is SCR+0x5000 (0 + SCR+0x5000)
    u.mem_write(RECP, struct.pack('<Q', SCR + 0x4000))
    jumps = [MAIN + a for a in bodies]
    # instruction counter for our own path (the stand-ins and their jumps are not counted)
    count = [0, False]

    def code(uc, addr, size, ud):
        if count[1] and not STUB <= addr < STUB + 0x10000 and not any(a <= addr < a + 0x10 for a in jumps):
            count[0] += 1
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
    regs0[0] = SCR                  # a "player" whose index byte ([+0x1ee8]) is not a player's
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
    print(f'hooked main+{s:#x} (not a player index): changed among x0-x8, x19-x29: {bad or "none"}, '
          f'sp delta {sp - (STACK + 0x80000):#x}; log: {logs}')
    assert not bad and sp == STACK + 0x80000 - 0xa0 and not logs
    wait_frames(u, call, logs, count, kept, CAP, calls)


def wait_frames(u, call, logs, count, kept, CAP, calls):
    """The cWait hook against a fake local player (index 0, as main's bss holds), a fake wear struct at SCR+0x5000,
    fake pockets (holder h = PD + HOLDER, region R = PD + 0x1000, a gate with lock / unlock / notify objects) and a
    RequestAction stand-in that captures (id, 0x80 bytes of data) at CAP. Down held fires once around frame
    HOLD_FRAMES (and skips that vanilla frame): the first wet suit in the pockets goes on (its slot emptied under the
    gate), a worn one goes back (added under the gate), full pockets / no suit / not a wet suit / a refused change send
    nothing; the fallback holder; full key, handheld or JoyDual; a remote or paused player never fires. Counts the
    instructions of the idle path."""
    P = 0x7200000000
    u.mem_map(P, 0x4000)
    u.mem_write(SCR + 0x4000 + build.REC_WEAR, struct.pack('<QQ', 0, SCR + 0x5000))
    SUIT = SCR + 0x5000 + build.WEAR_SUIT
    HDR = bytes(range(0xa0, 0xc0))
    E, H = build.EMPTY, build.HOLD_FRAMES
    WSI = 0x2_0000_332c                 # a wet suit Item with its variant word (pocket Items are kept whole)
    OTHER = 0x1_0000_2b00               # not a wet suit
    s = build.WAIT_UPDATE
    h = PD + build.HOLDER
    R = PD + 0x1000

    def suit(v): u.mem_write(SUIT, struct.pack('<Q', v))

    def q(a, v): u.mem_write(a, struct.pack('<Q', v))

    def pockets(p1=(), p2=(), n1=20, n2=20, r=R):
        """Write the pockets: n1 / n2 counts, Items from p1 / p2 (the rest empty)."""
        u.mem_write(r + build.P1_COUNT, struct.pack('<I', n1)); u.mem_write(r + build.P2_COUNT, struct.pack('<I', n2))
        for base, items in ((build.P1_ITEMS, p1), (build.P2_ITEMS, p2)):
            for i in range(build.POCKET_MAX):
                q(r + base + 8 * i, items[i] if i < len(items) else E)

    def btn(fk=0, hh=0, jd=0):
        u.mem_write(BTNS, struct.pack('<Q', fk)); u.mem_write(BTNS_HH, struct.pack('<Q', hh))
        u.mem_write(BTNS_JD, struct.pack('<Q', jd))

    def style(s0=1 << build.STYLE_FULLKEY, hh=1 << build.STYLE_HANDHELD):
        u.mem_write(STY_0, struct.pack('<Q', s0)); u.mem_write(STY_HH, struct.pack('<Q', hh))

    def frame(idx=0, paused=0):
        """One cWait update; returns (skipped, instructions, regs kept: x0-x8, x19-x29, d8-d15, x30 = the return)."""
        u.mem_write(P + build.PL_INDEX, bytes([idx])); u.mem_write(P + build.PL_PAUSED, struct.pack('<I', paused))
        regs = {i: 0x1111 * i for i in range(1, 30) if i not in (16, 17, 18)}
        regs[0] = P
        for i in SIMD_KEPT: u.reg_write(D(i), 0xd0d0_0000_0000 + i)
        count[0], count[1] = 0, True
        call(MAIN + s, MAIN + s + 4, regs)
        count[1] = False
        ok = (all(u.reg_read(X(i)) == regs[i] for i in kept) and u.reg_read(X(30)) == MAIN + s + 4
              and all(u.reg_read(D(i)) == 0xd0d0_0000_0000 + i for i in SIMD_KEPT))
        return u.reg_read(UC_ARM64_REG_SP) == STACK + 0x80000, count[0], ok

    def said(*lines): return logs == (list(lines) if LOGGED else [])

    def run(n, **kw):
        """n frames; returns [(frame, skipped)] for frames that logged or skipped vanilla."""
        logs.clear(); calls.clear(); u.mem_write(CAP, b'\0' * 0x88); fired = []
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

    def names(): return [c[0] for c in calls]

    def hold(fk=build.BTN_DOWN, hh=0):
        btn(); run(2); btn(fk, hh)
        return run(H + 5)

    def fired_once(f): return len(f) == 1 and f[0][1] and H - 1 <= f[0][0] <= H + 1

    def logged_only(f):
        """A hold that sent nothing: the vanilla frame ran; with the log, one frame logged."""
        return (len(f) == 1 and not f[0][1] and H - 1 <= f[0][0] <= H + 1) if LOGGED else f == []

    u.mem_write(P, b'\0' * 0x4000); u.mem_write(P + build.PL_ACTION_HDR, HDR)
    suit(E); btn()
    pockets(p1=(OTHER, OTHER, WSI))
    assert not run(3), logs                        # no per-frame log, nothing called
    assert not calls, calls
    # put on (full key): the first wet suit in the pockets, pocket 1 slot 2
    f = hold(); r = req()
    print('put on: fired', f, logs); print('  calls', names()); print('  request', r[:4])
    assert fired_once(f) and said(build.TAG + 'on')
    assert calls[0] == ('pd', SAVE_ROOT_VAL, 0, 1), calls[0]
    assert names() == ['pd', 'lock', 'note', 'set', 'unlock']
    assert calls[1] == ('lock', LOCKO) and calls[2] == ('note', NOTEO, PD, 0x1000, build.POCKET_SIZE)
    assert calls[3] == ('set', R, 2, E, 0) and calls[4] == ('unlock', UNLO)
    assert r[0] == build.ACT_OUTFIT and r[1] == [(WSI, build.SUIT_SLOT)] and r[2] == WSI and r[3] == 6 and r[4] == HDR
    # take off (handheld): the worn Item back in a free slot, then the suit slot emptied
    suit(WSI)
    f = hold(fk=0, hh=build.BTN_DOWN); r = req()
    print('take off (handheld): fired', f, logs); print('  calls', names()); print('  request', r[:4])
    assert fired_once(f) and said(build.TAG + 'off')
    assert names() == ['pd', 'lock', 'note', 'add', 'unlock'] and calls[3] == ('add', R, WSI, 0xff, 0xffffffff, 0)
    assert r[0] == build.ACT_OUTFIT and r[1] == [(E, build.SUIT_SLOT)] and r[2] == E
    # full pockets: the add fails, the suit stays on, the gate is still closed
    q(ADD_RET, 0)
    f = hold(); r = req(); print('full pockets: fired', f, logs, names())
    assert logged_only(f) and r[0] == 0 and said(build.TAG + 'pockets full, left on')
    assert names() == ['pd', 'lock', 'note', 'add', 'unlock']
    q(ADD_RET, 1)
    # every wet suit id comes off; anything else in the suit slot stays, nothing called
    for ws in build.WETSUITS:
        suit(ws); hold(); assert req()[1] == [(E, build.SUIT_SLOT)], hex(ws)
    for other in (0x32ab, 0x32a9, 0x3330, 0x3329, 0x32b4, 0x32bb, 0x2b00, 0x32aa0):
        suit(other); f = hold(); r = req()
        assert r[0] == 0 and 'lock' not in names() and said(build.TAG + 'not a wet suit, left on'), (hex(other), logs)
    print('the 9 wet suits come off; 8 near ids stay on')
    # no wet suit in the pockets (one is past pocket 1's count): nothing called past the player data
    suit(E); pockets(p1=(OTHER,) * 5 + (WSI,), n1=5, p2=(OTHER,))
    f = hold(); r = req(); print('no wet suit in the pockets: fired', f, logs, names())
    assert logged_only(f) and r[0] == 0 and names() == ['pd'] and said(build.TAG + 'no wet suit in the pockets')
    # pocket 2: numbered after pocket 1's count (9 + 3)
    pockets(p1=(OTHER,) * 9 + (WSI,), n1=9, p2=(OTHER, OTHER, OTHER, 0x3_0000_332d))
    hold(); r = req(); print('pocket 2 slot 3 (pocket 1 holds 9):', calls[3], r[1])
    assert calls[3] == ('set', R, 12, E, 0) and r[1] == [(0x3_0000_332d, build.SUIT_SLOT)]
    # a count above 20 is capped (as the game's set does)
    pockets(p1=(OTHER,) * 20, n1=25, p2=(WSI,))
    hold(); print('pocket 1 count 25:', calls[3]); assert calls[3] == ('set', R, 20, E, 0)
    # the first one wins: pocket 1 slot 5 before pocket 2 slot 0
    pockets(p1=(OTHER,) * 5 + (0x332f,), p2=(WSI,))
    hold(); r = req(); assert calls[3] == ('set', R, 5, E, 0) and r[1] == [(0x332f, build.SUIT_SLOT)]
    # the set refused: nothing sent
    pockets(p1=(WSI,)); q(SET_RET, 0)
    f = hold(); r = req(); print('set refused: fired', f, logs)
    assert logged_only(f) and r[0] == 0 and said(build.TAG + 'pockets refused the change') and names()[-1] == 'unlock'
    q(SET_RET, 1)
    # not locked: no unlock
    q(LOCK_RET, 0); hold(); print('lock not taken:', names()); assert names() == ['pd', 'lock', 'note', 'set']
    q(LOCK_RET, 1)
    # the save holder not set up ([h+8] == 0): the global holder's pockets, which have no gate here
    q(h + 8, 0); R2 = PD + 0x5000; pockets(p1=(OTHER, WSI), r=R2)
    hold(); r = req(); print('fallback holder:', calls)
    assert names() == ['pd', 'set'] and calls[1] == ('set', R2, 1, E, 0) and r[1] == [(WSI, build.SUIT_SLOT)]
    q(h + 8, 1); pockets(p1=(OTHER, OTHER, WSI))
    # no player data, a pockets region below 64 KiB: nothing sent, no log, no fault
    for pdv, hp in ((0, (PD, 0x1000)), (PD, (0, 0x1000))):
        q(PDP, pdv); u.mem_write(h + build.H_POCKETS, struct.pack('<QQ', *hp))
        f = hold(); r = req(); print(f'player data {pdv:#x} pockets {hp[0]:#x}+{hp[1]:#x}: fired', f, names())
        assert r[0] == 0 and not logs and 'lock' not in names()
    q(PDP, PD); u.mem_write(h + build.H_POCKETS, struct.pack('<QQ', PD, 0x1000))
    # remote and paused players
    btn(); run(2); btn(build.BTN_DOWN)
    f = run(H + 5, idx=1); print('remote player: fired', f); assert not f and not calls
    f = run(H + 5, paused=1); print('paused: fired', f); assert not f and not calls
    # a hold cut short when the player left the idle state: Down released meanwhile, the first idle frame back reads
    # the other style while Down's kept value is stale. Nothing fires, and the next hold needs its full length
    for lead in (2, 3):                             # both styles first
        for n in (H - 3, H - 2):                    # one count short of firing
            btn(); run(lead); btn(build.BTN_DOWN); assert not run(n)
            btn(); f = run(4); assert not f, (lead, n, f)
    print('cut-short holds, released while away: none fired')
    btn(build.BTN_DOWN); f = run(H + 5); print('  next hold fired', f); assert fired_once(f) and req()[1] == [(WSI, build.SUIT_SLOT)]
    btn(); run(2)
    # a hold kept down through a paused frame (a menu over the idle player) starts over
    suit(E); btn(build.BTN_DOWN)
    assert not run(H - 6); run(1, paused=1); f = run(H - 6); r = req()
    print('hold across a paused frame: fired', f); assert not f and r[0] == 0 and not calls
    f = run(10); r = req(); print('  held on: fired', f); assert r[1] == [(WSI, build.SUIT_SLOT)]
    btn(); run(2)
    # styles as the game reads them: JoyDual on npad 0 counts; a style that is not attached is never read, even when
    # its stand-in would report Down (a detached handheld, npad 0 with no style)
    style(s0=1 << build.STYLE_JOYDUAL | 1 << build.STYLE_FULLKEY)
    btn(); run(2); btn(jd=build.BTN_DOWN); f = run(H + 5); r = req()
    print('JoyDual: fired', f, r[1]); assert len(f) == 1 and r[1] == [(WSI, build.SUIT_SLOT)]
    btn(); run(2)
    style(s0=0, hh=0)
    f = hold(fk=build.BTN_DOWN, hh=build.BTN_DOWN); r = req()
    print('no style attached (stand-ins report Down): fired', f); assert not f and r[0] == 0
    style(); btn(); run(2)
    # no player record, or a record with no wear struct: nothing sent, no fault
    for recp, wear in ((0, (0, SCR + 0x5000)), (SCR + 0x4000, (0, 0)), (SCR + 0x4000, (0x40, 0))):
        u.mem_write(RECP, struct.pack('<Q', recp))
        u.mem_write(SCR + 0x4000 + build.REC_WEAR, struct.pack('<QQ', *wear))
        f = hold(); r = req(); print(f'record {recp:#x} wear {wear[0]:#x}+{wear[1]:#x}: fired', f)
        assert r[0] == 0 and not logs and not calls
    u.mem_write(RECP, struct.pack('<Q', SCR + 0x4000))
    u.mem_write(SCR + 0x4000 + build.REC_WEAR, struct.pack('<QQ', 0, SCR + 0x5000))
    # instruction counts: the idle frame (no hold), from the site's first word to site+4, the stand-ins not counted;
    # and the frame that puts the suit on
    suit(E); btn(); run(2)
    counts = sorted({frame()[1] for _ in range(4)})
    print(f'idle frame: {counts} instructions (full key or handheld frame)')
    btn(build.BTN_DOWN); fire = 0
    for _ in range(H + 5):
        skipped, n, _ = frame()
        if skipped: fire = n
    print(f'the put-on frame: {fire} instructions (pocket 1 slot 2)')
    btn(); run(2)
    paused = frame(paused=1)[1]; remote = frame(idx=1)[1]
    print(f'paused player: {paused}, remote player: {remote} instructions')
    print('cWait checks pass')
    print(f'IDLE {max(counts)}')


if __name__ == '__main__':
    main()
