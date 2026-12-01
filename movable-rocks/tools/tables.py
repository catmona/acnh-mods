"""Applies movable-rocks' table edits to the user's own ACNH 3.0.3 tables (the release zips carry the results; git
carries only this script, no game files).

    py tools/tables.py <romfs dir> <out dir>    reads <romfs>/Bcsv/{FgMainParam,ItemParam}.bcsv, writes the edited
                                                copies to <out>/Bcsv/ and prints what changed
    py tools/tables.py --check <romfs dir>      says whether those tables already hold the edits

The edits (the module makes the same ones in memory when the loaded tables lack them, e.g. when another mod's
ItemParam.bcsv wins over ours):
  FgMainParam.bcsv  DigItem (0xf4678f13) = 14136 on the five rock rows (UniqueID 0xeb12-0xeb16, StoneA-E): a dug-up
                    rock gives the rock item, GardenEditStone.
  ItemParam.bcsv    ItemMenu (0x348d7b06) of the rock items (14136, 1142, 1144, 1146, 1147) = the stone's (2502), so
                    the pocket shows the stone's picture instead of the Leaf placeholder.
Cells are found by column hash (names from CRCPedia) and rows by UniqueID, not by fixed offsets, and nothing changes
size, so the RSTB needs no new entry. The ACNH Mod Manager merges these tables with other mods' (it diffs each against
vanilla by UniqueID): https://acnhmodding.github.io/tools/mod-manager/
"""
import os, struct, sys

UNIQUE_ID = 0x54706054
DIG_ITEM = 0xf4678f13
ITEM_MENU = 0x348d7b06
ROCK_FG = (0xeb12, 0xeb13, 0xeb16, 0xeb15, 0xeb14)    # StoneA-E (the module's ROCK_FG)
ROCK_ITEMS = (14136, 1142, 1144, 1146, 1147)         # GardenEditStone, B-E (the module's ROCK_ITEM)
ROCK_DUG = 14136
STONE_ITEM = 2502                                   # DIYStone


class Bcsv:
    """A BCSV table in memory: rows of fixed size, columns as (hash, offset, size). Edits change cells only."""

    def __init__(self, data, name):
        self.b, self.name = bytearray(data), name
        self.n, self.row_len, nf = struct.unpack_from('<IIH', self.b, 0)
        hdr = 0x1c if self.b[0xc:0x10] == b'VSCB' else 0xc
        fields = sorted(struct.unpack_from('<II', self.b, hdr + 8 * i) for i in range(nf))
        by_off = sorted(fields, key=lambda f: f[1])
        ends = [f[1] for f in by_off[1:]] + [self.row_len]
        self.cols = {h: (o, e - o) for (h, o), e in zip(by_off, ends)}
        self.base = hdr + 8 * nf
        if self.base + self.n * self.row_len > len(self.b):
            sys.exit(f'{name}: {self.n} rows of {self.row_len} bytes do not fit in {len(self.b)} bytes')

    def col(self, h, size):
        if h not in self.cols:
            sys.exit(f'{self.name}: no column {h:#010x}')
        o, s = self.cols[h]
        if s < size:
            sys.exit(f'{self.name}: column {h:#010x} is {s} bytes, expected {size}')
        return o

    def rows_by_id(self):
        o = self.col(UNIQUE_ID, 2)
        return {struct.unpack_from('<H', self.b, self.base + r * self.row_len + o)[0]: self.base + r * self.row_len
                for r in range(self.n)}

    def get(self, row, h, fmt):
        return struct.unpack_from(fmt, self.b, row + self.col(h, struct.calcsize(fmt)))[0]

    def put(self, row, h, fmt, v):
        struct.pack_into(fmt, self.b, row + self.col(h, struct.calcsize(fmt)), v)


def need(rows, ids, name):
    missing = [i for i in ids if i not in rows]
    if missing:
        sys.exit(f'{name}: no row for UniqueID {", ".join(hex(i) for i in missing)}')
    return [rows[i] for i in ids]


def edits(fg, ip):
    """[(table, row, column hash, fmt, old, new)] for every cell the mod wants, changed or not."""
    out = []
    for r in need(fg.rows_by_id(), ROCK_FG, fg.name):
        out.append((fg, r, DIG_ITEM, '<H', fg.get(r, DIG_ITEM, '<H'), ROCK_DUG))
    ipr = ip.rows_by_id()
    (stone,) = need(ipr, (STONE_ITEM,), ip.name)
    icon = ip.get(stone, ITEM_MENU, '<I')
    for r in need(ipr, ROCK_ITEMS, ip.name):
        out.append((ip, r, ITEM_MENU, '<I', ip.get(r, ITEM_MENU, '<I'), icon))
    return out


def load(romfs):
    t = {}
    for name in ('FgMainParam', 'ItemParam'):
        p = os.path.join(romfs, 'Bcsv', name + '.bcsv')
        if not os.path.isfile(p):
            sys.exit(f'{p}: not found (point at the romfs folder of a 3.0.3 dump, the one holding Bcsv/)')
        t[name] = Bcsv(open(p, 'rb').read(), name + '.bcsv')
    return t['FgMainParam'], t['ItemParam']


def apply(romfs):
    """{'Bcsv/FgMainParam.bcsv': bytes, 'Bcsv/ItemParam.bcsv': bytes} with the edits made, and a report line."""
    fg, ip = load(romfs)
    sizes = (len(fg.b), len(ip.b))
    changed = 0
    for t, r, h, fmt, old, new in edits(fg, ip):
        if old != new:
            t.put(r, h, fmt, new)
            changed += 1
    assert (len(fg.b), len(ip.b)) == sizes
    return ({'Bcsv/FgMainParam.bcsv': bytes(fg.b), 'Bcsv/ItemParam.bcsv': bytes(ip.b)},
            f'tables: {changed} of {len(ROCK_FG) + len(ROCK_ITEMS)} cells changed (DigItem on {len(ROCK_FG)} rock rows, '
            f'ItemMenu on {len(ROCK_ITEMS)} rock items)')


def main():
    a = sys.argv[1:]
    if len(a) == 2 and a[0] == '--check':
        fg, ip = load(a[1])
        todo = [(t.name, h, old, new) for t, r, h, fmt, old, new in edits(fg, ip) if old != new]
        print('edits present' if not todo else f'{len(todo)} cells still to edit: ' +
              ', '.join(f'{n} {h:#x} {o:#x}->{v:#x}' for n, h, o, v in todo))
        return
    if len(a) != 2:
        sys.exit(__doc__)
    files, line = apply(a[0])
    for rel, data in files.items():
        p = os.path.join(a[1], *rel.split('/'))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, 'wb').write(data)
    print(line)


if __name__ == '__main__':
    main()
