# ACNH mods

Mods for Animal Crossing: New Horizons 3.0.3, made to run on Peanuts Native (Android) and on a modded Switch
(Atmosphere).

| Mod | What it does |
| --- | --- |
| [Memory fix](memory-fix/) | Grows a fixed draw heap so bigger mods (Jubbsticks' Additions) stop crashing at the title. |
| Outfit swap | Put the wet suit on and take it off without the pockets, unlocked with Nook Miles. In progress. |
| Movable rocks | Dig up a rock and replant it elsewhere, like a tree. In progress. |

Downloads are in [Releases](https://github.com/catmona/acnh-mods/releases). This repo holds no game code or game files.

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
of patching the wrong place.

These mods use or work with the community's tools:

- [ACNH Mod Manager](https://acnhmodding.github.io/tools/mod-manager/) (Rafa): merges table edits from many mods.
  Movable rocks ships its table edits for it.
- [Heaven Tool](https://github.com/acnhmodding/HeavenTool) (Rafa): opens and edits the game's BCSV tables.
- [CRCPedia](https://alexislours.github.io/crcpedia/): the names behind the tables' hashed column names.
- [additions-patches](https://github.com/Rafacasari/additions-patches) (Rafa): its check of each hooked function's
  first words before patching is the model for movable rocks' update guard.
- [auto-rstb](https://github.com/Rafacasari/auto-rstb) (Rafa) and Heaven Tool fix the RSTB on Switch and emulators;
  the RSTB Fixer above does it for Peanuts.

Skyline plugins, [nookkit](https://github.com/acnhmodding/nookkit) and Luau mods write game code at run time, which
Peanuts blocks, so these mods stay a subsdk module plus an IPS patch: one build that runs on Peanuts, Switch and
emulators.

## License

GPL-2.0. See [LICENSE](LICENSE).
