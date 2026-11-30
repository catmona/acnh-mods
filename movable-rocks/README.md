# Movable rocks

A code mod for ACNH 3.0.3 that lets you dig up a rock with a shovel and plant it somewhere else, as you would a tree.
Digging a rock puts a rock item in your pockets; planting the item puts the rock back. The island keeps its rock limit:
while it already has the most rocks it may hold (6, as in the game), a rock item can't be planted. An ini setting
turns the mod off.

## Install

Build it (below) or download `movable-rocks.zip` from the [latest release](https://github.com/catmona/acnh-mods/releases/latest).

- **Peanuts Native (Android):** add the zip as a mod for ACNH (Mods & Cheats > Add > Zip file).
- **Switch (Atmosphere):** unzip it to the root of your SD card. It puts `subsdk8` in
  `atmosphere/contents/01006F8002326000/exefs/` and `movable-rocks.ini` in `.../romfs/`.

Only for ACNH 3.0.3 (main build `ff1d1c05670db6021c85b624a710b963`). On any other version the mod checks main
before it changes anything, and stays off.

It uses the exefs slot `subsdk8`, so it goes with QoL Enhancements (`subsdk6`) and Outfit swap (`subsdk7`).

## Settings

`movable-rocks.ini`, in the mod's romfs:

```ini
[movable-rocks]
enabled = 1      ; 0: the game as it is
max_rocks = 0    ; the most rocks the island may hold; 0 = the island's own count (at least 6)
```

The mod reads the ini once, when the game has loaded its tables.

## How it works

The mod is an exefs module (`subsdk8`). It patches none of the game's code. Rocks already have a carryable item in the
game's data (the GardenEditStone items, one per rock kind), and the field object table says what a shovel dig gives.

- **Start:** at module start it finds main through one of main's exports and checks a string in main's read-only data
  to be sure it is 3.0.3. It then wraps one function pointer in main's import table (`nn::hid::GetNpadStates`,
  called every frame) so that it can run a little each frame. It chains to the original every time.
- **Digging:** once the game has loaded `FgMainParam` and `ItemParam`, the mod checks their shape (row sizes, ids). For
  each of the five rock objects, StoneA to StoneE, it writes the matching rock item into the row's dig fields.
- **Planting:** the game decides whether an item can be planted from its kind. The mod gives the five rock items the
  tree kind, copied at run time from a tree item (Kind_Tree), so planting one places its field object.
- **The limit:** about once a second it counts the rocks on the main island. It reads the field item layer through the
  same objects the game's own tile read uses. When the count reaches `max_rocks`, it gives the rock items their own
  kind back, and they can't be planted until a rock is dug up again.

With `DM_DBG=1` on Peanuts, the mod's log lines (all starting `[movable-rocks]`) show in the game log.

## Tested

(Filled in after the Thor test.)

## Limits

- The count is of the island the game treats as the current main field. On a mystery island tour, that may be the
  tour island.
- A rock item is "planted" by the game's tree planting, so where it may stand follows the tree rules.
- If the mod is removed while rock items are in pockets or storage, they stay ordinary rock items that can't be
  planted.

## Build

Needs Python 3 with `ziglang` and `pyelftools` (`py -m pip install --user ziglang pyelftools`).

```powershell
py tools/build.py
```

It writes `out/subsdk8` and `out/movable-rocks.zip`. Set `MR_OUT` to build somewhere else. Nothing in the build or the
repo holds game code or game data; the offsets are in `src/mr.c` with the game functions they come from.
