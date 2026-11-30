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

- Stand still on land with nothing open, then hold D-pad Down for 40 frames (about 1.3 seconds at the game's 30 fps,
  0.7 seconds at 60). It fires once per hold.
- You need the wet suit unlocked (the game's own `HasGottenMarinesuit` flag, set once you have had one); before that,
  holding Down does nothing.
- **Put on:** it wears the default wet suit through the game's own outfit change (the same one the pockets' Wear
  uses). The game keeps your clothes under it.
- **Take off:** it takes off only the suit it put on, and your clothes show again. A suit you put on from your
  pockets, or anything else in that slot, stays on: take it off in the pockets as usual. After a restart the mod no
  longer knows its suit, so take that one off in the pockets too.

No items are added to or taken from your pockets, storage or dresser: the mod only asks the game to change what you
wear. It never empties a slot it didn't fill, since the game's outfit change would delete what was there.

## How it works

One hook at the top of the player's idle state update (`main+0x226af00`). Each frame it checks that the player is
the local one and not paused, reads both controller states (full key and handheld), and counts frames with Down
held. On the 40th it checks `HasGottenMarinesuit`, reads the player's worn items from the save record, and requests
action `0x26` (OutfitChange) with a list of `{item, slot}` pairs. Slot 4 is the suit slot; an empty item is `0xfffe`.
On that frame the vanilla update is skipped, so nothing else asks for an action over it.

The IPS patch writes one branch at the hook site and two small trampolines in unused padding; `subsdk7` holds the
code. Every site avoids the words Peanuts rewrites and the ones QoL Enhancements patches or checks at run time.

## Tested

Release 0.3 on an AYN Thor (Peanuts Native 0.1.9, frame rate cap Game owned) next to QoL Enhancements, Jubbsticks'
Additions, ACNH Combined 3.0.3, the memory fix and movable rocks:
- Holding Down put the wet suit on. Holding it again took the suit off, and the character was back in the outfit
  worn before.
- With a wet suit worn from the pockets, holding Down logged "not ours" and left the suit on.

- At the 60 fps cap, on and off worked the same.

The character stayed controllable throughout and Peanuts reported no code mismatch. The game keeps the other
clothing slots as they were while the suit is on, so taking it off only has to empty the suit slot. 0.2 passed the
same on/off test earlier.

Not yet tested on a Switch. On a Switch, the game's permissions may not allow the debug log call
(`svcOutputDebugString`).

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
