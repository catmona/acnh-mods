"""Build the outfit-swap mod for ACNH 3.0.3 (main build ff1d1c05...).

Usage: build.py <profile> <out dir> [--main <decompressed main image>] [--peanuts-tables <dir>]
  profile  probe   logs the outfit-change path (RequestAction, OutfitChange, wear) with svc OutputDebugString
           release the mod: D-pad Down held 40 frames while the local player stands idle (cWait) wears the wet
                   suit through the game's own OutfitChange action, or takes it off and puts back the recorded
                   outfit. Needs HasGottenMarinesuit. No items move
  --main   the user's own main, decompressed (tools in acnh-qol-peanuts: nso.py). Checks every site and gap.
  --peanuts-tables  a folder with main.changed.tsv files (Peanuts' rewritten words) and qol_sites.tsv / qol_bindings.tsv
                    (QoL's patch sites and the run-time bindings its subsdk6 checks, 5 words each) to avoid.

Writes <out>/outfit-swap-<profile>.zip in Atmosphere layout:
  atmosphere/contents/01006F8002326000/exefs/subsdk7
  atmosphere/exefs_patches/outfit-swap/<build id>.ips
Peanuts' Install mod > Zip file reads the same layout. Nothing here holds game code: the IPS words are our branches
plus each hooked function's first instruction (a standard prologue, written out below as assembly)."""
import sys, os, struct, glob
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from modkit import (Hook, Module, hook_words, ips32, check_main, mov_imm, addr, zipfile_bytes, BUILD_ID, TITLE,
                    NNMAIN, SLOTS)

SET = 'outfit-swap'
TAG = '[outfit-swap] '
VERSION = '0.2'

# ---- shared assembly -------------------------------------------------------------------------------------------

def stub(i, h):
    """Entry stub of hook i: save, call handler, restore, back through gap3 (or ret when the handler says so)."""
    # x18 is left alone: Peanuts rewrites every instruction that names it, and nothing here changes it
    pair = lambda op, k: f'{op[:2]}r x19, [sp, #0x98]' if k == 18 else f'{op} x{k}, x{k+1}, [sp, #{8*k:#x}]'
    save = '\n'.join(pair('stp', k) for k in range(0, 30, 2))
    load = '\n'.join(pair('ldp', k) for k in range(0, 30, 2))
    return f'''
stub_{i}:
sub sp, sp, #0x110
{save}
str x30, [sp, #0xf0]
mrs x16, nzcv
str x16, [sp, #0xf8]
mov x0, sp
bl h_{h.handler}
str x0, [sp, #0x100]
ldr x16, [sp, #0xf8]
msr nzcv, x16
{load}
ldr x30, [sp, #0xf0]
ldr x16, [sp, #0x100]
add sp, sp, #0x110
cbnz x16, stub_{i}_ret
{addr_ld('x16', M.a(f'ret_{i}'))}
br x16
stub_{i}_ret:
ret
'''


def addr_ld(reg, off):
    return f'adrp {reg}, {off & ~0xfff:#x}\nldr {reg}, [{reg}, #{off & 0xfff:#x}]'


