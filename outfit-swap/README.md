# Outfit swap

A code mod for ACNH 3.0.3 that puts the wet suit on and takes it off without opening the pockets. Hold D-pad Down
while your character stands still: the first hold puts the suit on, the next takes it off and puts back what you
wore before.

## Install

Download `outfit-swap-release.zip` from the [latest release](https://github.com/catmona/acnh-mods/releases/latest).

- **Peanuts Native (Android):** add the zip as a mod for ACNH. The mod order does not matter.
- **Switch (Atmosphere):** unzip it to the root of your SD card. It puts `subsdk7` in
  `atmosphere/contents/01006F8002326000/exefs/` and one patch in `atmosphere/exefs_patches/outfit-swap/`.

It uses the `subsdk7` slot, so it works next to mods in other slots (QoL Enhancements uses `subsdk6`), but not next
to another mod that also ships a `subsdk7`. No settings file.

Only for ACNH 3.0.3 (main build `ff1d1c05670db6021c85b624a710b963`). The patch is keyed to that build, so on any other
version it does nothing.

## Use

- Stand still on land with nothing open, then hold D-pad Down for about a second and a half (40 frames). It fires once
  per hold.
- You need the wet suit unlocked (the game's own `HasGottenMarinesuit` flag, set once you have had one); before that,
  holding Down does nothing.
- **Put on:** the mod remembers the 8 clothing slots you wear, then wears the wet suit through the game's own outfit
  change (the same one the pockets' Wear uses). It wears the last suit you took off with the mod, or the default wet
  suit.
- **Take off:** it takes the suit off and puts back each piece the game took off when the suit went on. A piece you
  changed meanwhile stays as you set it. If the mod has no record (you put the suit on some other way, or restarted),
  only the suit comes off.

No items are added to or taken from your pockets, storage or dresser: the mod only asks the game to change what you
wear. The record lives in memory, so it is gone after a restart.

## How it works

One hook at the top of the player's idle state update (`main+0x226af00`). Each frame it checks that the player is
the local one and not paused, reads both controller states (full key and handheld), and counts frames with Down
held. On the 40th it checks `HasGottenMarinesuit`, reads the player's worn items from the save record, and requests
action `0x26` (OutfitChange) with a list of `{item, slot}` pairs. Slot 4 is the suit slot; an empty item is `0xfffe`.
On that frame the vanilla update is skipped, so nothing else asks for an action over it.

The IPS patch writes one branch at the hook site and two small trampolines in unused padding; `subsdk7` holds the
code. Every site avoids the words Peanuts rewrites and the ones QoL Enhancements patches or checks at run time.

## Tested

On an AYN Thor (Peanuts Native, frame rate cap Game owned) next to QoL Enhancements, Jubbsticks' Additions, ACNH
Combined 3.0.3, the memory fix and movable rocks: holding Down put the wet suit on, holding it again took it off
and the character was back in the outfit worn before. The character stayed controllable throughout, the pockets
held the same items afterwards, and Peanuts reported no code mismatch. The game keeps the other clothing slots as
they were while the suit is on, so taking it off only has to empty the suit slot.

Not yet tested on a Switch.

## Limits

- Only on land, standing still: the hook runs only in the idle state. Holding Down while walking does nothing.
- Local player only (the one holding the controller); in local multiplayer the others are not affected.
- On Peanuts, any exefs patch makes Peanuts build a modded variant of the game.

## Build

```
py -P tools/build.py release out --main <decompressed 3.0.3 main> [--peanuts-tables <dir>]
py -P tools/selftest.py out <decompressed 3.0.3 main>
```

Writes `out/outfit-swap-release.zip`, `out/subsdk7` and the bare `.ips`. `--main` checks every hook site and gap
holds its vanilla words first; `--peanuts-tables` also checks them against Peanuts' rewritten words and QoL's sites
and bindings. The selftest runs the hook in an emulator (unicorn) against a fake player. Needs `keystone-engine`,
`unicorn` and `lz4`. The decompressed main is the game's code: bring your own, never commit it. Release builds go in
this repo's Releases, not in git.
