"""Build the outfit-swap mod for ACNH 3.0.3 (main build ff1d1c05...).

Usage: build.py release <out dir> [--main <decompressed main image>] [--peanuts-tables <dir>] [--romfs <dir>]
                        [--no-log] [--debug]
  release  D-pad Down held 0.7 s (system tick) while the local player stands idle (cWait) wears the first wet suit in the
           pockets, or puts the worn wet suit back in a free pocket slot (with full pockets it stays on). Like wearing
           it from the pockets: the game's own pocket remove/add under the pockets' gate, then its OutfitChange action. The request is only queued, so it is checked on later idle frames:
           if the suit slot has not changed after 2 * the hold time, the pocket change is undone (put-on back in, take-off copy out)
  --main   the user's own main, decompressed (tools in acnh-qol-peanuts: nso.py). Checks the sites, their gaps and
           the code fingerprints (FINGERPRINTS).
  --romfs  the user's own 3.0.3 romfs dump (the folder holding Bcsv/ and Message/): also write outfit-swap-tables.zip
           (tools/tables.py).
  --peanuts-tables  a folder with main.changed.tsv files (Peanuts' rewritten words) and qol_sites.tsv / qol_bindings.tsv
                    (QoL's patch sites and the run-time bindings its subsdk6 checks, 5 words each) to avoid.
  --debug  device-round build: also log every Details entry and the sorted Redeem list (needs the log)
  --no-log compile the debug log out: no svc in the module (svcOutputDebugString may not be allowed on a Switch)

Writes <out>/subsdk7, <out>/<build id>.ips and two zips of the same two files (one binary for every platform):
  outfit-swap.zip            Atmosphere layout (a Switch's SD card root; Peanuts' Install mod > Zip file reads it too)
                               atmosphere/contents/01006F8002326000/exefs/subsdk7
                               atmosphere/exefs_patches/outfit-swap/<build id>.ips
  outfit-swap-emulators.zip  one mod folder for an emulator's mods directory (Ryujinx, Eden and the yuzu family)
                               outfit-swap/exefs/subsdk7
                               outfit-swap/exefs/<build id>.ips
  outfit-swap-tables.zip     (only with --romfs) romfs/Bcsv/ItemParam.bcsv, romfs/Message/String_<lang>.sarc.zs and
                             Dialog_<lang>.sarc.zs: the user's own tables and messages with the mod's row and labels
                             added (tools/tables.py), for the ACNH Mod Manager, which merges them with other mods'
                             files and builds the size table. It is a separate zip because unzipped onto the SD card a
                             whole table replaces another mod's (Jubbsticks' Additions and ACNH Combined ship
                             ItemParam.bcsv and String_USen); the install zips carry no tables and the module makes the
                             same edits in memory when they are missing (Peanuts runs only subsdk + IPS, so there the
                             module's edits are the ones that count).
Releases are built with --no-log. The IPS words are our own branches, with one exception (owner, 12-01): each
hook's gap3 re-runs the hooked function's own first instruction, which the branch at the site displaced (a standard
prologue, written out below as assembly). Those 8 words are the only game words in the IPS; no other game code is here.

The probe profile of the RE rounds (logging OutfitChange, WearItem, the tool ring and change-state) was dropped after
0.3; it is in git at ba2e2a8 (tools/build.py, PROBE_HOOKS)."""
import sys, os, struct, glob
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from modkit import Hook, Module, hook_words, ips32, check_main, mov_imm, addr, zipfile_bytes, BUILD_ID, TITLE, NNMAIN, SLOTS

SET = 'outfit-swap'
TAG = '[outfit-swap] '
VERSION = '1.0'
DEBUG = False                     # --debug: log the Details entries and the sorted list (device rounds)
WAND = False                      # --wand: the wand-effect test build (route b), never released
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
# the pockets (session 9 and movable-rocks 4/5; the vanilla add 0x2573a50 does each step below the same way)
PLAYER_DATA = 0x24830c0           # (save root, const u8* player index, 1) -> the player's data or 0
HOLDER = 0x194b0                  # data + HOLDER: the pockets' holder h (the save holder, live while playing)
GLOBAL_HOLDER = 0x5474040         # bss pointer: when [h+8] == 0, h = [[main+GLOBAL_HOLDER] + 0x20]
H_POCKETS = 0x78                  # h: {base, offset}: pockets region R = [h+0x78] + [h+0x80]
H_GATE = 0x98                     # h: gate g. [g+0x10] lock (vt0 -> locked), [g+0x18] unlock (vt0, only if locked),
G_LOCK, G_UNLOCK, G_NOTE = 0x10, 0x18, 0x20    # [g+0x20] notify (vt[4] with &{[h+0x78], [h+0x80], 0x17c})
POCKET_SIZE = 0x17c               # the region's size, as the notify takes it
P1_ITEMS, P1_COUNT = 0xb8, 0x158  # pocket 1: 8-byte Items, u32 count (capped at 20); slot index i < n1
P2_ITEMS, P2_COUNT = 0x0, 0xa0    # pocket 2: slot index n1 + j (0x26fa2dc: `subs w22, w21, min(n1, 20)`)
POCKET_MAX = 20
POCKET_ADD = 0x26faa50            # (R, const Item*, u8* page = 0xff, u32* slot = -1, 0) -> bool: first free slot
POCKET_SET = 0x26fa2dc            # (R, slot index, const Item*, 0) -> bool: an empty Item clears the slot
# items
EMPTY = 0xfffe                    # an empty Item
# the wet suits of 3.0.3 (TopsTexMarinesuit*; vanilla, Combined and Jubbsticks have the same 9). Their kind is
# Onepiece_Long, shared with 531 items, so the ids are listed
WETSUITS = (0x32aa, 0x32b5, 0x32ba, 0x332a, 0x332b, 0x332c, 0x332d, 0x332e, 0x332f)
SUIT_SLOT = 4                     # OutfitItems slot of the suit

# ---- the Nook Stop unlock (option B2; outfit-swap-11/12 notes in lead 3's notes folder) ----------------------------
# The swap is sold once at the Nook Stop. At load, hook 1 retypes one unused ItemParam row (kind DummyFtr, route
# NotAvailable: nothing places or gives such a row) as a copy of the Tool Ring book's row, keeping its own id; the
# list hook adds that id to the miles page while player flag slot 975 is clear; the name hook gives it our name;
# the buy hook sets slot 975; the ticket hook skips the Get demo, which would hand out the item. The toggle works only
# with slot 975 set. If hook 1 finds no row to retype, all of this stays off and the toggle works without buying.
ITEMPARAM_LOAD = 0x1962ed0        # ItemParam post-load (vt 0x49000f8 +0x40, called at 0x1962bfc), x0 = the resource.
                                  # It calls the base post-load 0x1963910, which builds the row pointers and the
                                  # per-row enum arrays from the rows, then the id table: so the entry sees raw rows
IP_DATA, IP_HDR = 0xb0, 8         # the bcsv header H = [[res+0xb0]+8] (0x1963a5c, 0x1963b04)
# H: u32 rows, u32 row size, u16 fields, u8 ext (field table at H+0x1c, else H+0xc), fields {u32 hash, u32 offset};
# rows follow the field table. A row's first u32 is not a field (the row's offset back to H, 0x195f3fc)
F_ID, F_KIND, F_ROUTE = 0x54706054, 0x5270eb75, 0xdb1a2f07    # field hashes: item id (u16; 0x195f3ac), kind, route
import zlib as _z
H_DUMMYFTR, H_NOTAVAIL, H_HOWTOBOOK = (_z.crc32(s.encode()) for s in ('DummyFtr', 'NotAvailable', 'DummyHowtoBook'))
TOOLRING_ID = 0x2590              # HowtoBookRingMenuUI, the Tool Ring book: MileExchangeOnce (vanilla, Jubbsticks, Combined)
NOOK_ID = 0x43d                   # the row to retype: DummyFtr / NotAvailable in Jubbsticks' table (36 such rows);
                                  # when it is not, the first DummyFtr / NotAvailable row