def init(hooks):
    """DT_INIT: main_base from nnMain, check the IPS words, set the return slots, then the main bss slots."""
    checks = []
    for i, h in enumerate(hooks):
        for off, d in hook_words(h, i):
            for k in range(0, len(d), 4):
                w = struct.unpack_from('<I', d, k)[0]
                checks.append(f'{mov_imm("x9", off + k)}\nldr w10, [x20, x9]\n{mov_imm("x11", w)}\ncmp w10, w11\nb.ne init_bad')
    rets = []
    for i, h in enumerate(hooks):
        rets.append(f'{addr("x9", M.a(f"ret_{i}"))}\n{mov_imm("x10", h.gaps[2])}\nadd x10, x20, x10\nstr x10, [x9]')
    slots = []
    for i, h in enumerate(hooks):
        slots.append(f'{mov_imm("x9", SLOTS + 8 * i)}\nadd x9, x20, x9\nadr x10, stub_{i}\nstr x10, [x9]')
    return f'''
init:
stp x29, x30, [sp, #-0x30]!
mov x29, sp
stp x19, x20, [sp, #0x10]
stp x21, x22, [sp, #0x20]
{addr_ld('x8', M.a('got_nnmain'))}
{mov_imm('x9', NNMAIN)}
sub x20, x8, x9
{addr('x9', M.a('main_base'))}
str x20, [x9]
{chr(10).join(checks)}
{chr(10).join(rets)}
dmb ish
{chr(10).join(slots)}
{addr('x0', M.s(TAG + VERSION + ' (' + PROFILE + '): ' + str(len(hooks)) + ' hooks on'))}
bl dbg
b init_end
init_bad:
{addr('x0', M.s(TAG + 'main does not match 3.0.3 with this IPS: hooks off'))}
bl dbg
init_end:
ldp x21, x22, [sp, #0x20]
ldp x19, x20, [sp, #0x10]
ldp x29, x30, [sp], #0x30
ret
'''


LIB = r'''
dbg:
mov x1, x0
dbg_len:
ldrb w2, [x1], #1
cbnz w2, dbg_len
sub x1, x1, x0
sub x1, x1, #1
svc #0x27
ret

lstr:
ldrb w1, [x0], #1
cbz w1, lstr_end
strb w1, [x19], #1
b lstr
lstr_end:
ret

lhex:
lsl x2, x1, #2
lhex_loop:
subs x2, x2, #4
b.lt lhex_end
lsr x3, x0, x2
and x3, x3, #0xf
add x4, x3, #0x30
add x5, x3, #0x57
cmp x3, #10
csel x4, x4, x5, lo
strb w4, [x19], #1
b lhex_loop
lhex_end:
ret

lbytes:
cbz x1, lbytes_end
ldrb w2, [x0], #1
lsr w3, w2, #4
and w2, w2, #0xf
add w4, w3, #0x30
add w5, w3, #0x57
cmp w3, #10
csel w4, w4, w5, lo
strb w4, [x19], #1
add w4, w2, #0x30
add w5, w2, #0x57
cmp w2, #10
csel w4, w4, w5, lo
strb w4, [x19], #1
sub x1, x1, #1
b lbytes
lbytes_end:
ret

lflush:
mov x0, x20
sub x1, x19, x20
svc #0x27
mov x19, x20
ret
'''


class H:
    """Handler body builder. Registers: x21 = saved regs, x22 = main_base, x20/x19 = log buffer start/cursor."""
    def __init__(self, name):
        self.name, self.lines = name, []

    def __call__(self, *ls): self.lines.extend(ls); return self

    def s(self, text): return self(addr('x0', M.s(text)), 'bl lstr')

    def hexr(self, src, n=16): return self(f'mov x0, {src}', f'mov x1, #{n}', 'bl lhex')

    def reg(self, k, n=16): return self(f'ldr x0, [x21, #{8*k:#x}]', f'mov x1, #{n}', 'bl lhex')

    def lr_rel(self, k=30):
        """regs[k] as main+offset."""
        return self(f'ldr x0, [x21, #{8*k:#x}]', 'sub x0, x0, x22', 'mov x1, #8', 'bl lhex')

    def bytes_at(self, ptr_reg, n):
        return self(f'mov x0, {ptr_reg}', f'mov x1, #{n:#x}', 'bl lbytes')

    def flush(self): return self('bl lflush')

    def asm(self, ret=0):
        """ret: the constant the handler returns, or 'slot': what the body stored at [sp, #RESULT] (0 unless
        stored; non-zero makes the stub return from the hooked function instead of running it)."""
        slot = ret == 'slot'
        return f'''
h_{self.name}:
stp x29, x30, [sp, #-0x60]!
mov x29, sp
stp x19, x20, [sp, #0x10]
stp x21, x22, [sp, #0x20]
stp x23, x24, [sp, #0x30]
stp x25, x26, [sp, #0x40]
sub sp, sp, #0x400
{f'str xzr, [sp, #{RESULT:#x}]' if slot else ''}
mov x20, sp
mov x19, sp
mov x21, x0
{addr_ld('x22', M.a('main_base'))}
{chr(10).join(self.lines)}
{f'ldr x9, [sp, #{RESULT:#x}]' if slot else f'mov x9, #{ret}'}
add sp, sp, #0x400
ldp x25, x26, [sp, #0x40]
ldp x23, x24, [sp, #0x30]
ldp x21, x22, [sp, #0x20]
ldp x19, x20, [sp, #0x10]
ldp x29, x30, [sp], #0x60
mov x0, x9
ret
'''


