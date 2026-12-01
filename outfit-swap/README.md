# Outfit swap

A code mod for ACNH 3.0.3 that puts your wet suit on and takes it off without opening the pockets. Hold D-pad Down
while your character stands still: the first hold wears the wet suit from your pockets, the next puts it back in your
pockets and your clothes show again. It works like wearing the suit from the pockets yourself.

You unlock it once per player: the Nook Stop in Resident Services sells `Swim Suit Swap` under Redeem Nook Miles,
for the same miles as the Tool Ring book. It is listed with the upgrades near the top, its Details (X) say what it
does and how to use it, and once bought it leaves the list. Until you buy it, holding Down only logs that it is
locked.

> [!NOTE]
> **How this was made:** Claude (Anthropic's AI, through Claude Code) wrote the mod, the build tools and the docs. I
> decided what to build and tested every build on my AYN Thor, but I haven't reviewed the code line by line, so assume
> any part of it may be AI-written.

## Install

Get the zip for your platform from the [latest release](https://github.com/catmona/acnh-mods/releases/latest). Both
zips hold the same two files: `subsdk7` (the code) and `ff1d1c05670db6021c85b624a710b963.ips` (the patch that calls it).

- **Peanuts Native (Android):** add `outfit-swap.zip` as a mod for ACNH (long-press ACNH, Mods & Cheats > Add > A file). The mod order does
  not matter.
- **Switch (Atmosphere):** unzip `outfit-swap.zip` to the root of your SD card. It puts `subsdk7` in
  `atmosphere/contents/01006F8002326000/exefs/` and the patch in `atmosphere/exefs_patches/outfit-swap/`.
- **Ryujinx:** right-click the game, Open Mods Directory, and unzip `outfit-swap-emulators.zip` there, so you get
  `outfit-swap/exefs/` inside the game's mods folder. If the game starts without the mod, clear the PPTC cache
  (right-click the game, Cache Management).
- **Eden, Citron, yuzu and the like:** right-click the game, Open Mod Data Location, and unzip
  `outfit-swap-emulators.zip` there (`outfit-swap/exefs/` inside it). Check that `outfit-swap` is ticked under the
  game's Add-Ons.

It uses the `subsdk7` slot, so it works next to mods in other slots (QoL Enhancements uses `subsdk6`), but not next
to another mod that also ships a `subsdk7`. No settings file.

Only for ACNH 3.0.3 (main build `ff1d1c05670db6021c85b624a710b963`). The patch is keyed to that build, so on any other
version it does nothing.

## Use

- Stand still on land with nothing open, then hold D-pad Down for about 1 second (timed by the system clock, so the
  same at 30 and 60 fps). It fires once per hold.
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
one's last buttons. The first fresh read that shows Down starts the hold and keeps the system tick; the hold fires
on the first fresh Down read at least 1 second later, and a read without Down ends it. On that frame it reads the suit slot from the player's save record and finds the
pockets the way the game's own pocket add does. It changes the pockets first with the game's own functions, inside
the pockets' lock and change notice: put on empties the suit's pocket slot, take off adds the worn suit to the first
free slot. Then it requests action `0x26` (OutfitChange) with one `{item, slot}` pair, the order the pockets' Wear
uses. Slot 4 is the suit slot; an empty item is `0xfffe`. On that frame the vanilla update is skipped, so nothing else
asks for an action over it.

The request is only queued, so the mod keeps what it asked for and checks it on the next idle frames: when the suit slot
shows the change it is done. If it has not after 2 seconds (the request was dropped), the mod undoes its pocket change
under the lock (a put-on puts the suit back in the pockets, a take-off removes the extra pocket copy) and logs it; until
then a new hold does nothing.

The cost per idle frame is about 94 instructions of the mod's own (counted by the selftest; 0.3 took 129 and two
controller reads); the frame that puts the suit on takes about 345. Every main offset the mod uses is named in one
table in `tools/build.py`, each with where it was found.

### The Nook Stop unlock

Seven more hooks, each at a function's first instruction:

- **Item table load** (`main+0x1962ed0`): before the game indexes ItemParam, the mod turns one unused row into the
  entry. It takes the row of item `0x43d` if that row is still a `DummyFtr` that is `NotAvailable` (in vanilla and in
  Jubbsticks' Additions it is), otherwise the first such row, and copies the Tool Ring book row (`0x2590`) over it,
  keeping the row's own id. A `DummyFtr`/`NotAvailable` row is a placeholder: its kind is a dummy and its route
  says no source gives it, so nothing in the game should give or place that id (reasoning from those two fields,
  not a search of every table). No ItemParam copy is made (the heaps are full at the 60 fps cap).
- **Nook Stop list** (`main+0x3126040`): the game lists the copied row itself, then sorts the list by kind, which
  puts it among the Nook Inc. goods. The mod runs the game's list filter itself and, after its sort, moves the entry
  to right after the upgrades at the top (the 78 `MileExchange*`/`SonkatsuRewardShop` items, the Nook Miles Ticket
  among them), or first when there are none. Once the player has bought it (flag 975 set), or when the flag store cannot
  be read, it is taken out of the page's items before the filter, so it is not listed.
- **Item name** (`main+0x1b0bafc`): the copied row's label has no text, so for that id the mod writes
  `Swim Suit Swap` into the game's name buffer.
- **Purchase done** (`main+0xce1710`) and **ticket demo** (`main+0xca6944`): for that id it sets player flag 975
  (unnamed and unused in vanilla and Jubbsticks), clears the book's follow-up results and skips the "you got a
  book" demo, since there is no book.
- **Details** (`main+0x3123f70`) and **message label lookup** (`main+0x3a0d9a0`): X "Details" opens a popup only for
  rows the game has a message label for, so for that id the mod does what the game does for its own rows with the
  label `SwimSwp` (the list's label string holds 7 characters): it copies it into the list's label string and opens the popup. The label lookup, which every
  message passes through, compares the label and for that one returns the mod's own text: "Swim Suit Swap: Hold
  D-pad Down about 1 second outside, standing still with empty hands, to put on the wet suit from your pockets or take
  it off." Any other label costs about 38 instructions there.

If the table has no free row or no Tool Ring book row, the mod logs it and leaves the swap unlocked, and the other
six hooks do nothing. The flag is saved with the player, so the unlock survives restarts. A save played without the
mod ignores it: 3.0.3 reads player flags only by name, and no name maps to slot 975 (main has no `0x3cf` immediate,
and only the whole-array fills at save init touch that slot).

### Log

The log has only events: `[outfit-swap] 0.8: on` at start, `nook stop: row <id>` at load, `nook stop: listed at
<index>` when the entry's place in the list changes, `nook stop: bought, left out of the list` once after the
purchase, `nook stop: details` per Details press, `nook stop: bought`, `nook stop: get demo skipped`, then per hold `locked: buy it at the Nook Stop`, `on`, `off`,
`no wet suit in the pockets`, `pockets full, left on`, `not a wet suit, left on` or `pockets refused the change`, and
2 seconds after a request that did not happen `put-on did not happen, suit back in the pockets` (or `..., pockets
full`) or `take-off did not happen, pocket copy removed`.

The IPS patch writes one branch at each of the eight hook sites and two small trampolines per hook in unused padding;
`subsdk7` holds the code. Each trampoline re-runs the hooked function's own first instruction, which the branch
replaced; those eight words are the only game words in the IPS. Every site avoids the words Peanuts rewrites and the ones QoL Enhancements patches or checks at run time.

## Tested

Release 0.6 (the Nook Stop unlock), on an AYN Thor (Peanuts Native 0.1.9) with the same mods, played by hand on
Nov 30, 2026. Before buying, holding Down logged `locked: buy it at the Nook Stop` and nothing changed. Redeem Nook
Miles showed `Swim Suit Swap` at 800 miles. Buying it logged `nook stop: bought` and `nook stop: get demo skipped`
(miles went from 2,500 to 1,700), and control came straight back. After that, holding Down put the wet suit on and
then took it off, each with its log line. There was no crash and Peanuts reported no code mismatch. Two things were
not seen on the device: the `nook stop: listed` line (the entry showed without it) and the entry leaving the list
after the purchase (the list was not reopened).

Release 0.8, on the same Thor on Dec 1, 2026 (a debug build of the same code). The list and sort passed: Redeem Nook
Miles showed `Swim Suit Swap` right after the upgrades at the top (log `nook stop: listed at 4`, between "Top 8 Pop
Hairstyles" and "Country fence"). Details (X) opened nothing in that run: the label "SwimSuitSwap" did not fit the
game's 8-byte label string, so the handler passed the press on. 0.8 uses the 7-character label `SwimSwp`, and the
selftest covers that case; the Details popup has not been checked on the device yet.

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

Not yet tested on a Switch or an emulator; only on Peanuts. The Switch and emulator steps follow the mod loaders of
Atmosphere, Ryujinx, Eden and Citron, read from their source code. The release is built with `--no-log`, so it makes no
debug log call (`svcOutputDebugString`, which the game's permissions on a Switch may not allow). If it does not work
for you, please open an issue and say which platform and version.

## Limits

- Only on land, standing still: the hook runs only in the idle state. Holding Down while walking does nothing.
- Local player only (the one holding the controller); in local multiplayer the others are not affected.
- On Peanuts, any exefs patch makes Peanuts build a modded variant of the game.
- It reads the controller styles the game itself reads: full key (a Pro Controller, or Peanuts' pad), handheld,
  and Joy-Cons held as a pair apart from the console. A single Joy-Con held sideways is not read.

## Build

```
py -P tools/build.py release out --main <decompressed 3.0.3 main> [--peanuts-tables <dir>] [--no-log]
py -P tools/selftest.py out <decompressed 3.0.3 main>
```

Writes `out/subsdk7`, the bare `.ips`, `out/outfit-swap.zip` (Atmosphere and Peanuts) and
`out/outfit-swap-emulators.zip` (one mod folder). Releases are built with `--no-log`, one binary for every platform. `--main` checks every hook site and gap
holds its vanilla words first; `--peanuts-tables` also checks them against Peanuts' rewritten words and QoL's sites
and bindings. The selftest runs the hook in an emulator (unicorn) against a fake player. Needs `keystone-engine`,
`unicorn` and `lz4`. The decompressed main is the game's code: bring your own, never commit it. Release builds go in
this repo's Releases, not in git.

`--debug` (device rounds) also logs every Details entry and the sorted Redeem list.
`--wand` builds a test `subsdk7` (version `0.8-wand-test`) that also posts the magic wand's spin and sparkle
animation events after a put-on, to see whether the game plays them outside the wand's own action. It is a build
flag, not a setting: release builds hold no wand code, so there is no settings file to read and nothing to switch
on by mistake.
