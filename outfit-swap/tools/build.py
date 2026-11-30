"""Build the outfit-swap mod for ACNH 3.0.3 (main build ff1d1c05...).

Usage: build.py release <out dir> [--main <decompressed main image>] [--peanuts-tables <dir>] [--no-log]
  release  D-pad Down held 40 frames while the local player stands idle (cWait) puts the default wet suit on through
           the game's own OutfitChange action, or takes off the suit the mod put on. Needs HasGottenMarinesuit. No
           items move
  --main   the user's own main, decompressed (tools in acnh-qol-peanuts: nso.py). Checks the site and its gaps.
  --peanuts-tables  a folder with main.changed.tsv files (Peanuts' rewritten words) and qol_sites.tsv / qol_bindings.tsv
                    (QoL's patch sites and the run-time bindings its subsdk6 checks, 5 words each) to avoid.
  --no-log compile the debug log out: no svc in the module (svcOutputDebugString may not be allowed on a Switch)

Writes <out>/outfit-swap-release.zip in Atmosphere layout:
  atmosphere/contents/01006F8002326000/exefs/subsdk7
  atmosphere/exefs_patches/outfit-swap/<build id>.ips
Peanuts' Install mod > Zip file reads the same layout. Nothing here holds game code: the IPS words are our branches
plus the hooked function's first instruction (a standard prologue, written out below as assembly).

The probe profile of the RE rounds (logging OutfitChange, WearItem, the tool ring and change-state) was dropped after
0.3; it is in git at ba2e2a8 (tools/build.py, PROBE_HOOKS)."""
import sys, os, struct, glob
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from modkit import Hook, Module, hook_words, ips32, check_main, mov_imm, addr, zipfile_bytes, BUILD_ID, TITLE, NNMAIN, SLOTS

SET = 'outfit-swap'
TAG = '[outfit-swap] '
VERSION = '0.4'
PROFILE = 'release'

# ---- main offsets (3.0.3), each with where it was found (outfit-swap/HANDOFF.md, RE sections) ----------------------
# hook: the player's cWait (state 0x5) update(player), a state vtable method. It runs once per frame while the player
# stands free on land (not in water, events, menus or other states). Static RE session 5
WAIT_UPDATE = 0x226af00           # first instruction `sub sp, sp, #0xa0`; outside QoL's sites and Peanuts' tables
WAIT_GAPS = (0x222dee4, 0x22306b4, 0x2231e54)    # 12-byte zero padding runs for the trampolines (check_main)
# the player object (x0 of cWait update)
PL_PAUSED = 0x178                 # u32: cWait update's own first check returns at once when non-zero
PL_INDEX = 0x1ee8                 # u8: this player's index (< 8)
PL_ACTION_HDR = 0x18e0            # 0x20 bytes the wand's select fn (0x2383978) copies as its action data header
LOCAL_PLAYER = 0x538e168          # bss u8: the local player's index (GOT 0x4ab5038, 2915 refs; callers clamp < 8)
# input: the game's own poller (0x37ab1b0, its only caller of each of these) asks GetNpadStyleSet for an npad, then
# calls the GetNpadStates of the style that is set, JoyDual before FullKey (0x37ab234-0x37ab244); the mod does the
# same, so it never reads a style that is not attached. Both npad ids it reads, 0 and 0x20 (handheld), are in the
# game's SetSupportedNpadIdType list (0x37aaf24, 9 ids). Peanuts reports the Thor's pad as full key on npad 0; a Switch
# reports handheld on 0x20, and detached Joy-Cons held together as JoyDual on 0
PLT_NPAD_STYLESET = 0x3f05530     # nn::hid::GetNpadStyleSet(const u32& npad id) -> NpadStyleSet bits in w0
PLT_NPAD_JOYDUAL = 0x3f05540      # nn::hid::GetNpadStates(NpadJoyDualState*, int count, const u32& npad id)
PLT_NPAD_FULLKEY = 0x3f05550      # nn::hid::GetNpadStates(NpadFullKeyState*, int count, const u32& npad id)
PLT_NPAD_HANDHELD = 0x3f05580     # nn::hid::GetNpadStates(NpadHandheldState*, int count, const u32& npad id)
STYLE_FULLKEY, STYLE_HANDHELD, STYLE_JOYDUAL = 0, 1, 2    # NpadStyleSet bit numbers
NPAD_STATE, NPAD_BUTTONS = 0x28, 8    # state size (all three styles); u64 buttons (nn::hid NpadButton) at +8
# player flags (Static RE 2:40 AM)
FLAG_CHECK = 0x264bce0            # (const u8* player index, const {vtbl, char*}* name) -> w0 != 0 when set
GOT_NAMEKEY_VT = 0x4ab2020        # [this] + 0x10 is the name key's vtable
STR_MARINESUIT = 0x3fab0e4        # "HasGottenMarinesuit" in main's ro
# what the player wears (session 5 and 6: OutfitItems 0x23232e0)
SAVE_ROOT = 0x54021a0             # bss: the save root pointer OutfitItems passes to PLAYER_SAVE
PLAYER_SAVE = 0x2483354           # (save root, const u8* player index, 1) -> the player's save record or 0
REC_WEAR = 0x158                  # record: {base, offset}: wear struct = [record+0x158] + [record+0x160] (0x232392c)
WEAR_SUIT = 0x1190                # wear struct: the suit slot's Item (OutfitItems slot 4: str 0x2323938, get 0x2714c00)
# the action (session 5; round 2 logged the pocket Wear's data)
REQUEST_ACTION = 0x2272704        # (player, id <= 0x148, data*): copies 0x7a bytes to player+0x1860, changes state
ACT_OUTFIT = 0x26                 # OutfitChange. Data: +0 header, +0x20 + 9i {Item u64, u8 slot} i < 8, +0x68 count,
OD_ITEM0, OD_SLOT0, OD_COUNT, OD_FEATURED, OD_FLAGS = 0x20, 0x28, 0x68, 0x69, 0x74   # +0x69 Item featured, +0x74 flags
OD_FLAGS_POCKET = 6               # the pocket Wear path's flags
# items
EMPTY = 0xfffe                    # an empty Item
WETSUIT = 0x32aa                  # the wet suit the pocket Wear sent in round 2
SUIT_SLOT = 4                     # OutfitItems slot of the suit