SHOP_LIST = 0x3126040             # Nook Stop list filter (x0 page, w1 tab); 7 callers, after the 128-Item copy
PG_ITEMS, PG_COUNT = 0x1c330, 0x1c1a8   # page: Items (8 bytes, first 64 counted), u32 count (0x3128d84-0x3128e0c)
LIST_MAX = 64
ITEM_NAME = 0x1b0bafc             # GetItemName(buffer x0, const Item* x1, x2), 95 callers
BUY_DONE = 0xce1710               # SonkatsuBuyDone execute (x0 action): miles taken, no item for this kind
GET_DEMO = 0xca6944               # ReservePlayerTicketGetDemo execute (x0 action): returns 0x244291c's bool
SHOP_SINGLETON = 0x5639190        # bss pointer P; S = [P+0x28]; the selected Item at S+0x2c (0xce1754, 0x312ae58)
S_PTR, S_SELECTED = 0x28, 0x2c
ACT_CTX, CTX_PLAYER, CTX_RESULTS = 8, 0x2a8, 0x288   # action: ctx [x0+8]; ctx+0x2a8 player index byte (else
FLOW_PLAYER_DEFAULT = 0x538e140   # main+0x538e140, GOT 0x4ab32e0; 0xce1728-0xce1748); subflow results
RESULT_IDX = (2, 3)               # [ctx+0x288]+0x2c+4*i, i = 2, 3 set to 0 (outfit-swap-11 note, purchase flow)
RESULTS_BASE = 0x2c
REC_FLAGS = 0x18300               # player data (PLAYER_DATA) + 0x18300: {base, offset} of the u16 player flag store,
FLAG_SLOT = 975                   # 0x800 slots (0x264bce0); slot 975 has no name in vanilla (NHSE) or Jubbsticks
NOOK_NAME = 'Swim Suit Swap'      # the shop's name for it
# X "Details" on the Redeem list: the handler (a delegate, adr at 0x3127ae0) picks a message label by the row's route
# or item id and opens the popup with it; any other id (ours) gets an empty label and no popup (0x3124c9c)
DETAILS = 0x3123f70               # (page x0, event x1): event [x1+0x10] 0 = Details, 1 = vt[0xb0]; returns 1
PG_LIST = 0x1c730                 # page: the list object L; L->vt[0x18](L) -> {u32 count, Item** items}
PG_ROWS, PG_CURSOR = 0x1c1ac, 0x1c318   # page: s32 row index per cursor slot; u32 cursor slot (< 8, else 0)
L_STATE, L_LABEL, L_CAP = 0x828, 0x838, 0x840   # L: popup state (3 = open), the label's FixedSafeString buf / cap
PG_REQ, PG_REQ_I = 0x1f0, 0x200   # page: u32 requests [4], byte index; a -1 entry gets 4 (as 0x3124208-0x3124228)
LABEL_FIND = 0x3a0d9a0            # msbt label lookup (msbt x0, const char* label x1) -> x8 {u16* text, s32 chars}
DT_LABEL = 'SwimSwp'              # our label: in no game msbt, so only our lookup hook answers it. 7 chars at most:
                                  # L's label string holds 8 bytes (round 15 log: cap 8; the game's labels are
                                  # 4 digits like '3019'), and 0.7's 'SwimSuitSwap' did not fit, so X did nothing
DT_TEXT = ('Swim Suit Swap:\n'
           'Hold D-pad Down for about 0.7 seconds,\n'
           'standing still with empty hands, to put on\n'
           'the wet suit from your pockets or take it off.')
# the magic wand's effect, test builds only (--wand): animation-FSM events (outfit-swap-11 wand note)
ANIM_POST = 0x16081d0             # (anim [player+0x60], const SafeString* name, 6, 0, 0)
SAFESTRING_VT = 0x47f9760         # GOT 0x4ab2020; a SafeString is {vt+0x10, const char*}
STR_CHANT, STR_CHANGE, STR_ANIMTYPE = 0x3f8d6f2, 0x3fcaff7, 0x3f92b55   # main's own strings
ANIM_PARAM = (0x1138, 0x78, 0x48) # the int param object [[[anim+0x1138]+0x78]+0x48], vt[0x28](obj, &name, int)
PL_ANIM = 0x60

HOLD_MS = 700                     # D-pad Down held this long fires once (timed by the system tick, any frame rate;
                                  # 1000 until 1.0, the owner asked for a little shorter)
PLT_TICK = 0x3f030c0              # nn::os::GetSystemTick() -> x0
PLT_TICK_FREQ = 0x3f04bf0         # nn::os::GetSystemTickFrequency() -> x0 (ticks per second)
BTN_DOWN = 0x8000                 # NpadButton Down (bit 15)
DOWN_BIT = BTN_DOWN.bit_length() - 1
# each npad (0, then 0x20) is read every other frame, and only a fresh read showing Down counts (an npad's kept value
# may be from before the player left the idle state): the first such read starts the hold (its tick kept), a later one
# at least HOLD_MS after it fires; the hold is then spent until Down is released
# hook i uses main bss slot SLOTS + 8*i (0x5a05c00-0x5a05c28; outfit swap owns 0x5a05c00-0x5a05cff). Sites and gaps
# were checked clear of Peanuts' rewritten words, QoL's sites and bindings, Jubbsticks, the memory fix and movable
# rocks (outfit-swap-11 note; compat-both-mods.md)
HOOKS = [Hook('Wait', WAIT_UPDATE, 'sub sp, sp, #0xa0', WAIT_GAPS, 'wait'),
         Hook('Load', ITEMPARAM_LOAD, 'stp x29, x30, [sp, #-0x60]!', (0x1961a24, 0x1960b04, 0x195f494), 'load'),
         Hook('List', SHOP_LIST, 'sub sp, sp, #0xc0', (0x3126034, 0x3122ab4, 0x312adc4), 'list'),
         Hook('Name', ITEM_NAME, 'stp x29, x30, [sp, #-0x40]!', (0x1b0c044, 0x1b0adc4, 0x1b0ad54), 'name'),
         Hook('Buy', BUY_DONE, 'sub sp, sp, #0x60', (0xcde9b4, 0xce6094, 0xcda094), 'buy'),
         Hook('Demo', GET_DEMO, 'sub sp, sp, #0x20', (0xca8034, 0xca5134, 0xca4e24), 'demo'),
         Hook('Details', DETAILS, 'sub sp, sp, #0x80', (0x311e684, 0x311e444, 0x311c074), 'det'),
         Hook('Label', LABEL_FIND, 'ldr x10, [x0]', (0x3a0dc94, 0x3a0e354, 0x3a09094), 'lbl')]
# Details and Label gaps (outfit-swap-14): 12-byte zero padding before a function, no reloc or branch into them, not
# in movable rocks' IPS or the gap lists of compat-both-mods.md

# The update guard (as movable rocks): a fingerprint (FNV-1a 32 of the first five instruction words, the span the
# community's Skyline plugins check before hooking, e.g. Rafacasari/additions-patches) of each piece of main the
# module calls, and of each hooked function after its first word (the IPS rewrites that one). DT_INIT checks them
# before it sets any slot and stays off on a mismatch, so a game update or another mod's patch there leaves the game
# as it is. Fingerprints, not the words, so no game code is kept here. --main checks them too. No span holds a word
# Peanuts rewrites (main.changed.tsv of both packs).
FINGERPRINTS = (
    (PLT_NPAD_STYLESET, 0x7a8a1573), (PLT_NPAD_JOYDUAL, 0x585f514f), (PLT_NPAD_FULLKEY, 0x2ea5287b),
    (PLT_NPAD_HANDHELD, 0x4a25e8bf), (PLT_TICK, 0x9198c9e7), (PLT_TICK_FREQ, 0x1b04cc8f),
    (PLAYER_SAVE, 0x5eaca8ce), (PLAYER_DATA, 0x5eaca8ce), (POCKET_ADD, 0x1f02d09b), (POCKET_SET, 0xdaecfad6),
    (REQUEST_ACTION, 0xec583cb0),
    (WAIT_UPDATE + 4, 0x221d750b), (ITEMPARAM_LOAD + 4, 0xf6f513b8), (SHOP_LIST + 4, 0x9d10fb28),
    (ITEM_NAME + 4, 0x22491d02), (BUY_DONE + 4, 0x7bda05fd), (GET_DEMO + 4, 0x188f53e9), (DETAILS + 4, 0x1342223a),
    (LABEL_FIND + 4, 0xb737ccc7),
)


def fnv20(img, o):
    h = 0x811c9dc5
    for x in img[o:o + 20]:
        h = ((h ^ x) * 0x01000193) & 0xffffffff
    return h

# the module's state, one bss block (x21 in the handler)
ST_TICK, ST_BTN, ST_DN, ST_PKIND, ST_PITEM, ST_PIDX, ST_PTICK, ST_SIZE = 0x0, 0x8, 0x18, 0x20, 0x28, 0x30, 0x38, 0x40
#   tick  idle frames seen; bit 0 picks the npad style read this frame
#   btn   the last buttons of each npad: [0] npad 0 (JoyDual or full key), [1] npad 0x20 (handheld); 0 when the
#         npad has no style the mod reads
#   dn    the tick of the hold's first fresh Down read (0 is kept as 1); -1 once the hold fired; 0 once neither
#         style shows Down
#   pkind 0 none, 1 a put-on was requested, 2 a take-off was requested (the check of the request, see wait_handler)
#   pitem the Item (u64) put on or taken off; pidx put on: POCKET_SET's index of the emptied slot; take off: the slot
#         POCKET_ADD reported; ptick GetSystemTick at the request

# the handler's frame (0x130 bytes)
F_X23 = 0x30                      # 0x00 fp/lr, 0x10 x19/x20, 0x20 x21/x22, 0x30 x23/x24, 0x40 x25/x26
F_NPAD_ID = 0x50                  # u32
F_INDEX = 0x54                    # u8 player index, as PLAYER_DATA and PLAYER_SAVE take it
F_PAGE = 0x55                     # u8 POCKET_ADD's page (in 0xff)
F_SLOT = 0x58                     # u32 POCKET_ADD's slot (in -1)
F_PIDX = 0x5c                     # u32 the pocket index a put-on emptied
F_NPAD = 0x60                     # the npad state (0x28 bytes)
F_ITEM = 0x88                     # the Item POCKET_ADD / POCKET_SET take
F_DATA = 0xb0                     # the action data (0x7a bytes)
FRAME = 0x130


