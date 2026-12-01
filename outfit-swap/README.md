# Outfit swap

A code mod for ACNH 3.0.3 that puts your wet suit on and takes it off without opening the pockets. Hold D-pad Down
while your character stands still: the first hold wears the wet suit from your pockets, the next puts it back in your
pockets and your clothes show again. It works like wearing the suit from the pockets yourself.

You unlock it once per player: the Nook Stop in Resident Services sells `Swim Suit Swap` under Redeem Nook Miles,
for the same miles as the Tool Ring book. Until you buy it, holding Down only logs that it is locked.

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

- Stand still on land with nothing open, then hold D-pad Down for about 40 frames (about 1.3 seconds at the game's 30 fps,
  0.7 seconds at 60). It fires once per hold.
- **Put on:** you need a wet suit in your pockets. It wears the first one it finds (first pocket page, then the
  second), and that pocket slot is left empty, as when you wear it from the pockets. The game keeps your clothes
  under it. With no wet suit in your pockets, holding Down does nothing.
- **Take off:** the suit you wear goes back into the first free pocket slot, and your clothes show again. With full
  pockets it stays on: make room, or take it off at the dresser.
- It counts the 9 wet suit items of 3.0.3, in any colour. Anything else worn in the suit
  slot, such as a wet suit added by another mod, stays on.

The suit is always a real item from your pockets, so saving with it on, or restarting, is safe: it is still worn
after a restart and the next hold takes it off. Your storage and dresser are never touched.

## How it works

### The hold

One hook at the top of the player's idle state update (`main+0x226af00`). Each frame it checks that the player is
the local one and not paused, then reads one controller state, taking full key and handheld in turn, and keeps each
one's last buttons. A frame counts toward the hold only when that frame's read shows Down; a hold fires after 20
such reads, about 40 frames. On that frame it reads the suit slot from the player's save record and finds the
pockets the way the game's own pocket add does. It changes the pockets first with the game's own functions, inside
the pockets' lock and change notice: put on empties the suit's pocket slot, take off adds the worn suit to the first
free slot. Then it requests action `0x26` (OutfitChange) with one `{item, slot}` pair, the order the pockets' Wear
uses. Slot 4 is the suit slot; an empty item is `0xfffe`. On that frame the vanilla update is skipped, so nothing else
asks for an action over it.

The cost per idle frame is 90-92 instructions of the mod's own (counted by the selftest; 0.3 took 129 and two
controller reads); the frame that puts the suit on takes about 320. Every main offset the mod uses is named in one
table in `tools/build.py`, each with where it was found.

### The Nook Stop unlock

Five more hooks, each at a function's first instruction:

