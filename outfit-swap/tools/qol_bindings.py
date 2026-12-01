"""List the main words QoL Enhancements (subsdk6) checks at run time, so outfit-swap's hooks stay clear of them.

Usage: qol_bindings.py <QoL subsdk6, decompressed image> <decompressed main> > qol_bindings.tsv

QoL's port keeps a table of native bindings: entries of 0x28 bytes {u64 main offset, 5 expected instruction words,
pad, char* name}. It reads the 5 words at start and turns the feature off on any mismatch ("instruction mismatch at
main+0x...") - this happened when outfit-swap's probe hooked RequestAction (main+0x2272704) and ChangeState
(main+0x3dbb160). The name pointers are R_AARCH64_RELATIVE relocations, so entries are found through the relocation
whose addend is a dotted name string; an entry counts when its words match the user's main."""
import sys, struct

R_RELATIVE = 0x403


def bindings(sub, main):
    out = {}
    i = 0
    while True:
        i = sub.find(struct.pack('<Q', R_RELATIVE), i + 1)
        if i < 0: break
        if (i - 8) % 8: continue
        where, add = struct.unpack_from('<Q', sub, i - 8)[0], struct.unpack_from('<q', sub, i + 8)[0]
        if not (0 <= add < len(sub) and 0x20 <= where < len(sub)): continue
        name = sub[add:sub.find(b'\0', add)]
        if not name or b'.' not in name or not all(32 <= c < 127 for c in name): continue
        off = struct.unpack_from('<Q', sub, where - 0x20)[0]
        if not 0x1000 <= off < len(main): continue
        if sub[where - 0x18:where - 0x4] == main[off:off + 0x14]:
            out[off] = name.decode()
    return out


def main():
    sub, img = (open(p, 'rb').read() for p in sys.argv[1:3])
    print("# QoL Enhancements (subsdk6) run-time bindings: main offset, words checked, name")
    for off, name in sorted(bindings(sub, img).items()):
        print(f'main+{off:x}\t5\t{name}')


if __name__ == '__main__':
    main()
