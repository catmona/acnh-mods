# Movable rocks - in flight (Nov 30, 2026, 2:45 PM)

Session: movable-rocks (worktree C:/worktrees/acnh-mods/movable-rocks-e2a709, branch claude/movable-rocks-e2a709). Commits on the branch, by path.
Work files (gitignored): C:/Users/goldy/personal/acnh-mods/work/main-asm (main.bin, main.s, xref.npz, acnh.py helpers,
q.py runner: `cd work/main-asm; py -P q.py "dis(0x21f5830,40)"`; plt.pkl maps PLT stub addr -> sdk name; exports.py)
and work/bcsv (bcsv.py parser, fg2.py, ip2.py `py -I ip2.py x <ids>`, ip3.py `<regex>`, spike_patch.py).

## Approved by the lead
- movable-rocks is exefs **subsdk8**, its own module; no main code writes, no main bss (outfit-swap is subsdk7, QoL subsdk6).
- Carried rock = vanilla GardenEditStone items (save-safe). Cap: refuse planting while the field has 6+ rocks.
- Spike must also run at the **60 fps cap** (variant 60, rewritten main) as well as Game owned, with and without QoL.
- Thor IP:port is still with the owner (ask the lead). Lock `ElinHandheld/spikes/.thor-lock`; device loops to a sonnet worker.

## Fast round loop (owner's decision, Nov 30 morning; replaces "remove the mod and its pack" in the rules below)
Source: C:/Users/goldy/personal/peanuts-native/acnh-mod-fast-iter.md (a1, a2). mods/movable-rocks, its variant pack
packs/01006F8002326000-mod-<id> and the `-work` folder stay installed between rounds. Each round, under the lock with
Peanuts force-stopped: adb push out/subsdk8 to mods/movable-rocks/exefs/subsdk8 (and the ini to romfs/), rm
packs/<pack>/subsdk8.android.key, open Peanuts and the game's Mods screen, wait for subsdk8.android.key to come back
(not pack.tsv), then Play. Never tap Play before the key is back. Ini-only change: push the ini, skip the rm, no build.
Don't change mod.json name or version or the folder name (new variant id = full build). Restore after each round: the
save (to the baseline the lead names; until then what was found) and the env file; the cap, other mods and their
order stay as found. Still lock every round. build.py pads subsdk8 to a fixed layout (text 0x4000, ro 0x4000, data
0x1000 + bss 0x3000; 37120 bytes) so main is not rewritten when only subsdk8 changes; it stops if the module outgrows
it. Time the first fast round against the old 5 min 20 s and tell the lead.
Correction (Peanuts speed session via the lead): main's key also holds the branches from subsdk8 into main, so a new
main call target means a main rewrite (about 3.5 min). movable-rocks calls main only through pointers (the GOT slot,
vtable methods), no direct branches, so it should stay at 1.7 min; keep it that way (no fixed-address calls into main).

## Overnight rules from the lead (2:08 AM, owner asleep until morning)
- Keep this note current after every step and commit it with that step (copy at movable-rocks/INFLIGHT.md on the branch).
- Don't start a new direction that needs the owner. Stop every background process when finished.
- Thor wireless adb: `adb connect 192.168.1.53:33467`. Take the lock for every device round and release it between rounds
  (outfit-swap and a QoL auto swim test also use the Thor tonight). Leave the Thor on the launcher or asleep, never in game.
- Each round: record the mod list (order, enabled), frame cap and cheats; test; restore exactly that state before
  releasing the lock. Correction from the lead (2:26 AM): the current pack mod-aad0d663a37f has neither 60 fps hand
  patch and ACNH's cap is Game owned, so restore what you find and don't add the hand patches; a 60 fps test needs the
  xmod copy (memory note thor-60fps-hand-patch) for that test only. Mods & Cheats > Add makes a separate mod. The pack
  builds at first Play (4+ min): wait with Monitor for pack.tsv in the new pack folder. Pristine QoL folder on the
  Thor: /sdcard/Download/swimtest-backup.
- Vanilla romfs: look on the Thor (where Peanuts points for the ACNH game file; packs folder
  /sdcard/Android/data/dev.nxnative.android.peanuts/files/packs/ for an extracted base romfs). Pull only the needed bcsvs
  into the gitignored work/ folder, read only, never commit. If none: note it for the morning and work from memory dumps.

## Outfit-swap's use of main (agreed, Nov 30 2:25 AM): stay off these
bss main+0x5a05c00-0x5a06000 (hook slots; 0x5a05a18-0x5a05c00 is ours only if we tell the lead first); zero 3-word
padding gaps 0x2312734 0x2314584 0x2323b04 0x2382f24 0x239a334 0x239dcc4 0x23dcaa4 0x23e13a4 0x23e8744 0x2405e84
0x24068c4 0x240c3d4 (more later); hook sites 0x2272704 0x2322b50 0x23232e0 0x2371f38. No vtable or GOT slots yet.
Told outfit-swap that movable-rocks wraps GOT slot main+0x4ae1260 (hid GetNpadStates FullKey) and chains.

## Findings
- GardenEditStone 14136 (A), B 1142, C 1144, D 1146, E 1147 (Kind_GardenEditList, name "rock", sell 888).
  Rock map: StoneA 0xeb12 -> 14136, B 0xeb13 -> 1142, C 0xeb16 -> 1144, D 0xeb15 -> 1146, E 0xeb14 -> 1147.
- FgMainParam rows (244 bytes): +44 field item id, +20 and +28 the item a dig gives (trees: their tree item; rocks 0xfffe).
- Peanuts: first mod in the list wins a whole file and Jubbsticks ships FgMainParam/ItemParam, so no romfs bcsv:
  patch the loaded tables in memory.
- Loaded tables (pointers are GOT slots in main data: `[main+slot]` = &global, then `[global]` = table):
  - FgMainParam: `[[main+0x4ab43c0]]` (see 0x21f5cd8).
  - ItemParam: `[[main+0x4ac0428]]` -> +0x1f8 u16 min id, +0x1d8 u32 count, +0x1e0 row pointer array by (id - min).
    A row's first u32 is its offset back to the table header; row index = (row - data start) / entryLen
    (code 0x21f5d7c-0x21f5e08). Item kind cache: `[main+0x4ac00c8]` -> {u32 count; +8 u16* kinds} by row index.
  - Kind strings are not in main (hashed), so get Kind_Tree's enum at run time: copy the kind of a known Kind_Tree
    item (pick one with ip3.py "Kind_Tree") and save GardenEditStone's own value to restore.
