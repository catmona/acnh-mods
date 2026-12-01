"""Applies outfit swap's table and text edits to the user's own ACNH 3.0.3 romfs (the tables zip carries the results;
git carries only this script and msgtool, no game files).

    py tools/tables.py <romfs dir> <out dir>    reads <romfs>/Bcsv/ItemParam.bcsv and <romfs>/Message/{String,Dialog}_*,
                                                writes the edited copies to <out>/ (same paths) and prints what changed
    py tools/tables.py --check <romfs dir>      says whether ItemParam.bcsv already holds the row edit

The edits (the module makes the same ones in memory when the loaded tables lack them, e.g. when Jubbsticks'
ItemParam.bcsv or String_USen wins over ours, or on a game with no table mods at all):
  ItemParam.bcsv      the unused row UniqueID 0x43d (DummyFtr, NotAvailable) becomes a copy of the Tool Ring book's row
                      (0x2590, DummyHowtoBook, MileExchangeOnce): every cell but UniqueID. It is the Nook Stop entry.
  String_<lang>       label DummyHowtoBook_01085 = NOOK_NAME in Item/STR_ItemName_80_Etc.msbt: the game finds an
                      item's name by its kind and 5-digit id.
  Dialog_<lang>       label DT_LABEL = DT_TEXT in DIALOG_Msg.msbt (attributes of the game's label "3021"): the text of
                      the Redeem list's Details popup, which the Details hook routes our row to.
The table's cells are found by column hash (names from CRCPedia) and rows by UniqueID; nothing changes size. The
messages are written by msgtool (AeonSake.NintendoTools, the ACNH Mod Manager's own library, with its SARC alignments),
which also writes <out>/System/Resource/ResourceSizeTable.srsizetable with the grown archives' entries raised. The
Mod Manager builds its own size table, so the tables zip leaves that file out; it is there for a manual install.
Needs: dotnet 8 (msgtool is built on first use).
"""
import os, shutil, struct, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build

UNIQUE_ID = 0x54706054
NOOK_ID, TOOLRING_ID = build.NOOK_ID, build.TOOLRING_ID
RSTB = 'System/Resource/ResourceSizeTable.srsizetable'
MSGTOOL = os.path.join(HERE, 'msgtool')
NAME_LABEL = f'DummyHowtoBook_{NOOK_ID:05d}'
SPEC = [('Message/String_*.sarc.zs', 'Item/STR_ItemName_80_Etc.msbt', NAME_LABEL, build.NOOK_NAME,
         f'DummyHowtoBook_{TOOLRING_ID:05d}'),
        ('Message/Dialog_*.sarc.zs', 'DIALOG_Msg.msbt', build.DT_LABEL, build.DT_TEXT, '3021')]


class Bcsv:
    """A BCSV table in memory: rows of fixed size, columns as (hash, offset, size). Edits change cells only.
    (As movable-rocks/tools/tables.py.)"""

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

    def rows_by_id(self):
        if UNIQUE_ID not in self.cols:
            sys.exit(f'{self.name}: no column {UNIQUE_ID:#010x}')
        o = self.cols[UNIQUE_ID][0]
        return {struct.unpack_from('<H', self.b, self.base + r * self.row_len + o)[0]: self.base + r * self.row_len
                for r in range(self.n)}


def row_edit(ip):
    """[(offset, old bytes, new bytes)] for every cell of row NOOK_ID that differs from the Tool Ring row's."""
    rows = ip.rows_by_id()
    missing = [hex(i) for i in (NOOK_ID, TOOLRING_ID) if i not in rows]
    if missing:
        sys.exit(f'{ip.name}: no row for UniqueID {", ".join(missing)}')
    dst, src = rows[NOOK_ID], rows[TOOLRING_ID]
    out = []
    for h, (o, s) in sorted(ip.cols.items(), key=lambda c: c[1][0]):
        if h == UNIQUE_ID:
            continue
        old, new = bytes(ip.b[dst + o:dst + o + s]), bytes(ip.b[src + o:src + o + s])
        if old != new:
            out.append((dst + o, old, new))
    return out


def load_itemparam(romfs):
    p = os.path.join(romfs, 'Bcsv', 'ItemParam.bcsv')
    if not os.path.isfile(p):
        sys.exit(f'{p}: not found (point at the romfs folder of a 3.0.3 dump, the one holding Bcsv/ and Message/)')
    return Bcsv(open(p, 'rb').read(), 'ItemParam.bcsv')


def msgtool_dll():
    dll = os.path.join(MSGTOOL, 'bin', 'Release', 'net8.0', 'msgtool.dll')
    if not os.path.isfile(dll):
        r = subprocess.run(['dotnet', 'build', '-c', 'Release'], cwd=MSGTOOL, capture_output=True, text=True)
        if r.returncode:
            sys.exit(f'msgtool build failed:\n{r.stdout}{r.stderr}')
    return dll


def apply(romfs):
    """({romfs-relative path: bytes} for ItemParam.bcsv, every String_* and Dialog_* archive and the size table, report
    lines)."""
    ip = load_itemparam(romfs)
    size = len(ip.b)
    todo = row_edit(ip)
    for at, _, new in todo:
        ip.b[at:at + len(new)] = new
    assert len(ip.b) == size and not row_edit(ip)
    files = {'Bcsv/ItemParam.bcsv': bytes(ip.b)}
    lines = [f'ItemParam: row {NOOK_ID:#x} = row {TOOLRING_ID:#x} but its UniqueID ({len(todo)} cells changed)']
    tmp = tempfile.mkdtemp(prefix='outfit-swap-msg-')
    try:
        spec = os.path.join(tmp, 'spec.tsv')
        esc = lambda s: s.replace('\\', '\\\\').replace('\n', '\\n')
        with open(spec, 'w', encoding='utf-8', newline='\n') as f:
            for g, m, label, text, attr in SPEC:
                f.write(f'{g}\t{m}\t{label}\t{esc(text)}\t{attr}\n')
        out = os.path.join(tmp, 'romfs')
        r = subprocess.run(['dotnet', msgtool_dll(), romfs, out, spec], capture_output=True, text=True, encoding='utf-8')
        if r.returncode:
            sys.exit(f'msgtool failed:\n{r.stdout}{r.stderr}')
        lines += [f'size table: {l}' for l in r.stdout.splitlines() if l.strip()]
        for dp, _, fs in os.walk(out):
            for fn in fs:
                p = os.path.join(dp, fn)
                files[os.path.relpath(p, out).replace('\\', '/')] = open(p, 'rb').read()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    n_str = sum(k.startswith('Message/String_') for k in files)
    n_dlg = sum(k.startswith('Message/Dialog_') for k in files)
    lines.append(f'messages: {NAME_LABEL} in {n_str} String archives, {build.DT_LABEL} in {n_dlg} Dialog archives')
    return dict(sorted(files.items())), lines


def main():
    a = sys.argv[1:]
    if len(a) == 2 and a[0] == '--check':
        todo = row_edit(load_itemparam(a[1]))
        print('row edit present' if not todo else f'row {NOOK_ID:#x}: {len(todo)} cells differ from row {TOOLRING_ID:#x}')
        return
    if len(a) != 2:
        sys.exit(__doc__)
    files, lines = apply(a[0])
    for rel, data in files.items():
        p = os.path.join(a[1], *rel.split('/'))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, 'wb').write(data)
    print('\n'.join(lines))


if __name__ == '__main__':
    main()