def addr_ld(reg, off):
    return f'adrp {reg}, {off & ~0xfff:#x}\nldr {reg}, [{reg}, #{off & 0xfff:#x}]'


def main_fn(reg, off):
    """reg = main_base (x20) + off."""
    return f'{mov_imm(reg, off)}\nadd {reg}, x20, {reg}'


def stub(i, h):
    """Entry stub of hook i at a function's first instruction. There the caller expects only x0-x7 (arguments), x8
    (indirect result), x19-x29, sp and x30 kept, so the stub saves x0-x8 and x30 and the handler (a normal function)
    keeps x19-x29. The cWait handler gets the hooked function's x0; the others get a pointer to the saved x0-x8
    (regs[0..8]) and may change them. A handler returns 0 to run the function (back through gap3) or non-zero to return
    from it at once, with x0 = regs[0]. The result is reloaded into x16 after the restore (no register is carried
    across it)."""
    return f'''
stub_{i}:
sub sp, sp, #0x60
stp x0, x1, [sp]
stp x2, x3, [sp, #0x10]
stp x4, x5, [sp, #0x20]
stp x6, x7, [sp, #0x30]
stp x8, x30, [sp, #0x40]
{'' if h.handler == 'wait' else 'mov x0, sp'}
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
    """DT_INIT: main_base from nnMain, check the code fingerprints and the IPS words, set the return slots, then the
    main bss slots."""
    fps = M.s(b''.join(struct.pack('<II', o, h) for o, h in FINGERPRINTS))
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
{addr('x11', fps)}
mov x12, #{len(FINGERPRINTS)}
fpr_next:
ldp w9, w10, [x11], #8
add x13, x20, x9
movz w14, #0x9dc5
movk w14, #0x811c, lsl #16
movz w15, #0x193
movk w15, #0x100, lsl #16
mov x16, #20
fpr_byte:
ldrb w17, [x13], #1
eor w14, w14, w17
mul w14, w14, w15
subs x16, x16, #1
b.ne fpr_byte
cmp w14, w10
b.ne init_fpr_bad
subs x12, x12, #1
b.ne fpr_next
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
b init_end
init_fpr_bad:
mov x1, x9
{addr('x0', M.s(TAG + 'off: game code not as expected at main+'))}
bl dbg_hex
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


def dbg_hex():
    """dbg_hex(const char* prefix, u64 value): logs the prefix and the value's low 32 bits as 8 hex digits;
    dbg_hex64 the same with all 64 bits (16 digits)."""
    return f'''
dbg_hex64:
mov x12, #60
b dh_start
dbg_hex:
mov x12, #28
dh_start:
{addr('x9', M.a('hexbuf'))}
mov x10, x9
dh_copy:
ldrb w11, [x0], #1
cbz w11, dh_digits
strb w11, [x10], #1
b dh_copy
dh_digits:
dh_next:
lsr x11, x1, x12
and w11, w11, #0xf
add w13, w11, #0x30
add w14, w11, #0x57
cmp w11, #10
csel w11, w13, w14, lo
strb w11, [x10], #1
subs x12, x12, #4
b.ge dh_next
strb wzr, [x10]
mov x0, x9
b dbg
'''


def flag_ptr():
    """flag_ptr(main_base, const u8* player index) -> &the player's flag slot FLAG_SLOT (u16), or 0: an index of 8 or
    more, no player data, or a flag store whose words add up below 64 KiB. As 0x264bce0 reads a flag."""
    return f'''
