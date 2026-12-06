# Island hop

A data mod for ACNH 3.0.3: on a Nook Miles mystery island, Wilbur can fly you straight to another mystery island,
so you don't have to go home and back through the airport between tours.

> [!NOTE]
> **How this was made:** Claude (Anthropic's AI, through Claude Code) wrote the patcher, its flow reader and the
> docs. I decided what to build and tested it on my AYN Thor, but I haven't reviewed the code line by line, so
> assume any part of it may be AI-written.

- **Talk to Wilbur** on a mystery island. His menu gets a new choice, **Another island!**, between "I need tools."
  and "Never mind.".
- **It costs a Nook Miles Ticket,** like a tour from the airport. With a ticket, Wilbur asks once more; say "Let's
  go!" and he takes the ticket and flies you to a new mystery island. Without one he says so and you stay. Build
  with `--free` (below) to hop without tickets.
- **Like Orville's flight:** each hop counts as a tour, so the count that unlocks rarer islands keeps going up, the
  same as when you leave from the airport. Orville saves the game before a tour; Wilbur doesn't on an island, as
  the game doesn't save while you're on a tour.
- **Going home works as before:** "I'm ready to go home." is unchanged, and so is everything you carry.
- **Text:** the new lines are in English, in every language version of the game. "Never mind." keeps each
  language's own words.

## Download and install

Get the zips from [Releases](https://github.com/catmona/acnh-mods/releases?q=island-hop). They're built from ACNH
3.0.3 with no other mods.

| Platform | Steps |
| --- | --- |
| **Peanuts Native (Android)** | Long-press ACNH, **Mods & Cheats > Add > A file**, pick `island-hop.zip`. Move it above any mod that ships the same files (below). |
| **Switch (Atmosphere)** | Unzip `island-hop.zip` to the root of your SD card. |
| **Ryujinx** | Right-click the game, Open Mods Directory, unzip `island-hop-emulators.zip` there. |
| **Eden, Citron, yuzu and the like** | Right-click the game, Open Mod Data Location, unzip `island-hop-emulators.zip` there. Tick it under Add-Ons. |

**Other mods with the same files.** The game takes each whole file from one mod: the first in the list that has
it. Island hop ships `EventFlow/SNPC_doc_50_MysteryTour.bfevfl`, all 14 `Message/TalkSNpc_<language>.sarc.zs` and a
size table.

- If another mod ships `TalkSNpc` archives (Jubbsticks' Additions does), don't use the zip: build island hop from
  your own files with the patcher below, so both mods' text ends up in one file.
- The size table: Peanuts and Atmosphere use only one. The zip's is ACNH 3.0.3's own with island hop's 15
  entries raised. If you already use a size table for other mods, keep yours and add island hop to it with the
  [ACNH RSTB Fixer](https://catmona.github.io/acnh-rstb-fixer/), or build with the patcher and `--mods`.

## Build it yourself

No game files are in this repo. The patcher reads your own ACNH 3.0.3 files and writes the mod.

```powershell
py island-hop/tools/patch.py <romfs> <out dir> [--mods <mod romfs> ...] [--free]
```

- `<romfs>`: the romfs of your own 3.0.3 dump (the folder that holds `EventFlow/`, `Message/` and `System/`).
- `--mods`: the romfs folders of your other mods, in load order, first one first. For each file the patcher uses the
  first mod that has it, so your other mods' changes stay in. The files it reads are
  `EventFlow/SNPC_doc_50_MysteryTour.bfevfl`, every `Message/TalkSNpc_<language>.sarc.zs` and
  `System/Resource/ResourceSizeTable.srsizetable`.
- `--free`: Wilbur flies you without taking a ticket.
- Output: `<out dir>/romfs/`, `<out dir>/island-hop.zip` (Atmosphere layout, also for Peanuts) and
  `<out dir>/island-hop-emulators.zip`.
- Needs Python 3 with `zstandard`, and the .NET 8 SDK: the message archives are written by the outfit swap's
  `msgtool` (in `outfit-swap/tools/msgtool`, built each run), the library the ACNH Mod Manager uses.

The patcher checks that the flow is the 3.0.3 one it expects and stops if it isn't.

Install your build the same way as the zip above, and put it above the mods you passed with `--mods`: it holds
their text and size table plus island hop's, so it has to win for those files.

### Size table

The flow grows from 12,184 to 18,104 bytes and the message archives change size, so their size-table entries
must fit, or the game can fail to load them. The patcher raises them (only upward) in the table it was given,
the first one in `--mods` or your dump's own. Build from your own dump's table rather than one from another game
version; if you use a prebuilt table such as the Universal RSTB, pass it with `--mods` so its entries get raised.
If you later rebuild your size table for other mods (RSTB Fixer, the Mod Manager), include island hop's files.

The message archives are written with the alignments the ACNH Mod Manager uses for each file type; archives saved
with wrong alignments are a known cause of crashes.

## Files it changes

| File | Change |
|---|---|
| `EventFlow/SNPC_doc_50_MysteryTour.bfevfl` | Wilbur's choice becomes a four-way choice; 14 new events (12 with `--free`) after the original ones. Every original byte stays where it was; the new data and a new relocation table are appended. |
| `Message/TalkSNpc_<language>.sarc.zs` | `doc/SP_doc_51_MysteryTour.msbt`: choice `002_c` becomes "Another island!", "Never mind." moves to `002_d` (each language's own text), the prompt `002` gets the four-choice attribute (copied from Wilbur's four-choice prompt `042`; its text stays), and the new lines `031`, `031_a`, `031_b`, `032` and `033`. |
| `System/Resource/ResourceSizeTable.srsizetable` | The entries of the files above raised to fit (never lowered). |

## How it works

Wilbur's flow already ends the trip with `EventFlowActionSystemRequestChangeStage` to `cFromOutlierToHomeland`. The
new branch copies the end of Orville's tour flow (`SNPC_dod_01_Airport_NormalSeq`, entry `MysteryTour`): check
for item 5851 (Nook Miles Ticket), delete one, add 1 to `cPlayer:GotoMysteryTour` and set
`cPlayer:EnableGotoRareMysteryTour` at 5, `EventFlowActionSelectMysteryTour` with type 0, the take-off sound and
camera, then the same stage change with `TargetStage` `cMysteryTourIsland`.

`tools/evfl.py` reads BFEVFL files and prints them as text (`py island-hop/tools/evfl.py <file>`); its dictionary
builder rebuilds all 1,112 dictionaries in the 24 Wilbur and Orville flows byte for byte, and the patcher's
relocation-table writer rebuilds those 24 files' tables byte for byte.

## Tested

Peanuts Native 0.1.10 on an AYN Thor, ACNH 3.0.3, English (US), Dec 5, 2026, with island hop second in the mod
order (above Jubbsticks' Additions) and its size-table entries raised in the first size-table mod:

- Started with 2 Nook Miles Tickets. A tour from Orville's counter took 1 (2 to 1).
- On the island Wilbur's menu showed all four choices, and B put the cursor on "Never mind.".
- "Another island!", "Let's go!": Wilbur took the second ticket (1 to 0) and flew to a new mystery island with the
  normal take-off and arrival.
- On that island, "Another island!" with no ticket gave the "Negative, civilian" line and the player stayed.
- "I'm ready to go home." flew home to the airport as before.
- 0 crash lines in the log for the whole run.

Not checked: whether the second island had a different layout. The map app doesn't open on mystery islands, so
the two islands weren't compared. The island is picked by the same action Orville's tour uses.

The run used a patcher build on top of Jubbsticks' Additions' message archives. The release zips have the same
flow file, byte for byte, with the message archives built from the game's own. Not tested: the release zips
themselves, other languages, a Switch (Atmosphere), emulators, and `--free`.
