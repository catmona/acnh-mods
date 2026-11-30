# Movable rocks - in flight (Nov 30, 2026, 2:20 AM)

Session: movable-rocks (worktree C:/worktrees/acnh-mods/movable-rocks-e2a709, branch claude/movable-rocks-e2a709). Nothing committed yet.
Work files (gitignored): C:/Users/goldy/personal/acnh-mods/work/main-asm (main.bin, main.s, xref.npz, acnh.py helpers,
q.py runner: `cd work/main-asm; py -P q.py "dis(0x21f5830,40)"`; plt.pkl maps PLT stub addr -> sdk name; exports.py)
and work/bcsv (bcsv.py parser, fg2.py, ip2.py `py -I ip2.py x <ids>`, ip3.py `<regex>`, spike_patch.py).

## Approved by the lead
- movable-rocks is exefs **subsdk8**, its own module; no main code writes, no main bss (outfit-swap is subsdk7, QoL subsdk6).
- Carried rock = vanilla GardenEditStone items (save-safe). Cap: refuse planting while the field has 6+ rocks.
- Spike must also run at the **60 fps cap** (variant 60, rewritten main) as well as Game owned, with and without QoL.
- Thor IP:port is still with the owner (ask the lead). Lock `ElinHandheld/spikes/.thor-lock`; device loops to a sonnet worker.

## Overnight rules from the lead (2:08 AM, owner asleep until morning)
- Keep this note current after every step and commit it with that step (copy at movable-rocks/INFLIGHT.md on the branch).
- Don't start a new direction that needs the owner. Stop every background process when finished.
- Thor wireless adb: `adb connect 192.168.1.53:33467`. Take the lock for every device round and release it between rounds
  (outfit-swap and a QoL auto swim test also use the Thor tonight). Leave the Thor on the launcher or asleep, never in game.
- Any mod set change makes Peanuts rebuild the pack, which wipes the owner's two 60 fps hand patches. Read
  C:/Users/goldy/.claude/projects/C--Users-goldy-personal-acnh-qol-peanuts/memory/thor-60fps-hand-patch.md before the
  first install. Each round: record the mod list (order, enabled), frame cap and cheats; test; restore exactly that state
  and redo the hand patches before releasing the lock. Update that note's pack folder name if it changes.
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

## Toolchain (works)
`py -m pip install --user ziglang` (zig 0.17.1). Build: `py -m ziglang cc -target aarch64-freestanding-none -fPIC -O2
-ffreestanding -c`, link `py -m ziglang ld.lld -shared -init mr_init -z notext` (zig cc's own -shared rejects -init).
pyelftools 0.33, lz4, capstone present. Still to write: a linker script (MOD0 header at +4, text/ro/data/bss 4K
aligned) and an ELF -> NSO writer (uncompressed segments are fine; reference reader acnh-qol-peanuts/tools/nso.py,
mod0.py). QoL's PORT.md: module image budget about 4 MiB in all, ours is tiny.

## Spike plan (needs the Thor)
spike_patch.py patches the device's first-winning copies (jubbsticks-additions-peanuts/romfs/Bcsv FgMainParam +
ItemParam; same sizes, RSTB holds): rock rows get dig items, GardenEditStone items become Kind_Tree. Test the shovel on
a rock with and without fruit, then plant the item; Game owned and 60 fps; QoL on and off. Restore the originals.
Thor mod backup: C:/Users/goldy/acnh-release-test-20261126/thor-backup/mods/.

## Next
1. Spike when the IP comes (or build the module first and spike with it: it can apply the same in-memory edits).
2. Module: ini (`romfs`? or sd path; check how QoL reads its ini on Peanuts), base check, GOT wrap, table patches
   once the tables are loaded, kind toggle by rock count, README, Thor test with shots, commit by path.