HOLD_FRAMES = 40                  # D-pad Down held this many cWait frames fires once
BTN_DOWN = 0x8000                 # NpadButton Down (bit 15)
DOWN_BIT = BTN_DOWN.bit_length() - 1
# each npad (0, then 0x20) is read every other frame, and only a fresh read showing Down counts (an npad's kept value
# may be from before the player left the idle state), so a hold counts once per 2 frames: 20 counts = 40 frames
HOLD_COUNT = HOLD_FRAMES // 2
CHECK_EVERY = 8                   # while the mod's suit is on, look at the suit slot every 8th idle frame

HOOKS = [Hook('Wait', WAIT_UPDATE, 'sub sp, sp, #0xa0', WAIT_GAPS, 'wait')]

# the module's state, one bss block (x21 in the handler)
ST_TICK, ST_BTN, ST_DN, ST_OURS, ST_REC, ST_SIZE = 0x0, 0x8, 0x18, 0x20, 0x28, 0x30
#   tick  idle frames seen; bit 0 picks the npad style read this frame
#   btn   the last buttons of each npad: [0] npad 0 (JoyDual or full key), [1] npad 0x20 (handheld); 0 when the
#         npad has no style the mod reads
#   dn    fresh reads with Down held; 0 once neither style shows Down
#   ours  the item id the mod put on
#   rec   0 none, 1 the mod asked for its suit, 2 its suit seen worn since (an empty slot after 2 means it came off)

# the handler's frame (0x100 bytes)
F_X23 = 0x30                      # 0x00 fp/lr, 0x10 x19/x20, 0x20 x21/x22, 0x30 x23
F_NPAD_ID = 0x38                  # u32
F_INDEX = 0x3c                    # u8 player index, as FLAG_CHECK and PLAYER_SAVE take it
F_NPAD = 0x40                     # the npad state (0x28 bytes)
F_KEY = 0x68                      # the flag name key {vtbl, char*}
F_DATA = 0x80                     # the action data (0x7a bytes)
FRAME = 0x100


def addr_ld(reg, off):
    return f'adrp {reg}, {off & ~0xfff:#x}\nldr {reg}, [{reg}, #{off & 0xfff:#x}]'


def main_fn(reg, off):
    """reg = main_base (x20) + off."""
    return f'{mov_imm(reg, off)}\nadd {reg}, x20, {reg}'


