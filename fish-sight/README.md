# Fish sight

A mod for ACNH 3.0.3 that makes fishing easier on the nerves:

- **Fish see your bobber from every side.** In the game a fish only notices a bobber in a cone in front of it; cast a
  little behind it and it ignores the bobber. With the mod every fish notices it all the way round, so a cast that
  lands behind a fish still draws it in.
- **Every fish is as keen as the keenest ones.** Rare fish (coelacanth, sturgeon, whale shark, golden trout and
  others) normally have the narrowest sight; with the mod they all notice the bobber from the distance the game
  gives its keenest fish (frogs, piranha, bluegill).
- **Fish aren't startled.** Landing a catch, running along the water or other noise no longer sends the fish around
  you fleeing, whether they are swimming about or already nibbling at a bobber. A fish still swims off if you swim or
  dive near it.

> [!NOTE]
> **How this was made:** Claude (Anthropic's AI, through Claude Code) found the fish data and code, wrote the build
> tool and the docs. I decided what to build and tested it on my AYN Thor, but I haven't reviewed the code line by
> line, so assume any part of it may be AI-written.

## Install

Download it from the [Fish sight 1.0 release](https://github.com/catmona/acnh-mods/releases/tag/fish-sight-v1.0) or
build it from your own game's files (below). There are two zips with the same files: `fish-sight.zip` (Atmosphere
layout) and `fish-sight-emulators.zip` (one mod folder).

- **Peanuts Native (Android):** add `fish-sight.zip` as a mod for ACNH (long-press ACNH, Mods & Cheats > Add > A
  file). Peanuts rebuilds the game's code once, for the "aren't startled" part.
- **Switch (Atmosphere):** unzip `fish-sight.zip` to the root of your SD card.
- **Eden, Citron and other yuzu-family emulators:** right-click ACNH in the game list > Open Mod Data Location, and
  unzip `fish-sight-emulators.zip` there, so you get a `fish-sight` folder holding `romfs` and `exefs`. Check it is
  ticked under the game's Properties > Add-Ons.
- **Ryujinx:** right-click ACNH > Open Mods Directory, unzip `fish-sight-emulators.zip` there and clear the PPTC
  cache once.

**Size table (RSTB):** both edited files keep their vanilla size, so the vanilla size table fits them and you don't
need to rebuild yours for this mod.

**ACNH 3.0.3 only.** The code part is keyed to the 3.0.3 build, so it does nothing on another version; the data files
are 3.0.3's, so leave the mod off on other versions.

## Other mods

The mod ships two game files, `Bcsv/FishStatusParam.bcsv` and `Pack/StaticParam.pack`. No common mod ships the fish
table, but `StaticParam.pack` is one big file that some mods ship whole: **ACNH Combined** (it changes the player's
movement there) and mods that add new villagers. Only one copy of the file is used, so if you use one of those,
build fish sight from that mod's copy instead (below) and put fish sight above it in your mod list; then both mods'
changes are kept.

The code part changes two instructions that QoL Enhancements, Outfit swap, Movable rocks, Island hop, the memory fix
and Peanuts' 30/60 fps rewrites don't touch.

## Build it yourself

You need Python 3 and two files from your own copy of ACNH 3.0.3 (or the mod that wins `StaticParam.pack` in your
list):

```powershell
py fish-sight/tools/build.py --fish <romfs>/Bcsv/FishStatusParam.bcsv --pack <romfs or mod>/Pack/StaticParam.pack --out out
```

Add `--main <decompressed main>` to check the code patch against your game's code. `out/` then holds the two zips.
Options: `--angle` (sight angle each side, default 180 = all the way round; the game's own is 30 to 90), `--level`
(0-4, default 4), `--radius` (a longer sight distance), `--no-calm` (leave out the "aren't startled" part).

## How it works

- `Bcsv/FishStatusParam.bcsv` has one row per fish. Its `SearchRadius` column gives each fish a sight level from 0
  (rare fish) to 4 (frogs, piranha, junk). The mod raises every fish to 4 (74 of 85 rows change).
- `StaticParam.pack` > `Param/Actor/FishFieldActor.byml` gives each level a sight distance
  (`mNormalLureSearchRadArray`, 12 to 14) and a sight angle (`mNormalLureSearchAngleArray`, 30 to 90 degrees). The
  game's bobber check (main `0x12b6a10`) measures the bobber's direction from where the fish faces, folded to 0-180
  degrees, and skips the bobber when that is more than the angle. So the angle counts each side: 90 is a half circle in
  front, and the mod's 180 is the full circle. 10 bytes change.
- Each fish runs a scare check every frame (main `0x12b9da0`; only fish use it, insects have their own). It flees
  when a shared alarm meter is full (landing a catch, running and noise fill it), and a nibbling or drifting fish also
  flees when a scary player is near. The code part changes two instructions: the "meter is full" branch at `0x12b9fd0`
  becomes a plain jump past the flee (`b.le` to `b`, same target), and the "scary player near" test at `0x12b9f68`
  (a call that only reads) becomes "no". The fish's own bite, lose-interest and swim-off code is elsewhere and
  unchanged, and the swimming-player check works as before.

## Tested

On an AYN Thor (Peanuts Native 0.1.10, English, with QoL Enhancements, Jubbsticks' Additions, ACNH Combined and the
other mods in this repo): fish turn and come to a bobber cast behind them.