- Per-frame hook candidate: PLT stub 0x3f05550 = nn::hid::GetNpadStates(NpadFullKeyState*,int,const u32&), GOT slot
  main+0x4ae1260 (RW data). Called from 0x37ab1b0 (no bl callers: a vfunc or thread entry; check its thread and rate).
  Peanuts' loader writes JUMP_SLOT into the GOT and nothing seals or rewrites PLTs (loader.c ~434).
- Peanuts loader (peanuts-native/dm/host/loader.c): imports resolve against loaded modules first (`resolve_sym` ~192),
  so importing a main export gives main's base (`nndetailRoGetRoDataStart` at main+0x320; check sdk has no same name).
  DT_INIT of each module is called in load order before nnMain (`run_module_inits` ~1216); init_array is NOT run.
  Verify the base at init by reading a rodata string at a known main offset before any write.
- Field rocks: counting needs the field item array. A research agent was asked for a main-relative pointer chain and
  NHSE 3.0 offsets (result below). Static route if that fails: the target query 0x21f6fe0 called from the classifier.
- Field items, research result (2:35 AM). NHSE MainSaveOffsets30.cs (github kwsch/NHSE): GSaveLandStart 0x110,
  GSaveMainFieldStart = +0x22f3f0, FieldItem at its +0, FieldItemAcreWidth 9, so layer0 sits at file 0x22F500.
  Each layer is 0x6C000 bytes = 288x192 tiles (9x6 acres of 32x32) x 8 bytes, with 2 layers. Item.cs: 8 bytes,
  u16 id at +0, u8 SystemParam +2, u8 AdditionalParam +3, u32 FreeParam +4. Tile order not checked.
  The file-to-RAM delta is unproven. No main-relative chain to the save or field was found: GBAtemp cheats returned 403,
  and CheatSlips was not checked. ACNHOrders (3.0.0, heap absolute) has FieldItemStart = VillagerAddress - 0x10 + 0x22f3f0.
  So the module needs its own path: static RE from the classifier's target query 0x21f6fe0 (calls 0x15f36e0) or from
  the daily rock spawner's own rock count, or find the save base pointer that save load writes.
- Shovel: classifier 0x21f5830 (dig type into [player+0x6f4]); QoL hooks main+0x23bfe84, 0x23bc518, 0x23c1fa0.

