# ACNH mods

Small code mods for Animal Crossing: New Horizons, made to run on Peanuts Native (Android) and on a modded Switch
(Atmosphere), and written to also load on Ryujinx and the yuzu-family emulators.

They are for **ACNH 3.0.3 only** (main build `ff1d1c05670db6021c85b624a710b963`). On any other version they do nothing.

> [!NOTE]
> **How this was made:** Claude (Anthropic's AI, through Claude Code) wrote the mods, the build tools and the docs. I
> decided what to build and tested every build on my AYN Thor, but I haven't reviewed the code line by line, so assume
> any part of it may be AI-written.

Downloads are in [Releases](https://github.com/catmona/acnh-mods/releases). This repo holds no game code or game files.
If something doesn't work for you, please open an issue and say which platform you use.

## Outfit swap

Hold D-pad Down while you stand still and your wet suit goes on, straight from your pockets. Hold it again and the
suit goes back in your pockets and your clothes show again. You unlock it once per player at the Nook Stop, under
Redeem Nook Miles ("Swim Suit Swap", 800 miles).

<img src="docs/img/outfit-swap-on.gif" alt="Holding D-pad Down puts the wet suit on" width="270"> <img src="docs/img/outfit-swap-off.gif" alt="Holding D-pad Down again takes it off" width="270">

<img src="docs/img/outfit-swap-nookstop.png" alt="Swim Suit Swap in the Nook Stop's Redeem Nook Miles list" width="540">

Download: `outfit-swap.zip` (Peanuts, Switch) or `outfit-swap-emulators.zip` (Ryujinx, Eden and friends). The
optional `outfit-swap-tables.zip` holds its table and text edits for the ACNH Mod Manager. [Read more](outfit-swap/).

## Movable rocks

Eat a fruit, dig a rock up with the shovel and it goes in your pockets, like a tree does. Plant it somewhere else
on your own island. A carried rock vanishes at the 5 AM day change.

<img src="docs/img/rocks-dig.gif" alt="Digging a rock up with the shovel" width="270"> <img src="docs/img/rocks-plant.gif" alt="Planting the rock from the pockets" width="270">

<img src="docs/img/rocks-pockets.png" alt="The Rock item in the pockets, with Plant" width="540">

Download: `movable-rocks.zip` (Peanuts, Switch) or `movable-rocks-emulators.zip` (Ryujinx, Eden and friends). The
optional `movable-rocks-tables.zip` holds its table edits for the ACNH Mod Manager. [Read more](movable-rocks/).

## Memory fix

Bigger mods like Jubbsticks' Additions can crash the game at the title because the game's own draw heap is too small.
This grows it. It does nothing on its own, so add it next to the mods that need it.

Download: `acnh-memory-fix-peanuts.zip`. [Read more](memory-fix/).

## Install

Get the zips from [Releases](https://github.com/catmona/acnh-mods/releases). Each mod's own page has the full steps.

| Platform | Outfit swap | Movable rocks | Memory fix |
| --- | --- | --- | --- |
| **Peanuts Native (Android)** | Add `outfit-swap.zip` as a mod for ACNH. | Add `movable-rocks.zip` as a mod for ACNH. Peanuts rebuilds the game's code once. | Add `acnh-memory-fix-peanuts.zip` as a mod for ACNH. |
| **Switch (Atmosphere)** | Unzip `outfit-swap.zip` to the root of your SD card. | Unzip `movable-rocks.zip` to the root of your SD card. | Unzip `acnh-memory-fix-peanuts.zip` to the root of your SD card. |
| **Ryujinx** | Right-click the game, Open Mods Directory, unzip `outfit-swap-emulators.zip` there. Clear the PPTC cache if the mod doesn't start. | Right-click the game, Open Mods Directory, unzip `movable-rocks-emulators.zip` there. Clear the PPTC cache once. | No emulator zip yet. |
| **Eden, Citron, yuzu and the like** | Right-click the game, Open Mod Data Location, unzip `outfit-swap-emulators.zip` there. Tick it under Add-Ons. | Right-click the game, Open Mod Data Location, unzip `movable-rocks-emulators.zip` there. Tick it under Add-Ons. | No emulator zip yet. |

On Peanuts, long-press ACNH, then go to **Mods & Cheats > Add > A file** and pick the zip. Any code patch makes Peanuts
build a modded variant of the game, which takes a few minutes the first time.

The three mods use different exefs slots (`subsdk7` for outfit swap, `subsdk8` for movable rocks), so they work next to
each other and next to QoL Enhancements.

**What was tested:** only Peanuts Native, on an AYN Thor. The Switch and emulator steps follow how Atmosphere and the
emulators load mods: I read the mod loaders of Atmosphere, Ryujinx, Eden and Citron and they take both the patch
format and the extra code module these mods use. yuzu and Sudachi share that loader code, but I couldn't read their
own copies. I haven't run any of them on a Switch or in an emulator, so if one doesn't work for you, please open an
issue.

## Peanuts ports

Other people's mods, ported to run on Peanuts Native:

- [QoL Enhancements for Peanuts](https://github.com/catmona/acnh-qol-peanuts): Arcusaren's QoL Enhancements. Patcher page:
  [catmona.github.io/acnh-qol-peanuts](https://catmona.github.io/acnh-qol-peanuts/)
- [Jubbsticks' Additions for Peanuts](https://github.com/catmona/acnh-jubbsticks-peanuts): a browser patcher for your own
  download. Page: [catmona.github.io/acnh-jubbsticks-peanuts](https://catmona.github.io/acnh-jubbsticks-peanuts/)
- [ACNH RSTB Fixer](https://github.com/catmona/acnh-rstb-fixer): builds one ResourceSizeTable for a whole set of mods.
  Page: [catmona.github.io/acnh-rstb-fixer](https://catmona.github.io/acnh-rstb-fixer/)

## Community and tools

The [ACNH modding wiki](https://acnhmodding.github.io/) is the place to start for ACNH modding: how mods are made,
the file formats, and the tools. Its community's feedback shaped these mods: put what can be data in the game's tables
instead of code, and check the game's code before patching it, so after a game update a mod turns itself off instead
of patching the wrong place (movable rocks and outfit swap do this now).

These mods use or work with the community's tools:

- [ACNH Mod Manager](https://acnhmodding.github.io/tools/mod-manager/) (Rafa): merges table edits from many mods.
  Movable rocks and outfit swap ship their table edits for it.
- [Heaven Tool](https://github.com/acnhmodding/HeavenTool) (Rafa): opens and edits the game's BCSV tables.
- [CRCPedia](https://alexislours.github.io/crcpedia/): the names behind the tables' hashed column names.
- [additions-patches](https://github.com/Rafacasari/additions-patches) (Rafa): its check of each hooked function's
  first words before patching is the model for the update guards in movable rocks and outfit swap.
- [AeonSake.NintendoTools](https://github.com/AeonSake/NintendoTools): outfit swap's msgtool uses it (the Mod
  Manager's library) to add its message labels to the user's own message archives.
- Jubbsticks' Additions (Jubbsticks): its Nook Stop bundles, made by editing the Nook Stop's event flow, showed
  outfit swap which parts of its Nook Stop entry could be data and which must stay code.
- [auto-rstb](https://github.com/Rafacasari/auto-rstb) (Rafa) and Heaven Tool fix the RSTB on Switch and emulators;
  the RSTB Fixer above does it for Peanuts.

Skyline plugins, [nookkit](https://github.com/acnhmodding/nookkit) and Luau mods write game code at run time. Peanuts
blocked that before 0.1.10. Since 0.1.10 it lets modules it recognises as exlaunch hook modules do it. These mods stay
a subsdk module plus an IPS patch: one build that runs on every Peanuts version, Switch and emulators.

Fan-made, not affiliated with Nintendo.

## License

GPL-2.0. See [LICENSE](LICENSE).
