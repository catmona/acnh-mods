# Memory fix

A small code mod for ACNH 3.0.3 that stops a crash bigger mods cause (Jubbsticks' Additions, for one), at the title or
when you enter a building. It is one IPS patch with two words. It does nothing on its own, so add it next to the mods that need it.

## Install

Download `acnh-memory-fix-peanuts.zip` from the [Memory fix 1.0.0 release](https://github.com/catmona/acnh-mods/releases/tag/memory-fix-v1.0.0).

- **Peanuts Native (Android):** add the zip as a mod for ACNH, next to your other mods.
- **Switch (Atmosphere):** unzip it to the root of your SD card. It puts one file in
  `atmosphere/exefs_patches/acnh-memory-fix/`.

The [Jubbsticks' Additions patcher page](https://catmona.github.io/acnh-jubbsticks-peanuts/) also gives you this zip, so you
don't need to add it twice.

Only for ACNH 3.0.3 (main build `ff1d1c05670db6021c85b624a710b963`). The patch is keyed to that build, so on any other
version it does nothing.

## What it fixes

ACNH draws repeated models from a fixed 22 MiB heap named `GfxDrawArrayHeap`. Every new model name that ends up drawn
(the Jubbsticks port's 25 UnitIcon models) takes another block from it. When it is full, the allocator returns NULL
and the game writes through it. That is the title crash `pc=sdk+0x582b2c lr=main+0x151ba24` (a memset of 0x7d000 bytes
through a NULL base). This is the game's own limit, not Peanuts': every size on the path is a constant in the game's
code.

The patch changes two words (file offset = main offset + 0x100, the NSO header):

| Site | Vanilla | What it is |
| --- | --- | --- |
| main+0x1563ba0 | `mov w0,#0x1600000` | GfxDrawArrayHeap's size, 22 MiB |
| main+0x404d678 | `0x23d00000` | cScene's size, the fifth entry of the root heap size table |

Both grow by the same amount. GfxDrawArrayHeap sits in Scene, which takes the rest of TaskHeap, which takes the rest of
cScene. Raising only the draw-array heap moved the crash one heap up: Scene ran out instead (`lr=main+0x14c39d0`).
Growing cScene by the same amount keeps Scene's free room what it is in vanilla. The memory comes from cOthers, which
takes the rest of the 3,130 MB app heap. Its only child through title and island load is AppStaticHeap (2,015 MB),
which leaves about 136 MB unused. Peanuts' heap probe measured these sizes on an AYN Thor.

The 60 fps crash with QoL and Jubbsticks (`addr=0x30 pc=main+0x38bb0cc`) is the same heap: at the 60 fps cap it fills
even without the port's icons.

## Tested

On an AYN Thor (Peanuts 0.1.8, frame rate cap Game owned): QoL plus the full Jubbsticks build crashes at the title
without the fix. With +42 MiB (GfxDrawArrayHeap 64 MiB) it loads the island; +16 MiB loads it too. The release uses
+42 MiB to leave room for bigger mod sets. With the fix, QoL, Jubbsticks, ACNH Combined 3.0.3 and the fix also load the
island at the 60 fps cap (42-49 fps).

On the same Thor with Peanuts 0.1.10 (Dec 2, 2026), QoL's own download, Jubbsticks, ACNH Combined 3.0.3, Movable rocks,
Outfit swap and a size table: without the fix the island loads and walking around outdoors works, but the game crashed
at the Resident Services door (frame rate cap Game owned, `pc=sdk+0x582b2c lr=main+0x151ba24`, the same crash as on
0.1.8; seen once). With the fix the same set went into Resident Services and talked to Tom Nook with no crash. So 0.1.10 still needs
it.

Not yet tested on a Switch.

## Limits

- It raises a fixed limit; it does not remove it. An island with enough different new models on screen could fill the
  bigger heap too, and crash the same way.
- cOthers' use was measured through title and island load only.
- On Peanuts, any exefs patch makes Peanuts build a modded variant of the game.

## Why it is code

The heap sizes are constants in the game's code, not values in its tables, so there is no data route for this fix. No
other mod or community fix for this limit is known (checked against the
[ACNH modding wiki](https://acnhmodding.github.io/) and the community's mods, Dec 2026). The patch is keyed to the
3.0.3 build, so after a game update it does nothing rather than write to the wrong place.

## Credits

- The [ACNH modding wiki](https://acnhmodding.github.io/) and its community, for the docs and the feedback.
- Peanuts' heap probe, for the heap sizes above.

## Build

```
py -I make_memfix.py 42 out --main <decompressed 3.0.3 main>
```

Writes `out/acnh-memory-fix-peanuts.zip` and the bare `.ips`, and prints the IPS as base64 (the patcher page's
`MEMFIX.ips`). `--main` checks both words hold their vanilla values first. The decompressed main is the game's code:
bring your own, never commit it. Release builds go in this repo's Releases, not in git.
