# acnh-mods

Own ACNH 3.0.3 mods (main build ff1d1c05670db6021c85b624a710b963, title 01006F8002326000) for Peanuts Native (Android, AYN Thor) and Atmosphere. No game files in the repo (README.md). Read HANDOFF.md first for current state.

## Layout
- `memory-fix/` (make_memfix.py, README.md): the shipped mod. `work/main-asm/` holds analysis scripts (acnh.py, xref.py, make_listing.py, q.py) and a vanilla `main.bin`/`main.s`; `work/bcsv/`.
- Outfit swap and movable rocks live in git worktrees, not in main:
  - `C:/worktrees/acnh-mods/outfit-swap-e0325f/outfit-swap/tools/` (build.py, selftest.py, modkit.py, qol_bindings.py)
  - `C:/worktrees/acnh-mods/movable-rocks-e2a709/movable-rocks/tools/` (build.py, selftest.py)

## Build (usage lines are in each script's docstring)
- Memory fix: `python memory-fix/make_memfix.py <extra MiB> <out dir> [--main <decompressed main>]`
- Outfit swap: `build.py release <out dir> [--main <decompressed main>] [--peanuts-tables <dir>] [--no-log]`
- Movable rocks: `py tools/build.py [--main work/main-asm/main.bin]` -> out/subsdk8, out/<BUILD_ID>.ips, out/movable-rocks.zip. Needs `py -m pip install --user ziglang` and pyelftools.

## Selftests (unicorn, no device; need unicorn + capstone)
- Outfit swap: `python tools/selftest.py <out dir from build.py> <decompressed main>`
- Movable rocks: `py tools/selftest.py work/main-asm/main.bin`

## Device (Thor)
- `python C:/Users/goldy/.claude/skills/thor/thor.py lock --who <unique name>` before anything that changes the device (`--wait MIN` to queue); `unlock --who <same>` after. `ui`, `shot`, `logcat` are read-only. Details: C:/Users/goldy/.claude/skills/thor/SKILL.md.
- No emulator script here; the one used for plugin runs is `acnh-qol-peanuts/tools/emu.py`. Decompress NSOs with `acnh-qol-peanuts/tools/nso.py`.

## Gotchas
- Never commit game code/bytes: IPS words must be our own branches (movable-rocks build.py docstring). One exception (owner, 12-01): an inline hook's trampoline may re-run the hooked function's own displaced first instruction (outfit swap gap3). Memory-fix IPS is keyed to the 3.0.3 build id and does nothing elsewhere (memory-fix/README.md).
- Outfit swap hooks live in main's padding gaps and must avoid QoL's sites; pass `--peanuts-tables` with main.changed.tsv / qol_sites.tsv / qol_bindings.tsv (build.py docstring).
- Other sessions work here: do not touch worktrees you do not own; check `git worktree list`.
- `work/main-asm/main.bin` is a big vanilla dump: do not Read it; use the scripts.