# a handler's 0x400-byte frame: log line from 0 up (keep lines under 0x300), BUF the 0x80-byte action data,
# RESULT the return slot, then npad_call (0x3c0-0x3e7, 0x3f8) and the flag check name key (0x3e0) and index (0x3f0)
BUF = 0x300
RESULT = 0x3b8


# ---- probe profile ---------------------------------------------------------------------------------------------

PROBE_HOOKS = [
    # (RequestAction 0x2272704 is a QoL run-time binding: not hooked. Its data pointer may be null.)
    # the OutfitChange action handler (action 0x26): (player, player+0x18e0 action data)
    Hook('OutfitChange', 0x2322b50, 'sub sp, sp, #0x60', (0x2382f24, 0x239a334, 0x239dcc4), 'och'),
    # its item loop: (byte*, action data); items at +0x20 (8 x {Item, u8}), count at +0x68
    Hook('OutfitItems', 0x23232e0, 'sub sp, sp, #0xb0', (0x23dcaa4, 0x23e13a4, 0x23e8744), 'oci'),
    # wear or pocket one item: (player info, Item*, 1, -1)
    Hook('WearItem', 0x2371f38, 'sub sp, sp, #0x70', (0x2405e84, 0x24068c4, 0x240c3d4), 'wear'),
    # RingMenuToolsPage vtable (main+0x4a0c938) slots 25 and 77, its own methods: which one runs per frame
    Hook('RingPage25', 0x30e21b0, 'sub sp, sp, #0xd0', (0x3002454, 0x30055f4, 0x3005664), 'rg25'),
    Hook('RingPage77', 0x30e253c, 'sub sp, sp, #0x100', (0x3005e44, 0x3006b34, 0x30084c4), 'rg77'),
    # the shared state machine's change-state (sm, id): RequestAction ends here with the action id, and most action
    # requests are inlined copies of it. QoL binds its first 5 words, so the site is the 6th (x1 = id, x30 = the
    # caller's return, x29 = this frame). Logs only id 0x26 (OutfitChange), at most 48 times
    Hook('ChangeState', 0x3dbb174, 'mov x20, x0', (0x3d81184, 0x3d82614, 0x3d841b4), 'sc'),
]


