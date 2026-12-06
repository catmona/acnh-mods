"""PC check of the fast pickup edit, no device: py tools/selftest.py <vanilla 3.0.3 CharaCommon.root.asb>

For every rate --rate can take, builds the edit in memory and checks:
  1. the file keeps its size, and only the planned bytes differ;
  2. every node this reader can walk links the same nodes as before, except the edited pickup animations;
  3. each edited pickup animation links its own Event node (the same one as before) and one FrameController whose rate
     is --rate, start 0, end -1, loop mode 0, with no connections of its own; Generic_Putaway's FrameController has
     the putaway rate and still plays frames 0-7;
  4. no slot the edit reads (the event and FrameController indexes) is an enum relocation target or an edited byte;
  5. the FrameController it borrows and every other FrameController keep their bytes;
  6. the build refuses an already-edited file and a file of another ASB version, and --check tells the two apart.
Prints one line per check and "selftest: N/N passed".
"""
import os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build
from asb407 import Asb, AsbError, BLOCK_AT, T_EVENT, T_FRAMECTL, T_SKEL

passed, total = 0, 0


def ok(cond, what):
    global passed, total
    total += 1
    passed += bool(cond)
    print(('PASS ' if cond else 'FAIL ') + what)


def one(data, rate, putaway):
    old = Asb(data)
    edits, info = build.plan(old, rate, putaway)
    new = build.apply(data, edits)
    planned = set()
    for ad, d in edits:
        planned.update(range(ad, ad + len(d)))
    diff = {k for k in range(len(data)) if data[k] != new[k]}
    ok(len(new) == len(data) and diff <= planned, f'rate {rate}: size kept, {len(diff)} bytes differ, all planned')
    a = Asb(new)
    picks = {i for i, *_ in info['picks']}
    moved = [i for i, (t, _) in enumerate(old.nodes) if t in BLOCK_AT and i not in picks and old.links(i) != a.links(i)]
    ok(not moved, f'rate {rate}: {sum(t in BLOCK_AT for t, _ in old.nodes) - len(picks)} other nodes link as before')
    good = True
    for i, nm, ev, slot in info['picks']:
        before, after = old.links(i), a.links(i)
        fc = after.get(7, [None])[0]
        f = a.fc_fields(fc) if fc is not None else None
        good &= after.get(6) == before.get(6) == [ev] and a.nodes[ev][0] == T_EVENT and f is not None \
            and abs(f[0] - rate) < 1e-3 and f[1:4] == (0.0, -1.0, 0) and not any(a.block(fc)[0])
    for f in info['put_fcs']:
        ff = a.fc_fields(f)
        good &= abs(ff[0] - putaway) < 1e-3 and ff[1:4] == (0.0, 7.0, 2)
    ok(good, f'rate {rate}: {len(picks)} pickup animations link their event and a rate-{rate} FrameController; '
             f'putaway at {putaway}, frames 0-7')
    slots = [s for *_, s in info['picks']] + [info['fc_slot']]
    ok(all(s not in a.enum_addrs and not planned & set(range(s, s + 4)) for s in slots),
       f'rate {rate}: {len(set(slots))} borrowed slots are constant and untouched')
    fcs_same = all(old.b[b:b + 0x5C] == a.b[b:b + 0x5C] for i, (t, b) in enumerate(old.nodes)
                   if t == T_FRAMECTL and i not in info['put_fcs'])
    ok(fcs_same, f'rate {rate}: every other FrameController (incl. borrowed {info["fc"]}) unchanged')
    return new


def main():
    data = open(sys.argv[1], 'rb').read()
    a = Asb(data)
    rates = sorted(r for r in build.neutral_fcs(a) if r > 1.0)
    ok(2.0 in rates, f'rates above 1.0 on offer: {rates}')
    new = None
    for r in rates:
        n = one(data, r, r)
        if r == 2.0:
            new = n
    try:
        build.plan(Asb(new), 2.0, 2.0)
        ok(False, 'an edited file is refused')
    except AsbError as e:
        ok('expected one event and no FrameController' in str(e) or 'not a literal rate 1.0' in str(e),
           f'an edited file is refused ({e})')
    try:
        Asb(data[:4] + struct.pack('<I', 0x417) + data[8:])
        ok(False, 'another ASB version is refused')
    except AsbError:
        ok(True, 'another ASB version is refused')
    v, e = build.check(data), build.check(new)
    ok(all(r is None for nm, _, r in v.values() if nm != build.PUTAWAY_ANIM)
       and all(r == 2.0 for _, _, r in e.values()), '--check: vanilla has no pickup rate, the edit has 2.0 on all')
    print(f'selftest: {passed}/{total} passed')
    sys.exit(passed != total)


if __name__ == '__main__':
    main()
