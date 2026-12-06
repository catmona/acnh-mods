# ACNH mods

Small mods for Animal Crossing: New Horizons, made to run on Peanuts Native (Android) and on a modded Switch
(Atmosphere), and written to also load on Ryujinx and the yuzu-family emulators.

They are for **ACNH 3.0.3 only** (main build `ff1d1c05670db6021c85b624a710b963`). On any other version the code mods do nothing; fast pickup and fish sight hold 3.0.3 game files, so leave
them off on other versions.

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

## Island hop

On a Nook Miles mystery island, Wilbur can fly you straight to another one: his menu gets **Another island!**, and
for one Nook Miles Ticket you're off to a new island without going home first. Without a ticket he says so and you
stay. Going home works as before, and so does fainting: you wake up on the same island.

Download: `island-hop.zip` (Peanuts, Switch) or `island-hop-emulators.zip` (Ryujinx, Eden and friends). If another
mod of yours changes villager or NPC talk text (Jubbsticks' Additions does), build it from your own files with its
patcher instead. [Read more](island-hop/).

## Fast pickup

Picking things up off the ground is faster: the bend-down and put-away animations play at twice their speed, so a
pickup takes 0.91 s instead of 1.27 s. QoL Enhancements' hold Y still picks up item after item, each one faster. It is
a data-only mod (no code), so it works next to any code mod and Peanuts needs no rebuild for it.

<img src="docs/img/fast-pickup.gif" alt="The same pickup without the mod (1.27 s) and with it (0.91 s)" width="540">

Download: `fast-pickup.zip` (Peanuts, Switch) or `fast-pickup-emulators.zip` (Ryujinx, Eden and friends).
[Read more](fast-pickup/).

## Fish sight

Fish notice your bobber from every side, so a cast that lands a little behind a fish still draws it in, and every
fish, rare ones included, notices it from as far as the keenest fish do. Landing a catch, running or noise no longer
sends the fish around you fleeing.

Download: `fish-sight.zip` (Peanuts, Switch) or `fish-sight-emulators.zip` (Ryujinx, Eden and friends). If you use
ACNH Combined or a mod that adds villagers, build it from that mod's files with its build tool instead.
[Read more](fish-sight/).

## Memory fix

Bigger mods like Jubbsticks' Additions can crash the game, at the title or when you enter a building, because the
game's own draw heap is too small. This grows it. It does nothing on its own, so add it next to the mods that need it.

Download: `acnh-memory-fix-peanuts.zip`. [Read more](memory-fix/).

## Install

Get the zips from [Releases](https://github.com/catmona/acnh-mods/releases). Each mod's own page has the full steps.

| Platform | Outfit swap | Movable rocks | Island hop | Fast pickup | Fish sight | Memory fix |
| --- | --- | --- | --- | --- | --- | --- |
| **Peanuts Native (Android)** | Add `outfit-swap.zip` as a mod for ACNH. | Add `movable-rocks.zip` as a mod for ACNH. Peanuts rebuilds the game's code once. | Add `island-hop.zip` as a mod for ACNH, above any mod with the same files. Peanuts rebuilds the game's code once. | Add `fast-pickup.zip` as a mod for ACNH. No rebuild. | Add `fish-sight.zip` as a mod for ACNH. Peanuts rebuilds the game's code once. | Add `acnh-memory-fix-peanuts.zip` as a mod for ACNH. |
| **Switch (Atmosphere)** | Unzip `outfit-swap.zip` to the root of your SD card. | Unzip `movable-rocks.zip` to the root of your SD card. | Unzip `island-hop.zip` to the root of your SD card. | Unzip `fast-pickup.zip` to the root of your SD card. | Unzip `fish-sight.zip` to the root of your SD card. | Unzip `acnh-memory-fix-peanuts.zip` to the root of your SD card. |
| **Ryujinx** | Right-click the game, Open Mods Directory, unzip `outfit-swap-emulators.zip` there. Clear the PPTC cache if the mod doesn't start. | Right-click the game, Open Mods Directory, unzip `movable-rocks-emulators.zip` there. Clear the PPTC cache once. | Right-click the game, Open Mods Directory, unzip `island-hop-emulators.zip` there. Clear the PPTC cache once. | Right-click the game, Open Mods Directory, unzip `fast-pickup-emulators.zip` there. | Right-click the game, Open Mods Directory, unzip `fish-sight-emulators.zip` there. Clear the PPTC cache once. | No emulator zip yet. |
| **Eden, Citron, yuzu and the like** | Right-click the game, Open Mod Data Location, unzip `outfit-swap-emulators.zip` there. Tick it under Add-Ons. | Right-click the game, Open Mod Data Location, unzip `movable-rocks-emulators.zip` there. Tick it under Add-Ons. | Right-click the game, Open Mod Data Location, unzip `island-hop-emulators.zip` there. Tick it under Add-Ons. | Right-click the game, Open Mod Data Location, unzip `fast-pickup-emulators.zip` there. Tick it under Add-Ons. | Right-click the game, Open Mod Data Location, unzip `fish-sight-emulators.zip` there. Tick it under Add-Ons. | No emulator zip yet. |

On Peanuts, long-press ACNH, then go to **Mods & Cheats > Add > A file** and pick the zip. Any code patch makes Peanuts
build a modded variant of the game, which takes a few minutes the first time. After updating a mod, press **Rebuild with
mods** at the bottom of the Mods page.

All six work next to each other and next to QoL Enhancements: outfit swap uses the exefs slot `subsdk7`, movable rocks
`subsdk8`, QoL Enhancements `subsdk6`, the memory fix and island hop's code part are patches that touch no word
another of these mods uses, island hop's data files are Wilbur's flow, his text and the size table (its page says
which mods share those files), fast pickup is one animation file no other common mod ships, and fish sight's code part is two instructions no other of
these mods touches (its `StaticParam.pack` is shared with ACNH Combined and villager mods; its page says how to
build it from theirs).

**What was tested:** only Peanuts Native, on an AYN Thor (last on 0.1.10, all four together with QoL Enhancements,
Jubbsticks' Additions and ACNH Combined). The Switch and emulator steps follow how Atmosphere and the
emulators load mods: I read the mod loaders of Atmosphere, Ryujinx, Eden and Citron and they take both the patch
format and the extra code module these mods use. yuzu and Sudachi share that loader code, but I couldn't read their
own copies. I haven't run any of them on a Switch or in an emulator, so if one doesn't work for you, please open an
issue.

## Other mods on Peanuts

- [QoL Enhancements](https://gamebanana.com/mods/727637) (Arcusaren): on Peanuts 0.1.10 and newer, add its own **Main
  download (Modded Switch)** as it is. It no longer needs my port, which is
  [archived](https://github.com/catmona/acnh-qol-peanuts).
- [Jubbsticks' Additions for Peanuts](https://github.com/catmona/acnh-jubbsticks-peanuts): a
  [patcher page](https://catmona.github.io/acnh-jubbsticks-peanuts/) that gets your own download ready for Peanuts. It also
  gives you the memory fix and a size table.
- [ACNH RSTB Fixer](https://github.com/catmona/acnh-rstb-fixer): a [page](https://catmona.github.io/acnh-rstb-fixer/) that
  builds one size table (ResourceSizeTable) for a whole set of mods, for Peanuts, Switch and emulators.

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
- [AeonSake.NintendoTools](https://gitlab.com/AeonSake/nintendo-tools): outfit swap's msgtool uses it (the Mod
  Manager's library) to add its message labels to the user's own message archives.
- Jubbsticks' Additions (Jubbsticks): its Nook Stop bundles, made by editing the Nook Stop's event flow, showed
  outfit swap which parts of its Nook Stop entry could be data and which must stay code.
- [auto-rstb](https://github.com/Rafacasari/auto-rstb) (Rafa) and Heaven Tool also fix the RSTB, on Switch and
  emulators. The RSTB Fixer above does it in the browser, for Peanuts too.

Skyline plugins, [nookkit](https://github.com/acnhmodding/nookkit) and Luau mods write game code at run time. Peanuts
blocked that before 0.1.10. Since 0.1.10 it lets modules it recognises as exlaunch hook modules do it. These mods stay
a subsdk module plus an IPS patch: one build that runs on every Peanuts version, Switch and emulators.

Fan-made, not affiliated with Nintendo.

## License

GPL-2.0. See [LICENSE](LICENSE).
