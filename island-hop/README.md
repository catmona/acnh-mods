# Island hop

A mod for ACNH 3.0.3: on a Nook Miles mystery island, Wilbur can fly you straight to another mystery island, so you
don't have to go home and back through the airport between tours.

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
- **A new island each hop,** with its own visiting villager. Everything else on a mystery island works as in the
  game: if you faint, you wake up on the same island with your holes and dropped items still there.
- **Going home works as before:** "I'm ready to go home." is unchanged, and so is everything you carry.
- **Text:** the new lines are in English, in every language version of the game. "Never mind." keeps each
  language's own words.

## Download and install

Get the zips from [Releases](https://github.com/catmona/acnh-mods/releases?q=island-hop). They're built from ACNH
3.0.3 with no other mods.

| Platform | Steps |
| --- | --- |
| **Peanuts Native (Android)** | Long-press ACNH, **Mods & Cheats > Add > A file**, pick `island-hop.zip`. Move it above any mod that ships the same files (below). Peanuts rebuilds the game's code once (a few minutes); after updating the mod, press **Rebuild with mods**. |
| **Switch (Atmosphere)** | Unzip `island-hop.zip` to the root of your SD card. |
| **Ryujinx** | Right-click the game, Open Mods Directory, unzip `island-hop-emulators.zip` there. Clear the PPTC cache once. |
| **Eden, Citron, yuzu and the like** | Right-click the game, Open Mod Data Location, unzip `island-hop-emulators.zip` there. Tick it under Add-Ons. |

**Other mods with the same files.** The game takes each whole file from one mod: the first in the list that has
it. Island hop ships `EventFlow/SNPC_doc_50_MysteryTour.bfevfl`, all 14 `Message/TalkSNpc_<language>.sarc.zs` and a
size table. Its code part is a patch of its own (`exefs_patches/island-hop/`), so it adds to other code mods instead of
replacing them; it shares no code address with QoL Enhancements, outfit swap, movable rocks, the memory fix or
Peanuts' own 30 and 60 fps rewrites (a static check; the addresses are below).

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
- Output: `<out dir>/romfs/`, `<out dir>/<build id>.ips` (the code part), `<out dir>/island-hop.zip` (Atmosphere
  layout, also for Peanuts) and `<out dir>/island-hop-emulators.zip`.
- Needs Python 3 with `zstandard`, and the .NET 8 SDK: the message archives are written by the outfit swap's
  `msgtool` (in `outfit-swap/tools/msgtool`, built each run), the library the ACNH Mod Manager uses.

The patcher checks that the flow is the 3.0.3 one it expects and stops if it isn't. The code patch is named after the
3.0.3 build id, so the game ignores it on any other version.

To check the code part without a device (needs Python with `unicorn` and `capstone`, `keystone` optional):

```powershell
py island-hop/tools/selftest.py <decompressed 3.0.3 main>
```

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
| `exefs_patches/island-hop/ff1d1c05670db6021c85b624a710b963.ips` | The code part (below): 3 words of `main` become branches of our own (`0x1264cd4`, `0x121df44`, `0x11028dc`), 40 instructions of our own go in 14 of the 12-byte zero gaps between functions inside `main`'s code (`0x1101734-0x12671a0`, listed in `patch.py`), and it keeps 17 bytes of state in unused data (`0x5a05e00-0x5a05e10`). |

## How it works

Wilbur's flow already ends the trip with `EventFlowActionSystemRequestChangeStage` to `cFromOutlierToHomeland`. The
new branch copies the end of Orville's tour flow (`SNPC_dod_01_Airport_NormalSeq`, entry `MysteryTour`): check
for item 5851 (Nook Miles Ticket), delete one, add 1 to `cPlayer:GotoMysteryTour` and set
`cPlayer:EnableGotoRareMysteryTour` at 5, `EventFlowActionSelectMysteryTour` with type 0, the take-off sound and
camera, then the same stage change with `TargetStage` `cMysteryTourIsland`.

**Why there's a code part.** The game keeps the island you're on whenever one mystery island scene follows another:
that's how it reloads the same island after you faint. A hop is also mystery island to mystery island, so the flow
alone lands you back on the same island (it did in testing), even though Wilbur's `SelectMysteryTour` has already
picked a new tour. The code part tells the two cases apart:

- When the game builds a mystery island, it notes which tour it built: the tour's date and id, which only
  `SelectMysteryTour` writes.
- When a mystery island scene ends on the way to another one, the island is let go only if the tour is no longer the
  one it was built from, which happens only after a hop. The next scene then builds the new island, and the
  villager pick, which the game skips on a same-island reload, runs once for it.
- Everything else (fainting, going home, Kapp'n's boat, May Day) runs the game's own code unchanged.

`tools/selftest.py` runs the game's own release, build call and villager test in unicorn with and without the
patch, over a whole trip: hop, faint, home and back, May Day, Kapp'n. Only a hop may act differently, and every
instruction of the code part has to run at least once. It also checks that each gap is zero padding inside `main`'s
code segment, right after a `ret` or `b`.

**Where the code goes.** The code sits in the small zero gaps the compiler leaves between functions, 12 bytes each,
chained by branches, and only in gaps nothing in the game branches to. They are clear of the words Peanuts' 30 and
60 fps rewrites change and of QoL Enhancements, outfit swap, movable rocks, the memory fix and fish sight. Version 1.0
put it in the zero bytes after the end of `main`'s code segment instead. Peanuts writes the patched `main` back one
segment at a time and leaves those bytes out, so on Peanuts the first island build of a tour jumped into nothing and
the game crashed as a tour started. 1.1 keeps every byte inside the code segment.

`tools/evfl.py` reads BFEVFL files and prints them as text (`py island-hop/tools/evfl.py <file>`); its dictionary
builder rebuilds all 1,112 dictionaries in the 24 Wilbur and Orville flows byte for byte, and the patcher's
relocation-table writer rebuilds those 24 files' tables byte for byte.

## Tested

Peanuts Native 0.1.10 on an AYN Thor, ACNH 3.0.3, English (US), Dec 5, 2026, with island hop second in the mod
order (above Jubbsticks' Additions) and its size-table entries raised in the first size-table mod:

- Started with 2 Nook Miles Tickets. A tour from Orville's counter took 1 (2 to 1).
- On the island Wilbur's menu showed all four choices, and B put the cursor on "Never mind.".
- "Another island!", "Let's go!": Wilbur took the second ticket (1 to 0) and flew to a mystery island with the
  normal take-off and arrival.
- On that island, "Another island!" with no ticket gave the "Negative, civilian" line and the player stayed.
- "I'm ready to go home." flew home to the airport as before.
- 0 crash lines in the log for the whole run.

That run had only the flow, and the hop landed on the same island again, which is how the code part came about.
A first code patch freed the island on every mystery-to-mystery reload; it hopped to a new island but would also
have reset the island after a faint, so it was replaced by the current code. Those Dec 5 hops to new islands ran
on that first patch: the current one was copied to the Thor after the last rebuild that day, so it first ran on Dec
6, and with 1.0's layout a tour crashed as it started (above, under How it works).

Version 1.1, on the Thor (Dec 6, 2026, Peanuts Native 0.1.10, the owner's full mod set, island hop's code part
at order 11 of 15), after Rebuild with mods: the island loaded, an Orville tour landed on a mystery island (the
step that crashed with 1.0), a hop with Wilbur landed on a different island, and "I'm ready to go home." flew home
to the airport. 0 crash lines in the log for the whole run.

The run used a patcher build on top of Jubbsticks' Additions' message archives. The release zips have the same
flow file, byte for byte, with the message archives built from the game's own. Not tested: the release zips
themselves, other languages, a Switch (Atmosphere), emulators, and `--free`. Fainting with the code part was
checked only in the selftest, not on a device.
