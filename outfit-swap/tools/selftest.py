"""Run a built module in unicorn against the user's main: DT_INIT, then the hook entered from its site.
Usage: selftest.py <out dir from build.py> <decompressed main image>

Checks: the GLOB_DAT import gives main_base, DT_INIT fills the slot, a call into the hooked site goes
site -> gap1 -> gap2 -> stub -> handler -> gap3 -> site+4 with what the caller may rely on at a function's entry
(x0-x8, x19-x29, sp, x30) unchanged, and prints what the module logged (svc 0x27). Also runs with the slot left at
zero: the site must fall through to vanilla. Then drives the cWait handler frame by frame against a fake player and
counts the instructions of its idle paths."""
import sys, os, struct, types, random, zlib
import lz4.block
from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_INTR, UC_HOOK_CODE
from unicorn.arm64_const import *

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from modkit import NNMAIN, SLOTS, PAGE, rup, asm, BUILD_ID, mov_imm, Module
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
TICKW, FREQW = SCR + 0x3fa8, SCR + 0x3fa0
ADD_SLOT = SCR + 0x3f98                        # the slot the pocket add reports (written through its u32* slot)    # what GetSystemTick / GetSystemTickFrequency return
FREQ = 19_200_000                   # the Switch's system tick rate
FPS = [30]                          # frames per second: each cWait frame moves the fake tick on by FREQ / FPS
PD = 0x7400000000                   # the fake player data: holder at PD + HOLDER, pockets at PD + 0x1000
LOCKO, UNLO, NOTEO = PD + 0x2100, PD + 0x2200, PD + 0x2300    # the gate's lock / unlock / notify objects
SAVE_ROOT_VAL = 0x5a5a_0000_1234    # main's save root pointer (only passed through)
RET = 0x6fff000000
NK = 0x7500000000                   # the Nook Stop fakes: res, bcsv, page, name object, flow action, flags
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
    # no data in text: Peanuts' xmod reads every text word as a possible far b/bl, and the module calls main only
    # through registers, so every b/bl word in text must land inside the module's own text
    text_end = struct.unpack_from('<I', mod, 4)[0]          # MOD0 sits at the start of ro, right after text
    for k in range(0, text_end, 4):
        w = struct.unpack_from('<I', mod, k)[0]
        if w & 0x7c000000 == 0x14000000:
            tgt = k + (((w & 0x3ffffff) ^ 0x2000000) - 0x2000000) * 4
            assert 0 <= tgt < text_end, f'text word {w:#010x} at {k:#x} reads as a b/bl to {tgt:#x}, outside text'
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
        build.PLAYER_DATA: ld('x0', PDP), build.POCKET_ADD: ld('x9', ADD_SLOT) + 'str w9, [x3]\n' + ld('x0', ADD_RET), build.POCKET_SET: ld('x0', SET_RET),
        build.ANIM_POST: 'mov x0, #0\n', build.PLT_TICK: ld('x0', TICKW), build.PLT_TICK_FREQ: ld('x0', FREQW),
        build.REQUEST_ACTION: f'{mov_imm("x9", CAP)}\nstr x1, [x9], #8\nmov x10, #0x80\n'
                              'cp:\nldrb w11, [x2], #1\nstrb w11, [x9], #1\nsubs x10, x10, #1\nb.ne cp\n'}
    jumpw = {}
    for k, (at, body) in enumerate(bodies.items()):
        tgt = STUB + 0x400 * k
        u.mem_write(tgt, asm(body + CLOB, tgt))
        jumpw[at] = struct.pack('<IIQ', 0x58000050, 0xd61f0200, tgt)
        u.mem_write(MAIN + at, jumpw[at])
    calls = []
    rd = lambda a, n: int.from_bytes(u.mem_read(a, n), 'little')
    xr = lambda i: u.reg_read(X(i))

    def cstr(a):
        b = bytes(u.mem_read(a, 64))
        return b.split(b'\0')[0].decode('latin1')
    record = {
        build.PLAYER_DATA: lambda: ('pd', xr(0), rd(xr(1), 1), xr(2)),
        build.POCKET_SET: lambda: ('set', xr(0), xr(1) & 0xffffffff, rd(xr(2), 8), xr(3)),
        build.ANIM_POST: lambda: ('anim', xr(2), cstr(rd(xr(1) + 8, 8))),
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
    for a, v in ((PDP, PD), (ADD_RET, 1), (ADD_SLOT, 0xffffffff), (SET_RET, 1), (LOCK_RET, 1), (TICKW, 10**12), (FREQW, FREQ)):
        u.mem_write(a, struct.pack('<Q', v))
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
        try: u.emu_start(start, until, count=2_000_000)
        except Exception: print('FAULT pc', hex(u.reg_read(UC_ARM64_REG_PC)), 'mod+', hex(u.reg_read(UC_ARM64_REG_PC)-MOD), {i: hex(u.reg_read(X(i))) for i in (0,8,9,10,19,20,21)}); raise

    print('module', hex(msize), 'IPS records', len(list(_recs(ips))))
    # the hook site is the record that is a single b word
    hooksites = []
    for o in _recs(ips):
        off = struct.unpack('>I', ips[o:o + 4])[0] - 0x100; n = struct.unpack('>H', ips[o + 4:o + 6])[0]
        if n == 4 and struct.unpack('<I', ips[o + 6:o + 10])[0] >> 26 == 0b000101: hooksites.append(off)
    assert sorted(hooksites) == sorted(h.site for h in build.HOOKS), hooksites
    s = build.WAIT_UPDATE
    regs0 = {i: 0x1111 * i for i in range(1, 30) if i not in (16, 17, 18)}
    regs0[0] = SCR                  # a "player" whose index byte ([+0x1ee8]) is not a player's
    call(MAIN + s, MAIN + s + 4, regs0)
    print(f'vanilla main+{s:#x}: fell through to site+4 (slot zero)')
    def run_init(img):
        # DT_INIT reads the fingerprinted code: the vanilla words go back for it, then the stand-ins' jumps again (the
        # jumps have not run yet, so unicorn holds no translation of them)
        for o, _ in build.FINGERPRINTS: u.mem_write(MAIN + o, bytes(img[o:o + 20]))
        u.reg_write(UC_ARM64_REG_SP, STACK + 0x80000)
        u.reg_write(UC_ARM64_REG_X30, RET)
        u.emu_start(MOD + tags[12], RET, count=2_000_000)
        for at, w in jumpw.items(): u.mem_write(MAIN + at, w)
    # the update guard: one byte off in one fingerprinted span (a hooked function after its first word) -> off, no slot
    bad_at = build.LABEL_FIND + 4
    img2 = bytearray(mimg); img2[bad_at + 9] ^= 0x10
    run_init(img2)
    slots0 = bytes(u.mem_read(MAIN + SLOTS, 8 * len(build.HOOKS)))
    print('DT_INIT, one changed byte at main+%#x:' % (bad_at + 9), logs[-1] if logs else None)
    assert slots0 == bytes(len(slots0)), 'a fingerprint mismatch must leave every slot zero'
    assert not logs or logs[-1] == build.TAG + f'off: game code not as expected at main+{bad_at:08x}', logs
    logs.clear()
    run_init(mimg)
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
    M, wand = module_layout(mod)
    u.mem_map(NK, 0x200000)
    FL = NK + 0x100000
    u.mem_write(PD + build.REC_FLAGS, struct.pack('<QQ', FL, 0))
    var = lambda n: rd(MOD + M.a(n), 8)
    setvar = lambda n, v: u.mem_write(MOD + M.a(n), struct.pack('<Q', v))
    flagslot = FL + 2 * build.FLAG_SLOT
    env = types.SimpleNamespace(M=M, wand=wand, var=var, setvar=setvar, rd=rd, FL=FL, NK=NK,
                                flag=lambda v: u.mem_write(flagslot, struct.pack('<H', v)),
                                getflag=lambda: rd(flagslot, 2))
    print('wand-test build' if wand else 'release build')
    wait_frames(u, call, logs, count, kept, CAP, calls, env)
    hook_tests(u, env, calls, logs, count)
    print('hook tests pass')


VERSION0 = build.VERSION


def module_layout(mod):
    """Rebuild the module's layout in process (build.gen twice, as build.main does) to find its variables; the text must
    equal the built one, which also tells the wand-test, --no-log and --debug builds apart."""
    for wand, log, debug in ((0, 1, 0), (0, 0, 0), (0, 1, 1), (1, 1, 0), (1, 0, 0)):
            build.LOG, build.WAND, build.DEBUG = log, wand, debug
            build.VERSION = VERSION0 + ('-wand-test' if wand else '') + ('-debug' if debug else '')
            build.M = M = Module(); M.layout(build.HOOKS); build.gen(); M.layout(build.HOOKS); M.build(build.gen())
            if M.text == mod[:len(M.text)]: return M, wand
    raise AssertionError('the module text does not match any build.gen() variant')


def fire_frame(fps):
    """The frame a hold fires at: each npad is read every other frame, so the hold (HOLD_MS in frames, rounded up)
    ends on the next read of the npad that started it, an even number of frames after the start (frame 1 or 2)."""
    n = -(-build.HOLD_MS * fps // 1000)
    return n + n % 2 + 1


def wait_frames(u, call, logs, count, kept, CAP, calls, env):
    """The cWait hook against a fake local player (index 0, as main's bss holds), a fake wear struct at SCR+0x5000,
    fake pockets (holder h = PD + HOLDER, region R = PD + 0x1000, a gate with lock / unlock / notify objects) and a
    RequestAction stand-in that captures (id, 0x80 bytes of data) at CAP. Each frame moves the fake system tick on by
    1/FPS s; Down held fires once HOLD_MS after its first read (frame 23 at 30 fps, 43 at 60 with HOLD_MS 700, fire_frame; it skips that vanilla frame): the first wet suit in the pockets goes on (its slot emptied under the
    gate), a worn one goes back (added under the gate), full pockets / no suit / not a wet suit / a refused change send
    nothing; the fallback holder; full key, handheld or JoyDual; a remote or paused player never fires. Counts the
    instructions of the idle path."""
    P = 0x7200000000
    u.mem_map(P, 0x4000)
    u.mem_write(SCR + 0x4000 + build.REC_WEAR, struct.pack('<QQ', 0, SCR + 0x5000))
    SUIT = SCR + 0x5000 + build.WEAR_SUIT
    HDR = bytes(range(0xa0, 0xc0))
    E, H = build.EMPTY, fire_frame(30)                       # the fire frame at 30 fps (the hold starts at frame 1 or 2)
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
        q(TICKW, env.rd(TICKW, 8) + FREQ // FPS[0])
        count[0], count[1] = 0, True
        call(MAIN + s, MAIN + s + 4, regs)
        count[1] = False
        ok = (all(u.reg_read(X(i)) == regs[i] for i in kept) and u.reg_read(X(30)) == MAIN + s + 4
              and all(u.reg_read(D(i)) == 0xd0d0_0000_0000 + i for i in SIMD_KEPT))
        return u.reg_read(UC_ARM64_REG_SP) == STACK + 0x80000, count[0], ok

    def said(*lines):
        """The log lines, the wand test build's own `wand:` lines left out."""
        return [l for l in logs if not l.startswith(build.TAG + 'wand:')] == (list(lines) if LOGGED else [])

    def pend(v=None):
        """The pending request's kind (0 none, 1 put on, 2 take off); with v, set it."""
        a = MOD + env.M.a('st') + build.ST_PKIND
        if v is not None: u.mem_write(a, struct.pack('<Q', v))
        return env.rd(a, 8)

    def run(n, keep=False, **kw):
        """n frames; returns [(frame, skipped)] for frames that logged or skipped vanilla. A request still pending from
        an earlier run is dropped first, unless keep."""
        if not keep: pend(0)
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

    def names(): return [c[0] for c in calls if c[0] != 'anim']

    def anims(): return [c[1:] for c in calls if c[0] == 'anim']

    def anim_expect():
        """The wand's ANIM_POST calls of the next put-on: odd calls of wand_fx post the chant first."""
        if not env.wand: return []
        return ([(6, 'PlayerChangeStickChant')] if env.var('wand_n') & 1 else []) + [(6, 'PlayerChangeStickChange')]

    def hold(fk=build.BTN_DOWN, hh=0, h=None):
        btn(); run(2); btn(fk, hh)
        return run((h or H) + 5)

    def fired_once(f, h=None): return len(f) == 1 and f[0][1] and (h or H) - 1 <= f[0][0] <= (h or H) + 1

    def logged_only(f):
        """A hold that sent nothing: the vanilla frame ran; with the log, one frame logged."""
        return (len(f) == 1 and not f[0][1] and H - 1 <= f[0][0] <= H + 1) if LOGGED else f == []

    u.mem_write(P, b'\0' * 0x4000); u.mem_write(P + build.PL_ACTION_HDR, HDR)
    u.mem_write(P + build.PL_ANIM, struct.pack("<Q", SCR + 0xa000))     # the wand test build's anim object
    u.mem_write(SCR + 0xa000, bytes(0x2000))                                 # empty (the scratch is a byte pattern): no int param chain
    suit(E); btn()
    pockets(p1=(OTHER, OTHER, WSI))
    assert not run(3), logs                        # no per-frame log, nothing called
    assert not calls, calls
    # put on (full key): the first wet suit in the pockets, pocket 1 slot 2
    want = anim_expect()
    f = hold(); r = req()
    print('put on: fired', f, logs); print('  calls', names()); print('  request', r[:4])
    assert fired_once(f) and said(build.TAG + 'on')
    print('  anim posts', anims()); assert anims() == want, anims()
    assert calls[0] == ('pd', SAVE_ROOT_VAL, 0, 1), calls[0]
    assert names() == ['pd', 'lock', 'note', 'set', 'unlock']
    assert calls[1] == ('lock', LOCKO) and calls[2] == ('note', NOTEO, PD, 0x1000, build.POCKET_SIZE)
    assert calls[3] == ('set', R, 2, E, 0) and calls[4] == ('unlock', UNLO)
    assert r[0] == build.ACT_OUTFIT and r[1] == [(WSI, build.SUIT_SLOT)] and r[2] == WSI and r[3] == 6 and r[4] == HDR
    # the hold is timed, not counted: at 60 fps it takes twice the frames; a little short of the time never fires
    suit(E); FPS[0] = 60; H60 = fire_frame(60)
    f = hold(h=H60); print('60 fps: fired', f); assert fired_once(f, H60) and req()[1] == [(WSI, build.SUIT_SLOT)]
    btn(); run(2); btn(build.BTN_DOWN); assert not run(H60 - 3); btn(); assert not run(2); FPS[0] = 30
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
    want = anim_expect()
    btn(); run(2); btn(jd=build.BTN_DOWN); f = run(H + 5); r = req()
    assert anims() == want, (anims(), want)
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
    # the Nook Stop gate: `nook` set and slot 975 clear -> the log says so and nothing is sent; set, or no nook row
    # -> as before. No player data: nothing at all
    suit(E); pockets(p1=(OTHER, OTHER, WSI)); btn(); run(2)
    env.setvar('nook', build.NOOK_ID); env.flag(0)
    f = hold(); r = req(); print('locked: fired', f, logs, names())
    assert logged_only(f) and r[0] == 0 and said(build.TAG + 'locked: buy it at the Nook Stop') and names() == ['pd']
    q(PDP, 0); f = hold(); r = req()
    assert not f and r[0] == 0 and not logs and names() == ['pd'], (f, logs)
    q(PDP, PD)
    env.flag(1); f = hold(); r = req(); print('bought: fired', f, logs)
    assert fired_once(f) and said(build.TAG + 'on') and r[1] == [(WSI, build.SUIT_SLOT)]
    env.flag(0); env.setvar('nook', 0); suit(E); f = hold(); r = req(); print('no nook row: fired', f, logs)
    assert fired_once(f) and said(build.TAG + 'on') and r[1] == [(WSI, build.SUIT_SLOT)] and 'lock' in names()
    suit(E); btn(); run(2)
    # S5, the check after the request (the stand-ins do not change the suit slot or the pockets: each case does what
    # the game would). Pocket 1 holds 20, so POCKET_SET's index is POCKET_ADD's slot in pocket 1
    DUE = build.HOLD_MS * 2 * FPS[0] // 1000 + 4                       # frames past 2 * HOLD_MS
    P1 = (OTHER, OTHER, WSI)
    pockets(p1=P1); suit(E); f = hold(); assert fired_once(f) and pend() == 1
    suit(WSI); run(1, keep=True)                                       # put on applied: the slot holds the item
    assert pend() == 0 and not calls and not logs, (pend(), calls, logs)
    btn(); run(DUE, keep=True); assert not calls and not logs
    pockets(p1=P1); suit(E); f = hold(); assert fired_once(f) and pend() == 1
    pockets(p1=(OTHER, OTHER, E))                                      # what the game's set did
    btn(); run(8, keep=True)                                           # put on, not yet due: nothing called
    assert pend() == 1 and not calls and not logs, (pend(), calls, logs)
    btn(build.BTN_DOWN); f = run(H + 5, keep=True); r = req()          # a hold while pending does nothing
    assert not f and r[0] == 0 and not calls and not logs and pend() == 1, (f, calls, logs)
    btn(); run(DUE, keep=True)                                         # put on dropped: past 2 * HOLD_MS
    print('put on dropped:', names(), logs)
    assert names() == ['pd', 'lock', 'note', 'set', 'unlock'] and calls[3] == ('set', R, 2, WSI, 0), calls
    assert said(build.TAG + 'put-on did not happen, suit back in the pockets') and pend() == 0
    run(DUE, keep=True); assert not calls and not logs                 # once only
    pockets(p1=P1); suit(E); hold(); pockets(p1=(OTHER, OTHER, OTHER))    # the emptied slot taken meanwhile: the add
    btn(); run(DUE, keep=True)
    assert names() == ['pd', 'lock', 'note', 'add', 'unlock'] and calls[3] == ('add', R, WSI, 0xff, 0xffffffff, 0), calls
    assert said(build.TAG + 'put-on did not happen, suit back in the pockets')
    pockets(p1=P1); suit(E); hold(); pockets(p1=(OTHER, OTHER, OTHER)); q(ADD_RET, 0)
    btn(); run(DUE, keep=True); q(ADD_RET, 1)
    assert said(build.TAG + 'put-on did not happen, pockets full') and names()[-1] == 'unlock' and pend() == 0
    # take off applied: the slot is empty
    pockets(p1=(OTHER, OTHER, E)); suit(WSI); f = hold(); assert fired_once(f) and pend() == 2
    suit(E); run(1, keep=True)
    assert pend() == 0 and not calls and not logs, (pend(), calls, logs)
    # take off dropped: the slot still holds the suit; POCKET_ADD reported slot 22 (pocket 2 slot 2), pocket 1 holds 5
    # (POCKET_SET's index is 5 + 2 = 7)
    q(ADD_SLOT, 22); pockets(p1=(OTHER,) * 5, n1=5, p2=(OTHER, OTHER)); suit(WSI); f = hold(); assert pend() == 2
    pockets(p1=(OTHER,) * 5, n1=5, p2=(OTHER, OTHER, WSI))               # what the game's add did
    btn(); run(8, keep=True); assert pend() == 2 and not calls and not logs      # not yet due
    run(DUE, keep=True)
    print('take off dropped:', names(), logs)
    assert names() == ['pd', 'lock', 'note', 'set', 'unlock'] and calls[3] == ('set', R, 7, E, 0), calls
    assert said(build.TAG + 'take-off did not happen, pocket copy removed') and pend() == 0
    # the reported slot no longer holds the Item (a stale slot): the first exact u64 match
    q(ADD_SLOT, 3); pockets(p1=(OTHER,) * 5, n1=5, p2=(OTHER, OTHER)); suit(WSI); hold()
    pockets(p1=(OTHER, OTHER, 0x1_0000_332c, 0x1_0000_332c, WSI), n1=5, p2=(OTHER, OTHER))   # slot 3: another variant
    btn(); run(DUE, keep=True)
    assert calls[3] == ('set', R, 4, E, 0), calls
    q(ADD_SLOT, 0xffffffff); pockets(p1=(OTHER,) * 5, n1=5, p2=(OTHER, OTHER)); suit(WSI); hold()
    pockets(p1=(OTHER, OTHER, 0x1_0000_332c, OTHER, OTHER), n1=5, p2=(OTHER, WSI))     # no slot: a scan
    btn(); run(DUE, keep=True)
    assert calls[3] == ('set', R, 6, E, 0) and pend() == 0, calls
    pockets(p1=(OTHER,) * 5, n1=5, p2=(OTHER, OTHER)); suit(WSI); hold(); btn(); run(DUE, keep=True)    # no copy left
    assert names() == ['pd'] and not logs and pend() == 0, (calls, logs)
    # pending survives leaving cWait (a paused or remote frame) and is checked on the next local frame
    pockets(p1=P1); suit(E); hold(); suit(WSI); run(3, keep=True, idx=1); run(3, keep=True, paused=1)
    assert pend() == 1; run(1, keep=True); assert pend() == 0
    print('S5 checks (applied, dropped, not yet due) pass')
    suit(E); pockets(p1=P1); btn(); run(2)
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


IDLE_MAX = 60                       # a hook's cheap path: the site, 3 gap words, the stub (about 30), the handler's first checks


def hook_tests(u, env, calls, logs, count):
    """The seven Nook Stop hooks, each entered from its site: h_load against a fake bcsv in mapped memory, h_list on a
    fake page, h_name on a fake message text object, h_buy and h_demo on a fake flow action, h_det on a fake Redeem
    page and list object, h_lbl on label strings. A fall-through is a code
    hook at site+4 (it stops the run there); a return to the caller is x30 = RET. Each call also checks that x1-x8,
    x19-x29, x30, sp and d8-d15 are what the caller gave, and that x0 is regs[0] as the handler left it."""
    TAG = build.TAG
    site = {h.name: h.site for h in build.HOOKS}
    rd, setvar, var = env.rd, env.setvar, env.var
    q = lambda a, v, n=8: u.mem_write(a, int(v).to_bytes(n, 'little'))
    st = {'fell': False}
    idle_regs = {}

    own = {MAIN + site[n] + 4 for n in ('List', 'Name', 'Label')}

    def stop(uc, a, sz, ud):
        if a in own and MOD <= uc.reg_read(X(30)) < MOD + 0x100000: return   # a handler's own call of the function
        st['fell'] = True; uc.emu_stop()
    for n in ('Load', 'List', 'Name', 'Buy', 'Demo', 'Details', 'Label'):
        u.hook_add(UC_HOOK_CODE, stop, None, MAIN + site[n] + 4, MAIN + site[n] + 4)
    VT10 = STUB + 0xc000                # the name object's vt[0x10] stand-in
    u.mem_write(VT10, asm('mov x0, #0\n' + CLOB, VT10))
    u.hook_add(UC_HOOK_CODE, lambda uc, a, sz, ud: calls.append(('vt10', uc.reg_read(X(0)))), None, VT10, VT10)

    def hcall(name, **regs):
        """Enter the hook's site as its caller; returns (fell through, x0 on return, instructions to the fall-through
        or the return, not counting the stand-ins)."""
        r = {i: 0x1111 * i for i in range(1, 30) if i not in (16, 17, 18)}
        r.update({int(k[1:]): v for k, v in regs.items()})
        if name not in idle_regs:
            # the displaced instruction (it runs before site+4) may change registers or push: learn its effect from a
            # call the handler does nothing in (nook 0, not armed), then every fall-through must match it
            keep = var('nook'), var('armed')
            setvar('nook', 0); setvar('armed', 0)
            idle_regs[name] = None
            hcall(name, **{**regs, **({'x0': 0} if name == 'Load' else {})})   # h_load ignores nook: null table
            idle_regs[name] = {i: v for i, v in st['delta'].items()}
            setvar('nook', keep[0]); setvar('armed', keep[1])
        st['fell'] = False; calls.clear(); logs.clear()
        for i, v in r.items(): u.reg_write(X(i), v)
        u.reg_write(UC_ARM64_REG_SP, STACK + 0x80000); u.reg_write(X(30), RET)
        for i in SIMD_KEPT: u.reg_write(D(i), 0xd0d0_0000_0000 + i)
        count[0], count[1] = 0, True
        u.emu_start(MAIN + site[name], RET, count=2_000_000)
        count[1] = False
        n = count[0] - (1 if st['fell'] else 0)
        after = [u.reg_read(X(i)) for i in range(31)] + [u.reg_read(UC_ARM64_REG_SP)]
        if st['fell']:
            if idle_regs[name] is not None:
                want = {i: idle_regs[name].get(i, r.get(i, STACK + 0x80000 if i == 31 else RET if i == 30 else 0)) for i in range(32)}
                bad = [i for i in [*range(0, 9), *range(19, 32)] if after[i] != want[i]]
                assert not bad, (name, 'registers differ from the idle fall-through', bad)
        else:
            bad = [i for i in [*range(1, 9), *range(19, 30)] if after[i] != r[i]]
            assert not bad, (name, 'changed', bad)
            assert after[31] == STACK + 0x80000 and after[30] == RET, name
        assert all(u.reg_read(D(i)) == 0xd0d0_0000_0000 + i for i in SIMD_KEPT), name
        full = {**r, 30: RET, 31: STACK + 0x80000}
        st['delta'] = {i: after[i] for i in full if after[i] != full[i]}
        logs[:] = [l for l in logs if not l.startswith((TAG + 'list', TAG + 'det '))]   # --debug lines
        return st['fell'], after[0], n

    def said(*lines): return logs == (list(lines) if LOGGED else [])

    idle = {}
    # ---- h_load ----------------------------------------------------------------------------------------------------
    RES, DAT, BC = NK + 0x30000, NK + 0x30100, NK + 0x40000
    EL = 548
    rng = random.Random(7)
    O_ID, O_KIND, O_ROUTE = 280, 112, 64
    PLAIN = (0x11111111, 0x22222222)

    def row(back, id_, kind, route):
        r = bytearray(rng.randrange(256) for _ in range(EL))
        struct.pack_into('<I', r, 0, back); struct.pack_into('<H', r, O_ID, id_)
        struct.pack_into('<I', r, O_KIND, kind); struct.pack_into('<I', r, O_ROUTE, route)
        return bytes(r)

    def table(rows, ext, hashes=(build.F_ID, build.F_KIND, build.F_ROUTE)):
        fields = [(0x1234, 8), (hashes[1], O_KIND), (0x5678, 200), (hashes[0], O_ID), (hashes[2], O_ROUTE), (0x9abc, 300)]
        ft = 0x1c if ext else 0xc
        body = bytearray(ft + 8 * len(fields))
        struct.pack_into('<IIHB', body, 0, len(rows), EL, len(fields), ext)
        for k, (hh, o) in enumerate(fields): struct.pack_into('<II', body, ft + 8 * k, hh, o)
        u.mem_write(BC, bytes(body) + b''.join(rows))
        q(RES + build.IP_DATA, DAT); q(DAT + build.IP_HDR, BC)
        return BC + len(body)

    def rows_of(base, n): return [bytes(u.mem_read(base + EL * i, EL)) for i in range(n)]

    DF, NA, BK = build.H_DUMMYFTR, build.H_NOTAVAIL, build.H_HOWTOBOOK
    ROUTE_X = 0x33333333

    def rowset(target=True):
        return [row(0x1000, 0x100, *PLAIN),
                row(0x1001, 0x500, DF, NA),                         # an earlier free row (not NOOK_ID)
                row(0x1002, build.TOOLRING_ID, *PLAIN),             # the template's id, another kind
                row(0x1003, build.TOOLRING_ID, BK, ROUTE_X),        # the template
                row(0x1004, 0x2591, BK, ROUTE_X),                   # a book of another id
                row(0x1005, 0x600, DF, ROUTE_X),                    # DummyFtr with a route
                row(0x1006, build.NOOK_ID, DF, NA) if target else row(0x1006, build.NOOK_ID, *PLAIN),
                row(0x1007, 0x700, DF, NA)]

    def load(rows, ext=0, **kw):
        base = table(rows, ext, **kw)
        setvar('nook', 0x999)
        fell, x0, n = hcall('Load', x0=RES)
        assert fell, 'h_load must fall through'
        return base, n

    def expect(rows, i):
        e = bytearray(rows[3]); e[0:4] = rows[i][0:4]; e[O_ID:O_ID + 2] = rows[i][O_ID:O_ID + 2]
        out = list(rows); out[i] = bytes(e)
        return out

    for ext in (0, 1):
        rows = rowset(); base, n = load(rows, ext)
        assert rows_of(base, len(rows)) == expect(rows, 6), f'ext {ext}: the target row is not the template with its own id'
        assert var('nook') == build.NOOK_ID and said(TAG + 'nook stop: row 0000043d'), logs
        print(f'load (a) ext {ext}: row 6 retyped, nook {var("nook"):#x}, {n} instructions')
    rows = rowset(); rows[6] = row(0x1006, build.NOOK_ID, BK, ROUTE_X)     # (a2) the tables zip's row won: kept
    base, n = load(rows)
    assert rows_of(base, 8) == rows and var('nook') == build.NOOK_ID, 'the tables row must be kept as it is'
    assert said(TAG + 'nook stop: from the tables, row 0000043d'), logs
    rows[3] = row(0x1003, build.TOOLRING_ID, DF, ROUTE_X); base, _ = load(rows)   # no template needed for it
    assert rows_of(base, 8) == rows and var('nook') == build.NOOK_ID and said(TAG + 'nook stop: from the tables, row 0000043d'), logs
    print(f'load (a2): row 0x43d already the book (tables zip): kept, nook {var("nook"):#x}, {n} instructions')
    rows = rowset(target=False); base, n = load(rows)                       # (b) the first free row
    assert rows_of(base, 8) == expect(rows, 1) and var('nook') == 0x500 and said(TAG + 'nook stop: row 00000500'), logs
    print('load (b): row 1 used, nook 0x500')
    rows = rowset(target=False); rows[1] = row(0x1001, 0x500, DF, ROUTE_X); rows[7] = row(0x1007, 0x700, *PLAIN)
    base, _ = load(rows)                                                    # (c) no free row
    assert rows_of(base, 8) == rows and var('nook') == 0 and said(TAG + 'nook stop: no free row, toggle unlocked'), logs
    rows = rowset(); rows[3] = row(0x1003, build.TOOLRING_ID, DF, ROUTE_X)  # (d) no template
    base, _ = load(rows)
    assert rows_of(base, 8) == rows and var('nook') == 0 and said(TAG + 'nook stop: no Tool Ring book row, toggle unlocked'), logs
    rows = rowset(); base, _ = load(rows, hashes=(build.F_ID, build.F_KIND, 0xdead))      # a field missing
    assert rows_of(base, 8) == rows and var('nook') == 0 and said(TAG + 'nook stop: ItemParam fields not found, toggle unlocked'), logs
    rows = rowset(); table(rows, 0)
    for what in ('data null', 'hdr null', 'res null'):                      # (e) nothing to read
        q(RES + build.IP_DATA, DAT); q(DAT + build.IP_HDR, BC)
        if what == 'data null': q(RES + build.IP_DATA, 0)
        if what == 'hdr null': q(DAT + build.IP_HDR, 0)
        setvar('nook', 0x999)
        fell, _, _ = hcall('Load', x0=0 if what == 'res null' else RES)
        assert fell and var('nook') == 0 and said(TAG + 'nook stop: no ItemParam table, toggle unlocked'), (what, logs)
    print('load (c) no free row, (d) no template, fields missing, (e) null table: nook 0, logged, fell through')

    # ---- h_list ----------------------------------------------------------------------------------------------------
    # h_list runs the filter itself (through the return slot, which ends at site+4): a code hook there stands in for
    # the filter's body when the caller is the module (x30 in MOD): it builds L from the page's Items of the tab,
    # sorted like the game (upgrades first, then by kind, ours among the goods), sets the count and returns.
    PAGE_A = NK
    NOOK = build.NOOK_ID
    N = build.PG_SLOTS
    E = build.EMPTY
    UP = (0x16db, 0x3963, 0x2405)                                           # upgrades first, as the game lists them
    TAIL = 0x9a00_0000_0000_0000                                            # the upper bytes of an Item are kept
    LARR, LPTRS, LVT = NK + 0x90000, NK + 0x91000, NK + 0x92000
    LFN0 = STUB + 0xc800                                                    # PAGE_A's L->vt[0x18] stand-in: returns LARR
    u.mem_write(LFN0, asm(f'{mov_imm("x0", LARR)}\n' + CLOB, LFN0))
    flt = {'skip': (), 'n': 0}                                              # ids of another tab; filter runs

    def sortkey(i):
        return (0, UP.index(i), 0) if i in UP else (1, 0x102, 1) if i == NOOK else (1, i, 0)

    def filt(uc, a, sz, ud):
        if not MOD <= uc.reg_read(X(30)) < MOD + 0x100000: return
        flt['n'] += 1
        sel = [(k, rd(PAGE_A + build.PG_ITEMS + 8 * k, 2)) for k in range(N)]
        sel = sorted([t for t in sel if t[1] != E and t[1] not in flt['skip']], key=lambda t: sortkey(t[1]))
        q(LARR, len(sel), 4); q(LARR + 8, LPTRS)
        for j, (k, _) in enumerate(sel): q(LPTRS + 8 * j, PAGE_A + build.PG_ITEMS + 8 * k)
        q(PAGE_A + build.PG_COUNT, len(sel), 4)
        uc.reg_write(UC_ARM64_REG_SP, uc.reg_read(UC_ARM64_REG_SP) + 0xc0)  # undo the displaced sub sp, #0xc0
        uc.reg_write(UC_ARM64_REG_PC, uc.reg_read(X(30)))
    u.hook_add(UC_HOOK_CODE, filt, None, MAIN + site['List'] + 4, MAIN + site['List'] + 4)

    def page(fill):
        u.mem_write(PAGE_A, b'\0' * (build.PG_ITEMS + 8 * N))
        for i in range(N): q(PAGE_A + build.PG_ITEMS + 8 * i, fill(i))
        q(PAGE_A + build.PG_LIST, LVT); q(LVT + 0x18, LFN0); q(LARR, 0xdead, 4)
        flt['n'] = 0

    def items(): return [rd(PAGE_A + build.PG_ITEMS + 8 * i, 8) for i in range(N)]
    def lids(): return [rd(rd(LPTRS + 8 * j, 8), 2) for j in range(rd(LARR, 4))]
    game = lambda i: (UP + (0x100, 0x101, 0x102, NOOK | TAIL, 0x103))[i] if i < 8 else E
    gitems = [game(i) for i in range(N)]
    page(game)
    setvar('nook', NOOK); setvar('listed', 0); setvar('listsrc', 0); env.flag(0)
    fell, _, n_list = hcall('List', x0=PAGE_A, x1=0x60)
    want = list(UP) + [NOOK, 0x100, 0x101, 0x102, 0x103]
    assert not fell and flt['n'] == 1 and lids() == want and items() == gitems, ([hex(x) for x in lids()], fell)
    assert said(TAG + 'nook stop: listed by the game (its route)', TAG + 'nook stop: listed at 00000003'), logs
    page(game); hcall('List', x0=PAGE_A)                                    # a second call: same place, no second log
    assert lids() == want and items() == gitems and not logs, ([hex(x) for x in lids()], logs)
    page(lambda i: (UP + (0x100,))[i] if i < 4 else E); hcall('List', x0=PAGE_A)    # not on the page: put in
    assert items()[:6] == list(UP) + [0x100, NOOK, E] and lids() == list(UP) + [NOOK, 0x100] and said(TAG + 'nook stop: not listed by the game, put on the page'), logs
    page(lambda i: UP[i] if i < 3 else E); hcall('List', x0=PAGE_A)         # only upgrades: after them
    assert lids() == list(UP) + [NOOK] and not logs
    page(lambda i: (0x101, NOOK, 0x100)[i] if i < 3 else E); hcall('List', x0=PAGE_A)  # no upgrades: first
    assert lids() == [NOOK, 0x100, 0x101] and said(TAG + 'nook stop: listed by the game (its route)', TAG + 'nook stop: listed at 00000000'), ([hex(x) for x in lids()], logs)
    page(lambda i: 0x100 + i); hcall('List', x0=PAGE_A)                     # no empty Item: left out, untouched
    assert items() == [0x100 + i for i in range(N)] and NOOK not in lids() and len(lids()) == N and not logs
    flt['skip'] = (NOOK,); page(game); hcall('List', x0=PAGE_A, x1=0x61)    # another tab: the filter leaves it out
    assert items() == gitems and NOOK not in lids() and not logs, logs
    flt['skip'] = ()
    page(game); env.flag(1)                                                 # bought: taken out, logged once
    fell, _, n_flag = hcall('List', x0=PAGE_A)
    assert not fell and items() == list(UP) + [0x100, 0x101, 0x102, 0x103] + [E] * (N - 7)
    assert lids() == list(UP) + [0x100, 0x101, 0x102, 0x103] and said(TAG + 'nook stop: bought, left out of the list'), logs
    page(lambda i: UP[i] if i < 3 else E); hcall('List', x0=PAGE_A)        # bought, not on the page: untouched
    assert items()[:4] == list(UP) + [E] and lids() == list(UP) and not logs
    env.flag(0); setvar('nook', 0); page(game)
    fell, _, n_idle = hcall('List', x0=PAGE_A)
    assert fell and flt['n'] == 0 and items() == gitems and not logs
    idle['list'] = n_idle
    u.mem_write(PD + build.REC_FLAGS, bytes(16)); setvar('nook', NOOK); setvar('listed', 0)   # no flag store: left out
    page(game); fell, _, _ = hcall('List', x0=PAGE_A)
    assert not fell and NOOK not in [x & 0xffff for x in items()] and NOOK not in lids()
    assert said(TAG + 'nook stop: bought, left out of the list'), logs
    u.mem_write(PD + build.REC_FLAGS, struct.pack('<QQ', env.FL, 0))
    print(f'list: placed after the upgrades in the sorted list (listed by the game: kept), put in when absent (logged), full page / '
          f'other tab untouched, bought / no store: taken out; {n_list} listed, {n_flag} flag set, {n_idle} idle')

    # ---- h_name ----------------------------------------------------------------------------------------------------
    OBJ, VT, BUF, ITEM = NK + 0x31000, NK + 0x31100, NK + 0x32000, NK + 0x38000
    q(OBJ, VT); q(VT + 0x10, VT10); q(OBJ + 0x18, BUF)
    # h_name runs GetItemName first (through the return slot, ending at site+4): a code hook there stands in for its
    # body when the caller is the module. It writes the row's label text into the buffer: none ('': the String
    # archive lacks our label, the terminator only) or the tables' name, and returns NAME_RET.
    NAME_RET, DATA_NAME = 0x5a5a, 'Swim Suit Swap (tables)'
    nm = {'text': ''}

    def gin(uc, a, sz, ud):
        if not MOD <= uc.reg_read(X(30)) < MOD + 0x100000: return
        calls.append(('gin', uc.reg_read(X(0)), uc.reg_read(X(1)), uc.reg_read(X(2))))
        b = rd(OBJ + 0x18, 8)
        if b: uc.mem_write(b, nm['text'].encode('utf-16-le') + bytes(2))
        uc.reg_write(X(0), NAME_RET)
        uc.reg_write(UC_ARM64_REG_SP, uc.reg_read(UC_ARM64_REG_SP) + 0x40)  # undo the displaced stp x29, x30, [sp, #-0x40]!
        uc.reg_write(UC_ARM64_REG_PC, uc.reg_read(X(30)))
    u.hook_add(UC_HOOK_CODE, gin, None, MAIN + site['Name'] + 4, MAIN + site['Name'] + 4)

    def name(cap, itemid, nook=NOOK, item_ptr=ITEM):
        u.mem_write(BUF, b'\xaa' * 0x100); q(OBJ + 0x20, cap, 4); q(OBJ + 0x28, 0xffffffff, 4)
        q(ITEM, itemid | 0x1_0000_0000)
        setvar('nook', nook)
        return hcall('Name', x0=OBJ, x1=item_ptr, x2=0x77)

    for cap in (0x80, 5, 1, 0):
        fell, x0, n = name(cap, NOOK)
        text = build.NOOK_NAME[:max(cap - 1, 0)]
        want = (text.encode('utf-16-le') + bytes(2)) if cap >= 1 else bytes(2)     # cap 0: the function's terminator
        buf = bytes(u.mem_read(BUF, 0x100))
        assert not fell and x0 == NAME_RET, (cap, fell, hex(x0))
        assert [c for c in calls if c[0] in ('vt10', 'gin')] == [('gin', OBJ, ITEM, 0x77), ('vt10', OBJ)], (cap, calls)
        assert buf[:len(want)] == want and buf[len(want):] == b'\xaa' * (0x100 - len(want)), (cap, buf[:40])
        assert rd(OBJ + 0x28, 4) == 0 and not logs, cap
    print(f'name: {build.NOOK_NAME!r} written (cap 0x80), cut to 4 chars (cap 5), terminator only (cap 1), nothing (cap 0)')
    nm['text'] = DATA_NAME                                                  # the tables' String archive won: kept
    fell, x0, n_data = name(0x80, NOOK)
    want = DATA_NAME.encode('utf-16-le') + bytes(2)
    assert not fell and x0 == NAME_RET and [c for c in calls if c[0] in ('vt10', 'gin')] == [('gin', OBJ, ITEM, 0x77)], calls
    assert bytes(u.mem_read(BUF, len(want))) == want and rd(OBJ + 0x28, 4) == 0xffffffff and not logs
    nm['text'] = ''
    q(OBJ + 0x18, 0); fell, x0, _ = name(0x80, NOOK)                        # no buffer: nothing written
    assert not fell and x0 == NAME_RET and not [c for c in calls if c[0] == 'vt10'] and rd(OBJ + 0x28, 4) == 0xffffffff
    q(OBJ + 0x18, BUF)
    print(f"name: the tables' name kept (no reset, no write), no buffer: untouched; {n_data} instructions")
    for what, kw in (('other id', dict(itemid=NOOK + 1)), ('nook 0', dict(itemid=NOOK, nook=0)),
                     ('null Item*', dict(itemid=NOOK, item_ptr=0))):
        fell, x0, n = name(0x80, **kw)
        assert fell and not [c for c in calls if c[0] == 'vt10'], what
        assert bytes(u.mem_read(BUF, 0x100)) == b'\xaa' * 0x100 and rd(OBJ + 0x28, 4) == 0xffffffff, what
        idle['name ' + what] = n
    print('name: other id, nook 0, null Item*: fell through, buffer untouched')

    # ---- h_buy -----------------------------------------------------------------------------------------------------
    ACT, CTX, RESU, P, S = NK + 0x33000, NK + 0x34000, NK + 0x35000, NK + 0x36000, NK + 0x37000
    q(ACT + build.ACT_CTX, CTX); q(CTX + build.CTX_RESULTS, RESU)
    q(MAIN + build.SHOP_SINGLETON, P); q(P + build.S_PTR, S)
    q(ACT, ACT)                                                             # regs[0] = the action: x0 below

    def buy(sel, nook=NOOK, flag=0, idx=0, ctx=CTX, default=0):
        q(S + build.S_SELECTED, sel, 2); setvar('nook', nook); setvar('armed', 0); env.flag(flag)
        u.mem_write(CTX + build.CTX_PLAYER, bytes([idx])); q(ACT + build.ACT_CTX, ctx)
        u.mem_write(MAIN + build.FLOW_PLAYER_DEFAULT, bytes([default]))
        for i in range(8): q(RESU + build.RESULTS_BASE + 4 * i, 0xdead0000 + i, 4)
        return hcall('Buy', x0=ACT)

    res = lambda: [rd(RESU + build.RESULTS_BASE + 4 * i, 4) for i in range(8)]
    kept = [0xdead0000 + i for i in range(8)]
    zero = [0 if i in build.RESULT_IDX else k for i, k in enumerate(kept)]
    fell, _, n_buy = buy(NOOK)
    assert fell and env.getflag() == 1 and res() == zero and var('armed') == 1 and said(TAG + 'nook stop: bought'), (res(), logs)
    fell, _, n_other = buy(NOOK + 1)
    assert fell and env.getflag() == 0 and res() == kept and var('armed') == 0 and not logs
    fell, _, _ = buy(0xffff)
    assert fell and env.getflag() == 0 and res() == kept and var('armed') == 0 and not logs
    fell, _, _ = buy(NOOK, idx=9)                                           # an index of 8 or more: no flag, the rest as before
    assert fell and env.getflag() == 0 and res() == zero and var('armed') == 1 and said(TAG + 'nook stop: bought, flag not set'), logs
    fell, _, _ = buy(NOOK, ctx=0, default=0)                                # no ctx: the flow's default player
    assert fell and env.getflag() == 1 and res() == kept and var('armed') == 1 and said(TAG + 'nook stop: bought'), logs
    fell, _, _ = buy(NOOK, ctx=0, default=9)
    assert fell and env.getflag() == 0 and var('armed') == 1 and said(TAG + 'nook stop: bought, flag not set'), logs
    q(MAIN + build.SHOP_SINGLETON, 0); fell, _, _ = buy(NOOK)               # no shop singleton: the selection is unknown
    assert fell and env.getflag() == 0 and var('armed') == 0 and not logs
    q(MAIN + build.SHOP_SINGLETON, P)
    fell, _, n_buy0 = buy(NOOK, nook=0)
    assert fell and env.getflag() == 0 and res() == kept and var('armed') == 0 and not logs
    idle['buy'] = n_buy0; idle['buy sel != nook'] = n_other
    print('buy: flag 975 set, results 2 and 3 zeroed, armed, logged; other item / nook 0: untouched')

    # ---- h_demo ----------------------------------------------------------------------------------------------------
    def demo(sel, armed, nook=NOOK):
        q(S + build.S_SELECTED, sel, 2); setvar('nook', nook); setvar('armed', armed)
        return hcall('Demo', x0=ACT)

    fell, x0, n = demo(NOOK, 1)
    assert not fell and x0 == 1 and var('armed') == 0 and said(TAG + 'nook stop: get demo skipped'), (fell, x0, logs)
    fell, x0, n_unarmed = demo(NOOK, 0)
    assert fell and var('armed') == 0 and not logs
    fell, x0, n_o = demo(NOOK + 1, 1)
    assert fell and var('armed') == 0 and not logs
    fell, x0, _ = demo(NOOK, 0, nook=0)
    assert fell and not logs
    idle['demo'] = n_unarmed; idle['demo armed, other item'] = n_o
    print('demo: armed + nook item -> returns 1, armed cleared, logged; not armed: fell through; armed, other item: cleared')


    # ---- h_det -----------------------------------------------------------------------------------------------------
    PG, EV, ARR, ITEMS, IT = NK + 0x60000, NK + 0x85000, NK + 0x81000, NK + 0x82000, NK + 0x83000
    L = PG + build.PG_LIST; LBUF = NK + 0x84000; VTL = NK + 0x80000
    LFN = STUB + 0xc400                 # L->vt[0x18] stand-in: returns ARR
    u.mem_write(LFN, asm(f'{mov_imm("x0", ARR)}\n' + CLOB, LFN))
    u.hook_add(UC_HOOK_CODE, lambda uc, a, sz, ud: calls.append(('items', uc.reg_read(X(0)))), None, LFN, LFN)
    q(L, VTL); q(VTL + 0x18, LFN); q(ARR + 8, ITEMS)
    for k in range(4): q(ITEMS + 8 * k, IT + 0x10 * k); q(IT + 0x10 * k, 0x100 + k)

    def det(item, nook=NOOK, event=0, count=4, slot=2, row=1, cap=8, req=-1):
        if row < 4: q(IT + 0x10 * row, item, 2)
        q(ARR, count, 4); q(PG + build.PG_CURSOR, slot, 4)
        for k in range(8): q(PG + build.PG_ROWS + 4 * k, row if k == (slot if slot < 8 else 0) else 7, 4)
        q(L + build.L_LABEL, LBUF); q(L + build.L_CAP, cap, 4); u.mem_write(LBUF, b'\xaa' * 0x40)
        q(L + build.L_STATE, 0x55, 4); u.mem_write(PG + build.PG_REQ_I, bytes([3]))
        for k in range(4): q(PG + build.PG_REQ + 4 * k, 2, 4)
        q(PG + build.PG_REQ + 4 * 3, req & 0xffffffff, 4)
        q(EV + 0x10, event, 4); setvar('nook', nook)
        r = hcall('Details', x0=PG, x1=EV)
        for k in range(4): q(IT + 0x10 * k, 0x100 + k, 2)
        return r

    lab = lambda: bytes(u.mem_read(LBUF, 0x40))
    want_lab = build.DT_LABEL.encode() + b'\0'
    for slot in (2, 9):                                                     # a slot of 8 or more reads slot 0, as the game
        fell, x0, n_det = det(NOOK, slot=slot)
        assert not fell and x0 == 1 and lab() == want_lab + b'\xaa' * (0x40 - len(want_lab)), (slot, fell, lab()[:16])
        assert rd(L + build.L_STATE, 4) == 3 and rd(PG + build.PG_REQ + 12, 4) == 4, slot
        assert ('items', L) in calls and said(TAG + 'nook stop: details'), (calls, logs)
    fell, x0, _ = det(NOOK, req=1)                                          # a pending request is kept
    assert not fell and x0 == 1 and rd(L + build.L_STATE, 4) == 3 and rd(PG + build.PG_REQ + 12, 4) == 1
    fell, _, _ = det(NOOK, cap=len(want_lab))                               # just fits
    assert not fell and lab()[:len(want_lab)] == want_lab
    for what, kw in (('other id', dict(item=NOOK + 1)), ('nook 0', dict(item=NOOK, nook=0)),
                     ('event 1', dict(item=NOOK, event=1)), ('row out of range', dict(item=NOOK, row=4, count=4)),
                     ('no items', dict(item=NOOK, count=0)), ('label too small', dict(item=NOOK, cap=len(want_lab) - 1))):
        fell, _, n = det(**kw)
        assert fell and lab() == b'\xaa' * 0x40 and rd(L + build.L_STATE, 4) == 0x55 and rd(PG + build.PG_REQ + 12, 4) == 0xffffffff, what
        assert not logs, (what, logs)
        if what == 'nook 0': idle['details ' + what] = n            # 'other id' runs only on an X press
    print(f'details: label {build.DT_LABEL!r}, state 3, request 4 (pending kept), logged; other id, nook 0, event 1, '
          f'row out of range, no items, label too small: fell through, untouched; {n_det} instructions')

    # ---- h_lbl -----------------------------------------------------------------------------------------------------
    KEY, MSBT, RES = NK + 0x86000, NK + 0x88000, NK + 0x87000
    q(MSBT, NK + 0x89000)
    # h_lbl runs the lookup first (through the return slot, ending at site+4; the displaced ldr x10, [x0] moves no
    # sp): a code hook there stands in for it when the caller is the module. It writes lk['res'] to [x8]: a miss
    # {0, 0}, the lookup's error {0, -1}, or a found text {FOUND, 5} (the tables' Dialog archive won).
    FOUND = NK + 0x8a000
    lk = {'res': (0, 0)}

    def look(uc, a, sz, ud):
        if not MOD <= uc.reg_read(X(30)) < MOD + 0x100000: return
        calls.append(('look', uc.reg_read(X(0)), uc.reg_read(X(1)), uc.reg_read(X(8))))
        uc.mem_write(uc.reg_read(X(8)), struct.pack('<QI', lk['res'][0], lk['res'][1] & 0xffffffff))
        uc.reg_write(UC_ARM64_REG_PC, uc.reg_read(X(30)))
    u.hook_add(UC_HOOK_CODE, look, None, MAIN + site['Label'] + 4, MAIN + site['Label'] + 4)

    def lbl(label):
        if label is not None: u.mem_write(KEY, label + b'\0')
        u.mem_write(RES, b'\xaa' * 16)
        return hcall('Label', x0=MSBT, x1=0 if label is None else KEY, x8=RES)

    fell, _, n_lbl = lbl(b'3019')                                           # learns the idle fall-through first
    for what in (b'3019', b'SwimSuitSwap', build.DT_LABEL.encode()[:-1], build.DT_LABEL.encode() + b'X', build.DT_LABEL.lower().encode(), b'', None):
        fell, _, n = lbl(what)
        assert fell and bytes(u.mem_read(RES, 16)) == b'\xaa' * 16 and not logs, what
    idle['label'] = n_lbl
    fell, x0, n = lbl(build.DT_LABEL.encode())
    tp, tl = rd(RES, 8), rd(RES + 8, 4)
    assert not fell and x0 == MSBT and tl == len(build.DT_TEXT) and rd(RES + 12, 4) == 0xaaaaaaaa, (fell, hex(x0), tl)
    got = bytes(u.mem_read(tp, 2 * tl + 2)).decode('utf-16-le')
    assert got == build.DT_TEXT + '\0' and MOD <= tp < MOD + 0x100000 and not logs, got
    assert [c for c in calls if c[0] == 'look'] == [('look', MSBT, KEY, RES)], calls
    lk['res'] = (0, -1); fell, x0, _ = lbl(build.DT_LABEL.encode())          # the lookup's error: ours too
    assert not fell and x0 == MSBT and rd(RES, 8) == tp and rd(RES + 8, 4) == len(build.DT_TEXT)
    lk['res'] = (FOUND, 5); fell, x0, n_found = lbl(build.DT_LABEL.encode())  # found in the loaded data: kept
    assert not fell and x0 == MSBT and rd(RES, 8) == FOUND and rd(RES + 8, 4) == 5 and not logs
    lk['res'] = (0, 0)
    print(f"label: a miss or an error -> DT_TEXT; found in the tables' Dialog archive -> kept ({n_found} instructions)")
    print(f'label: {build.DT_LABEL!r} -> {tl} chars of DT_TEXT (terminated), {n} instructions; '
          f'other labels, prefixes, null: fell through ({n_lbl} instructions idle)')

    for k, v in idle.items():
        hook, _, case = k.partition(' ')
        print(f'IDLE {hook} {v}' + (f'   ({case})' if case else ''))
        assert build.DEBUG or v <= (40 if case in ('', 'nook 0') else IDLE_MAX), (k, v)   # --debug logs every entry; nook 0 / not armed: site + gaps + stub


if __name__ == '__main__':
    main()
