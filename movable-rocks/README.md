# Movable rocks

A code mod for ACNH 3.0.3 that lets you dig a rock up and plant it somewhere else, as you would a tree.

> [!NOTE]
> **How this was made:** Claude (Anthropic's AI, through Claude Code) wrote the module, the patch, the build tools and
> the docs. I decided what to build and tested every build on my AYN Thor, but I haven't reviewed the code line by
> line, so assume any part of it may be AI-written.

- **Dig up:** eat a fruit, then use the shovel on a rock on your own island. You get the tree's dig-up animation and
  hold-up, and the rock goes into your pockets. It costs one fruit, as digging up a tree does.
- **Plant:** pick the rock in your pockets and choose Plant. While the island already has its most rocks, the game
  answers "There's no place to plant things in this area!" and the rock stays in your pockets.
- **Overnight:** a carried rock vanishes at the 5 AM day change, from pockets and home storage, when the game's own
  rock refill happens.
- **Otherwise as usual:** without fruit the shovel hits a rock as it always does. On a mystery island or any other
  island, and while more than one player is present, a fruit-powered hit breaks the rock as it always does, and rocks
  can only be planted on your own island.

## The rock item

A dug rock is the game's own item "rock" (item 14136, the one the island-designer rock uses), whatever the rock's
shape. In the pockets it shows the stone's picture. ACNH pockets show no item descriptions, so it has none.

- **Shape:** a planted rock takes one of the five rock shapes, picked from the island's rock count and the day, so
  a replanted rock may not keep its old shape.
- **Not sellable:** Nook's Cranny and its drop box won't take it (the game's own answer for items it doesn't buy).
- **Other languages:** only the English text was checked (there it is "rock"); other languages use the game's own
  text for item 14136.

An ini setting turns the mod off. With `enabled = 0` the rock item stays pocketable (the patch file does that on its
own), so a rock you're still carrying can be dropped or stored, but not planted.

## Install

Build it (below) or download it from the [Movable rocks 1.1.1 release](https://github.com/catmona/acnh-mods/releases/tag/movable-rocks-v1.1.1). There
are two zips with the same files: `movable-rocks.zip` (Atmosphere layout) and `movable-rocks-emulators.zip` (one mod
folder). A third, `movable-rocks-tables.zip`, is optional and only for the ACNH Mod Manager (below).

- **Peanuts Native (Android):** add `movable-rocks.zip` as a mod for ACNH (long-press ACNH, Mods & Cheats > Add > A file). Peanuts
  rebuilds the game's code once, because the mod has a patch file.
  Updating from an older version: replace the old one, then press **Rebuild with mods** at the bottom of the Mods page.
  When the new files were copied over the old ones on Peanuts 0.1.10, it kept using the old build until that was pressed.
- **Switch (Atmosphere):** unzip `movable-rocks.zip` to the root of your SD card. It puts `subsdk8` in
  `atmosphere/contents/01006F8002326000/exefs/`, `movable-rocks.ini` in `.../romfs/`, and the patch in
  `atmosphere/exefs_patches/movable-rocks/`.
- **Eden, Citron and other yuzu-family emulators:** right-click ACNH in the game list > Open Mod Data Location, and
  unzip `movable-rocks-emulators.zip` there, so you get a `movable-rocks` folder holding `exefs` and `romfs`. Check it
  is ticked under the game's Properties > Add-Ons.
- **Ryujinx:** right-click ACNH > Open Mods Directory, and unzip `movable-rocks-emulators.zip` there (the same
  `movable-rocks` folder). Clear the game's PPTC cache once afterwards (right-click > Cache Management > Purge PPTC
  Cache), so it doesn't run code cached from before the patch.

It was tested on Peanuts only. The Switch and emulator steps follow how Atmosphere and the emulators load mods (read
from their source code); if one doesn't work for you, please open an issue.

Only for ACNH 3.0.3 (main build `ff1d1c05670db6021c85b624a710b963`). On any other version the patch file doesn't
apply, and the module stays off (see "Game updates" below).

### Optional: the tables, for the ACNH Mod Manager

`movable-rocks-tables.zip` holds the mod's two table edits as data (`romfs/Bcsv/FgMainParam.bcsv` and
`romfs/Bcsv/ItemParam.bcsv`, see "How it works"). Add it to the [ACNH Mod Manager](https://acnhmodding.github.io/tools/mod-manager/)
together with your other table mods, and the Mod Manager merges them into one set of tables.

Don't unzip it onto an SD card or add it on its own next to other table mods. A table file replaces the whole table,
so it would hide every item another mod (Jubbsticks' additions, ACNH Combined and others) adds to `ItemParam`, or
theirs would hide ours.

You don't need it: without it, the module makes the same two edits in memory once the game has loaded its tables.

- **ACNH 3.0.3 only.** The zip holds whole 3.0.3 tables, and the Mod Manager doesn't check versions. Merged on another
  version, it would undo that version's own table changes. For another version, build the zip from that version's
  tables with `tools/tables.py` (see Build).
- **RSTB:** the edits keep both files at their vanilla size, so the vanilla size table already fits them. Merged with
  mods that grow these tables, the merged files need bigger entries. Build one size table for your whole mod set
  afterwards with the [ACNH RSTB Fixer](https://catmona.github.io/acnh-rstb-fixer/) or Heaven Tool from your own dump.
  The Mod Manager's own RSTB has been reported to crash at boot.
- It changes 10 cells and adds no rows.

## Settings

`movable-rocks.ini`, in the mod's romfs:

```ini
[movable-rocks]
enabled = 1      ; 0: no digging, planting or overnight removal (carried rocks can still be dropped or stored)
max_rocks = 0    ; the most rocks the island may hold; 0 = the island's own count (at least 6)
```

With `max_rocks = 0` the limit is the most rocks seen on your island since the game started, and never less than 6.
The mod reads the ini once, when the game has loaded its tables. An extra line `debug = 1` adds detail and cost lines
to the log.

## How it works

Two parts: an exefs module (`subsdk8`) and a small IPS patch.

- **The patch** turns one branch in the shovel's own tile check (`main+0x21f7e14`, the test for a fruit-powered hit on
  a rock) into a jump to a few instructions placed in unused padding. They read one byte the module sets. Byte set: the
  game takes its tree dig-up path with the rock's tile. Byte clear: the normal powered break. The axe, the net and
  everything else never reach this code.
- **Pocketing:** the game won't put a rock item in the pockets by itself. The patch also changes the one check its
  "can this be pocketed" tests share (`main+0x1a14730`): it answers yes for the five rock item ids and leaves every
  other item, including the 63 others of the same item kind, as the game has it.
- **Holes:** Plant first looks for a hole in front of you (`main+0x21b3080`) and only then for clear ground. The patch
  makes the first answer "no hole" for the five rock item ids, so a rock is always planted by the clear-ground path,
  which keeps the item when it finds no place. In 1.1 a rock planted into a hole was lost.
- **The module** wraps the game's controller reads (all five controller styles) and chains to the originals. About
  every 33 ms it does a small slice of work. On a Switch and on emulators the game's own loader links those reads on
  first use, so where a read isn't linked yet the module chains to its own link to the same function; a wrapper that
  another mod put there first is kept and chained. That path was checked by the selftest (below) and against the
  loaders' source, and live-tested only on Peanuts, which links every read at load.
- **The gate:** the byte is set only on your own island with one player present, and only if every patch word is in
  place.
- **Tables (data):** two edits are plain table data:
  - in `FgMainParam`, each of the five rock objects gets item 14136 (a GardenEditStone item, which the game doesn't
    otherwise put in pockets) as its `DigItem`;
  - in `ItemParam`, the rock items' `ItemMenu` (the pocket icon) becomes the stone's.

  `tools/tables.py` makes those cell edits for the tables zip. It finds columns by their hash and rows by
  `UniqueID`, so it doesn't depend on fixed offsets. Once the game has loaded the tables, the module checks their
  shape. Edits already present (from the tables zip, merged by the Mod Manager) are left alone. Missing ones, because
  no tables zip is installed or another mod's table won, are made in memory, with the icon cache the game built from
  the table. If the game ever reloads those tables, the module stops writing.
- **Planting:** the rock items' own kind already lets the game bury them. While you're alone on your island and it is
  below the limit, one rock object at a time names 14136 as its planted item (the game plants the first object that
  names it), and after each plant the next one does. Otherwise the objects get their own value back and no rock can
  come out of the item.
- **Day change:** when the module sees the game day change, it removes every rock item from every player's pockets and
  home storage, with the game's own lock and change notice, only on the game's main thread.
- **Logs:** events only. `debug = 1` adds a line per change seen and the cost once a minute.

### What is data and what is code

The community's way is to make as much of a mod as possible data (tables and text), since data survives game
updates better and the Mod Manager merges it with other mods. Here the dig item and the icon are data.

The rest has to stay code, for three reasons:

- **The dig-up:** a fruit-powered shovel hit taking the tree's dig-up path is a branch in the game's code.
- **Pocketing:** whether an item can be pocketed comes from its item kind. Item 14136 shares its kind with 63 other
  island-designer items, and the `ItemKind` table already has the most rows the game accepts (189), so the rock can't
  get a kind of its own.
- **Rules:** the planting cap, the own-island and one-player rules, and the day-change removal.

Those parts are an exefs module plus a patch, not a Skyline plugin, so that one build runs on Peanuts Native too.
Peanuts compiles the game's code ahead of time. Before 0.1.10 it allowed no code changes at run time, and since then
only for modules it recognises as exlaunch hook modules. The patch file works on every version.

### Game updates

The module checks main's build id, the patch words it relies on, and 9 fingerprints of the game functions it calls
or patches. Each fingerprint is a hash of the function's first five instructions, the same check the community's
[additions-patches](https://github.com/Rafacasari/additions-patches) makes. On any mismatch it logs
`game code not as expected at main+...` and installs nothing. The patch file is keyed to the 3.0.3 build id, so it
doesn't apply to another version. A game update therefore turns the mod off instead of breaking the game; a new
build is needed for the new version.

The tables zip has no such guard: it's whole 3.0.3 tables, which change in every game update. Remove it from the Mod
Manager when the game updates, and build a new one from the new version's tables.

## With other mods

It uses the exefs slot `subsdk8`, next to QoL Enhancements (`subsdk6`) and Outfit swap (`subsdk7`). A static check
found no overlap with QoL Enhancements, Peanuts' own code rewrites (30 and 60 fps), the banana tree fix,
the memory fix, the 2x swim cheat or Outfit swap.

| Mod | Words of `main` it uses |
|---|---|
| Movable rocks | `0x21f7e14`; `0x1a14730`; `0x21b3080`; padding `0x21f91b4`, `0x21f63f4`, `0x21fa4d4`, `0x1a0e7b4`, `0x1a0f9f4`, `0x1a102d4`, `0x1a12e34`, `0x1a17df4`, `0x1a199b4`, `0x1a1a5b4`, `0x21b7b44`, `0x21ad154`, `0x21c04d4`, `0x21a56d4`, `0x21a3df4`, `0x21a2f54`, `0x21a24f4` (up to 12 bytes each); data `0x5a05f80-0x5a05fff` |
| Outfit swap | `0x226af00`; padding `0x222dee4`, `0x22306b4`, `0x2231e54`; data `0x5a05c00-0x5a05cff` |
| Island hop | `0x1264cd4`, `0x121df44`, `0x11028dc`; end of code `0x3f06e00-0x3f06e87`; data `0x5a05e00-0x5a05e10` |

## Cost

Measured on an AYN Thor (Peanuts Native) with `debug = 1`, over several minutes at home:

- The module's work runs in slices of about 35 us on average (at most about 250-400 us), one slice about every 33 ms
  whatever the frame rate, about 1800 slices a minute at most.
- A whole walk of the island's tiles is spread over 8 slices: about 300-350 us in all (at most about 550-700 us).
- The day change sweep of pockets and storage runs once a day and wasn't caught in a cost window.

## Tested

Release 1.1.1 (`subsdk8` md5 `be719cfd`, rocks no longer go into holes), on an AYN Thor (Peanuts 0.1.10, frame rate cap
Game owned) with QoL Enhancements' own download, Jubbsticks' Additions, ACNH Combined 3.0.3, the memory fix, Outfit swap
and a size table, Dec 2, 2026. In 1.1 on the same setup the rock was lost both times it was planted into its own hole.

- Facing the hole the rock came out of: Plant put the rock on the ground beside the hole, and the hole stayed open.
- Facing a plain hole dug with the shovel: the same.
- On clear ground: the rock stands, and it was still there after going in and out of the house and after walking two
  screens away and back.
- One rock was used for all of it, dug up and planted three times. No crash in the log.
- Other items still go into holes: the selftest runs all 65,536 item ids. Not tried on the device.

Release 1.1 (`subsdk8` md5 `c1776307`, the table edits and the update guard), on an AYN Thor (Peanuts Native) with
QoL Enhancements, Jubbsticks' Additions and ACNH Combined 3.0.3 installed, Dec 1, 2026:

- No tables mod (Jubbsticks' FgMainParam and ItemParam are the ones loaded): no "game code not as expected", "DigItem
  0x3738 set in memory on rows: 0x5" and "menu icon: stone's index 0xc4 rock rows 0x5". A rock in the pockets shows
  the stone's picture.
- The edited tables as their own mod, loaded ahead of Jubbsticks' (made with `tools/tables.py` from Jubbsticks'
  tables): "DigItem 0x3738 from the table, rows set: 0x0" and "menu icon from the table". The module wrote no table
  cells.
- With the island at its most rocks, Plant gets the game's "There's no place to plant things in this area!" and the
  rock stays in the pockets.
- By hand, with no tables mod: dug a rock up after eating a fruit, and planted it again on clear ground.

Release 1.0 (`subsdk8` md5 `ba3ee7b0`), on the same Thor with QoL Enhancements and Outfit swap:

- Dug a rock up after eating a fruit: the tree's dig-up animation and hold-up, then "Rock" with the stone's picture
  in the pockets.
- Planted it again from the pockets on clear ground.
- With the island at its most rocks, Plant gets the game's "There's no place to plant things in this area!" and the
  rock stays in the pockets.
- The drop box at Nook's Cranny greys the rock out, as it does the ladder.
- With `enabled = 0` the game loads with a rock in the pockets and keeps it; with the mod on again, it is still there.
- With the mod removed (`subsdk8`, the ini and the patch taken out) the game loads and saves as usual, but the rock in
  the pockets is gone (see Limits).
- The day change, moved a few minutes ahead with a test setting: the carried rock left the pockets when the day
  changed, not at load.

Not checked on the device: walking into a planted rock.

## Limits

- A rock can't be planted into a hole. Facing one, the game uses clear ground in front of you or says there's no place,
  and the rock stays in the pockets. Fill the hole to use that spot.
- The day change is seen only while the game runs. A rock carried while the game was closed over 5 AM stays until the
  next day change the module sees.
- Rock items anywhere other than pockets and home storage (dropped on the ground, for example) aren't removed.
- The day change removes every GardenEditStone item. No other source of them was found in the game's item, recipe,
  remake or event flag tables; shop, mail and Nook Miles reward tables weren't checked.
- A second, name-based item query in the game (`main+0x1a12e40`, its "belongings" and "bag" questions) reads the
  item kind itself and isn't changed. Digging, receiving and planting don't call it directly.
- Removing the mod loses the rocks you carry: when the game loads without it, a rock item in the pockets is gone. Rock
  items in home storage or dropped on the ground weren't checked with the mod removed. Plant every rock first, or turn
  the mod off with `enabled = 0` instead, which keeps them.
- Remove the whole mod (both `subsdk8` and the `.ips` file). Leaving only one of them behind isn't supported.

## Build

Needs Python 3 with `ziglang` and `pyelftools` (`py -m pip install --user ziglang pyelftools`).

```powershell
py tools/build.py
```

It writes `out/subsdk8`, the IPS, `out/movable-rocks.zip` and `out/movable-rocks-emulators.zip`. Set `MR_OUT` to build
somewhere else.

`py tools/build.py --romfs <romfs folder>` also writes `out/movable-rocks-tables.zip`. `<romfs folder>` is the romfs
of your own ACNH 3.0.3 dump, the folder holding `Bcsv/`.

`py tools/tables.py --check <romfs folder>` says whether a set of tables already holds the edits.

`py tools/selftest.py <main.bin>` runs the patched instructions and the update checks in an emulator (needs
`unicorn`).

Nothing in the repo holds game code or game data:
- the offsets are in `src/mr.c` and `tools/build.py`;
- the fingerprints are hashes, not code;
- the tables come from your own dump at build time.

## Credits

- The [ACNH modding wiki](https://acnhmodding.github.io/) and its community, whose feedback led to the table route
  and the update checks.
- The [ACNH Mod Manager](https://acnhmodding.github.io/tools/mod-manager/) and
  [Heaven Tool](https://github.com/acnhmodding/HeavenTool), for merging and editing the tables.
- [CRCPedia](https://alexislours.github.io/crcpedia/), for the table column names behind the hashes.
- [additions-patches](https://github.com/Rafacasari/additions-patches), whose prologue check is the model for the
  update guard.