def probe_handlers():
    hs = []
    h = H('och')
    h.s('OC lr=').lr_rel().s(' p=').reg(0, 10).s(' a=').reg(1, 10).s(' d=')
    h('ldr x23, [x21, #0x8]').bytes_at('x23', 0x7a).flush()
    hs.append(h)
    h = H('oci')
    h.s('OI lr=').lr_rel().s(' x0=').reg(0, 10).s(' x1=').reg(1, 10).s(' d=')
    h('ldr x23, [x21, #0x8]').bytes_at('x23', 0x70).flush()
    hs.append(h)
    h = H('wear')
    h.s('WR lr=').lr_rel().s(' up=')
    h('ldr x0, [x21, #0xe8]', 'cbz x0, wr_noup', 'ldr x0, [x0, #8]', 'sub x0, x0, x22', 'wr_noup:', 'mov x1, #8', 'bl lhex')
    h.s(' x0=').reg(0, 10).s(' x1=').reg(1, 10).s(' w2=').reg(2, 8).s(' w3=').reg(3, 8).s(' it=')
    # the item only when x1 points into the stack (within 1 MiB of sp): every caller seen passes a stack Item
    h('ldr x23, [x21, #0x8]', 'add x24, x21, #0x110', 'subs x0, x23, x24', 'cneg x0, x0, mi',
      'mov x1, #0x100000', 'cmp x0, x1', 'b.hs wr_noit')
    h.bytes_at('x23', 8)
    h('wr_noit:').flush()
    hs.append(h)
    hs += [ring_probe('rg25'), ring_probe('rg77')]
    M.var('sc_n', 8, bss=True)
    h = H('sc')
    h('ldr x9, [x21, #0x8]', 'cmp w9, #0x26', 'b.ne sc_end', addr('x9', M.a('sc_n')), 'ldr x10, [x9]',
      'cmp x10, #48', 'b.hs sc_end', 'add x10, x10, #1', 'str x10, [x9]')
    h.s('SC lr=').lr_rel().s(' up=')
    h('ldr x0, [x21, #0xe8]', 'cbz x0, sc_noup', 'ldr x0, [x0]', 'cbz x0, sc_noup', 'ldr x0, [x0, #8]', 'sub x0, x0, x22',
      'sc_noup:', 'mov x1, #8', 'bl lhex')
    h.s(' sm=').reg(0, 10).s(' d=')
    h('ldr x23, [x21, #0x0]').bytes_at('x23', 0x30).flush()
    h('sc_end:')
    hs.append(h)
    return hs


# main offsets the ring probe reads (3.0.3)
PLT_NPAD_FULLKEY = 0x3f05550      # nn::hid::GetNpadStates(NpadFullKeyState*, int, const u32&)
PLT_NPAD_HANDHELD = 0x3f05580     # nn::hid::GetNpadStates(NpadHandheldState*, int, const u32&)
GOT_GAME = 0x4ab3960              # -> the game object; its pad object pointer is at +0xf5b20 (u16 buttons at +8)
FLAG_CHECK = 0x264bce0            # (const u8* player index, const {vtbl, char*}* name) -> w0 != 0 when set
GOT_NAMEKEY_VT = 0x4ab2020        # [this] + 0x10 is the name key's vtable
STR_MARINESUIT = 0x3fab0e4        # "HasGottenMarinesuit" in main's ro
LOCAL_PLAYER = 0x538e168          # u8: the local player's index


def npad_call(h, plt, npad_id, out):
    """Buttons (u64) of one npad into callee-saved `out`. Uses sp+0x3c0..0x3fc of the handler's buffer."""
    return h(f'add x0, sp, #0x3c0', 'str xzr, [x0, #8]', f'mov w9, #{npad_id:#x}', 'str w9, [sp, #0x3f8]',
             'mov w1, #1', 'add x2, sp, #0x3f8', mov_imm('x9', plt), 'add x9, x22, x9', 'blr x9',
             f'ldr {out}, [sp, #0x3c8]')


