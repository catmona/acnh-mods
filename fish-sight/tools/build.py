"""Fish sight: fish notice your bobber from every side and from the keenest fish's distance, and are never startled
into fleeing by a catch, running or noise nearby.

usage: py tools/build.py --fish <FishStatusParam.bcsv> --pack <StaticParam.pack> [--main <decompressed main>]
                         [--out out] [--level 0-4] [--angle DEG] [--radius N] [--no-calm]

Inputs are your own game's files (or, for StaticParam.pack, the copy from the mod that wins it in your list, such as
ACNH Combined); nothing of the game ships with this script. Data edits are in place, so both files keep their size
and the size table needs no change:
- FishStatusParam.bcsv (one row per fish): column SearchRadius (hash 0x7ec9ada7) is an enum whose values are the
  strings "0".."4" stored as CRC32 hashes; 4 is the keenest (junk, piranha, bluegill, frogs), 0 the least
  (coelacanth, sturgeon, whale shark). Every row below --level (default 4) is raised to it.
- StaticParam.pack > Param/Actor/FishFieldActor.byml holds, per level 0-4, the sight distance
  (mNormalLureSearchRadArray[].f32, key 0x41fe020e) and sight angle (mNormalLureSearchAngleArray[].f32, key
  0xf25faf1b). The game compares the angle to the bobber's direction folded to 0-180 degrees either side of where
  the fish faces (main 0x12b6a10), so the angle is a half-angle: vanilla 90 at level 4 is a 180-degree cone, and
  --angle 180 (default) is a full circle. --radius, if given, raises every level's distance to at least N.
- Code part (unless --no-calm): the two-word IPS below; --main checks the words it replaces.

Writes <out>/romfs/ (the two files), <out>/<build id>.ips, <out>/fish-sight.zip (Atmosphere layout: Peanuts Native,
Switch) and <out>/fish-sight-emulators.zip (Ryujinx, yuzu family).
"""
import argparse, os, struct, sys, zipfile, zlib

SEARCH_RADIUS = 0x7ec9ada7
FFA = 'Param/Actor/FishFieldActor.byml'
K_ROOT, K_RAD, K_ANGLE = 0x3fef3ab5, 0x41fe020e, 0xf25faf1b


def load_bcsv(b):
    n, el, nf = struct.unpack_from('<IIH', b, 0)
    hdr = 0x1c if b[0xc:0x10] == b'VSCB' else 0xc
    fields = {struct.unpack_from('<I', b, hdr + i * 8)[0]: struct.unpack_from('<I', b, hdr + i * 8 + 4)[0]
              for i in range(nf)}
    return n, el, hdr + nf * 8, fields


def fish_status(src, level):
    b = bytearray(open(src, 'rb').read()); orig = bytes(b)
    n, el, base, fields = load_bcsv(b)
    if SEARCH_RADIUS not in fields:
        sys.exit('no SearchRadius column: not ACNH FishStatusParam.bcsv')
    off = fields[SEARCH_RADIUS]
    lv = {zlib.crc32(str(i).encode()): i for i in range(5)}
    target = zlib.crc32(str(level).encode())
    before = [0] * 5; raised = 0
    for r in range(n):
        o = base + r * el + off
        v = struct.unpack_from('<I', b, o)[0]
        if v not in lv:
            sys.exit(f'row {r}: SearchRadius {v:#010x} is not 0-4')
        before[lv[v]] += 1
        if lv[v] < level:
            struct.pack_into('<I', b, o, target); raised += 1
    diff = [i for i in range(len(b)) if b[i] != orig[i]]
    assert all(i >= base and off <= (i - base) % el < off + 4 for i in diff), 'changed outside SearchRadius'
    print(f'FishStatusParam: {n} rows; SearchRadius before (levels 0-4): {before}; raised to {level}: {raised}; '
          f'{len(diff)} bytes changed, size {len(b)} (same)')
    return bytes(b)


def sarc_file(p, name):
    """(start, end) of a file's data in an uncompressed SARC."""
    assert p[:4] == b'SARC' and p[6:8] == b'\xff\xfe', 'not a little-endian SARC'
    n = struct.unpack_from('<H', p, 0x1a)[0]; doff = struct.unpack_from('<I', p, 0xc)[0]
    sfnt = 0x20 + n * 16 + 8
    for i in range(n):
        _, attr, s, e = struct.unpack_from('<IIII', p, 0x20 + i * 16)
        no = sfnt + (attr & 0xffffff) * 4
        if p[no:p.index(b'\0', no)].decode() == name:
            return doff + s, doff + e
    sys.exit(f'{name} not in the pack')


def byml_float_array(b, root_key, key):
    """Absolute offsets of the f32 values of root[root_key][key] in a v2+ little-endian BYML."""
    assert b[:2] == b'YB', 'not a little-endian BYML'
    kt, _, root = struct.unpack_from('<III', b, 4)
    nk = struct.unpack_from('<I', b, kt)[0] >> 8
    keys = [b[kt + x:b.index(b'\0', kt + x)].decode() for x in struct.unpack_from(f'<{nk}I', b, kt + 4)]

    def dict_get(o, h):
        assert b[o] == 0xC1
        for i in range(struct.unpack_from('<I', b, o)[0] >> 8):
            e = o + 4 + i * 8
            name = keys[struct.unpack_from('<I', b, e)[0] & 0xffffff]
            if int(name, 16) == h:   # ACNH stores the keys as hex strings of the CRC32 of mName.type
                return b[e + 3], struct.unpack_from('<I', b, e + 4)[0]
        sys.exit(f'key {h:#010x} not found')
    t, o = dict_get(root, root_key); assert t == 0xC1
    t, a = dict_get(o, key); assert t == 0xC0 and b[a] == 0xC0
    n = struct.unpack_from('<I', b, a)[0] >> 8
    types = b[a + 4:a + 4 + n]; assert all(x == 0xD2 for x in types), 'not a float array'
    base = a + 4 + ((n + 3) & ~3)
    return [base + 4 * i for i in range(n)]