- **Item table load** (`main+0x1962ed0`): before the game indexes ItemParam, the mod turns one unused row into the
  entry. It takes the row of item `0x43d` if that row is still a `DummyFtr` that is `NotAvailable` (in vanilla and in
  Jubbsticks' Additions it is), otherwise the first such row, and copies the Tool Ring book row (`0x2590`) over it,
  keeping the row's own id. A `DummyFtr`/`NotAvailable` row is a placeholder: its kind is a dummy and its route
  says no source gives it, so nothing in the game should give or place that id (reasoning from those two fields,
  not a search of every table). No ItemParam copy is made (the heaps are full at the 60 fps cap).
- **Nook Stop list** (`main+0x3126040`): adds the entry once while the player has not bought it.
- **Item name** (`main+0x1b0bafc`): the copied row's label has no text, so for that id the mod writes
  `Swim Suit Swap` into the game's name buffer.
- **Purchase done** (`main+0xce1710`) and **ticket demo** (`main+0xca6944`): for that id it sets player flag 975
  (unnamed and unused in vanilla and Jubbsticks), clears the book's follow-up results and skips the "you got a
  book" demo, since there is no book.

If the table has no free row or no Tool Ring book row, the mod logs it and leaves the swap unlocked, and the other
four hooks do nothing. The flag is saved with the player, so the unlock survives restarts.

### Log

The log has only events: `[outfit-swap] 0.6: on` at start, `nook stop: row <id>` at load, `nook stop: listed`,
`nook stop: bought`, `nook stop: get demo skipped`, then per hold `locked: buy it at the Nook Stop`, `on`, `off`,
`no wet suit in the pockets`, `pockets full, left on`, `not a wet suit, left on` or `pockets refused the change`.

The IPS patch writes one branch at each of the six hook sites and two small trampolines per hook in unused padding;
`subsdk7` holds the code. Every site avoids the words Peanuts rewrites and the ones QoL Enhancements patches or checks at run time.

## Tested

Release 0.6 (the Nook Stop unlock), on an AYN Thor (Peanuts Native 0.1.9) with the same mods, played by hand on
Nov 30, 2026. Before buying, holding Down logged `locked: buy it at the Nook Stop` and nothing changed. Redeem Nook
Miles showed `Swim Suit Swap` at 800 miles. Buying it logged `nook stop: bought` and `nook stop: get demo skipped`
(miles went from 2,500 to 1,700), and control came straight back. After that, holding Down put the wet suit on and
then took it off, each with its log line. There was no crash and Peanuts reported no code mismatch. Two things were
not seen on the device: the `nook stop: listed` line (the entry showed without it) and the entry leaving the list
after the purchase (the list was not reopened).

Release 0.5 (the suit from the pockets), on an AYN Thor (Peanuts Native 0.1.9, frame rate cap Game owned) with
the same mods: holding Down wore the wet suit from pocket slot 9, and the pocket screen then showed that slot empty;
the next hold put it back in slot 9 and the outfit worn before showed again. Saved in game with the suit on and
restarted: it was still worn, and the next hold took it off into the pockets. Each hold logged its line, control
came straight back, and Peanuts reported no code mismatch. The full-pockets case (`pockets full, left on`) is
checked by the selftest but not yet on a device.

Earlier releases, which put on a suit of their own, on an AYN Thor (Peanuts Native 0.1.9, frame rate cap Game owned)
next to QoL Enhancements, Jubbsticks' Additions, ACNH Combined 3.0.3, the memory fix and movable rocks: 0.4 put the
suit on and took it off, each with its log line, at about 50 fps idle; 0.3 the same, also at the 60 fps cap, and the
character was back in the outfit worn before. The character stayed controllable throughout and Peanuts reported no
code mismatch. The game keeps the other clothing slots as they were while the suit is on, so taking it off only has
to empty the suit slot.

Not yet tested on a Switch. On a Switch, the game's permissions may not allow the debug log call
(`svcOutputDebugString`); a build with `--no-log` leaves that call out.

## Limits

- Only on land, standing still: the hook runs only in the idle state. Holding Down while walking does nothing.
- Local player only (the one holding the controller); in local multiplayer the others are not affected.
- On Peanuts, any exefs patch makes Peanuts build a modded variant of the game.
- It reads the controller styles the game itself reads: full key (a Pro Controller, or Peanuts' pad), handheld,
  and Joy-Cons held as a pair apart from the console. A single Joy-Con held sideways is not read.
- The hold is counted in game frames, not in time: at a 60 fps cap it is half as long (about 0.7 seconds).

## Build

```
py -P tools/build.py release out --main <decompressed 3.0.3 main> [--peanuts-tables <dir>] [--no-log]
py -P tools/selftest.py out <decompressed 3.0.3 main>
```

Writes `out/outfit-swap-release.zip`, `out/subsdk7` and the bare `.ips`. `--main` checks every hook site and gap
holds its vanilla words first; `--peanuts-tables` also checks them against Peanuts' rewritten words and QoL's sites
and bindings. The selftest runs the hook in an emulator (unicorn) against a fake player. Needs `keystone-engine`,
`unicorn` and `lz4`. The decompressed main is the game's code: bring your own, never commit it. Release builds go in
this repo's Releases, not in git.

`--wand` builds a test `subsdk7` (version `0.6-wand-test`) that also posts the magic wand's spin and sparkle
animation events after a put-on, to see whether the game plays them outside the wand's own action. It is a build
flag, not a setting: release builds hold no wand code, so there is no settings file to read and nothing to switch
on by mistake.