def stub(i, h):
    """Entry stub of hook i at a function's first instruction. There the caller expects only x0-x7 (arguments), x8
    (indirect result), x19-x29, sp and x30 kept, so the stub saves x0-x8 and x30 and the handler (a normal function)
    keeps x19-x29. The handler gets the hooked function's x0 and returns 0 to run it (back through gap3) or non-zero
    to return from it at once. The result is reloaded into x16 after the restore (no register is carried across it)."""
    return f'''
stub_{i}:
sub sp, sp, #0x60
stp x0, x1, [sp]
stp x2, x3, [sp, #0x10]
stp x4, x5, [sp, #0x20]
stp x6, x7, [sp, #0x30]
stp x8, x30, [sp, #0x40]
bl h_{h.handler}
str x0, [sp, #0x50]
ldp x0, x1, [sp]
ldp x2, x3, [sp, #0x10]
ldp x4, x5, [sp, #0x20]
ldp x6, x7, [sp, #0x30]
ldp x8, x30, [sp, #0x40]
ldr x16, [sp, #0x50]
add sp, sp, #0x60
cbnz x16, stub_{i}_ret
{addr_ld('x16', M.a(f'ret_{i}'))}
br x16
stub_{i}_ret:
ret
'''


def init(hooks):
    """DT_INIT: main_base from nnMain, check the IPS words, set the return slots, then the main bss slots."""
    checks = []
    for i, h in enumerate(hooks):
        for off, d in hook_words(h, i):
            for k in range(0, len(d), 4):
                w = struct.unpack_from('<I', d, k)[0]
                checks.append(f'{mov_imm("x9", off + k)}\nldr w10, [x20, x9]\n{mov_imm("x11", w)}\ncmp w10, w11\nb.ne init_bad')
    rets = [f'{addr("x9", M.a(f"ret_{i}"))}\n{mov_imm("x10", h.gaps[2])}\nadd x10, x20, x10\nstr x10, [x9]'
            for i, h in enumerate(hooks)]
    slots = [f'{mov_imm("x9", SLOTS + 8 * i)}\nadd x9, x20, x9\nadr x10, stub_{i}\nstr x10, [x9]' for i in range(len(hooks))]
    return f'''
init:
stp x29, x30, [sp, #-0x20]!
mov x29, sp
stp x19, x20, [sp, #0x10]
{addr_ld('x8', M.a('got_nnmain'))}
{mov_imm('x9', NNMAIN)}
sub x20, x8, x9
{addr('x9', M.a('main_base'))}
str x20, [x9]
{chr(10).join(checks)}
{chr(10).join(rets)}
dmb ish
{chr(10).join(slots)}
{addr('x0', M.s(TAG + VERSION + ': on'))}
bl dbg
b init_end
init_bad:
{addr('x0', M.s(TAG + 'main does not match 3.0.3 with this IPS: off'))}
bl dbg
init_end:
ldp x19, x20, [sp, #0x10]
ldp x29, x30, [sp], #0x20
ret
'''


def dbg():
    """dbg(const char* line): svcOutputDebugString, or nothing with --no-log."""
    if not LOG:
        return '\ndbg:\nret\n'
    return '''
dbg:
mov x1, x0
dbg_len:
ldrb w2, [x1], #1
cbnz w2, dbg_len
sub x1, x1, x0
sub x1, x1, #1
svc #0x27
ret
'''


def suit_slot():
    """suit_slot(main_base, const u8* player index) -> &the suit slot's Item in the wear struct, or 0 (no record, or a
    record whose wear words add up below 64 KiB: a null base, whichever of the two words it is)."""
    return f'''
suit_slot:
stp x29, x30, [sp, #-0x10]!
mov x29, sp
mov x9, x0
{mov_imm('x10', SAVE_ROOT)}
ldr x0, [x9, x10]
mov w2, #1
{mov_imm('x10', PLAYER_SAVE)}
add x10, x9, x10
blr x10
cbz x0, suit_slot_end
ldp x9, x10, [x0, #{REC_WEAR:#x}]
add x9, x9, x10
mov x0, #0
cmp x9, #0x10, lsl #12
b.lo suit_slot_end
mov w10, #{WEAR_SUIT:#x}
add x0, x9, x10
suit_slot_end:
ldp x29, x30, [sp], #0x10
ret
'''