def static_param(src, angle, radius):
    p = bytearray(open(src, 'rb').read()); orig = bytes(p)
    s, e = sarc_file(p, FFA)
    sub = bytes(p[s:e])
    rad = [s + o for o in byml_float_array(sub, K_ROOT, K_RAD)]
    ang = [s + o for o in byml_float_array(sub, K_ROOT, K_ANGLE)]
    get = lambda offs: [struct.unpack_from('<f', p, o)[0] for o in offs]
    r0, a0 = get(rad), get(ang)
    for o in ang:
        struct.pack_into('<f', p, o, float(angle))
    if radius is not None:
        for o in rad:
            struct.pack_into('<f', p, o, max(struct.unpack_from('<f', p, o)[0], float(radius)))
    diff = [i for i in range(len(p)) if p[i] != orig[i]]
    allowed = {o + k for o in rad + ang for k in range(4)}
    assert all(i in allowed for i in diff), 'changed outside the two arrays'
    print(f'StaticParam: radius {r0} -> {get(rad)}; angle {a0} -> {get(ang)}; {len(diff)} bytes changed, '
          f'size {len(p)} (same)')
    return bytes(p)


# Code part, "never startled" (main 3.0.3). Each fish runs a scare check every frame (0x12b9da0, fish only; insects
# have their own). Two words of ours change it; nothing of the game ships:
# - 0x12b9fd0: the "alarm meter not full" branch (b.le 0x12ba01c, vanilla 0x5400026d) becomes an unconditional
#   branch to the same place, so a full meter (filled by a catch, running or noise nearby) never makes a fish flee.
#   The skipped block only flees and syncs that flee online.
# - 0x12b9f68: the direct "is a scary player near" test for nibbling and drifting fish (bl 0x88d8b0, vanilla
#   0x97d74e52; 0x88d8b0 has this one caller and writes nothing) becomes mov w0, #0, so those fish don't flee
#   either. Their own bite, lose-interest and swim-off code is elsewhere and unchanged.
# What still scares a fish: you swimming or diving near it (0x12ba1c4).
BUILD_ID = 'ff1d1c05670db6021c85b624a710b963'
CALM = [(0x12b9fd0, 0x5400026d, 0x14000000 | ((0x12ba01c - 0x12b9fd0) // 4)),   # b 0x12ba01c
        (0x12b9f68, 0x97d74e52, 0x52800000)]                                    # mov w0, #0


def calm_ips(main_path):
    img = open(main_path, 'rb').read() if main_path else None
    recs = b''
    for at, vanilla, word in sorted(CALM):
        if img is not None and struct.unpack_from('<I', img, at)[0] != vanilla:
            sys.exit(f'main word at {at:#x} is not {vanilla:#010x}: not vanilla 3.0.3 main')
        print(f'never startled: {at:#x}: {vanilla:#010x} -> {word:#010x}')
        recs += struct.pack('>IH', at + 0x100, 4) + struct.pack('<I', word)
    return b'IPS32' + recs + b'EEOF'


TITLE = '01006F8002326000'


def main():
    p = argparse.ArgumentParser(description=__doc__.split(chr(10))[0])
    p.add_argument('--fish', required=True)
    p.add_argument('--pack', required=True)
    p.add_argument('--main')
    p.add_argument('--out', default='out')
    p.add_argument('--level', type=int, default=4, choices=range(5))
    p.add_argument('--angle', type=float, default=180.0)
    p.add_argument('--radius', type=float)
    p.add_argument('--no-calm', action='store_true')
    a = p.parse_args()
    files = {'Bcsv/FishStatusParam.bcsv': fish_status(a.fish, a.level),
             'Pack/StaticParam.pack': static_param(a.pack, a.angle, a.radius)}
    for rel, data in files.items():
        dst = os.path.join(a.out, 'romfs', rel); os.makedirs(os.path.dirname(dst), exist_ok=True)
        open(dst, 'wb').write(data)
    ips = None if a.no_calm else calm_ips(a.main)
    if ips:
        open(os.path.join(a.out, BUILD_ID + '.ips'), 'wb').write(ips)
    for name, romfs, ips_path in (
            ('fish-sight.zip', f'atmosphere/contents/{TITLE}/romfs/', f'atmosphere/exefs_patches/fish-sight/{BUILD_ID}.ips'),
            ('fish-sight-emulators.zip', 'fish-sight/romfs/', f'fish-sight/exefs/{BUILD_ID}.ips')):
        with zipfile.ZipFile(os.path.join(a.out, name), 'w', zipfile.ZIP_DEFLATED) as z:
            for rel, data in files.items():
                z.writestr(romfs + rel, data)
            if ips:
                z.writestr(ips_path, ips)
    print(f'wrote {a.out}/romfs, ' + (f'{BUILD_ID}.ips, ' if ips else '') + 'fish-sight.zip, fish-sight-emulators.zip')


if __name__ == '__main__':
    main()
