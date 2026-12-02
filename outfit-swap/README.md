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

Get the zip for your platform from the [newest Outfit swap release](https://github.com/catmona/acnh-mods/releases?q=%22Outfit+swap%22&expanded=true). Both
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

### Optional: the tables, for the ACNH Mod Manager

`outfit-swap-tables.zip` holds the mod's table and text edits as data (see "What is data and what is code"):
`romfs/Bcsv/ItemParam.bcsv` with the Nook Stop row, the name `Swim Suit Swap` in every `romfs/Message/String_*`
archive and the Details text in every `romfs/Message/Dialog_*` archive. Add it to the
[ACNH Mod Manager](https://acnhmodding.github.io/tools/mod-manager/) together with your other table and text mods,
and the Mod Manager merges them into one set of files and builds the size table (`ResourceSizeTable.srsizetable`) for
the result, so the zip leaves that file out.

Don't unzip it onto an SD card or add it on its own next to other table mods. A table or message file replaces the
whole file, so it would hide every item and name another mod (Jubbsticks' Additions, ACNH Combined and others) adds,
or theirs would hide ours. The release zip is built from an unmodded 3.0.3 dump; `tools/tables.py` applies the same
edits to any set of files (see "Build").

You don't need it: without it, or where another mod's file wins over it, the module makes the same edits in memory.

## Use

- Stand still with nothing open, outdoors or indoors, then hold D-pad Down for about 0.7 seconds (timed by the system clock, so the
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
on the first fresh Down read at least 0.7 seconds later, and a read without Down ends it. On that frame it reads the suit slot from the player's save record and finds the
pockets the way the game's own pocket add does. It changes the pockets first with the game's own functions, inside
the pockets' lock and change notice: put on empties the suit's pocket slot, take off adds the worn suit to the first
free slot. Then it requests action `0x26` (OutfitChange) with one `{item, slot}` pair, the order the pockets' Wear
uses. Slot 4 is the suit slot; an empty item is `0xfffe`. On that frame the vanilla update is skipped, so nothing else
asks for an action over it.

The request is only queued, so the mod keeps what it asked for and checks it on the next idle frames: when the suit slot
shows the change it is done. If it has not after 1.4 seconds, twice the hold (the request was dropped), the mod undoes its pocket change
under the lock (a put-on puts the suit back in the pockets, a take-off removes the extra pocket copy) and logs it; until
then a new hold does nothing.

The cost per idle frame is about 94 instructions of the mod's own (counted by the selftest; 0.3 took 129 and two
controller reads); the frame that puts the suit on takes about 345. Every main offset the mod uses is named in one
table in `tools/build.py`, each with where it was found.

### The Nook Stop unlock

Seven more hooks, each at a function's first instruction:

- **Item table load** (`main+0x1962ed0`): before the game indexes ItemParam, the mod finds the entry's row. If row
  `0x43d` already has the book's kind, `DummyHowtoBook` (the tables zip's `ItemParam.bcsv` was loaded), it leaves the table as it
  is and logs `nook stop: from the tables`. Otherwise it turns one unused row into the entry. It takes the row of item `0x43d` if that row is still a `DummyFtr` that is `NotAvailable` (in vanilla and in
  Jubbsticks' Additions it is), otherwise the first such row, and copies the Tool Ring book row (`0x2590`) over it,
  keeping the row's own id. A `DummyFtr`/`NotAvailable` row is a placeholder: its kind is a dummy and its route
  says no source gives it, so nothing in the game should give or place that id (reasoning from those two fields,
  not a search of every table). No ItemParam copy is made (the heaps are full at the 60 fps cap).
- **Nook Stop list** (`main+0x3126040`): the game should list the copied row itself, since the row's route is
  `MileExchangeOnce`, the Tool Ring book's (the table `ShopItemRouteFlags` opens that route once the move-in fee is
  paid). Only if the entry is not on the page does the mod put it there, and it logs which of the two happened, so a device run shows which. The
  game then sorts the list by kind, which puts the entry among the Nook Inc. goods, so the mod runs the game's list
  filter itself and, after its sort, moves the entry to right after the upgrades at the top (the 78
  `MileExchange*`/`SonkatsuRewardShop` items, the Nook Miles Ticket among them), or first when there are none. Once
  the player has bought it (flag 975 set), or when the flag store cannot be read, it is taken out of the page's items
  before the filter, so it is not listed.
- **Item name** (`main+0x1b0bafc`): for that id the mod lets the game write the name first. The tables zip's
  `String_*` archives give the row's label (`DummyHowtoBook_01085`) the text `Swim Suit Swap`; when the archive that
  was loaded has no text for it (no tables zip, or Jubbsticks' `String_USen` won), the name comes back empty and the
  mod writes `Swim Suit Swap` into the game's name buffer.
- **Purchase done** (`main+0xce1710`) and **ticket demo** (`main+0xca6944`): for that id it sets player flag 975
  (unnamed and unused in vanilla and Jubbsticks), clears the book's follow-up results and skips the "you got a
  book" demo, since there is no book.
- **Details** (`main+0x3123f70`) and **message label lookup** (`main+0x3a0d9a0`): X "Details" opens a popup only for
  rows the game has a message label for, so for that id the mod does what the game does for its own rows with the
  label `SwimSwp` (the list's label string holds 7 characters): it copies it into the list's label string and opens the popup. The tables zip's `Dialog_*` archives hold that label's
  text: "Swim Suit Swap: Hold D-pad Down for about 0.7 seconds, standing still with empty hands, to put on the wet
  suit from your pockets or take it off." The label lookup, which every message passes through, compares the label;
  for `SwimSwp` it runs the game's lookup first and returns the mod's own copy of that text only when the loaded
  archive has none. Any other label costs about 38 instructions there.

If the table has no free row or no Tool Ring book row, the mod logs it and leaves the swap unlocked, and the other
six hooks do nothing. The flag is saved with the player, so the unlock survives restarts. A save played without the
mod ignores it: 3.0.3 reads player flags only by name, and no name maps to slot 975 (main has no `0x3cf` immediate,
and only the whole-array fills at save init touch that slot).

### What is data and what is code

The community's way is to make as much of a mod as possible data (tables and text), since data survives game
updates better and the Mod Manager merges it with other mods. Here the Nook Stop row, its name and its Details text
are data (the tables zip), and so is the entry being listed at all: its route puts it on the Nook Stop, as it does
the game's own books. The rest has to stay code, for these reasons:

- The hold and the outfit change: no table describes a button that changes clothes.
- The purchase record, and leaving the entry out once bought: the tables have no per-item "bought" record for the
  Nook Stop. `ShopItemRouteFlags` opens or closes a whole route on one player flag, and the player flags
  (`EventFlagsPlayerParam`) are only names for slots; slot 975, the mod's, has none.
- Skipping the book's demo and its follow-up: they are steps of the Nook Stop's event flow
  (`Obj_RcoMachine_MileExchange.bfevfl`). Jubbsticks' Additions adds its Nook Stop bundles by editing that file, which
  is how we checked what the data can do. But an edited copy would replace theirs or be replaced by it, the same
  whole-file problem the tables zip has, and there is no row for an event flow that the Mod Manager could merge.
- The place near the top of the list: the game sorts by kind; we found no column that sets the order.
- Routing X to a popup for a row the game has no Details for.

Those parts are an exefs module plus a patch, not a Skyline plugin, so that one build runs on Peanuts Native too.
Peanuts compiles the game's code ahead of time. Before 0.1.10 it allowed no code changes at run time, and since then
only for modules it recognises as exlaunch hook modules. The patch file works on every version. The module also keeps the
data edits as a fallback in memory, made only when the loaded files lack them: without the tables zip, when another
mod's `ItemParam.bcsv` or `String_USen` wins over it, or wherever no Mod Manager is used.

### Game updates

The module checks main's build id, the patch words it relies on, and 19 fingerprints of the game functions it calls
or hooks. Each fingerprint is a hash of 20 bytes of the function (from its second instruction for a hooked one, since
the first is the patch's branch), the same check the community's
[additions-patches](https://github.com/Rafacasari/additions-patches) makes. On any mismatch it logs
`off: game code not as expected at main+...` and installs nothing. The patch file is keyed to the 3.0.3 build id, so
it doesn't apply to another version. A game update therefore turns the mod off instead of breaking the game; a new
build is needed for the new version.

### Log

The log has only events: `[outfit-swap] 1.0: on` at start (or `off: game code not as expected at main+<offset>`),
`nook stop: row <id>` at load (`nook stop: from the tables, row <id>` when the tables zip's row was loaded), `nook
stop: listed by the game (its route)` or `nook stop: not listed by the game, put on the page` when that changes, `nook
stop: listed at <index>` when the entry's place in the list changes, `nook stop: bought, left out of the list` once after the
purchase, `nook stop: details` per Details press, `nook stop: bought`, `nook stop: get demo skipped`, then per hold `locked: buy it at the Nook Stop`, `on`, `off`,
`no wet suit in the pockets`, `pockets full, left on`, `not a wet suit, left on` or `pockets refused the change`, and
1.4 seconds after a request that did not happen `put-on did not happen, suit back in the pockets` (or `..., pockets
full`) or `take-off did not happen, pocket copy removed`.

The IPS patch writes one branch at each of the eight hook sites and two small trampolines per hook in unused padding;
`subsdk7` holds the code. Each trampoline re-runs the hooked function's own first instruction, which the branch
replaced; those eight words are the only game words in the IPS. Every site avoids the words Peanuts rewrites and the ones QoL Enhancements patches or checks at run time.

## Tested

Release 1.0, on an AYN Thor with Peanuts 0.1.10 (frame rate cap Game owned), QoL Enhancements' own download,
Jubbsticks' Additions, ACNH Combined 3.0.3, the memory fix, Movable rocks 1.1.1 and a size table, Dec 2, 2026: holding
Down before buying did nothing; Redeem Nook Miles listed `Swim Suit Swap` at 800 miles; after buying it, holding Down
outdoors put the wet suit on and a second hold put the clothes back. Indoors was not tried on 0.1.10.

Release 1.0, on the same Thor, played by hand on Dec 1, 2026 (a logging build of the same code with the 1-second
hold), with the tables zip added as the last mod, so Jubbsticks' `ItemParam.bcsv` and `String_USen` won: every check
passed. Before buying, holding Down did nothing; Redeem Nook Miles listed `Swim Suit Swap`; X opened its Details
popup; buying it worked and control came back; the entry was gone when the list was opened again; holding Down then
put the wet suit on and took it off, outdoors and indoors. After that test the hold was shortened from 1 second to
0.7 seconds and the Details text lost the word "outside"; that change is checked by the selftest only (the hold fires
at frame 23 at 30 fps and 43 at 60). The order where the tables zip's files win was not run on the device; the
selftest covers it (the tables' row, name and Details text kept as loaded), and the list hook's two paths (the entry
already on the page, and put on it).

Release 0.9 (the tables as data, the update checks), on the same Thor on Dec 1, 2026 (a logging build of the same
code), with the tables zip added as the last mod, so Jubbsticks' `ItemParam.bcsv` and `String_USen` won: the module
started (`[outfit-swap] 0.9: on`, all 19 fingerprints matched) and made the row in memory (`nook stop: row
0000043d`). The Nook Stop checks (name, Details, buying) with this build, and the order where the tables zip's files
win, have not been run on the device yet. The selftest runs both paths in an emulator: the tables' row, name and
Details text kept as loaded, and the in-memory edits when they are missing, and one changed byte in a fingerprinted
function leaving every hook off.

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

- Only standing still (outdoors or indoors, not swimming): the hook runs only in the idle state. Holding Down while
  walking does nothing.
- Local player only (the one holding the controller); in local multiplayer the others are not affected.
- On Peanuts, any exefs patch makes Peanuts build a modded variant of the game.
- It reads the controller styles the game itself reads: full key (a Pro Controller, or Peanuts' pad), handheld,
  and Joy-Cons held as a pair apart from the console. A single Joy-Con held sideways is not read.

## Build

```
py -P tools/build.py release out --main <decompressed 3.0.3 main> [--peanuts-tables <dir>] [--romfs <dir>] [--no-log]
py -P tools/selftest.py out <decompressed 3.0.3 main>
```

`--romfs <romfs folder>` also writes `out/outfit-swap-tables.zip`. `<romfs folder>` is the romfs of your own ACNH
3.0.3 dump, the folder holding `Bcsv/` and `Message/`. `py -P tools/tables.py <romfs folder> <out folder>` writes
the edited files alone (with a size table raised for them, for a manual install), and
`py -P tools/tables.py --check <romfs folder>` says whether an `ItemParam.bcsv` already holds the row edit. The
messages are written by `tools/msgtool` (needs the .NET 8 SDK; built on first use) with AeonSake.NintendoTools, the
Mod Manager's own library, and size table entries are raised by the RSTB Fixer rule.

Nothing in the repo holds game code or game data:
- the offsets are named in `tools/build.py`;
- the fingerprints are hashes, not code;
- the tables and messages come from your own dump at build time.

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

## Credits

The tools and people behind the table route and the update checks are credited in the root README, Community and
tools.