flag_ptr:
ldrb w9, [x1]
cmp w9, #8
b.hs fp_none
stp x29, x30, [sp, #-0x10]!
mov x29, sp
mov x9, x0
{mov_imm('x10', SAVE_ROOT)}
ldr x0, [x9, x10]
mov w2, #1
{mov_imm('x10', PLAYER_DATA)}
add x10, x9, x10
blr x10
cbz x0, fp_end
{mov_imm('x9', REC_FLAGS)}
add x9, x0, x9
ldp x10, x11, [x9]
add x10, x10, x11
mov x0, #0
cmp x10, #0x10, lsl #12
b.lo fp_end
mov w9, #{FLAG_SLOT * 2:#x}
add x0, x10, x9
fp_end:
ldp x29, x30, [sp], #0x10
ret
fp_none:
mov x0, #0
ret
'''


def load_handler():
    """h_load(regs) at ItemParam's post-load entry, before the rows are indexed: retype one DummyFtr / NotAvailable row
    (NOOK_ID, else the first one) as a copy of the Tool Ring book's row (every byte after the row's first u32, then
    its own id back), and keep its id in `nook` for the other hooks. Field offsets come from the table's own field
    list, by hash, as the game finds them. No such row, no book row, or a field missing: log, `nook` stays 0 (the
    toggle then works without buying). The guard: when row NOOK_ID already has the book's kind (the tables zip's
    ItemParam.bcsv, tools/tables.py, won), nothing is copied and `nook` = NOOK_ID. Runs once per ItemParam load;
    returns 0 (the post-load runs)."""
    return f'''
h_load:
stp x29, x30, [sp, #-0x50]!
mov x29, sp
stp x19, x20, [sp, #0x10]
stp x21, x22, [sp, #0x20]
stp x23, x24, [sp, #0x30]
stp x25, x26, [sp, #0x40]
{addr('x9', M.a('nook'))}
str xzr, [x9]
ldr x8, [x0]
cbz x8, ld_no_table
ldr x8, [x8, #{IP_DATA:#x}]
cbz x8, ld_no_table
ldr x19, [x8, #{IP_HDR}]
cbz x19, ld_no_table
ldp w20, w21, [x19]
ldrh w9, [x19, #8]
ldrb w10, [x19, #0xa]
cmp w10, #0
mov w11, #0xc
mov w12, #0x1c
csel w11, w11, w12, eq
add x13, x19, x11
add x22, x13, x9, lsl #3
mov w23, #-1
mov w24, #-1
mov w25, #-1
{mov_imm('x3', F_ID)}
{mov_imm('x4', F_KIND)}
{mov_imm('x5', F_ROUTE)}
cbz w9, ld_fields_done
ld_field:
ldp w6, w7, [x13], #8
cmp w6, w3
csel w23, w7, w23, eq
cmp w6, w4
csel w24, w7, w24, eq
cmp w6, w5
csel w25, w7, w25, eq
subs w9, w9, #1
b.ne ld_field
ld_fields_done:
add x9, x23, #2
cmp x9, x21
b.hi ld_no_fields
add x9, x24, #4
cmp x9, x21
b.hi ld_no_fields
add x9, x25, #4
cmp x9, x21
b.hi ld_no_fields
cmp w23, #4
b.lo ld_no_fields
cmp w24, #4
b.lo ld_no_fields
cmp w25, #4
b.lo ld_no_fields
{mov_imm('x3', H_DUMMYFTR)}
{mov_imm('x4', H_NOTAVAIL)}
{mov_imm('x5', H_HOWTOBOOK)}
mov w14, #{TOOLRING_ID:#x}
mov w15, #{NOOK_ID:#x}
mov x26, #0
mov x6, #0
mov x7, #0
mov x2, #0
mov x9, x22
mov w8, #0
cbz w20, ld_scanned
ld_row:
ldrh w10, [x9, w23, uxtw]
ldr w12, [x9, w24, uxtw]
cmp w10, w15
ccmp w12, w5, #0, eq
csel x2, x9, x2, eq
cmp w10, w14
b.ne ld_cand
cmp w12, w5
csel x26, x9, x26, eq
ld_cand:
cmp w12, w3
b.ne ld_next
ldr w12, [x9, w25, uxtw]
cmp w12, w4
b.ne ld_next
cmp w10, w15
csel x6, x9, x6, eq
cbnz x7, ld_next
mov x7, x9
ld_next:
add x9, x9, w21, uxtw
add w8, w8, #1
cmp w8, w20
b.lo ld_row
ld_scanned:
cbnz x2, ld_data
{addr('x0', M.s(TAG + 'nook stop: no Tool Ring book row, toggle unlocked'))}
cbz x26, ld_log
cbnz x6, ld_have
mov x6, x7
{addr('x0', M.s(TAG + 'nook stop: no free row, toggle unlocked'))}
cbz x6, ld_log
ld_have:
ldrh w10, [x6, w23, uxtw]
mov x12, #4
ld_copy:
ldrb w11, [x26, x12]
strb w11, [x6, x12]
add x12, x12, #1
cmp x12, x21
b.lo ld_copy
strh w10, [x6, w23, uxtw]
{addr('x9', M.a('nook'))}
str x10, [x9]
mov x1, x10
{addr('x0', M.s(TAG + 'nook stop: row '))}
bl dbg_hex
b ld_end
ld_data:
mov w10, w15
{addr('x9', M.a('nook'))}
str x10, [x9]
mov x1, x10
{addr('x0', M.s(TAG + 'nook stop: from the tables, row '))}
bl dbg_hex
b ld_end
ld_no_table:
{addr('x0', M.s(TAG + 'nook stop: no ItemParam table, toggle unlocked'))}
b ld_log
ld_no_fields:
{addr('x0', M.s(TAG + 'nook stop: ItemParam fields not found, toggle unlocked'))}
ld_log:
bl dbg
ld_end:
mov w0, #0
ldp x25, x26, [sp, #0x40]
ldp x23, x24, [sp, #0x30]
ldp x21, x22, [sp, #0x20]
ldp x19, x20, [sp, #0x10]
ldp x29, x30, [sp], #0x50
ret
'''


# The Nook Stop upgrade ids: every ItemParam row of 3.0.3 whose shop route is MileExchange* or SonkatsuRewardShop
# (bcsv dump, outfit-swap-13; MilePlaneTicket 0x16db, the Nook Miles Ticket, among them). The game sorts our
# retyped row by its kind into the Nook Inc. block; h_list moves it to the end of the run of these ids at the top.
UPGRADE_IDS = (
    0x90, 0x299, 0x3c3, 0x3c7, 0x457, 0x5e5, 0x90f, 0xac2, 0xe21, 0xec0, 0x1064, 0x10d5, 0x16db, 0x1c4f, 0x1f5f,
    0x2238, 0x2245, 0x2246, 0x2247, 0x2248, 0x2249, 0x224a, 0x224b, 0x224c, 0x224d, 0x2359, 0x235a, 0x235b, 0x235c,
    0x2405, 0x2590, 0x262b, 0x2b84, 0x2ea5, 0x2ea7, 0x2f99, 0x3034, 0x304e, 0x306c, 0x318b, 0x318c, 0x318d, 0x318e,
    0x3191, 0x3192, 0x3193, 0x3195, 0x3203, 0x338b, 0x339e, 0x33c8, 0x33c9, 0x3400, 0x3401, 0x34a0, 0x352a, 0x356c,
    0x356e, 0x35c5, 0x35c6, 0x371a, 0x371c, 0x374e, 0x3768, 0x38c0, 0x38ec, 0x38ef, 0x3963, 0x3964, 0x3965, 0x3966,
    0x3967, 0x397a, 0x39cc, 0x39ec, 0x39ed, 0x39ef, 0x3a42)
PG_SLOTS = 128                    # the page's Item array (the filter walks all 0x80)


def list_handler():
    """h_list(regs) at the Nook Stop list filter (x0 page, w1 tab; it runs on every tab change, and the page's
    128-Item copy is redone before each). The filter appends the page's Items of the tab to the list L, then sorts L
    with the tab's comparator (0x2b5ef70 at 0x312753c), which puts our retyped row among the Nook Inc. goods by its
    kind. So while `nook` is set, h_list runs the filter itself (through the hook's return slot) and returns 1:
    before it, take {nook} out of the page when the local player's flag slot is set (bought) or missing (later Items
    move down one), or put it in the first empty Item when it is listed and absent; after it (listed), move our
    entry in L (Item pointers, L->vt[0x18] -> {{u32 count, Item** items}}) to the first place that is not an upgrade
    (UPGRADE_IDS, the ticket included), the rest moving up one. The game lists the row by itself when it lists every
    row of the route (MileExchangeOnce, opened by ShopItemRouteFlags), so putting it in is a guard; leaving it out once
    bought and the place stay code (no table records a book's purchase or sets its place). Logs each change of state
    once: 'listed by the game (its route)' / 'not listed by the game, put on the page', 'listed at <index>' /
    'bought, left out of the list'. --debug: logs L's count and first ids after each call. First check: `nook` is
    0 -> out (3 instrs)."""
    ret = M.a(f'ret_{[h.handler for h in HOOKS].index("list")}')
    return f'''
h_list:
{addr_ld('x9', M.a('nook'))}
cbz x9, li_zero
stp x29, x30, [sp, #-0x50]!
mov x29, sp
stp x19, x20, [sp, #0x10]
stp x21, x22, [sp, #0x20]
stp x23, x24, [sp, #0x30]
mov x24, x0
ldr x19, [x0]
and w20, w9, #0xffff
{mov_imm('x23', PG_ITEMS)}
add x23, x19, x23
{addr_ld('x21', M.a('main_base'))}
{mov_imm('x9', LOCAL_PLAYER)}
ldrb w9, [x21, x9]
strb w9, [sp, #0x40]
mov x0, x21
add x1, sp, #0x40
bl flag_ptr
mov x22, #1
cbz x0, li_pre
ldrh w9, [x0]
cmp w9, #0
cset x22, ne
li_pre:
mov x11, #0
li_find:
add x16, x23, x11, lsl #3
ldrh w9, [x16]
cmp w9, w20
b.eq li_found
add x11, x11, #1
cmp x11, #{PG_SLOTS}
b.lo li_find
cbnz x22, li_call
mov w13, #{EMPTY:#x}
mov x11, #0
li_free:
add x16, x23, x11, lsl #3
ldrh w9, [x16]
cmp w9, w13
b.eq li_put
add x11, x11, #1
cmp x11, #{PG_SLOTS}
b.lo li_free
b li_call
li_put:
mov w9, w20
str x9, [x23, x11, lsl #3]
mov x9, #2
b li_src
li_found:
cbnz x22, li_down
mov x9, #1
li_src:
{addr('x10', M.a('listsrc'))}
ldr x11, [x10]
cmp x11, x9
b.eq li_call
str x9, [x10]
cmp x9, #1
b.ne li_srcm
{addr('x0', M.s(TAG + 'nook stop: listed by the game (its route)'))}
bl dbg
b li_call
li_srcm:
{addr('x0', M.s(TAG + 'nook stop: not listed by the game, put on the page'))}
bl dbg
b li_call
li_down:
add x12, x11, #1
cmp x12, #{PG_SLOTS}
b.hs li_last
ldr x9, [x23, x12, lsl #3]
str x9, [x23, x11, lsl #3]
mov x11, x12
b li_down
li_last:
mov x9, #{EMPTY:#x}
str x9, [x23, x11, lsl #3]
li_call:
ldr x0, [x24]
ldr x1, [x24, #8]
{addr_ld('x16', ret)}
blr x16
mov x21, #1
cbnz x22, li_log
{mov_imm('x9', PG_LIST)}
add x0, x19, x9
ldr x8, [x0]
ldr x8, [x8, #0x18]
blr x8
ldr w15, [x0]
ldr x13, [x0, #8]
mov x11, #0
li_k:
cmp x11, x15
b.hs li_dbg
ldr x10, [x13, x11, lsl #3]
cbz x10, li_kn
ldrh w9, [x10]
cmp w9, w20
b.eq li_have
li_kn:
add x11, x11, #1
b li_k
li_have:
mov x22, x10
sub x15, x15, #1
li_rm:
cmp x11, x15
b.hs li_rmd
add x14, x11, #1
ldr x9, [x13, x14, lsl #3]
str x9, [x13, x11, lsl #3]
mov x11, x14
b li_rm
li_rmd:
{addr('x12', M.s(struct.pack(f'<{len(UPGRADE_IDS)}H', *UPGRADE_IDS)))}
mov x11, #0
li_p:
cmp x11, x15
b.hs li_ins
ldr x10, [x13, x11, lsl #3]
cbz x10, li_ins
ldrh w9, [x10]
mov x14, #0
li_m:
ldrh w16, [x12, x14, lsl #1]
cmp w16, w9
b.eq li_pn
add x14, x14, #1
cmp x14, #{len(UPGRADE_IDS)}
b.lo li_m
b li_ins
li_pn:
add x11, x11, #1
b li_p
li_ins:
mov x14, x15
li_up:
cmp x14, x11
b.ls li_set
sub x16, x14, #1
ldr x9, [x13, x16, lsl #3]
str x9, [x13, x14, lsl #3]
mov x14, x16
b li_up
li_set:
str x22, [x13, x11, lsl #3]
add x21, x11, #0x100
li_log:
{addr('x9', M.a('listed'))}
ldr x10, [x9]
cmp x10, x21
b.eq li_dbg
str x21, [x9]
cmp x21, #1
b.eq li_logb
{addr('x0', M.s(TAG + 'nook stop: listed at '))}
sub x1, x21, #0x100
bl dbg_hex
b li_dbg
li_logb:
{addr('x0', M.s(TAG + 'nook stop: bought, left out of the list'))}
bl dbg
li_dbg:
{list_dump() if DEBUG else ''}
mov w0, #1
ldp x23, x24, [sp, #0x30]
ldp x21, x22, [sp, #0x20]
ldp x19, x20, [sp, #0x10]
ldp x29, x30, [sp], #0x50
ret
li_zero:
mov w0, #0
ret
'''


def list_dump():
    """--debug, inside h_list (x19 = page): two lines, 'list <count><id0><id1><id2>' and 'list+ <id3>..<id6>', from
    L after the filter (an id past the count is ffff)."""
    lines = []
    for name, first in (('list ', None), ('list+ ', 3)):
        ks = [None, 0, 1, 2] if first is None else [3, 4, 5, 6]
        body = []
        for k in ks:
            if k is None:
                body.append('ldr w9, [x0]\norr x1, x1, x9')
                continue
            body.append(f'''lsl x1, x1, #16
ldr w9, [x0]
mov w10, #0xffff
cmp w9, #{k}
b.ls ld_{name.strip().replace('+', 'p')}_{k}
ldr x10, [x0, #8]
ldr x10, [x10, #{8 * k}]
ldrh w10, [x10]
ld_{name.strip().replace('+', 'p')}_{k}:
orr x1, x1, x10''')
        lines.append(f'''{mov_imm('x9', PG_LIST)}
add x0, x19, x9
ldr x8, [x0]
ldr x8, [x8, #0x18]
blr x8
mov x1, #0
{chr(10).join(body)}
{addr('x0', M.s(TAG + name))}
bl dbg_hex64''')
    return '\n'.join(lines)


def name_handler():
    """h_name(regs) at GetItemName(obj x0, const Item* x1, provider x2): for `nook`, the name NOOK_NAME instead of
    the row's label text (DummyFtr_<id>, which has none). obj is the game's message text object (vt 0x493f8b8): reset
    it (vt[0x10], as 0x1b0bb14 does), write the UTF-16 text to [obj+0x18] up to [obj+0x20]-1 chars and a terminator,
    0 to obj+0x28 (as 0x1b0c2f0), and return at once (the function's result is unused by its 95 callers). Note
    outfit-swap-12-name-buffer.md. The guard: it runs the function first (through the hook's return slot) and keeps
    its text when that is not empty (the tables zip's String archive, tools/tables.py, won and has our label).
    First check (every call): `nook`, the Item pointer, its id (8 instructions)."""
    ret = M.a(f'ret_{[h.handler for h in HOOKS].index("name")}')
    return f'''
h_name:
{addr_ld('x9', M.a('nook'))}
cbz x9, na_zero
ldr x10, [x0, #8]
cbz x10, na_zero
ldrh w10, [x10]
cmp w10, w9
b.ne na_zero
stp x29, x30, [sp, #-0x20]!
mov x29, sp
stp x19, x20, [sp, #0x10]
mov x19, x0
ldr x20, [x0]
ldp x0, x1, [x19]
ldp x2, x3, [x19, #0x10]
ldp x4, x5, [x19, #0x20]
ldp x6, x7, [x19, #0x30]
ldr x8, [x19, #0x40]
{addr_ld('x16', ret)}
blr x16
str x0, [x19]
ldr x9, [x20, #0x18]
cbz x9, na_kept
ldrh w10, [x9]
cbnz w10, na_kept
ldr x8, [x20]
ldr x8, [x8, #0x10]
mov x0, x20
blr x8
ldr x9, [x20, #0x18]
cbz x9, na_done
ldr w10, [x20, #0x20]
subs w10, w10, #1
b.lt na_done
{addr('x11', M.s(NOOK_NAME))}
na_char:
ldrb w12, [x11], #1
cbz w12, na_term
cbz w10, na_term
strh w12, [x9], #2
sub w10, w10, #1
b na_char
na_term:
strh wzr, [x9]
na_done:
str wzr, [x20, #0x28]
na_kept:
ldp x19, x20, [sp, #0x10]
ldp x29, x30, [sp], #0x20
mov w0, #1
ret
na_zero:
mov w0, #0
ret
'''


def shop_selected():
    """sel(main_base) -> w0 = the id of the Nook Stop's selected Item ([[P]+0x28]+0x2c), or 0xffff. A leaf."""
    return f'''
shop_sel:
{mov_imm('x9', SHOP_SINGLETON)}
ldr x9, [x0, x9]
cbz x9, ss_none
ldr x9, [x9, #{S_PTR:#x}]
cbz x9, ss_none
ldrh w0, [x9, #{S_SELECTED:#x}]
ret
ss_none:
mov w0, #0xffff
ret
'''


def details_handler():
    """h_det(regs) at the Redeem list's Details handler (page x0, event x1): for event 0 on the row whose Item is
    `nook`, do what the game does for its own labelled rows (0x31241c4-0x312422c) with DT_LABEL: copy it into the list
    object's label string, popup state 3, page request 4 when the slot is -1; return 1. The row is found as the game
    finds it (cursor slot -> row index -> L->vt[0x18] items). A label string too small for DT_LABEL: as vanilla (no
    popup). First check: `nook` 0 or another event -> out."""
    n = len(DT_LABEL)
    pre = 'stp x0, x30, [sp, #-0x10]!\nbl det_log\nldp x0, x30, [sp], #0x10' if DEBUG else ''
    return f'''
h_det:
{pre}
{addr_ld('x9', M.a('nook'))}
cbz x9, dt_zero
ldr x10, [x0, #8]
ldr w10, [x10, #0x10]
cbnz w10, dt_zero
stp x29, x30, [sp, #-0x40]!
mov x29, sp
stp x19, x20, [sp, #0x10]
stp x21, x22, [sp, #0x20]
stp x23, x24, [sp, #0x30]
mov x23, x0
mov x22, x9
ldr x19, [x0]
{mov_imm('x9', PG_ROWS)}
add x9, x19, x9
{mov_imm('x10', PG_CURSOR)}
ldr w10, [x19, x10]
cmp w10, #8
csel x10, x10, xzr, lo
ldrsw x21, [x9, x10, lsl #2]
{mov_imm('x20', PG_LIST)}
add x20, x19, x20
ldr x8, [x20]
ldr x8, [x8, #0x18]
mov x0, x20
blr x8
ldr w9, [x0]
cbz w9, dt_out
sub w9, w9, #1
cmp w9, w21
b.lo dt_out
ldr x8, [x0, #8]
ldr x8, [x8, x21, lsl #3]
cbz x8, dt_out
ldrh w9, [x8]
cmp w9, w22
b.ne dt_out
ldr x9, [x20, #{L_LABEL:#x}]
cbz x9, dt_out
ldr w10, [x20, #{L_CAP:#x}]
cmp w10, #{n + 1}
b.lt dt_out
{addr('x11', M.s(DT_LABEL))}
dt_c:
ldrb w12, [x11], #1
strb w12, [x9], #1
cbnz w12, dt_c
mov w9, #3
str w9, [x20, #{L_STATE:#x}]
add x9, x19, #{PG_REQ:#x}
ldrb w10, [x19, #{PG_REQ_I:#x}]
ldr w11, [x9, x10, lsl #2]
cmn w11, #1
b.ne dt_log
mov w11, #4
str w11, [x9, x10, lsl #2]
dt_log:
{addr('x0', M.s(TAG + 'nook stop: details'))}
bl dbg
mov x9, #1
str x9, [x23]
mov w0, #1
b dt_ret
dt_out:
mov w0, #0
dt_ret:
ldp x23, x24, [sp, #0x30]
ldp x21, x22, [sp, #0x20]
ldp x19, x20, [sp, #0x10]
ldp x29, x30, [sp], #0x40
ret
dt_zero:
mov w0, #0
ret
'''


def det_log():
    """--debug: det_log(regs) on every h_det entry logs 'det <id><count><row><cursor><event><cap>' (16 hex digits:
    u16 id of the cursor's row or ffff, u8 L count, u8 row, u8 cursor slot, u8 event, u16 label cap) when it differs
    from the last one logged."""
    return f'''
det_log:
stp x29, x30, [sp, #-0x30]!
mov x29, sp
stp x19, x20, [sp, #0x10]
stp x21, x22, [sp, #0x20]
ldr x19, [x0]
ldr x10, [x0, #8]
ldr w20, [x10, #0x10]
and x20, x20, #0xff
lsl x20, x20, #16
{mov_imm('x9', PG_CURSOR)}
ldr w10, [x19, x9]
and x11, x10, #0xff
orr x20, x20, x11, lsl #24
cmp w10, #8
csel x10, x10, xzr, lo
{mov_imm('x9', PG_ROWS)}
add x9, x19, x9
ldrsw x21, [x9, x10, lsl #2]
and x11, x21, #0xff
orr x20, x20, x11, lsl #32
{mov_imm('x22', PG_LIST)}
add x22, x19, x22
ldr w9, [x22, #{L_CAP:#x}]
and x9, x9, #0xffff
orr x20, x20, x9
ldr x8, [x22]
ldr x8, [x8, #0x18]
mov x0, x22
blr x8
ldr w9, [x0]
and x11, x9, #0xff
orr x20, x20, x11, lsl #40
mov x11, #0xffff
cmp x21, x9
b.hs dl_id
ldr x10, [x0, #8]
ldr x10, [x10, x21, lsl #3]
cbz x10, dl_id
ldrh w11, [x10]
dl_id:
orr x20, x20, x11, lsl #48
{addr('x9', M.a('detlast'))}
ldr x10, [x9]
cmp x10, x20
b.eq dl_end
str x20, [x9]
{addr('x0', M.s(TAG + 'det '))}
mov x1, x20
bl dbg_hex64
dl_end:
ldp x21, x22, [sp, #0x20]
ldp x19, x20, [sp, #0x10]
ldp x29, x30, [sp], #0x30
ret
'''


def label_handler():
    """h_lbl(regs) at the msbt label lookup (msbt x0, label x1, result x8): for DT_LABEL, {DT_TEXT, its length in
    chars} into [x8] (as the lookup gives a found label: no terminator counted) and return. The guard: it runs the
    lookup first (through the hook's return slot) and keeps a found text (the tables zip's Dialog archive,
    tools/tables.py, won). Every message lookup in the game passes here: first check, the label's bytes against
    DT_LABEL up to the first difference."""
    assert all(0 < ord(c) < 0x10000 for c in DT_TEXT)
    ret = M.a(f'ret_{[h.handler for h in HOOKS].index("lbl")}')
    return f'''
h_lbl:
ldr x9, [x0, #8]
cbz x9, lb_zero
{addr('x10', M.s(DT_LABEL))}
lb_c:
ldrb w11, [x9], #1
ldrb w12, [x10], #1
cmp w11, w12
b.ne lb_zero
cbnz w11, lb_c
stp x29, x30, [sp, #-0x20]!
mov x29, sp
str x19, [sp, #0x10]
mov x19, x0
ldp x0, x1, [x19]
ldp x2, x3, [x19, #0x10]
ldp x4, x5, [x19, #0x20]
ldp x6, x7, [x19, #0x30]
ldr x8, [x19, #0x40]
{addr_ld('x16', ret)}
blr x16
ldr x8, [x19, #0x40]
ldr x9, [x8]
cbnz x9, lb_found
{addr('x9', M.s(DT_TEXT.encode('utf-16-le') + bytes(2)))}
str x9, [x8]
{mov_imm('x9', len(DT_TEXT))}
str w9, [x8, #8]
lb_found:
ldr x19, [sp, #0x10]
ldp x29, x30, [sp], #0x20
mov w0, #1
ret
lb_zero:
mov w0, #0
ret
'''


def buy_handler():
    """h_buy(regs) at SonkatsuBuyDone: when the selected Item is `nook`, set the flow's player's flag slot to 1,
    the flow's results 2 and 3 to 0 (the path past the existing-item check), and arm the ticket hook. Returns 0 (the
    action runs: the miles are taken; for this kind it gives no item). First check: `nook` is 0 -> out."""
    return f'''
h_buy:
{addr_ld('x9', M.a('nook'))}
cbz x9, bu_zero
stp x29, x30, [sp, #-0x30]!
mov x29, sp
stp x19, x20, [sp, #0x10]
stp x21, x22, [sp, #0x20]
ldr x19, [x0]
mov x21, x9
{addr_ld('x20', M.a('main_base'))}
mov x0, x20
bl shop_sel
cmp w0, w21
b.ne bu_out
ldr x22, [x19, #{ACT_CTX}]
mov w9, #{CTX_PLAYER:#x}
add x1, x22, x9
{mov_imm('x9', FLOW_PLAYER_DEFAULT)}
add x9, x20, x9
cmp x22, #0
csel x1, x9, x1, eq
mov x0, x20
bl flag_ptr
{addr('x9', M.s(TAG + 'nook stop: bought, flag not set'))}
cbz x0, bu_results
mov w9, #1
strh w9, [x0]
{addr('x9', M.s(TAG + 'nook stop: bought'))}
bu_results:
cbz x22, bu_arm
ldr x10, [x22, #{CTX_RESULTS:#x}]
cbz x10, bu_arm
{chr(10).join(f'str wzr, [x10, #{RESULTS_BASE + 4 * i:#x}]' for i in RESULT_IDX)}
bu_arm:
{addr('x10', M.a('armed'))}
mov x11, #1
str x11, [x10]
mov x0, x9
bl dbg
bu_out:
ldp x21, x22, [sp, #0x20]
ldp x19, x20, [sp, #0x10]
ldp x29, x30, [sp], #0x30
bu_zero:
mov w0, #0
ret
'''


def demo_handler():
    """h_demo(regs) at ReservePlayerTicketGetDemo: once after our purchase (armed) and while the selected Item is
    still `nook`, skip the reserve (it would play the Get demo and hand out the item) and return 1, as a reserve that
    worked. First check: not armed -> out (3 instructions)."""
    return f'''
h_demo:
{addr_ld('x9', M.a('armed'))}
cbz x9, de_zero
stp x29, x30, [sp, #-0x20]!
mov x29, sp
str x19, [sp, #0x10]
mov x19, x0
{addr('x9', M.a('armed'))}
str xzr, [x9]
{addr_ld('x0', M.a('main_base'))}
bl shop_sel
{addr_ld('x9', M.a('nook'))}
cmp w0, w9
b.ne de_out
mov x9, #1
str x9, [x19]
{addr('x0', M.s(TAG + 'nook stop: get demo skipped'))}
bl dbg
mov w0, #1
ldr x19, [sp, #0x10]
ldp x29, x30, [sp], #0x20
ret
de_out:
ldr x19, [sp, #0x10]
ldp x29, x30, [sp], #0x20
de_zero:
mov w0, #0
ret
'''


def wand_fx():
    """wand_fx(player), test builds only: after the OutfitChange request, post the wand's animation-FSM events.
    The 2nd, 4th... calls post "PlayerChangeStickChant" first (the 1st tries Change alone). Then the int param "ChangeStickAnimType" = 0 and
    "PlayerChangeStickChange". Each return value is logged."""
    ss = lambda reg, s: f'''{mov_imm('x9', SAFESTRING_VT + 0x10)}
add x9, x20, x9
{mov_imm('x10', s)}
add x10, x20, x10
stp x9, x10, [{reg}]'''
    post = lambda s, tag: f'''{ss('sp, #0x20', s)}
mov x0, x21
add x1, sp, #0x20
mov w2, #6
mov w3, #0
mov w4, #0
{main_fn('x9', ANIM_POST)}
blr x9
mov x1, x0
{addr('x0', M.s(TAG + tag))}
bl dbg_hex'''
    a1, a2, a3 = ANIM_PARAM
    return f'''
wand_fx:
stp x29, x30, [sp, #-0x40]!
mov x29, sp
stp x19, x20, [sp, #0x10]
str x21, [sp, #0x30]
mov x19, x0
{addr_ld('x20', M.a('main_base'))}
ldr x21, [x19, #{PL_ANIM:#x}]
{addr('x0', M.s(TAG + 'wand: no anim object'))}
cbz x21, wf_log
{addr('x9', M.a('wand_n'))}
ldr x10, [x9]
add x11, x10, #1
str x11, [x9]
tbz x10, #0, wf_change
{post(STR_CHANT, 'wand: chant ')}
wf_change:
mov w9, #{a1:#x}
ldr x8, [x21, x9]
cbz x8, wf_post
ldr x8, [x8, #{a2:#x}]
cbz x8, wf_post
ldr x0, [x8, #{a3:#x}]
cbz x0, wf_post
{ss('sp, #0x20', STR_ANIMTYPE)}
add x1, sp, #0x20
mov w2, #0
ldr x9, [x0]
ldr x9, [x9, #0x28]
blr x9
mov x1, x0
{addr('x0', M.s(TAG + 'wand: anim type set '))}
bl dbg_hex
wf_post:
{post(STR_CHANGE, 'wand: change ')}
b wf_end
wf_log:
bl dbg
wf_end:
ldr x21, [sp, #0x30]
ldp x19, x20, [sp, #0x10]
ldp x29, x30, [sp], #0x40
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


def wetsuit_test(w, t, hit):
    """Branch to hit when the item id in w is one of WETSUITS (t: a scratch register)."""
    b = WETSUITS[0]
    assert WETSUITS == (b, b + 0xb, b + 0x10, *range(b + 0x80, b + 0x86))
    return f'''mov {t}, #{b:#x}
sub {t}, {w}, {t}
cmp {t}, #0
ccmp {t}, #0xb, #4, ne
ccmp {t}, #0x10, #4, ne
b.eq {hit}
sub {t}, {t}, #0x80
cmp {t}, #5
b.ls {hit}'''


def find_suit():
    """find_suit(R) -> w0 = the slot index of the first wet suit in the pockets (pocket 1, then pocket 2, numbered as
    POCKET_SET takes them) and x1 = its Item, or w0 = -1. A leaf: reads only."""
    assert P2_ITEMS == 0
    return f'''
find_suit:
mov w12, #{POCKET_MAX}
ldr w10, [x0, #{P1_COUNT:#x}]
cmp w10, w12
csel w10, w10, w12, lo
add x13, x0, #{P1_ITEMS:#x}
mov w11, #0
fs_p1:
cmp w11, w10
b.hs fs_p2
add x9, x13, x11, lsl #3
ldrh w14, [x9]
{wetsuit_test('w14', 'w15', 'fs_hit')}
add w11, w11, #1
b fs_p1
fs_p2:
ldr w13, [x0, #{P2_COUNT:#x}]
cmp w13, w12
csel w13, w13, w12, lo
mov w11, #0
fs_p2_next:
cmp w11, w13
b.hs fs_none
add x9, x0, x11, lsl #3
ldrh w14, [x9]
{wetsuit_test('w14', 'w15', 'fs_hit2')}
add w11, w11, #1
b fs_p2_next
fs_hit2:
add w11, w11, w10
fs_hit:
ldr x1, [x9]
mov w0, w11
ret
fs_none:
mov w0, #-1
ret
'''


def pocket_at():
    """pocket_at(R, w1 = index) -> x0 = &the Item at POCKET_SET's slot index (pocket 1 below its count capped at 20,
    then pocket 2), or 0. A leaf: reads only."""
    assert P2_ITEMS == 0
    return f'''
pocket_at:
ldr w9, [x0, #{P1_COUNT:#x}]
mov w10, #{POCKET_MAX}
cmp w9, w10
csel w9, w9, w10, lo
cmp w1, w9
b.hs pa_two
add x0, x0, #{P1_ITEMS:#x}
add x0, x0, w1, uxtw #3
ret
pa_two:
sub w1, w1, w9
ldr w9, [x0, #{P2_COUNT:#x}]
cmp w9, w10
csel w9, w9, w10, lo
cmp w1, w9
b.hs pa_none
add x0, x0, w1, uxtw #3
ret
pa_none:
mov x0, #0
ret
'''


def gate():
    """gate_lock(h) -> w0 = locked: the lock [g+0x10] (vt0), then the notify [g+0x20] (vt[4]) with
    &{[h+0x78], [h+0x80], 0x17c}; no gate g, no calls. gate_unlock(h, locked): the unlock [g+0x18] (vt0) only if locked
    (a tail call). Each null object is skipped, as 0x2573a50 does (0x2573b24-0x2573d40)."""
    return f'''
gate_lock:
stp x29, x30, [sp, #-0x40]!
mov x29, sp
stp x19, x20, [sp, #0x10]
mov x19, x0
mov w20, #0
ldr x8, [x19, #{H_GATE:#x}]
cbz x8, gl_end
ldr x0, [x8, #{G_LOCK:#x}]
cbz x0, gl_note
ldr x9, [x0]
ldr x9, [x9]
blr x9
and w20, w0, #1
ldr x8, [x19, #{H_GATE:#x}]
cbz x8, gl_end
gl_note:
ldr x0, [x8, #{G_NOTE:#x}]
cbz x0, gl_end
ldp x9, x10, [x19, #{H_POCKETS:#x}]
stp x9, x10, [sp, #0x20]
mov x9, #{POCKET_SIZE:#x}
str x9, [sp, #0x30]
add x1, sp, #0x20
ldr x9, [x0]
ldr x9, [x9, #0x20]
blr x9
gl_end:
mov w0, w20
ldp x19, x20, [sp, #0x10]
ldp x29, x30, [sp], #0x40
ret

gate_unlock:
tbz w1, #0, gu_end
ldr x8, [x0, #{H_GATE:#x}]
cbz x8, gu_end
ldr x0, [x8, #{G_UNLOCK:#x}]
cbz x0, gu_end
ldr x9, [x0]
ldr x9, [x9]
br x9
gu_end:
ret
'''


def pockets_r(reg, h):
    """reg = the pockets region R = [h+0x78] + [h+0x80] (x9, x10 scratch)."""
    return f'ldp x9, x10, [{h}, #{H_POCKETS:#x}]\nadd {reg}, x9, x10'


def wait_handler():
    """h_wait(player) for cWait update; returns 1 on the frame it sends an action (that vanilla frame is skipped, so
    nothing else requests an action over ours), else 0.

    Idle path (every frame, the common case): three guard loads (this player is the local one, not paused), then
    for one npad (0 and 0x20 on alternate frames, each npad's last buttons kept) GetNpadStyleSet and the GetNpadStates
    of the style that is set, as the game's own poller does; the Down counter, then out. A paused frame (the
    vanilla early return) clears the Down counter, so a hold kept down through a menu starts over.

    Down held HOLD_MS (GetSystemTick at each fresh Down read, the frequency only once a hold is running): the pockets' holder h from the player data (as 0x2573a50 finds it), then
    - suit slot empty: the first wet suit in the pockets (pocket 1, then 2); under the gate POCKET_SET empties its
      slot; then OutfitChange {that Item, slot 4} (log `on`). None: `no wet suit in the pockets`
    - a wet suit worn: under the gate POCKET_ADD puts it in the first free slot; then OutfitChange {empty, slot 4};
      the game keeps the clothes under it (round 5) (log `off`). Full pockets: it stays on (`pockets full, left on`)
    - anything else in the suit slot: nothing (`not a wet suit, left on`)
    The pockets change first, then the action, the order of the pocket screen and the dresser (RequestAction
    0x2272704 never refuses an id below 0x149: it returns `id < 0x149` and queues the change).

    The request is only queued, so after it the state kept in st (pkind, pitem, pidx, ptick) says what is pending.
    From the next local-player frame the suit slot is read: a put-on is done when it holds the item, a take-off when
    it is empty (pending cleared). Otherwise nothing starts (no new hold) until 2 * HOLD_MS after the request; then,
    under the gate, a put-on that did not happen puts the suit back in the pockets (POCKET_SET into the emptied slot
    if it is still empty, else POCKET_ADD) and a take-off that did not happen removes one pocket copy of the exact
    u64 Item (the slot POCKET_ADD reported, mapped to POCKET_SET's index, else the first match), each logged once."""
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
stp x23, x24, [sp, #{F_X23:#x}]
stp x25, x26, [sp, #{F_X23 + 0x10:#x}]
mov x19, x0
mov x20, x11
strb w10, [sp, #{F_INDEX:#x}]
{addr('x21', M.a('st'))}
ldr x9, [x21, #{ST_PKIND:#x}]
cbnz x9, wt_pend
wt_idle:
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
tbnz x11, #{DOWN_BIT}, wt_done
str xzr, [x21, #{ST_DN:#x}]
b wt_done
wt_count:
cmn x10, #1
b.eq wt_done
{main_fn('x9', PLT_TICK)}
blr x9
ldr x10, [x21, #{ST_DN:#x}]
cbnz x10, wt_since
cmp x0, #0
csinc x0, x0, xzr, ne
str x0, [x21, #{ST_DN:#x}]
b wt_done
wt_since:
sub x25, x0, x10
{main_fn('x9', PLT_TICK_FREQ)}
blr x9
mov x9, #{HOLD_MS}
mul x0, x0, x9
mov x9, #1000
udiv x0, x0, x9
cmp x25, x0
b.lo wt_done
mov x9, #-1
str x9, [x21, #{ST_DN:#x}]

wt_fire:
{addr_ld('x9', M.a('nook'))}
cbz x9, wt_unlocked
mov x0, x20
add x1, sp, #{F_INDEX:#x}
bl flag_ptr
cbz x0, wt_done
ldrh w9, [x0]
cbnz w9, wt_unlocked
{addr('x0', M.s(TAG + 'locked: buy it at the Nook Stop'))}
b wt_log
wt_unlocked:
mov x0, x20
add x1, sp, #{F_INDEX:#x}
bl suit_slot
cbz x0, wt_done
ldr x26, [x0]
{main_fn('x9', SAVE_ROOT)}
ldr x0, [x9]
add x1, sp, #{F_INDEX:#x}
mov w2, #1
{main_fn('x9', PLAYER_DATA)}
blr x9
cbz x0, wt_done
{mov_imm('x9', HOLDER)}
add x24, x0, x9
ldr x9, [x24, #8]
cbnz x9, wt_holder
{main_fn('x9', GLOBAL_HOLDER)}
ldr x9, [x9]
cbz x9, wt_done
ldr x24, [x9, #0x20]
cbz x24, wt_done
wt_holder:
{pockets_r('x0', 'x24')}
cmp x0, #0x10, lsl #12
b.lo wt_done
and w9, w26, #0xffff
mov w10, #{EMPTY:#x}
cmp w9, w10
b.ne wt_off
bl find_suit
tbnz w0, #31, wt_none
mov w22, w0
str w22, [sp, #{F_PIDX:#x}]
mov x26, x1
mov x9, #{EMPTY:#x}
str x9, [sp, #{F_ITEM:#x}]
mov x0, x24
bl gate_lock
mov w25, w0
{pockets_r('x0', 'x24')}
mov w1, w22
add x2, sp, #{F_ITEM:#x}
mov x3, #0
{main_fn('x9', POCKET_SET)}
blr x9
mov w22, w0
mov x0, x24
mov w1, w25
bl gate_unlock
{addr('x0', M.s(TAG + 'pockets refused the change'))}
tbz w22, #0, wt_log
{addr('x23', M.s(TAG + 'on'))}
b wt_send
wt_none:
{addr('x0', M.s(TAG + 'no wet suit in the pockets'))}
b wt_log
wt_off:
{wetsuit_test('w9', 'w10', 'wt_off_suit')}
{addr('x0', M.s(TAG + 'not a wet suit, left on'))}
b wt_log
wt_off_suit:
str x26, [sp, #{F_ITEM:#x}]
mov w9, #0xff
strb w9, [sp, #{F_PAGE:#x}]
mov w9, #-1
str w9, [sp, #{F_SLOT:#x}]
mov x0, x24
bl gate_lock
mov w25, w0
{pockets_r('x0', 'x24')}
add x1, sp, #{F_ITEM:#x}
add x2, sp, #{F_PAGE:#x}
add x3, sp, #{F_SLOT:#x}
mov x4, #0
{main_fn('x9', POCKET_ADD)}
blr x9
mov w22, w0
mov x0, x24
mov w1, w25
bl gate_unlock
{addr('x0', M.s(TAG + 'pockets full, left on'))}
tbz w22, #0, wt_log
mov x26, #{EMPTY:#x}
{addr('x23', M.s(TAG + 'off'))}
wt_send:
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
str x26, [x12, #{OD_ITEM0:#x}]
mov w9, #{SUIT_SLOT}
strb w9, [x12, #{OD_SLOT0:#x}]
mov w9, #1
strb w9, [x12, #{OD_COUNT:#x}]
stur x26, [x12, #{OD_FEATURED:#x}]
mov x0, x19
mov w1, #{ACT_OUTFIT:#x}
mov x2, x12
{main_fn('x9', REQUEST_ACTION)}
blr x9
{main_fn('x9', PLT_TICK)}
blr x9
str x0, [x21, #{ST_PTICK:#x}]
mov x9, #{EMPTY:#x}
cmp x26, x9
b.eq wt_rec_off
mov x10, #1
str x26, [x21, #{ST_PITEM:#x}]
ldr w11, [sp, #{F_PIDX:#x}]
b wt_rec_end
wt_rec_off:
mov x10, #2
ldr x9, [sp, #{F_ITEM:#x}]
str x9, [x21, #{ST_PITEM:#x}]
ldr w11, [sp, #{F_SLOT:#x}]
wt_rec_end:
str x11, [x21, #{ST_PIDX:#x}]
str x10, [x21, #{ST_PKIND:#x}]
{f"""mov x9, #{EMPTY:#x}
cmp x26, x9
b.eq wt_no_fx
mov x0, x19
bl wand_fx
wt_no_fx:""" if WAND else ''}
mov x0, x23
bl dbg
mov w0, #1
b wt_out
wt_log:
bl dbg
wt_done:
mov w0, #0
wt_out:
ldp x25, x26, [sp, #{F_X23 + 0x10:#x}]
ldp x23, x24, [sp, #{F_X23:#x}]
ldp x21, x22, [sp, #0x20]
ldp x19, x20, [sp, #0x10]
ldp x29, x30, [sp], #{FRAME:#x}
ret
wt_pend:
mov x0, x20
add x1, sp, #{F_INDEX:#x}
bl suit_slot
cbz x0, wt_done
ldr x23, [x0]
ldr x26, [x21, #{ST_PITEM:#x}]
ldr x9, [x21, #{ST_PKIND:#x}]
and w10, w23, #0xffff
cmp x9, #1
b.ne wp_off
and w11, w26, #0xffff
cmp w10, w11
b.eq wp_clear
b wp_due
wp_off:
mov w11, #{EMPTY:#x}
cmp w10, w11
b.ne wp_due
wp_clear:
str xzr, [x21, #{ST_PKIND:#x}]
b wt_idle
wp_due:
{main_fn('x9', PLT_TICK)}
blr x9
ldr x9, [x21, #{ST_PTICK:#x}]
sub x25, x0, x9
{main_fn('x9', PLT_TICK_FREQ)}
blr x9
mov x9, #{2 * HOLD_MS}
mul x0, x0, x9
mov x9, #1000
udiv x0, x0, x9
cmp x25, x0
b.lo wt_done
ldr x22, [x21, #{ST_PIDX:#x}]
ldr x23, [x21, #{ST_PKIND:#x}]
str xzr, [x21, #{ST_PKIND:#x}]
str x26, [sp, #{F_ITEM:#x}]
{main_fn('x9', SAVE_ROOT)}
ldr x0, [x9]
add x1, sp, #{F_INDEX:#x}
mov w2, #1
{main_fn('x9', PLAYER_DATA)}
blr x9
cbz x0, wt_done
{mov_imm('x9', HOLDER)}
add x24, x0, x9
ldr x9, [x24, #8]
cbnz x9, wp_holder
{main_fn('x9', GLOBAL_HOLDER)}
ldr x9, [x9]
cbz x9, wt_done
ldr x24, [x9, #0x20]
cbz x24, wt_done
wp_holder:
{pockets_r('x0', 'x24')}
cmp x0, #0x10, lsl #12
b.lo wt_done
cmp x23, #1
b.ne wp_take
mov x0, x24
bl gate_lock
mov w25, w0
{pockets_r('x0', 'x24')}
mov w1, w22
bl pocket_at
cbz x0, wp_add
ldrh w9, [x0]
mov w10, #{EMPTY:#x}
cmp w9, w10
b.ne wp_add
{pockets_r('x0', 'x24')}
mov w1, w22
add x2, sp, #{F_ITEM:#x}
mov x3, #0
{main_fn('x9', POCKET_SET)}
blr x9
tbz w0, #0, wp_add
mov w22, #1
b wp_put_end
wp_add:
mov w9, #0xff
strb w9, [sp, #{F_PAGE:#x}]
mov w9, #-1
str w9, [sp, #{F_SLOT:#x}]
{pockets_r('x0', 'x24')}
add x1, sp, #{F_ITEM:#x}
add x2, sp, #{F_PAGE:#x}
add x3, sp, #{F_SLOT:#x}
mov x4, #0
{main_fn('x9', POCKET_ADD)}
blr x9
mov w22, w0
wp_put_end:
mov x0, x24
mov w1, w25
bl gate_unlock
{addr('x0', M.s(TAG + 'put-on did not happen, pockets full'))}
tbz w22, #0, wt_log
{addr('x0', M.s(TAG + 'put-on did not happen, suit back in the pockets'))}
b wt_log
wp_take:
{pockets_r('x0', 'x24')}
ldr w9, [x0, #{P1_COUNT:#x}]
mov w10, #{POCKET_MAX}
cmp w9, w10
csel w9, w9, w10, lo
cmp w22, w10
b.lo wp_cand
sub w22, w22, w10
add w22, w22, w9
wp_cand:
mov w1, w22
bl pocket_at
cbz x0, wp_scan
ldr x9, [x0]
cmp x9, x26
b.eq wp_found
wp_scan:
mov w22, #0
wp_scan_next:
{pockets_r('x0', 'x24')}
mov w1, w22
bl pocket_at
cbz x0, wt_done
ldr x9, [x0]
cmp x9, x26
b.eq wp_found
add w22, w22, #1
b wp_scan_next
wp_found:
mov x9, #{EMPTY:#x}
str x9, [sp, #{F_ITEM:#x}]
mov x0, x24
bl gate_lock
mov w25, w0
{pockets_r('x0', 'x24')}
mov w1, w22
add x2, sp, #{F_ITEM:#x}
mov x3, #0
{main_fn('x9', POCKET_SET)}
blr x9
mov w22, w0
mov x0, x24
mov w1, w25
bl gate_unlock
tbz w22, #0, wt_done
{addr('x0', M.s(TAG + 'take-off did not happen, pocket copy removed'))}
b wt_log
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
    for v, n in (('nook', 8), ('armed', 8), ('listed', 8), ('listsrc', 8), ('detlast', 8), ('wand_n', 8), ('hexbuf', 0x80)): M.var(v, n, bss=True)
    return (init(HOOKS) + dbg() + dbg_hex() + flag_ptr() + suit_slot() + find_suit() + pocket_at() + gate()
            + ''.join(stub(i, h) for i, h in enumerate(HOOKS)) + wait_handler() + load_handler() + list_handler()
            + name_handler() + shop_selected() + buy_handler() + demo_handler() + details_handler() + (det_log() if DEBUG else '') + label_handler()
            + (wand_fx() if WAND else ''))


def main():
    global M, LOG, WAND, VERSION, DEBUG
    a = sys.argv[1:]
    if len(a) < 2 or a[0] != PROFILE: sys.exit(__doc__)
    out = a[1]
    LOG = '--no-log' not in a
    WAND = '--wand' in a
    if WAND: VERSION += '-wand-test'
    DEBUG = '--debug' in a and LOG
    if DEBUG: VERSION += '-debug'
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
        bad += [f'fingerprint main+{o:#x} is {fnv20(img, o):#010x}, not {h:#010x}' for o, h in FINGERPRINTS
                if fnv20(img, o) != h]
        if bad: sys.exit('main check failed:\n  ' + '\n  '.join(bad))
        print(f'main: {len(HOOKS)} sites, {3 * len(HOOKS)} gaps and {len(FINGERPRINTS)} fingerprints check out')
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
    open(os.path.join(out, 'subsdk7'), 'wb').write(nso)
    open(os.path.join(out, f'{BUILD_ID}.ips'), 'wb').write(ips)
    layouts = {f'{SET}.zip': ((f'atmosphere/contents/{TITLE}/exefs/subsdk7', nso),
                              (f'atmosphere/exefs_patches/{SET}/{BUILD_ID}.ips', ips)),
               f'{SET}-emulators.zip': ((f'{SET}/exefs/subsdk7', nso), (f'{SET}/exefs/{BUILD_ID}.ips', ips))}
    if '--romfs' in a:
        import tables
        edited, lines = tables.apply(a[a.index('--romfs') + 1])
        edited.pop(tables.RSTB, None)       # the Mod Manager builds its own size table
        layouts[f'{SET}-tables.zip'] = tuple((f'romfs/{rel}', data) for rel, data in edited.items())
        print('tables: ' + lines[0] + '; ' + lines[-1])
    for zname, files in layouts.items():
        open(os.path.join(out, zname), 'wb').write(zipfile_bytes(list(files)))
    text_used = len(M.text.rstrip(b'\0'))
    print(f'{SET} {VERSION}{"" if LOG else " (no log)"}: text {text_used:#x} used, segments {M.seg}, '
          f'nso {len(nso)} B, ips {len(ips)} B, {len(recs)} records')


if __name__ == '__main__':
    main()