## Toolchain and module (built, commit d7eb61c)
zig 0.17.1 (`py -m pip install --user ziglang`). `py tools/build.py` compiles src/*.c and src/crt0.s with
`zig cc -c` (freestanding aarch64, -fPIC -Os, hidden visibility), links with `zig ld.lld -shared -init mr_init
-z norelro -Bsymbolic -T src/link.ld` (zig cc's own -shared rejects -init; no -z notext, it set TEXTREL), writes an
uncompressed NSO (flags 0, hashes filled) to out/subsdk8 and out/movable-rocks.zip (Atmosphere layout, with the ini
in romfs). Last build: text 0x970, ro 0x3c0, data 0x138, bss 0x978, 3944 bytes; imports nndetailRoGetRoDataStart
and nn::fs Open/GetFileSize/Read/Close; nothing exported (memcpy, memset, mr_init hidden so no other module binds
to them). Module: DT_INIT finds main by the import minus 0x320, checks "FgMainParam.bcsv" at main+0x3f86dea,
wraps the GetNpadStates GOT slot main+0x4ae1260; every 16th call it checks the tables (row sizes, ids), reads
content:/movable-rocks.ini, patches the 5 rock rows, sets the 5 items' kind cache to the tree kind (copied from
PltOak4 2799).
Rock count (Nov 30, 2:25 AM, built not yet run): from the game's tile read 0x195033c -> 0x11e4f58. fields =
[[main+0x4ab27a8]], main field map [fields+0x1f8] (0x30 + 0x39*8: the slot after a 57-map array, used for index 0),
layer 0 [map+0xd0] (layers at +0xc8 + i*16, ptr at +8), holder object at layer+0x28 (vt[0] store, vt[2] ready),
store vt[3] width, vt[4] height, vt[5](x,y) byte offset into [store+8], 8-byte items. 0x112c1e0 compares tile ids
with 0xeb12-0xeb16, so rocks are those ids in layer 0 (extension tiles are 0xfffd). Module counts once a second,
vtables checked inside main, -1 while no field. Build to another folder with MR_OUT=<dir> py tools/build.py.

## Spike rounds
- Round 1 (2:26-2:45 AM): recorded state, backed up the save (C:/Users/goldy/acnh-mods-test/save-backup-0226/),
  installed the zip, then ran out of turns in the Extra environment UI; nothing booted; restored and unlocked. As found:
  mods 00-acnh-size-table, qol-enhancements-peanuts, jubbsticks-additions-peanuts, ACNH-Combined-3.0.3,
  acnh-memory-fix-peanuts; cap Game owned, global 0; pack mod-aad0d663a37f; launcher.xml copy in acnh-mods-test/state/.
  No vanilla bcsv on the Thor (the game is one .nup; packs hold only Pack/StaticParam.pack).
- DM_DBG without the UI: Peanuts reads files/env-01006F8002326000.txt at every start (GameActivity.java:1019).
- x18 (lead, from outfit-swap ddb1832): Peanuts rewrites a module's x18 saves and restores (Android reserves x18).
  build.py now compiles with -ffixed-x18; the module's text has 0 x18 uses (capstone scan). Check the Peanuts build
  log for rewritten instructions in subsdk8 on the next round.
- Round 2 (3:00-3:15 AM): pack built (5.5 min; rewrite_subsdk8.log: 6 svc sites, no x18 rewrites), then
  CRASH at load: write to subsdk8+0x20f0 (the GOT) on an r-x page, before any log line. Cause: Peanuts maps modules
  in 16 KB pages and seals [0, round16K(text_end)) r-x (loader.c:21, 1045); with 4 KB alignment ro (0x1000) and data
  (0x2000) sat inside it. Fix: link.ld aligns ro and data to 0x4000 (ro 0x4000, data 0x8000, relocs 0x80f0-0x8128).
  Device restored; the save changed at 2:54 AM (another test), current backup C:/Users/goldy/acnh-mods-test/save-backup-0301/.
  Packs as found at 3:01: 010055D009F78000, 01006BB00C6F0000, 01006F8002326000, mod-9fa00766e193, mod-aad0d663a37f, peanuts.
- Round 3 (3:52-4:02 AM, this session, "continue here"): pack built, the module loaded on Peanuts with no crash:
  `[movable-rocks] main 0x77dc0be000 npad was 0x77f24c2f98` (DT_INIT ran, base found, GOT wrap chained), then about
  4.7 s in `tables not as expected: off`. Dig and plant not tested (mod off). The worker left the game running; I
  force-stopped Peanuts under the lock. Save backup now C:/Users/goldy/acnh-mods-test/save-backup-0353/; log in
  acnh-mods-test/state/r3-game.log, shots r3-*. Guesses: the tables are half built when first checked, or the romfs
  mods (Jubbsticks, ACNH-Combined) change ItemParam or FgMainParam row lengths or columns.
- Round 4 build (4:06 AM): setup_tables now fails with a code and the value it saw (1 no tree row, 2 tree row len,
  3 tree index, 4 no fg row, 5 fg row len, 6 fg id, 7 no item row, 8 item row len, 9 item id, 10 item index) and
  retries for about 5 min before turning off; logs `table check failed: code .. saw ..` on each new failure and `tables fine after
  failed checks: ..` if it recovers. 5208-byte subsdk8.

- Round 4 (4:14-4:38 AM): module loaded (`main 0x77d7776000 npad was 0x77f0d13f98`), then `table check failed: code
  0x4 saw 0x3a89` at about 7.4 s and the same for 10 min (no off line: at 30 fps 1200 checks take about 10 min). Code 4
  = no FgMainParam row for StoneA. The "FG table" had 0x3a89 = 14985 rows; FgMainParam has 628 rows, ids 0xea60-0xf618.
  So [[main+0x4ab43c0]]+0x57e58 is another table keyed by item id. Cause found statically: the FgMainParam object is
  the main global [main+0x5050358] (its class's file name method 0x1143d64 returns "FgMainParam.bcsv"; vtables
  0x4887fd0/0x4888028 stored over it in 0x1130d30; 157 code refs, e.g. 0x11342bc does the same id - min lookup).
  Fixed in mr.c (G_FGMAIN). Restore: fine; the UI showed 5 mods all on in order and cap Game owned; save matched the
  fresh backup save-backup-0415. Worker notes: tapping the ACNH tile launches the game (long-press opens details);
  thor.py pad found no Odin Controller, so the dig needs another input route (see the thor skill).

- Round 5 (4:40-4:55 AM): tables fine at once: `enabled 1 max_rocks 6`, `rock rows patched; tree kind 0x4c rock item
  kind 0xba`, `plantable 1 rocks -1`, then `plantable 1 rocks 5` (the count works). Dig: no rock item, but the worker
  could not tell whether its shovel hit the rock (two holes beside it). Pad input that works: `su sendevent` on
  /dev/input/event9 (A=304, X=307, D-pad ABS 16/17, left stick ABS 0/1); thor.py pad looks for "Odin Controller".
- Why the dig fields alone are not enough (static, 4:58 AM): field objects have a kind cache like items. The count is
  at main+0x50503b8 (u32) and the u16* at main+0x50503c0, by row index (0x113db50), and the shovel's target query
  0x127d05c branches on that kind. The rock kind means "hit". The new build gives the 5 rock rows the kind of PltTreeOak0
  (0xea65: dig 0x1420, chop 0xfffe, so it digs without fruit and can't be chopped) and logs `rock field kind .. now
  sapling field kind ..`. ItemParam has no column naming the field object an item plants, so planting probably finds
  it through the dig fields (patched). Risks to check: an axe on a rock, and the daily growth step (FG +32/+34 are the
  next stage for saplings; rocks have +32 = another rock id, +34 0xfffe).
  If growth turns rocks into other things, switch the kind only while a shovel is out (the held tool is not found yet).

- Round 6 (4:59-5:12 AM): `rock field kind 0x2e now sapling field kind 0x1`; the shovel DUG the rock up (no clang,
  dirt, hole; count 7 -> 6), but no item. Count lines: `plantable 0 rocks 6`, `rocks 7`, then 6 after the dig (7 rocks
  as found, not checked why). Round 6 guessed +22 was the dig item and set it to the rock item too
  (WRONG guess, see the CRCPedia names below; setting it is harmless).

- Round 7 (5:15-5:31 AM, subsdk8 with +22 set): dug again (count 7 -> 6), still no item, pockets unchanged.
  The worker's Atmosphere-layout install was ignored by Peanuts; the mods/movable-rocks/{exefs,romfs,mod.json}
  layout works. Restored to save-backup-0415 (r7-restored.md5); a `01006F8002326000-mod-ee5d2635406d-work` folder
  may be left in /sdcard/Switch/games/Animal Crossing New Horizons/ (remove it on the next restore if it is this mod's).
- FG column names (CRCPedia FgMainParam page): +20 BuryItem 0x6ac5a6df, +22 and +24 BuryItem variants
  (0xd59ff85e, 0xe8ffd1ee), +28 **DigItem 0xf4678f13** (already the rock item since round 5), +26 ChangeFg, +32 next
  variant, +34 GrowupFg, +12 Kind hash, +176 flags 0x623dc307 (rocks 0x0002, sapling 0x0081), +178 0xa4b2d66d
  (rocks 0, sapling 6). Only 0x1139cf0 (plant lookup: item -> FG through BuryItem) and 0x113c9b0 read DigItem.
- Dig-up give path (static, 5:35 AM): 0x23c43c4 (skips if [x20+0x40]==3) -> gate bit -> 0x22273f8(out, fg id)
  (0x15e4c7c gate + 0x1150394; 0x113feb0 special ids; 0x114c4c0 reads DigItem; item table checks) -> 0x2227084
  gives (-> 0x15e49e4 -> 0x267e56c -> 0x1a09000, an item-kind transform indexed by the item kind cache and the kind
  table [0x522a778]). Gate off -> 0x2226c70 generic give with the FG id itself. Gate: idx = s16 [[main+0x4ab6298]]
  (-1 off), bit = u32 [[main+0x4ac39f8] + idx*8 + 4] & 1.
- Hypotheses for "no item": (A) the rock items' kind swapped to Kind_Tree breaks the transform or give; (B) the gate
  bit is 0, so the FG id itself is given (nothing); (C) another branch. Round 8 build (5:39 AM, subsdk8 md5
  6e4b4f2825f81a66ebaff1223dcc4cde, zip c6f5c73440bcd210ded29fd56f991513): ini `kind_swap = 0` skips the item kind
  swap (logs `test: kind_swap 0`), and every plantable/rocks line is followed by `dig gate (index << 16 | bit) ..`.
  Fallback if neither: the module grants the rock item itself on a detected rock removal (needs the pocket address).

- Round 8 attempt (10:02-10:12 AM, successor session's worker): NOT RUN. The Thor's lid was closed (logcat
  "Screen ON while lid is closed -> false wake suppressed", lockNow by device_admin from about 10:06 AM), so every
  wake went back to sleep within 2 s. Before state = round 7's (state/round8-before.txt); save on the device at
  files/saves/01006F8002326000{,.work}, md5s = save-backup-0415. Restored: mod and env file removed, save untouched
  (r8-restored.md5), r8-after.txt = before, asleep, unlocked. Ready to re-run: inst8/subsdk8, state/r8.ini,
  r8-mod.json, r8-env.txt, tools/snap8.sh (records before/after). Both adb entries (726e787e USB,
  192.168.1.53:33467) are the same Thor. The leftover `01006F8002326000-mod-ee5d2635406d-work` folder predates round 2;
  leave it. Lead told at 10:15 AM; waiting for someone to open the lid.
- Round 8b (10:09-10:30 AM, lid open): mod loaded, `test: kind_swap 0`, tables and rows patched, rocks 6 then 7.
  Gate lines (log2 appends a stray "0x0"): 0xffff (index -1), 0x0, 0x3e0000 (while rocks -1), 0x10000 = index 1,
  bit 0 on the island. No dig (the worker ran out of turns before reaching a rock); pockets r8b-pk0: tools only.
  Restored to the save found (save-backup-r8b = backup-0415 md5s), mod, env and pack removed, asleep, unlocked.
- Round 8c (lock 10:29 AM, dig about 10:41 AM by the worker's clock): same save as 8b, kind_swap 0. The shovel dug
  the sphinx-side rock up (hole, no clang), NO item in pockets (r8c-pockets) or on the ground (r8c-ground). No log line
  after the dig; gate 0x10000 (index 1, bit 0) on the island. So the item kind swap is not the cause. Mod and pack
  01006F8002326000-mod-ee5d2635406d left installed (new loop). The restore left both save folders owned by shell, not
  the app (fixed in round 9).
- OWNER (10:40 AM): in the final version a rock may be picked up only after eating fruit, like trees; for testing it
  may work without fruit. Hypothesis now: the game's dig-up gives the item only with fruit power (sapling kind without
  fruit = dug and destroyed, which is what rounds 6-8c saw). Round 9 tests: eat a fruit, then dig.
- Lead is now "ACNH mods lead (2)" local_ca703ad6-32f1-4cd3-a71f-a95c729c8769 (the old lead retired); status sent.
  Baseline save for every restore: acnh-mods-test/save-backup-0226 (owner's choice). Round 9's worker (background,
  this session) waits for the Thor lock held by acnh-layout (--wait is in minutes), then runs round 9 below and
  restores to 0226 (pushing files in place, keeping the app's owner).
- Round 9 (started 10:44 AM): fast loop with the padded build (inst9/subsdk8 a8a92595..., ini kind_swap 1, max_rocks 7),
  timed; fix the save folders' owner; eat a fruit, dig, try to plant if an item arrives.
- Gate meaning (static, 10:35 AM): bit 32 is the most tested bit of that flag set (492 sites; then bit 1 336, bit 3 242),
  so it is a basic mode flag (online play?). Never force it. Gate off: 0x23c4548 -> 0x2226c70(x19, &[msg+0x38], &1):
  player byte <= 7, per-player bytes +0x13d4/+0x13d6, gate again, then 0x15e6498 (bits 0x1a, 1) -> 0x359fe54
  ([main 0x4ac3a50 global], item) which looks the item up in [[main+0x4ab43c0]]+0x57e58 (the 14985-row item table
  from round 4). So locally the item given is whatever the event put at +0x38. 0x23c43c4 is called directly from
  0x23c2928 and 0x23c46a4 and sits in a handler table at 0x49809d8 (player action states 0x23xxxxx).
- Gate code checked (0x23c446c-0x23c448c): word [[main+0x4ac39f8] + idx*8 + 4] bit 0 (bit 0x20 of the set), idx =
  s16 [main 0x4b487d4] (1487 code refs: a widely used global index, maybe the current player or map).
- outfit-swap (2) (local_516bebad) will chain the same GetNpadStates slot main+0x4ae1260 from subsdk7; agreed at
  10:12 AM (save-old-then-store, never restore, call the old one first). Call rate not measured (under about 32/s).

- Round 9 (lock 11:24-about 11:45 AM): save found = 0226 baseline; owner was already the app (10182:1078, nothing to fix).
  Fast loop: pushed padded subsdk8 + ini, rm key; neither opening Peanuts nor the tile built; Mods & Cheats > Mods >
  "Rebuild with mods" did (11:30:47), key back 11:33, "ready (after 3 min 36 s)" vs 5 min 20 s; main, subsdk6, subsdk8
  rewritten (first padded build + new variant id 01006F8002326000-mod-24fe06e51676, subsdk7 reused: outfit-swap is
  installed too); old pack ee5d2635406d still on the Thor. The 1.7 min case is unproven. The worker once started the
  game before the key was back (force-stopped after 20 s, save restored). Log as round 8b (tables patched, rocks 7, gate
  index 1 bit 0). Fruit test NOT run: the apple tree south-east of the house (by resident services) would not shake;
  the player got behind the foliage; approach from the south facing up with no tool, put the net away first. Restored to
  0226 (r9-restored.md5 = 0226 list, mode rw-rw----, owner 10182:1078), env removed, mod kept, asleep, unlocked.
  Lead (11:20 AM): rounds alternate with outfit-swap, one each; release the lock right after a round; the lead says when
  it is my turn. Lead told the round 9 result.
- Round 10 (lock 11:51-11:52 AM): STOPPED before the fruit, battery at 1% (USB, charging, not rising). The game
  launched from variant 24fe06e51676 with no rebuild (just Play). Force-stopped while it was loading, saves restored to
  0226 (state/r10-restored.md5, all 22 match, owner 10182:1078, rw-rw----), r10-after = r10-before, asleep, unlocked.
  Lead's rule: no round below 15% battery; the owner was asked for a wall charger. Next movable-rocks turn = round 10
  again (same brief: notes folder movable-rocks-r10-brief.md). Worker tip from the lead: put the tool away with a SHORT
  D-pad Down tap (a 40-frame hold toggles outfit-swap's wet suit), face the trunk from the south, A shakes, Y picks up.

## Lead's offline review (Nov 30, 1:59 PM; no Thor) - read before round 10
Findings on 5af9848 (mr.c lines). CONFIRMED = seen in rounds 6-9; the rest are code reads.
- B1 HIGH, CONFIRMED (mr.c:177-180): every rock row gets the sapling field kind for good, so the shovel digs any rock
  with no fruit, and rocks can no longer be hit for materials or the money rock. Breaks the prompt's "rock hitting
  still works" and the owner's "pick-up only after eating fruit".
- B2 HIGH, CONFIRMED (mr.c:290): plantable needs n < max_rocks, default 6, but the test island has 7 rocks, so after a
  dig the count is 6 and the dug rock can never be replanted. Default the cap to the island's own count at load (or
  n <= cap), not a fixed 6.
- B3 MED (mr.c:210-239): only field layer 0 is counted, so dig, keep the item, the spawner refills: unlimited rocks
  (items sell for 888). Owner's decision below.
- B4 MED (mr.c:288-293): the cap is re-checked every 64 hook calls (~1 s), so quick plants at max-1 overshoot. Check
  at plant time instead, or after every plant.
- B5 MED (mr.c:171,125): kind cache and FG row pointers cached once, never re-checked, g_state never resets; a table
  reload makes set_plantable (mr.c:243) write freed memory.
- B6 MED (mr.c:200-239): the count walks the live map from the npad thread, unlocked; island travel can free it.
- B7 MED (mr.c:92): `enabled = False`/`no` (not exact lowercase) falls back to 1. Parse case-insensitively.
- B8 MED: save safety of a dug or replanted rock not shown (tree path may write growth params into the item; a vanilla
  load of a pocket GardenEditStone not checked).
- No-item cause (agent C, code read): with the gate off on the island, the raw field id 0xeb12-0xeb16 reaches the give
  at 0x2226c70, which gives nothing. Deciding log line: hook 0x23c43c4 (or the bl at 0x23c4548 / 0x232da70) and log
  [x20+0x38], the byte at +0x40 and s16 [[main+0x4ab6298]]. 0xeb12-0xeb16 = cause confirmed (fix: wrap 0x2226c70 and
  swap the field id for the rock item, or call 0x114c1e8); 0xfffe or mode 3 = trace the sender; the rock item id = the
  give refuses it.
- Suggested design change for B1 (fits the owner's fruit rule, drops the sapling swap and B5/B6's table writes): hook
  the vanilla fruit-powered rock break (fruit + shovel breaks a rock; 0x113fca0 maps field kind 0x2e to 14136, callers
  0x13e1bc4, 0x13eac80, 0x13ec5b0 are candidates) so it gives the rock's GardenEditStone item instead of destroying it.
  Without fruit, rocks behave as vanilla (hit for materials).

## Owner's decision on rock refill (Nov 30, 1:55 PM)
"vanilla refill but maybe have them disappear from inv/storage overnight or something? when the refill woulld happen".
So: keep the game's overnight refill, and at that same day change remove carried rock items (the five GardenEditStone
ids) from pockets and home storage (likely also dropped on the ground). That ends B3 and makes the count cap simple:
a rock dug and not replanted the same day is gone by morning, replaced by the refill. Check first whether vanilla ever
gives these items any other way (shop, recipe, gift); if it does, remove only as many as the refill adds. Say in the
README that a carried rock vanishes at the day change.

## Successor session (Nov 30, 2:00 PM on)
- B2 and B7 fixed (0a042ff): max_rocks 0 (new default, ini and README) = the most rocks seen on the island since boot,
  at least 6; an explicit max_rocks still wins. Logs `most rocks seen ..` and `cap ..` with each plantable line. The ini
  buffer is lower-cased before parsing; yes/no accepted. Build: out/subsdk8 md5 2518a0e740a99335cbdabf2009c18f11 (copy
  in acnh-mods-test/inst10 with the new ini), zip d584db898f1e79a850c8cfea2bf39d97.
- Round 10 brief: lead notes folder movable-rocks-r10-brief.md (fast-loop install of inst10, time the rebuild, fruit,
  dig, pockets, one plant try, restore to 0226). Lock waited on from 2:03 PM (held by te-thor98 for handheld-lead-98).
- Two sonnet workers on static research meanwhile: fruit-power state + the fruit rock break + pointer hook slots (B1),
  and vanilla sources of the rock items + pockets/storage + a day-change signal (overnight removal). Plans go to the lead
  before any build.
- movable-rocks-2 (local_c938fc34): the lead archives it once the branches land (shares this worktree).
- Round 10 (lock 2:12-2:21 PM, battery 51%): fast-loop install of inst10; rebuild 1 min 58 s (2:12:46 to 2:14:44 PM;
  round 9 3 min 36 s, old 5 min 20 s; main not rewritten). The build started by itself once the key was removed; Play
  said "not ready" for about 30 s after the key came back (profile.bin 2:15 PM). B2 on the device: `most rocks seen 6`
  (a first map), then 7 on the island, `cap 7`, plantable 0 at 7. Apple tree by the house shaken, apple picked up, NOT
  eaten (worker out of turns in the pockets: D-pad hold jumps 4 slots, a 0.03 s tap moves one). No dig. psdump: "short
  read at 0x0" (now reads whole pages and checks the "FgMainParam.bcsv" string first). Restored to 0226 (all 22 md5s
  checked), env removed, mod kept with inst10, asleep, unlocked. Round 10b brief (same file) adds a pockets guide.
  TAINTED: movable-rocks-2's battery wait (same --who movable-rocks) also held the lock from 2:11 PM and its worker
  drove the Thor at the same time (thor.py lock_take returns success when the lock names the same --who). Its report:
  apple tree shaken, apple + branch picked up, the game died in the pockets about 2:20 PM (A on the branch, then B).
  Input results of round 10 (cursor jumps, the crash, psdump) are unreliable; B2 log lines and the rebuild time stand.
  This session now locks as --who movable-rocks-3. Round 10b: eat first, one input at a time; psdump left out.
- Round 10b (lock 2:26-2:33 PM, battery 51%): no rebuild (all keys there), game in about 90 s. X opens the pockets;
  the apple landed in row 1 col 10 (one Left tap from col 1 wraps to it); A on it: "Drop Item", then "Eat". Fruit
  EATEN (meter 1/10), shovel (row 1 col 5) on the rock about 8 steps south-east of the apple tree (west of the
  workbench stump, by the pond and sphinx): hole, rocks 7 -> 6, plantable 1 cap 7, NO item in pockets or on the ground,
  no log line at the dig. So the fruit doesn't matter with the sapling kind; agent C's cause stands (raw field id to
  0x2226c70, which has no data slot). Restored to 0226 (22 md5s checked by me); I removed 11 stray backup copies the
  worker's push loop left in saves/ (Villager0/, main.dat, mainHeader.dat, landname.dat, owner shell). Asleep, unlocked.
- Plan sent to the lead at 2:40 PM, waiting for the OK before building (lead notes folder movable-rocks-b1-plan.md):
  vanilla rocks without fruit; the module detects the fruit break as a vanished rock tile and writes the rock item
  into the pockets; it stamps the item's FreeParam with the game day (sdk nn::time) and clears stale stamped rock items
  from pockets and storage after the day change.
- LEAD APPROVED the plan (2:45 PM) with changes; build it:
  1. Give the item through the game's own pocket-add function (the one the vanilla pickup path uses; check first what
     0x114c1e8 is), called through a computed pointer (no fixed bl: main must not be rewritten). Raw pocket write only
     as a fallback, then test UI and save explicitly.
  2. Break detection tied to the player: tile vanished on the same map AND the local player's fruit-power count dropped
     in the same window (find the counter behind the 1/10 meter) AND the player within 1-2 tiles. If the counter can't
     be found quickly, ship with adjacency and say so in the README.
  3. Overnight removal: home storage needs its own confirmed chain (static guess C=[H+0x158]+[H+0x160]); find it or
     say it's left out. Cleared on pickup from the ground is fine. R13: load a stamped rock with the mod OFF, in pockets
     AND storage, then sell it once (does FreeParam change price or name?).
  4. Thread: change pockets from the GetNpadStates caller only if that is the game's main update thread; check it.
  B4 and B5 as planned. Thor order: after outfit-swap-7 (it held the lock at 2:45 PM); release right after each round.
  Lock as --who movable-rocks-4 (each session its own name; thor.py treats the same name as already held).
- Static research for B1 and the overnight removal: lead notes folder movable-rocks-b1-research.md. Fruit power not
  found statically (lead: find it by player-slot dumps in the round). 0x23c43c4 has one writable slot 0x49809d8
  (handler table 0x4980840) plus two direct bl callers; 0x2226c70 has no slot. Pockets/storage chain from
  [main+0x5474040]; no confirmed day-change signal.

## Successor 4 (movable-rocks-4, Nov 30, afternoon): B1 + overnight build, static findings
- 0x114c1e8 is NOT a pocket add: an FgMainParam lookup (G_FGMAIN, row by id, field kind via 0x113db50).
- Pocket add = 0x25738b0(const PlayerId*, const Item*, 1, NULL) -> bool (75 callers, nearly all with w2=1, x3=0).
  PlayerId is a byte struct (0-7, 0xff none), on actors at +0x2a8. It looks the player data up with
  0x24830c0([main+0x54021a0], &id, 1), then 0x2573a50: holder h = pd+0x194b0 (if [h+8]==0: h = [[main+0x5474040]+0x20]),
  g = [h+0x98]: write lock [g+0x10]->vt0, dirty notify [g+0x20]->vt[4](&{[h+0x78], [h+0x80], 0x17c}), insert
  0x26faa50(pockets B=[h+0x78]+[h+0x80], item, ...), unlock [g+0x18]->vt0. 0x2227084 (the dig give) calls it the same way.
- Home storage (confirmed, 0x257c230 read, 0x257bfc0 write): same holder h; C = [h+0x158]+[h+0x160], slots 8 bytes
  from C, capacity u32 C+0x11940 (capped 9000); g = [h+0x178]: read lock [g+0]/[g+8], write lock [g+0x10], notify
  [g+0x20]->vt[4](&{[h+0x158], [h+0x160], 0x11944}), unlock [g+0x18].
- Local player id: offline the game resolves it to the byte at main+0x538e168 (0x2235d54's fallback, GOT 0x4ab5038,
  2915 refs); that address is also the start of a table of PlayerId(i) (0x2573a50 walks 0x538e168+i), so it may just
  be player 0. Unconfirmed for islands with more residents.
- Thread (sonnet worker): 0x37ab1b0 is vtable slot +0x20 of an Lp::Sys controller object (0x4a628c0), polls every pad
  once per call, no lock; not the vibration thread; caller not found. Peanuts runs DT_INIT inside nn::init::Start on
  the thread that then runs nnMain (loader.c:1217), so the module compares nn::os::GetCurrentThread() in the hook with
  the one at DT_INIT and changes pockets only when they match (logged).
- Fruit counter: s32 at [[main+0x4ab4fb8]] + idx*0x13f0 + 8 (0..10; eat adds, clamped 0x221e35c; powered break -1
  at 0x221e478), player there when u8 +0x13d4 and +0x13d6 are set. Player position: floats actor+0x6c8/0x6cc/0x6d0,
  but no global path to the local actor found, so the 1-2 tile check is left out (README says so).
- B1 build (2:46 PM, 37120-byte subsdk8, zip md5 06c1ce4904d2cafd7afdc275c338ca6d; rebuild 0.9 s): rocks vanilla
  (only BuryItem written; DIG_B/C, sapling field kind and gate probe gone); scan every 16 hook calls lists rock tiles,
  a gone tile + a fruit drop within 6 scans gives the rock item via 0x25738b0 with FreeParam 0x4d52<<16|day
  (day = date of now-5 h, days since 2020-01-01); every 16 scans on the main thread a sweep clears stamped rock
  items of another day from pockets (both) and storage of every holder (lock, notify, unlock only if locked, as
  0x2573a50 does). B4: cap checked each scan. B5: table objects, kind array, rock rows re-checked each scan, off on
  change. Test-only ini keys: kind_swap, any_thread.
- Logs to look for: "local player", "hook thread .. init thread", "rock tile gone", "fruit power dropped",
  "picked up item", "rock gone with no fruit drop", "game day", "day change: rock items removed".
- Quality pass (lead's list, ce37c03; log fix 0b450e3): walk split into 8 row slices (one every 2nd hook call, a pass
  every 16 calls as before); sweep of all holders only on an island load or day change, local pockets (40 slots)
  checked each pass; release logs events only; `debug = 1` logs cost/min via nnosGetSystemTick; offsets named in one
  block; vmethod checks every virtual call; zip reproducible (fixed zip times).
- Round 11 (lock 2:56-3:04 PM, battery 49%): thread gate PASS (`hook thread 0x77e0ef1110 init thread 0x77e0ef1110`);
  key back in about 1 min (only subsdk8 rewritten, the new sdk imports did not rewrite main); Play "not ready" at
  69% and 80% first. 6 rocks seen, cap 6, game day 0x9dd. Cost (Thor, 3 minutes): hook calls (counted, every 2nd)
  893-1642/min; slice avg 32-41 us, max 171-391 us; whole pass avg 332-352 us, max 453-696 us (spread over 8 calls);
  sweep at load 8-15 us. No break test: the worker went east of the house to a river and never found the rock (it
  is south of the workbench stump, south-west of the door; shots/r10b-dig-s.png). Shovel menu says "Hold", not
  "Equip". restore0226.sh stopped after the first folder (su -c quoting); the worker restored .work by hand; I
  checked: 22 ACNH md5s equal the backup, the only other files are another title's saves from Nov 24. Script fixed.
  Round 11b brief: lead notes folder movable-rocks-r11b-brief.md.
- Round 11b (lock 3:05-3:17 PM): thread gate PASS (`hook thread 0x77e4d4a110 init thread 0x77e4d4a110`). No-fruit
  hit vanilla (bounce, a stone pops out). Fruit hit broke the rock and the mod saw it ("fruit power dropped ... credits
  0x1", "rock tile gone 0x682a id 0xeb16", rocks 6 -> 5) but the add failed: "pockets full or add refused: rock lost,
  item 0x478 tile 0x682a" with 10 free slots. Cost: slice avg 33-42 us, max 109-416 us; pass avg 328-364 us, max
  422-739 us; sweep at load 121-145 us. I checked the restore: 22 md5s equal, no ACNH strays, env file gone.
- Why (static): 0x25738b0 -> 0x2573a50 first walks the players matching 0x2407c6c(mode 2), which is the in-play bit
  mask [mgr+0x431fc0], and returns false if the target is one of them: it is the add for players not in play. Fix:
  give_rock calls the core 0x26faa50(pockets base, item, &page, &slot, NULL) itself, inside the pocket gate (lock,
  notice {p0, p1, 0x17c}, unlock if locked), the same order 0x2573a50 uses; the gate code is shared with clear_stale.
  Not done (0x2573a50 does them after a good add): 0x2549bf0 catalog mark, 0x2573de0 per-slot byte 0xff, 0x2574420.
  Build md5 02990d8e (inst11c). Round 11c: the fruit break + pockets + plant again.
- HANDOFF to movable-rocks-5 (3:25 PM, context drain). R11c NOT run: lead 3 asked two review points first, and the
  first one found a real doubt. Brief ready: notes folder movable-rocks-r11c-brief.md (inst11c). Lock not held.
  1. In-play players have a RUNTIME pocket copy: player info + idx*0x13f0 + 0x12c0 (region [+8] + [+0x10], same
     0x17c layout, gate object [+0x28] with lock +0x10, unlock +0x18, notice +0x20). 0x2576570 (a vtable method,
     only caller 0xf79260) walks it with 0x26f9664 (slot count) and 0x26fa2dc(region, i, item, 0) (set slot) and
     adds into the root holder's pockets ([[GOT 0x4ab26b0]]+0x20, +0x78) with 0x26faa50. So 95e1827 writes the save
     holder's pockets, which may NOT be what the in-play player sees or what gets saved. To do: find which copy the
     pockets screen and the save read (likely the runtime one while playing), find the vanilla in-play pick-up add
     (callers of 0x26fa2dc / 0x26faa50: 0x26fb5c0, 0x26fd5c0, 0x26ff9e0; or writers of info+0x12c0), and give
     (and sweep the local player's pockets) there with that gate. Multiplayer case: the mod gives only to the local
     player on its own console (each console owns its player's pockets); a visitor without the mod gets vanilla.
  2. 0x2573de0 (after a good add, count arg 1) sets a per-slot byte to 0xff: pocket base +0x15c+slot (pocket 1,
     slots < [+0x158]) or +0xa4+(slot - n) (pocket 2), under the gate. Likely the tool-ring binding (0xff = none);
     not proven. Lead wants: say what it holds, whether an old occupant can leave a value on our rock's slot; if so
     set it 0xff the same way. Catalog mark 0x2549bf0 skipped: rock items are catalogued in vanilla; README must say.
  Then R11c, R12 (plant + cap), R13 (day change, mod off), README Tested, final line to lead 3.

## Next (Nov 30 10:45 AM)
1. Round 10 when the lead says it is my turn (no build: subsdk8 unchanged, just Play; if the variant is not ready use
   "Rebuild with mods"): shake a tree, pick up and eat the fruit, dig a rock, pockets, plant. Restore to 0226.
   Item with fruit -> the vanilla fruit rule already gives the owner's final behaviour; add a test-only
   ini switch that fakes the fruit state (find the player's fruit-power counter) so tests need no fruit; then planting
   (BuryItem +20 path, kind swap 1, cap refusal at max_rocks), an axe on a rock, a day change (growth +32/+34).
   No item even with fruit -> find what fills the player's dig state +0x38 (player+0x1918, read by 0x23c43c4 through
   0x23c46a4 with x1 = player+0x18e0) or the fallback (the module gives the item on a detected rock removal).
2. Tell the lead the fast-loop time against 5 min 20 s.
3. A 60 fps test (xmod copy for that test only, memory note thor-60fps-hand-patch), and a QoL-off test.
4. README (ini, the fruit rule, "Tested"), final commit by path. No push or PR unless asked.
5. Then send the lead one line with the final install zip's path and md5, plus install notes (slot subsdk8, ini default
   enabled=1 max_rocks=6). The lead does one final install of all mods together on the Thor. Restore the save after
   every round (baseline: what was found, until outfit-swap says the 2:26 AM save is in place).

## Successor 5 (movable-rocks-5, Nov 30, from 3:30 PM): tree dig-up animation (owner's ask)
- Owner: "id like it if it had the pick up animation and stuff the tree uses". Static first, plan to lead 3.
- Vanilla dig-up: states ScoopDig 51 -> ScoopDigGetDemo 53 -> ScoopDigGetPutaway 52 (names/ids from 0x2287054).
  Target query 0x21f6fe0 -> 0x19fb044 -> 0x114c1e8 (field kind cache, then 0x114c4c0 / 0x113c9b0 DigItem FG+28,
  refuses kind 0x2d). Putaway exec 0x23c2540: 0x221e380 (fruit -1), then 0x23c43c4 -> 0x2226c70 (in-play give).
- Ring byte (owed point 2): pocket +0xa4/+0x15c = tool-ring index, 0xff none; 0x26faa50/0x26fa2dc write 0xff
  themselves. Live pockets while playing = save holder h; info+0x12c0 = reserve copy (states in 0xc9d794).
- Plan sent to lead 3 (Route 1: rock rows take a tree's field kind + DigItem while local fruit > 0, alone in play;
  the game's own dig-up gives). Notes: lead 3 folder movable-rocks-5-dig-plan.md. Waiting for the OK; no build yet.
- Lead 3 (about 3:40 PM), second owner ask: "also you should only be abloe to move rocks like this on your own
  island.. outside of that it shoulld break as normal". The dig path runs only on the player's own island (not a
  mystery island, a friend's island, the dream or Harv's); decide the visitors-on-my-island case. Find how the game
  tells "my island" apart (field type, island/village id vs the player's, ticket island flag), check it before any
  other mod logic, put it and its cost in the plan, and test one other place (a mystery island) where it breaks as
  vanilla.
- HANDOFF to movable-rocks-6 (context full). Lead 3 has the Route 1 plan (sent about 3:40 PM) but has NOT OKed it;
  the own-island check is not researched yet. Next: research it, send lead 3 the plan addendum, wait for the OK,
  then build Route 1 and run R11c/R12/R13 + the mystery island check.
- Lead 3 OKed Route 1 (about 3:50 PM) with 6 conditions: own island + alone + fruit > 0; swap only the dig fields
  (list the other readers first); shovel-only tool gate (axe stays vanilla); restore at fruit 0 / leave / join /
  before save; R11c logs the converted item, ship only on exactly one item + hole + count -1; day stamp under the live
  gate, one write, match the tree flow on full pockets. Verbatim: notes folder movable-rocks-lead3-ok-route1.md.

## Successor 6 (movable-rocks-6, Nov 30, from about 3:55 PM): own-island check + kind readers (static)
- Archived movable-rocks-5. Two sonnet workers, both partial. Notes in the lead 3 folder: movable-rocks-6-addendum.md
  (sent to lead 3 about 4:12 PM), -own-island.md, -kind-readers.md.
- No narrower lever than the field kind: the shovel's dig vs hit is 0x21f7c24 by kind (trees {1,3,5,7,9,0xa,0x20} ->
  5 dig, rock 0x2e -> 0xc hit). Minimal swap = kind + DigItem per rock row; 860 kind readers (75 test 0x2e, 58 tree).
  Proposed: swap only while own island + alone + fruit > 0 + shovel in hand. Held-tool read not found.
- Own island: candidate u32 [[main+0x4ab27a8]]+0x200 == 0 (unproven); alone = 8 slots' u8 +0x13d4 count == 1.
  Asked lead 3 for a log-only round R11a (home, mystery island, home) before the swap build. Waiting for the OK.
- Lead 3 OKed R11a (log-only), then a targeted static pass on state-writing readers (one sonnet worker, running:
  notes movable-rocks-6-state-readers.md), then the swap build; R11c must shot the rock still blocking movement.
- Probe build: ini `probe = 1` (test only) = log-only state 2: place (fields+0x200, map), present bits, sess+0x476,
  and a quiet-word diff of fields[0,0x300), local info block, mgr+0x20+idx*0x740 block, sess+0x400[0,0x100).
  subsdk8 md5 6a0f070d, staged C:/Users/goldy/acnh-mods-test/inst11a. Lock taken 4:16 PM; R11a worker running
  (brief: lead 3 notes folder movable-rocks-r11a-brief.md).
