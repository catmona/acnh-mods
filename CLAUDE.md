# acnh-mods

Own ACNH 3.0.3 mods (main build ff1d1c05670db6021c85b624a710b963, title 01006F8002326000) for Peanuts Native (Android, AYN Thor) and Atmosphere. No game files in the repo (README.md). All six mods are released (README.md, `gh release list`); HANDOFF.md is a local note from Dec 1 and older than the releases.

## Layout
- `fast-pickup/` (tools/build.py, asb407.py, selftest.py): data-only, edits `AnimationSequence/CharaCommon.root.asb` from your dump; released (zips hold the edited file, built from 3.0.3).
- `island-hop/` (tools/patch.py, evfl.py, selftest.py): Wilbur's flow + text + size table from your dump, plus an IPS (3 branch words, own code in 14 12-byte zero gaps inside main's text, bss 0x5a05e00; never write past TEXT_END 0x3f06df0: Peanuts drops those bytes, 1.0 crashed tours so) so a hop rebuilds the island; faints keep it as vanilla. Messages via outfit-swap/tools/msgtool (.NET 8).
- `fish-sight/` (tools/build.py): FishStatusParam SearchRadius all 4 + StaticParam.pack FishFieldActor sight angle 180 (full circle; data edits in place) + a two-word IPS at 0x12b9fd0 and 0x12b9f68 (fish never flee from the alarm meter or a scary player; only swimming still scares them); StaticParam.pack is whole-file shared with ACNH Combined, so personal builds use the winning mod's copy.
- `memory-fix/` (make_memfix.py), `outfit-swap/tools/` (build.py, selftest.py, tables.py, modkit.py, qol_bindings.py), `movable-rocks/` (src/mr.c, tools/build.py, selftest.py, tables.py): the code mods, each with its README.
- `work/` is local only: `work/main-asm/` holds analysis scripts (acnh.py, xref.py, make_listing.py, q.py) and a vanilla `main.bin`/`main.s`; `work/bcsv/`.

## Build (usage lines are in each script's docstring)
- Memory fix: `python memory-fix/make_memfix.py <extra MiB> <out dir> [--main <decompressed main>]`
- Outfit swap: `build.py release <out dir> [--main <decompressed main>] [--peanuts-tables <dir>] [--no-log]`
- Movable rocks: `py tools/build.py [--main work/main-asm/main.bin]` -> out/subsdk8, out/<BUILD_ID>.ips, out/movable-rocks.zip. Needs `py -m pip install --user ziglang` and pyelftools.
- Island hop: `py island-hop/tools/patch.py <romfs> <out dir> [--mods <mod romfs> ...] [--free]` (needs zstandard and the .NET 8 SDK).
- Fast pickup: `py tools/build.py --asb <vanilla CharaCommon.root.asb> [--out out]` (pull it from the Thor's NUP with work/vanilla-3.0.3/nuptoc.py + nuppull.py).
- Fish sight: `py fish-sight/tools/build.py --fish <FishStatusParam.bcsv> --pack <StaticParam.pack> [--main work/main-asm/main.bin] [--out out]` (vanilla copies in work/vanilla-3.0.3/romfs).

## Selftests (unicorn, no device; need unicorn + capstone)
- Fast pickup (PC check, plain Python): `py tools/selftest.py <vanilla CharaCommon.root.asb>`
- Outfit swap: `python tools/selftest.py <out dir from build.py> <decompressed main>`
- Movable rocks: `py tools/selftest.py work/main-asm/main.bin`
- Island hop: `py island-hop/tools/selftest.py work/main-asm/main.bin` (29 steps, vanilla vs patched)

## Device (Thor)
- `python C:/Users/goldy/.claude/skills/thor/thor.py lock --who <unique name>` before anything that changes the device (`--wait MIN` to queue); `unlock --who <same>` after. `ui`, `shot`, `logcat` are read-only. Details: C:/Users/goldy/.claude/skills/thor/SKILL.md.
- No emulator script here; the one used for plugin runs is `acnh-qol-peanuts/tools/emu.py`. Decompress NSOs with `acnh-qol-peanuts/tools/nso.py`.

## Gotchas
- Never commit game code/bytes: IPS words must be our own branches (movable-rocks build.py docstring). One exception (owner, 12-01): an inline hook's trampoline may re-run the hooked function's own displaced first instruction (outfit swap gap3). Memory-fix IPS is keyed to the 3.0.3 build id and does nothing elsewhere (memory-fix/README.md).
- Outfit swap hooks live in main's padding gaps and must avoid QoL's sites; pass `--peanuts-tables` with main.changed.tsv / qol_sites.tsv / qol_bindings.tsv (build.py docstring).
- Other sessions work here: do not touch worktrees you do not own; check `git worktree list`.
- `work/main-asm/main.bin` is a big vanilla dump: do not Read it; use the scripts.
