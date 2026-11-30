# Movable rocks

A code mod for ACNH 3.0.3 that lets you carry a rock to a new spot and plant it, as you would a tree.
Rocks stay as they are in the game: a shovel or an axe only hits them. Eat a fruit and break a rock (the game's own
fruit-powered break), and the rock goes into your pockets as a rock item; plant the item and the rock is back. The
island keeps its rock limit: while it already has the most rocks it may hold (6, as in the game), a rock item can't be
planted. A carried rock that isn't planted vanishes at the next day change (5 AM), as broken rocks do. An ini setting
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
- **Tables:** once the game has loaded `FgMainParam` and `ItemParam`, the mod checks their shape (row sizes, ids). For
  each of the five rock objects, StoneA to StoneE, it writes the matching rock item into the row's BuryItem field, so
  that planting that item places that rock. If the game ever reloads those tables, the mod stops writing.
- **Pick-up:** about twice a second it lists the rocks on the main island, reading the field item layer through the
  same objects the game's own tile read uses. When a rock is gone from the list and the local player's fruit power
  went down by one within about 3 seconds, the rock was broken with fruit: the mod gives that player the rock's item
  with the pockets' own add, inside the same lock and change notice the game uses, stamped with the day. A rock gone with no fruit used gives nothing. If the
  pockets are full, the rock is lost, as in the game.
- **Planting:** the game decides whether an item can be planted from its kind. The mod gives the five rock items the
  tree kind, copied at run time from a tree item (Kind_Tree), so planting one places its rock.
- **The limit:** on each count, when the island has `max_rocks` rocks, it gives the rock items their own kind back,
  and they can't be planted until a rock is broken again.
- **Day change:** every few seconds it works out the game day (the date at 5 AM). Rock items it gave on an earlier
  day are removed from every player's pockets and home storage, with the game's own lock and change notice. Rock
  items with no stamp (from anywhere else) are left alone.
- **Threads:** pockets are changed only on the game's main thread (the one that started the module).
- **Logs:** only events (start, a rock given, the limit reached or freed, a day-change removal, turning off).
  `debug = 1` in the ini adds a line per change seen and the cost once a minute.

## Cost

Measured on an AYN Thor (Peanuts Native, the island loaded, `debug = 1`, three one-minute blocks): the controller
read runs about once a frame, and the mod does work on every second call. That work averages 32 to 41 microseconds,
at most 0.4 ms, about 0.1 % of a 30 fps frame on average. A whole pass over the island's tiles costs about 0.35 ms (at
most 0.7 ms) but is split over 8 calls. On the other calls the mod only counts and returns. The pockets and storage
sweep at an island load took 8 to 15 microseconds.

With `DM_DBG=1` on Peanuts, the mod's log lines (all starting `[movable-rocks]`) show in the game log.

## Tested

(Filled in after the Thor test.)

## Limits

- The count is of the island the game treats as the current main field. On a mystery island tour, that may be the
  tour island.
- A rock item is planted by the game's tree planting, so where it may stand follows the tree rules.
- A break is matched by the rock vanishing and the fruit power dropping, not by where the player stands (the mod has
  no reliable way to read the player's position). A rock removed some other way at the same moment as a fruit-powered
  hit on something else could give an item.
- If the mod is removed while rock items are in pockets or storage, they stay ordinary rock items that can't be
  planted and no longer vanish at the day change.

## Build

Needs Python 3 with `ziglang` and `pyelftools` (`py -m pip install --user ziglang pyelftools`).

```powershell
py tools/build.py
```

It writes `out/subsdk8` and `out/movable-rocks.zip`. Set `MR_OUT` to build somewhere else. Nothing in the build or the
repo holds game code or game data; the offsets are in `src/mr.c` with the game functions they come from.