def ring_probe(name):
    """A tool ring page method: count calls; log every npad button change and every 64th call with the game pad
    object, the HasGottenMarinesuit flag and the caller."""
    cnt, last = M.var(f'{name}_n', 8, bss=True) or f'{name}_n', f'{name}_last'
    M.var(last, 8, bss=True)
    h = H(name)
    h(addr('x9', M.a(cnt)), 'ldr x10, [x9]', 'add x10, x10, #1', 'str x10, [x9]', 'mov x26, x10')
    npad_call(h, PLT_NPAD_FULLKEY, 0, 'x23')
    npad_call(h, PLT_NPAD_HANDHELD, 0x20, 'x24')
    h('orr x25, x23, x24', addr('x9', M.a(last)), 'ldr x10, [x9]', 'str x25, [x9]', 'cmp x10, x25',
      f'b.ne {name}_log', 'and x10, x26, #0x3f', 'cmp x10, #1', f'b.ne {name}_end', f'{name}_log:')
    h.s(name.upper() + ' n=').hexr('x26', 6).s(' fk=').hexr('x23', 6).s(' hh=').hexr('x24', 6)
    h.s(' lr=').lr_rel().s(' this=').reg(0, 10).s(' x1=').reg(1, 10).s(' gp=')
    h(mov_imm('x9', GOT_GAME), 'add x9, x22, x9', 'ldr x9, [x9]', f'cbz x9, {name}_nogp', 'ldr x9, [x9]', f'cbz x9, {name}_nogp',
      mov_imm('x10', 0xf5b20), 'ldr x23, [x9, x10]', f'cbz x23, {name}_nogp')
    h.bytes_at('x23', 0x18)
    h(f'{name}_nogp:')
    h.s(' mf=')
    h(mov_imm('x9', LOCAL_PLAYER), 'ldrb w9, [x22, x9]', 'mov w10, #0xff', 'cmp w9, #8', 'csel w9, w9, w10, lo',
      'strb w9, [sp, #0x3f0]', mov_imm('x9', GOT_NAMEKEY_VT), 'add x9, x22, x9', 'ldr x9, [x9]',
      'add x9, x9, #0x10', mov_imm('x10', STR_MARINESUIT), 'add x10, x22, x10', 'add x11, sp, #0x3e0', 'stp x9, x10, [x11]',
      'add x0, sp, #0x3f0', 'add x1, sp, #0x3e0', mov_imm('x9', FLAG_CHECK), 'add x9, x22, x9', 'blr x9',
      'and x0, x0, #0xff')
    h.hexr('x0', 2).s(' pl=')
    h(mov_imm('x9', LOCAL_PLAYER), 'ldrb w0, [x22, x9]')
    h.hexr('x0', 2).flush()
    h(f'{name}_end:')
    return h


# ---- release profile: design A (wand-style, the lead 10:40 AM): no item moves, the vanilla OutfitChange action -----

WAIT_SITE = 0x226af00             # the player's cWait (state 0x5) update: (player); per frame, only free and on land
SAVE_ROOT = 0x54021a0             # main bss: the save root pointer OutfitItems passes to PLAYER_SAVE
PLAYER_SAVE = 0x2483354           # (save root, const u8* player index, 1) -> the player's save record or 0
REQUEST_ACTION = 0x2272704        # (player, id <= 0x148, data*): copies 0x7a bytes to player+0x1860, changes state
ACT_OUTFIT = 0x26                 # OutfitChange: data +0x20 + 9i {Item u64, u8 slot} i < 8, +0x68 count,
                                  # +0x69 Item featured, +0x74 flags (6 on the pocket Wear path)
HOLD_FRAMES = 40                  # D-pad Down held this many cWait frames fires once
BTN_DOWN = 0x8000                 # nn::hid NpadButton Down (bit 15)
EMPTY = 0xfffe                    # an empty Item
WETSUIT = 0x32aa                  # the wet suit the save's pocket Wear sent (round 2); a suit taken off replaces it
SUIT_SLOT, SUIT_OFF = 4, 0x1190
# wear struct = [record+0x158] + [record+0x160] (OutfitItems 0x232392c); OutfitItems slot -> offset. Slot 1 (+0x0)
# and slot 9 (special items) are not garments; these 8 are the record
WEAR_SLOTS = ((2, 0x8b0), (3, 0x8b8), (4, 0x1190), (5, 0x8c0), (6, 0x1170), (7, 0x1178), (8, 0x1180), (10, 0x1188))

RELEASE_HOOKS = [
    Hook('Wait', WAIT_SITE, 'sub sp, sp, #0xa0', (0x222dee4, 0x22306b4, 0x2231e54), 'wait'),
]


def worn(h):
    """Log ' worn 2:<item> 3:<item> ...' from the wear struct in x26 (or ' worn=none')."""
    p = h.p
    h.p += 'w'
    h.s(' worn')
    h(f'cbz x26, {p}_noworn')
    for slot, off in WEAR_SLOTS:
        h.s(f' {slot}:')
        h(mov_imm('x0', off), 'add x0, x26, x0', 'mov x1, #8', 'bl lbytes')
    h(f'b {p}_worn', f'{p}_noworn:')
    h.s('=none')
    h(f'{p}_worn:')


