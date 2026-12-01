# Movable rocks

A code mod for ACNH 3.0.3 that lets you dig a rock up and plant it somewhere else, as you would a tree.

- **Dig up:** eat a fruit, then use the shovel on a rock on your own island. You get the tree's dig-up animation and
  hold-up, and the rock goes into your pockets. It costs one fruit, as digging up a tree does.
- **Plant:** pick the rock in your pockets and choose Plant. While the island already has its most rocks, Plant isn't
  offered.
- **Overnight:** a carried rock vanishes at the 5 AM day change, from pockets and home storage, when the game's own
  rock refill happens.
- **Otherwise as usual:** without fruit the shovel hits a rock as it always does. On a mystery island or any other
  island, and while more than one player is present, a fruit-powered hit breaks the rock as it always does, and rocks
  can only be planted on your own island.

An ini setting turns the mod off. With `enabled = 0` the five rock items stay pocketable (the patch file does that on
its own), so a rock you're still carrying can be moved or sold.

## Install

Build it (below) or download `movable-rocks.zip` from the [latest release](https://github.com/catmona/acnh-mods/releases/latest).

- **Peanuts Native (Android):** add the zip as a mod for ACNH (Mods & Cheats > Add > Zip file). Peanuts rebuilds the
  game's code once, because the mod has a patch file.
- **Switch (Atmosphere):** unzip it to the root of your SD card. It puts `subsdk8` in
  `atmosphere/contents/01006F8002326000/exefs/`, `movable-rocks.ini` in `.../romfs/`, and the patch in
  `atmosphere/exefs_patches/movable-rocks/`.

Only for ACNH 3.0.3 (main build `ff1d1c05670db6021c85b624a710b963`). On any other version the patch file doesn't
apply, and the module checks main before it changes anything and stays off.

## Settings

`movable-rocks.ini`, in the mod's romfs:

```ini
[movable-rocks]
enabled = 1      ; 0: no digging, planting or overnight removal (carried rocks can still be moved or sold)
max_rocks = 0    ; the most rocks the island may hold; 0 = the island's own count (at least 6)
```

With `max_rocks = 0` the limit is the most rocks seen on your island since the game started, and never less than 6.
The mod reads the ini once, when the game has loaded its tables.

## How it works

Two parts: an exefs module (`subsdk8`) and a small IPS patch.

- **The patch** turns one branch in the shovel's own tile check (`main+0x21f7e14`, the test for a fruit-powered hit on
  a rock) into a jump to a few instructions placed in unused padding. They read one byte the module sets. Byte set: the
  game takes its tree dig-up path with the rock's tile. Byte clear: the normal powered break. The axe, the net and
  everything else never reach this code.
- **Pocketing:** the game won't put a rock item in the pockets by itself. The patch also changes the one check its
  "can this be pocketed" tests share (`main+0x1a14730`): it answers yes for the five rock item ids and leaves every
  other item, including the 63 others of the same item kind, as the game has it.
- **The module** wraps the game's controller reads (all five controller styles) and chains to the originals. About
  every 33 ms it does a small slice of work.
- **The gate:** the byte is set only on your own island with one player present, and only if every patch word is in
  place.
- **Tables:** once the game has loaded `FgMainParam` and `ItemParam`, the module checks their shape. Each of the five
  rock objects gets its rock item (a GardenEditStone item, which the game doesn't otherwise put in pockets) as its dig
  item. If the game ever reloads those tables, the module stops writing.
- **Planting:** the rock items' own kind already lets the game bury them. While you're alone on your island and it is
  below the limit, each rock object names its rock item as its planted item, so planting one puts the rock back.
  Otherwise the objects get their own value back and no rock can come out of the item.
- **Day change:** when the module sees the game day change, it removes every rock item from every player's pockets and
  home storage, with the game's own lock and change notice, only on the game's main thread.
- **Logs:** events only. `debug = 1` in the ini adds a line per change seen and the cost once a minute.

## With other mods

It uses the exefs slot `subsdk8`, next to QoL Enhancements (`subsdk6`) and Outfit swap (`subsdk7`). A static check
found no overlap with QoL Enhancements for Peanuts, Peanuts' own code rewrites (30 and 60 fps), the banana tree fix,
the memory fix, the 2x swim cheat or Outfit swap.

| Mod | Words of `main` it uses |
|---|---|
| Movable rocks | `0x21f7e14`; `0x1a14730`; padding `0x21f91b4`, `0x21f63f4`, `0x21fa4d4`, `0x1a0e7b4`, `0x1a0f9f4`, `0x1a102d4`, `0x1a12e34`, `0x1a17df4`, `0x1a199b4`, `0x1a1a5b4` (up to 12 bytes each); data `0x5a05f80-0x5a05fff` |
| Outfit swap | `0x226af00`; padding `0x222dee4`, `0x22306b4`, `0x2231e54`; data `0x5a05c00-0x5a05cff` |

## Cost

(Filled in from the Thor test.)

## Tested

(Filled in from the Thor test.)

## Limits

- The day change is seen only while the game runs. A rock carried while the game was closed over 5 AM stays until the
  next day change the module sees.
- Rock items anywhere other than pockets and home storage (dropped on the ground, for example) aren't removed.
- The day change removes every GardenEditStone item. No other source of them was found in the game's item, recipe,
  remake or event flag tables; shop, mail and Nook Miles reward tables weren't checked.
- A second, name-based item query in the game (`main+0x1a12e40`, its "belongings" and "bag" questions) reads the
  item kind itself and isn't changed. Digging, receiving and planting don't call it directly.
- Without the mod, rock items left in pockets or storage can't be planted and no longer vanish.

## Build

Needs Python 3 with `ziglang` and `pyelftools` (`py -m pip install --user ziglang pyelftools`).

```powershell
py tools/build.py
```

It writes `out/subsdk8`, the IPS and `out/movable-rocks.zip`. Set `MR_OUT` to build somewhere else.
`py tools/selftest.py <main.bin>` runs the patched instructions in an emulator (needs `unicorn`). Nothing in the build
or the repo holds game code or game data; the offsets are in `src/mr.c` and `tools/build.py`.