def wait_handler():
    """h_wait(player) for cWait update; returns 1 on the frame it sends an action (that vanilla frame is skipped, so
    nothing else requests an action over ours), else 0.

    Idle path (every frame, the common case): three guard loads (this player is the local one, not paused), then
    for one npad (0 and 0x20 on alternate frames, each npad's last buttons kept) GetNpadStyleSet and the GetNpadStates
    of the style that is set, as the game's own poller does; the Down counter, then out. A paused frame (the
    vanilla early return) clears the Down counter, so a hold kept down through a menu starts over. While the mod's suit is on, every CHECK_EVERY-th frame also reads the suit slot: an empty slot after the
    suit was seen worn, or another item there, drops the claim, so a suit worn later from the pockets (a real item,
    which emptying the slot would delete) is never taken off.

    Down held HOLD_FRAMES frames with HasGottenMarinesuit set:
    - suit slot empty: OutfitChange {wet suit, slot 4}; the mod claims it (log `on`)
    - the mod's suit: OutfitChange {empty, slot 4}; the game kept the clothes under it (round 5) (log `off`)
    - anything else: nothing sent (log `not ours, left on`)"""
    empty = [f'mov w10, #{EMPTY:#x}', 'cmp w9, w10']
    return f'''
h_wait:
mov w9, #{PL_INDEX:#x}
ldrb w10, [x0, x9]
cmp w10, #8
b.hs wt_zero
{addr_ld('x11', M.a('main_base'))}
{mov_imm('x9', LOCAL_PLAYER)}
ldrb w9, [x11, x9]
cmp w9, w10
b.ne wt_zero
ldr w9, [x0, #{PL_PAUSED:#x}]
cbnz w9, wt_paused
stp x29, x30, [sp, #-{FRAME:#x}]!
mov x29, sp
stp x19, x20, [sp, #0x10]
stp x21, x22, [sp, #0x20]
str x23, [sp, #{F_X23:#x}]
mov x19, x0
mov x20, x11
strb w10, [sp, #{F_INDEX:#x}]
{addr('x21', M.a('st'))}
ldr x9, [x21, #{ST_TICK:#x}]
add x9, x9, #1
str x9, [x21, #{ST_TICK:#x}]
and x22, x9, #1
lsl w9, w22, #5
str w9, [sp, #{F_NPAD_ID:#x}]
add x0, sp, #{F_NPAD_ID:#x}
{main_fn('x9', PLT_NPAD_STYLESET)}
blr x9
mov x9, #0
cbnz x22, wt_style_hh
tbnz w0, #{STYLE_JOYDUAL}, wt_style_jd
tbz w0, #{STYLE_FULLKEY}, wt_btn
{mov_imm('x10', PLT_NPAD_FULLKEY)}
b wt_read
wt_style_jd:
{mov_imm('x10', PLT_NPAD_JOYDUAL)}
b wt_read
wt_style_hh:
tbz w0, #{STYLE_HANDHELD}, wt_btn
{mov_imm('x10', PLT_NPAD_HANDHELD)}
wt_read:
add x0, sp, #{F_NPAD:#x}
str xzr, [x0, #{NPAD_BUTTONS}]
mov w1, #1
add x2, sp, #{F_NPAD_ID:#x}
add x9, x20, x10
blr x9
ldr x9, [sp, #{F_NPAD + NPAD_BUTTONS:#x}]
wt_btn:
add x12, x21, #{ST_BTN:#x}
str x9, [x12, x22, lsl #3]
ldr x10, [x21, #{ST_DN:#x}]
tbnz x9, #{DOWN_BIT}, wt_count
eor x11, x22, #1
ldr x11, [x12, x11, lsl #3]
tbnz x11, #{DOWN_BIT}, wt_held
str xzr, [x21, #{ST_DN:#x}]
b wt_held
wt_count:
add x10, x10, #1
str x10, [x21, #{ST_DN:#x}]
cmp x10, #{HOLD_COUNT}
b.eq wt_fire
wt_held:
ldr x10, [x21, #{ST_REC:#x}]
cbz x10, wt_done
ldr x9, [x21, #{ST_TICK:#x}]
tst x9, #{CHECK_EVERY - 1}
b.ne wt_done
mov x0, x20
add x1, sp, #{F_INDEX:#x}
bl suit_slot
cbz x0, wt_done
ldrh w9, [x0]
{chr(10).join(empty)}
b.eq wt_chk_empty
ldr x10, [x21, #{ST_OURS:#x}]
cmp w9, w10
b.ne wt_drop
mov x9, #2
str x9, [x21, #{ST_REC:#x}]
b wt_done
wt_chk_empty:
ldr x9, [x21, #{ST_REC:#x}]
cmp x9, #2
b.ne wt_done
wt_drop:
str xzr, [x21, #{ST_REC:#x}]
b wt_done

wt_fire:
{mov_imm('x9', GOT_NAMEKEY_VT)}
add x9, x20, x9
ldr x9, [x9]
add x9, x9, #0x10
{main_fn('x10', STR_MARINESUIT)}
stp x9, x10, [sp, #{F_KEY:#x}]
add x0, sp, #{F_INDEX:#x}
add x1, sp, #{F_KEY:#x}
{main_fn('x9', FLAG_CHECK)}
blr x9
tst w0, #0xff
b.eq wt_done
mov x0, x20
add x1, sp, #{F_INDEX:#x}
bl suit_slot
cbz x0, wt_done
ldrh w23, [x0]
add x12, sp, #{F_DATA:#x}
mov w9, #{PL_ACTION_HDR:#x}
add x9, x19, x9
ldp x10, x11, [x9]
stp x10, x11, [x12]
ldp x10, x11, [x9, #0x10]
stp x10, x11, [x12, #0x10]
{chr(10).join(f'stp xzr, xzr, [x12, #{o:#x}]' for o in range(0x20, 0x80, 0x10))}
mov w9, #{OD_FLAGS_POCKET}
strb w9, [x12, #{OD_FLAGS:#x}]
mov w9, w23
{chr(10).join(empty)}
b.eq wt_on
ldr x11, [x21, #{ST_REC:#x}]
cbz x11, wt_notours
ldr x11, [x21, #{ST_OURS:#x}]
cmp w23, w11
b.ne wt_notours
str xzr, [x21, #{ST_REC:#x}]
mov x10, #{EMPTY:#x}
{addr('x23', M.s(TAG + 'off'))}
b wt_send
wt_notours:
str xzr, [x21, #{ST_REC:#x}]
{addr('x0', M.s(TAG + 'not ours, left on'))}
bl dbg
b wt_done
wt_on:
mov x10, #{WETSUIT:#x}
str x10, [x21, #{ST_OURS:#x}]
mov x11, #1
str x11, [x21, #{ST_REC:#x}]
{addr('x23', M.s(TAG + 'on'))}
wt_send:
str x10, [x12, #{OD_ITEM0:#x}]
mov w9, #{SUIT_SLOT}
strb w9, [x12, #{OD_SLOT0:#x}]
mov w9, #1
strb w9, [x12, #{OD_COUNT:#x}]
stur x10, [x12, #{OD_FEATURED:#x}]
mov x0, x19
mov w1, #{ACT_OUTFIT:#x}
mov x2, x12
{main_fn('x9', REQUEST_ACTION)}
blr x9
mov x0, x23
bl dbg
mov w0, #1
b wt_out
wt_done:
mov w0, #0
wt_out:
ldr x23, [sp, #{F_X23:#x}]
ldp x21, x22, [sp, #0x20]
ldp x19, x20, [sp, #0x10]
ldp x29, x30, [sp], #{FRAME:#x}
ret
wt_paused:
{addr('x9', M.a('st'))}
str xzr, [x9, #{ST_DN:#x}]
wt_zero:
mov w0, #0
ret
'''


