# Fast pickup

A data mod for ACNH 3.0.3 that makes picking items up off the ground faster: the bend-down and put-away animations
play at twice their speed.

<img src="../docs/img/fast-pickup.gif" alt="The same pickup without the mod (1.27 s) and with it (0.91 s)" width="540">

> [!NOTE]
> **How this was made:** Claude (Anthropic's AI, through Claude Code) found the animation data, wrote the build tools
> and the docs. I decided what to build and tested it on my AYN Thor, but I haven't reviewed the code line by line,
> so assume any part of it may be AI-written.

- **What gets faster:** picking up an item, a weed or a furniture item from the ground with Y, and plucking flowers
  and other plants (the game's `PlayerPickup` and `PlayerFtrPickup1` animations).
- **What doesn't change:** the first-time "You got it!" pose, shaking trees, digging, fishing and every other action.
- **QoL Enhancements' hold Y** ("hoover mode", picking up item after item while you walk) works as before, with
  each pickup faster.
- It changes no code, so it works with any code mod.
- Unlike the "animation speed x2" cheat code shared on the ACNH Modding Hub (for 2.0.6), which speeds up every
  animation in the game, this one changes only the pickup.

## Install

Download it from the [Fast pickup 1.0 release](https://github.com/catmona/acnh-mods/releases/tag/fast-pickup-v1.0) or
build it from your own game's file (below). There are two zips with the same file: `fast-pickup.zip` (Atmosphere layout) and
`fast-pickup-emulators.zip` (one mod folder).

- **Peanuts Native (Android):** add `fast-pickup.zip` as a mod for ACNH (long-press ACNH, Mods & Cheats > Add > A
  file). It has no code, so Peanuts needs no rebuild; it applies at the next game start.
- **Switch (Atmosphere):** unzip `fast-pickup.zip` to the root of your SD card. It puts the file in
  `atmosphere/contents/01006F8002326000/romfs/AnimationSequence/`.
- **Eden, Citron and other yuzu-family emulators:** right-click ACNH in the game list > Open Mod Data Location, and
  unzip `fast-pickup-emulators.zip` there, so you get a `fast-pickup` folder holding `romfs`. Check it is ticked
  under the game's Properties > Add-Ons.
- **Ryujinx:** right-click ACNH > Open Mods Directory, and unzip `fast-pickup-emulators.zip` there.

It was tested on Peanuts only. The Switch and emulator steps are the usual romfs mod layout; if one doesn't work for
you, please open an issue.

**Size table (RSTB):** the edited file keeps its vanilla size, so the vanilla size table fits it and you don't need
to rebuild yours for this mod.

**Frame rate:** Peanuts' 60 fps variant ships no animation sequence files of its own (checked on the Thor's packs),
so the mod is used at both caps.

**Other mods:** it conflicts only with a mod that ships its own `AnimationSequence/CharaCommon.root.asb` (none of
the common ones do: QoL Enhancements, Jubbsticks' additions, ACNH Combined). Then only one of the two files is used.

## How it works

The player's animations are chosen by the animation sequence file `AnimationSequence/CharaCommon.root.asb` (ASB
format, version 0x407 in ACNH). When you pick something up, the game runs its command `PlayerPickup`, which picks by
the item's kind (`IconPickupType`) a sequence of two animations: `Pickup` (or `Pickup_PluckBottom` /
`Pickup_PluckUpper` for plants), then `Generic_Putaway`. The game waits for that sequence to end before you can move
on, so the animations' speed is the pickup time.

ASB animations get their speed from a FrameController node:
- `Generic_Putaway` already has one (rate 1.0, frames 0-7); its rate becomes 2.0.
- The three pickup animations have none, so they play at 1.0. Each gets one: the file already holds rate-only
  FrameControllers (rate 2.0, whole animation, no loop change, nothing else; one is used by two villager turn
  animations), and the pickup animations now link to one of them, as several animations in the file already share
  one.

The edit keeps every node, string and section where it was, so the file keeps its size (30 bytes differ). Linking
the FrameController takes one more entry in each animation's connection list. To fit it in place, the list's two
offsets point at slots elsewhere in the file that already hold the needed node numbers (the animation's own Event
node and the FrameController), instead of at copies next to the list. The build checks each such slot holds the
value, is not one the game rewrites when it loads the file (enum relocation), and is outside every byte it changes.

The animations' timed events stay linked (each animation keeps its own Event node), so they should keep their place
in the faster motion; in the Thor test the items went into the pockets as usual.

## Tested

On Peanuts Native 0.1.10 (AYN Thor), ACNH 3.0.3, with the full mod set (size table, QoL Enhancements 1.1.0,
Jubbsticks' additions, ACNH Combined, memory fix, movable rocks, outfit swap), Dec 5, 2026:
- **Pickup time** (dropped sea cucumbers picked up with Y, 3 trials each, measured from screen recordings as the time
  the player moves): vanilla 1274, 1271 and 1275 ms (mean 1273), with the mod 906, 904 and 904 ms (mean 905), 29%
  shorter. The animations play at twice the speed; the rest of a pickup (turning to the item, blending in and out
  of the animations) is unchanged, which is why the whole pickup is not half as long.
- **Frame rate:** 29.9 game frames a second with and without the mod (Peanuts' log, Game owned cap).
- **Crashes:** none; 0 crash lines in the log in either run.
- **QoL Enhancements' hold Y:** with the mod on, holding Y while walking along a row of dropped items still picked
  them up one after another, each with the faster animation (tested by hand; 29.9 game frames a second, 0 crash lines).
- Added through Peanuts' Mods & Cheats > Add > A file, it applied at the next start with no rebuild.

Not tested yet: plucking a weed or flower (it uses the same edit, on the `Pickup_PluckBottom` / `Pickup_PluckUpper`
animations), Switch and emulators.

## Limits

- **ACNH 3.0.3's file.** The build reads the 3.0.3 file and refuses another ASB version. On another game version,
  build again from that version's file: the build finds everything by name, not by offset, and stops if the file
  is shaped differently.
- **Game updates** replace this file's content; rebuild the mod from the new version's file.
- **Rate:** `--rate` takes only rates the file already has a rate-only FrameController for (`--rates` lists them: on
  3.0.3 1.1667, 1.2, 1.2917, 1.4 and 2.0). `--putaway-rate` takes any value.

## Build

You don't need to build it to use it: the release has the zips. To build it yourself, you need Python 3 and your own ACNH 3.0.3 file `romfs/AnimationSequence/CharaCommon.root.asb` (from your dump of
the game).

```
py tools/build.py --asb <your CharaCommon.root.asb> [--out out] [--rate 2.0] [--putaway-rate 2.0]
py tools/build.py --romfs <your romfs folder>
```

It writes `out/romfs/AnimationSequence/CharaCommon.root.asb`, `out/fast-pickup.zip` and
`out/fast-pickup-emulators.zip`, and prints what it linked. The 3.0.3 file has sha256
`007beec059be4096420a3be2da6a253bc8a2faa122a74e33ec02bbee28d6331c`; with the default rates the result has md5
`dd70c813e3c141232fa617241fcbfe4a`.

- `py tools/build.py --check <file>` says whether a file holds the edit (the rate of each pickup animation).
- `py tools/selftest.py <vanilla file>` checks the edit on the PC, for every rate on offer: size kept, only planned
  bytes changed, every other node links as before, each pickup animation links its own event and the right
  FrameController, the borrowed slots are constant, and an already-edited or other-version file is refused.

The repo holds no game files: the build reads yours. The release zips hold the edited file, built from 3.0.3.

## Credits

- The ASB format notes of the [Zelda Modding wiki](https://epd.zeldamods.org/wiki/ASB),
  [dt-12345/asb](https://github.com/dt-12345/asb) and [TKVSC-Team/asb](https://github.com/TKVSC-Team/asb) (versions
  0x410-0x41b). ACNH's version 0x407 differs in the
  header, command and node sizes and the connection block; `tools/asb407.py` documents what was read off the file.