def is_empty(reg, out_label):
    """b.eq out_label when the Item in reg is empty (uses w9, w11)."""
    return [f'and w9, w{reg[1:]}, #0xffff', f'mov w11, #{EMPTY:#x}', 'cmp w9, w11', f'b.eq {out_label}']


def release_handlers():
    """cWait update of the local player, not paused ([player+0x178] != 0 is the vanilla early return):
    - first frame after boot: one line with the worn items (ST)
    - while our record is held: drop it once the suit slot is empty (taken off some other way)
    - D-pad Down held HOLD_FRAMES frames, HasGottenMarinesuit set: suit slot empty -> record the 8 slots and wear the
      suit; suit worn -> take it off, putting back from the record every slot the game emptied meanwhile (no
      record: only the suit comes off). Logs DN with the worn items before, then ON / OFF n=<items sent>."""
    for n, size in (('dn_n', 8), ('st_done', 8), ('rec_ok', 8), ('rec', 8 * len(WEAR_SLOTS)), ('last_suit', 8)):
        M.var(n, size, bss=True)
    h = H('wait')
    h.p = 'wt'
    h('ldr x23, [x21]', 'ldr w9, [x23, #0x178]', 'cbnz w9, wt_end',
      'mov w9, #0x1ee8', 'ldrb w24, [x23, x9]', 'cmp w24, #8', 'b.hs wt_end',
      mov_imm('x9', LOCAL_PLAYER), 'ldrb w9, [x22, x9]', 'cmp w9, w24', 'b.ne wt_end')
    npad_call(h, PLT_NPAD_FULLKEY, 0, 'x25')
    npad_call(h, PLT_NPAD_HANDHELD, 0x20, 'x26')
    # held: count up; released: back to 0; x25 = 1 on the frame the count reaches HOLD_FRAMES
    h('orr x25, x25, x26', addr('x9', M.a('dn_n')), 'ldr x10, [x9]', f'tst x25, #{BTN_DOWN:#x}',
      'csinc x10, xzr, x10, eq', 'str x10, [x9]', f'cmp x10, #{HOLD_FRAMES}', 'cset x25, eq')
    # the wear struct is needed on the first frame, while a record is held, and on the firing frame:
    # skip when st_done != 0 and rec_ok == 0 and x25 == 0
    h(addr('x9', M.a('st_done')), 'ldr x10, [x9]', addr('x9', M.a('rec_ok')), 'ldr x11, [x9]',
      'cmp x10, #0', 'ccmp x11, #0, #0, ne', 'ccmp x25, #0, #0, eq', 'b.eq wt_end')
    h('strb w24, [sp, #0x3f0]', mov_imm('x9', SAVE_ROOT), 'ldr x0, [x22, x9]', 'add x1, sp, #0x3f0', 'mov w2, #1',
      mov_imm('x9', PLAYER_SAVE), 'add x9, x22, x9', 'blr x9', 'mov x26, x0', 'cbz x26, wt_norec',
      'ldp x9, x10, [x26, #0x158]', 'add x26, x9, x10', 'wt_norec:')
    # first frame: ST line
    h(addr('x9', M.a('st_done')), 'ldr x10, [x9]', 'cbnz x10, wt_st_done', 'mov x10, #1', 'str x10, [x9]')
    h.s(TAG + 'ST pl=').hexr('x24', 2)
    worn(h)
    h.flush()
    h('wt_st_done:')
    # a held record whose suit came off some other way is stale
    # (rec_ok 1 = recorded, 2 = the suit seen worn since: the action applies after our frame, so only an empty
    # suit slot after it was seen worn is stale)
    h(addr('x15', M.a('rec_ok')), 'ldr x10, [x15]', 'cbz x10, wt_rec_fresh', 'cbz x26, wt_rec_fresh',
      mov_imm('x9', SUIT_OFF), 'ldr x11, [x26, x9]', *is_empty('x11', 'wt_rec_empty'),
      'mov x10, #2', 'str x10, [x15]', 'b wt_rec_fresh',
      'wt_rec_empty:', 'cmp x10, #2', 'b.ne wt_rec_fresh', 'str xzr, [x15]')
    h.s(TAG + 'record dropped: the suit is off').flush()
    h('wt_rec_fresh:', 'cbz x25, wt_end')
    # HasGottenMarinesuit
    h(mov_imm('x9', GOT_NAMEKEY_VT), 'add x9, x22, x9', 'ldr x9, [x9]',
      'add x9, x9, #0x10', mov_imm('x10', STR_MARINESUIT), 'add x10, x22, x10', 'add x11, sp, #0x3e0',
      'stp x9, x10, [x11]', 'add x0, sp, #0x3f0', 'add x1, sp, #0x3e0', mov_imm('x9', FLAG_CHECK),
      'add x9, x22, x9', 'blr x9', 'and x25, x0, #0xff')
    h.s(TAG + 'DN pl=').hexr('x24', 2).s(' mf=').hexr('x25', 2)
    worn(h)
    h('cbz x26, wt_log', 'cbz x25, wt_log')
    # the action data: header from player+0x18e0 (as the wand's requests), the rest zero, flags 6
    h(f'add x12, sp, #{BUF:#x}', 'mov w9, #0x18e0', 'add x9, x23, x9', 'ldp x10, x11, [x9]', 'stp x10, x11, [x12]',
      'ldp x10, x11, [x9, #0x10]', 'stp x10, x11, [x12, #0x10]',
      *[f'stp xzr, xzr, [x12, #{o:#x}]' for o in range(0x20, 0x80, 0x10)], 'mov w9, #6', 'strb w9, [x12, #0x74]')
    h(mov_imm('x9', SUIT_OFF), 'ldr x10, [x26, x9]', *is_empty('x10', 'wt_on'))
    # take off: remember the suit, then the items
    h(addr('x9', M.a('last_suit')), 'str x10, [x9]', 'mov x13, xzr', 'mov x14, xzr',
      addr('x15', M.a('rec_ok')), 'ldr x10, [x15]', 'cbz x10, wt_off_norec', 'str xzr, [x15]')
    for k, (slot, off) in enumerate(WEAR_SLOTS):
        skip = f'wt_off_{slot}'
        h(addr('x15', M.a('rec')), f'ldr x10, [x15, #{8 * k:#x}]')
        if slot != SUIT_SLOT:      # put back only what the game emptied (a garment changed meanwhile stays)
            h(mov_imm('x9', off), 'ldr x15, [x26, x9]', *is_empty('x15', f'{skip}_e'), f'b {skip}', f'{skip}_e:',
              'cmp x15, x10', f'b.eq {skip}')
        h('add x11, x12, #0x20', 'add x9, x13, x13, lsl #3', 'add x11, x11, x9', 'str x10, [x11]',
          f'mov w9, #{slot}', 'strb w9, [x11, #8]', 'add x13, x13, #1', f'cbnz x14, {skip}',
          *is_empty('x10', skip), 'mov x14, x10', f'{skip}:')
    h('b wt_off_send', 'wt_off_norec:', f'mov x10, #{EMPTY:#x}', 'str x10, [x12, #0x20]', f'mov w9, #{SUIT_SLOT}',
      'strb w9, [x12, #0x28]', 'mov x13, #1',
      'wt_off_send:', 'cbnz x14, wt_off_feat', f'mov x14, #{EMPTY:#x}', 'wt_off_feat:',
      'strb w13, [x12, #0x68]', 'stur x14, [x12, #0x69]', 'mov x25, x13')
    h.s(' -> OFF n=').hexr('x25', 2)
    h('b wt_send')
    # put on: record the 8 slots, then the suit (the last one taken off, else WETSUIT)
    h('wt_on:', addr('x15', M.a('rec')))
    for k, (slot, off) in enumerate(WEAR_SLOTS):
        h(mov_imm('x9', off), 'ldr x10, [x26, x9]', f'str x10, [x15, #{8 * k:#x}]')
    h(addr('x15', M.a('rec_ok')), 'mov x10, #1', 'str x10, [x15]',
      addr('x9', M.a('last_suit')), 'ldr x10, [x9]', 'cbnz x10, wt_on_suit', mov_imm('x10', WETSUIT), 'wt_on_suit:',
      'str x10, [x12, #0x20]', f'mov w9, #{SUIT_SLOT}', 'strb w9, [x12, #0x28]', 'mov w9, #1',
      'strb w9, [x12, #0x68]', 'stur x10, [x12, #0x69]')
    h.s(' -> ON')
    # send, and skip the vanilla update this frame so nothing else requests an action over ours
    h('wt_send:', 'mov x0, x23', f'mov w1, #{ACT_OUTFIT:#x}', f'add x2, sp, #{BUF:#x}', mov_imm('x9', REQUEST_ACTION),
      'add x9, x22, x9', 'blr x9', 'mov x9, #1', f'str x9, [sp, #{RESULT:#x}]')
    h('wt_log:').flush()
    h('wt_end:')
    h.ret = 'slot'
    return [h]