def gen():
    """The module text; it runs once per layout pass, so string and variable addresses are current."""
    M.var('st', ST_SIZE, bss=True)
    return init(HOOKS) + dbg() + suit_slot() + ''.join(stub(i, h) for i, h in enumerate(HOOKS)) + wait_handler()


def main():
    global M, LOG
    a = sys.argv[1:]
    if len(a) < 2 or a[0] != PROFILE: sys.exit(__doc__)
    out = a[1]
    LOG = '--no-log' not in a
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
        bad = check_main(img, HOOKS, changed, avoid)
        if bad: sys.exit('main check failed:\n  ' + '\n  '.join(bad))
        print(f'main: {len(HOOKS)} sites and {3 * len(HOOKS)} gaps check out')
    # two passes: the first collects strings and variables, the second has their addresses
    M = Module()
    M.layout(HOOKS)
    gen()
    M.layout(HOOKS)
    M.build(gen())
    nso = M.nso()
    recs = [r for i, h in enumerate(HOOKS) for r in hook_words(h, i)]
    ips = ips32(recs)
    os.makedirs(out, exist_ok=True)
    name = f'outfit-swap-{PROFILE}'
    open(os.path.join(out, 'subsdk7'), 'wb').write(nso)
    open(os.path.join(out, f'{BUILD_ID}.ips'), 'wb').write(ips)
    z = zipfile_bytes([(f'atmosphere/contents/{TITLE}/exefs/subsdk7', nso),
                       (f'atmosphere/exefs_patches/{SET}/{BUILD_ID}.ips', ips)])
    open(os.path.join(out, name + '.zip'), 'wb').write(z)
    text_used = len(M.text.rstrip(b'\0'))
    print(f'{name} {VERSION}{"" if LOG else " (no log)"}: text {text_used:#x} used, segments {M.seg}, '
          f'nso {len(nso)} B, ips {len(ips)} B, {len(recs)} records')


if __name__ == '__main__':
    main()