PROFILES = {'probe': (PROBE_HOOKS, probe_handlers), 'release': (RELEASE_HOOKS, release_handlers)}


def gen(hooks, handlers):
    """handlers() builds the handler bodies; it runs once per layout pass, so string addresses are current."""
    return init(hooks) + LIB + ''.join(stub(i, h) for i, h in enumerate(hooks)) + ''.join(h.asm(getattr(h, 'ret', 0)) for h in handlers())


def main():
    global M, PROFILE
    a = sys.argv[1:]
    if len(a) < 2 or a[0] not in PROFILES: sys.exit(__doc__)
    PROFILE, out = a[0], a[1]
    hooks, handlers = PROFILES[PROFILE]
    changed, avoid = set(), set()
    if '--peanuts-tables' in a:
        d = a[a.index('--peanuts-tables') + 1]
        for f in glob.glob(os.path.join(d, '**', 'main.changed.tsv'), recursive=True):
            for l in open(f):
                if l.startswith('#') or not l.strip(): continue
                off, n = (int(x, 16) for x in l.split()[:2])
                changed.update(off + k for k in range(0, max(n, 4), 4))
        for q in ('qol_sites.tsv', 'qol_bindings.tsv'):
            q = os.path.join(d, q)
            if os.path.exists(q):
                for l in open(q):
                    if l.startswith('main+'):
                        o = int(l.split()[0].replace('main+', ''), 16)
                        avoid.update(o + 4 * k for k in range(5))
        print(f'tables: {len(changed)} rewritten words, {len(avoid)} QoL words')
    if '--main' in a:
        img = open(a[a.index('--main') + 1], 'rb').read()
        bad = check_main(img, hooks, changed, avoid)
        if bad: sys.exit('main check failed:\n  ' + '\n  '.join(bad))
        print(f'main: {len(hooks)} sites and {3 * len(hooks)} gaps check out')
    # two passes: the first collects strings and variables, the second has their addresses
    M = Module()
    M.layout(hooks)
    gen(hooks, handlers)
    M.layout(hooks)
    src = gen(hooks, handlers)
    M.build(src)
    nso = M.nso()
    recs = [r for i, h in enumerate(hooks) for r in hook_words(h, i)]
    ips = ips32(recs)
    os.makedirs(out, exist_ok=True)
    name = f'outfit-swap-{PROFILE}'
    open(os.path.join(out, 'subsdk7'), 'wb').write(nso)
    open(os.path.join(out, f'{BUILD_ID}.ips'), 'wb').write(ips)
    z = zipfile_bytes([(f'atmosphere/contents/{TITLE}/exefs/subsdk7', nso),
                       (f'atmosphere/exefs_patches/{SET}/{BUILD_ID}.ips', ips)])
    open(os.path.join(out, name + '.zip'), 'wb').write(z)
    text_used = len(M.text.rstrip(b'\0'))
    print(f'{name}: text {text_used:#x} used, segments {M.seg}, nso {len(nso)} B, ips {len(ips)} B, '
          f'{len(recs)} records')


if __name__ == '__main__':
    main()
