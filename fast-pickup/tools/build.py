"""Fast pickup for ACNH 3.0.3: plays the player's ground pickup animations faster, by data only.

    py tools/build.py --asb <CharaCommon.root.asb> [--out out] [--rate 2.0] [--putaway-rate 2.0]
    py tools/build.py --romfs <romfs folder> ...          (reads <romfs>/AnimationSequence/CharaCommon.root.asb)
    py tools/build.py --check <CharaCommon.root.asb>      (says whether a file holds the edits, changes nothing)
    py tools/build.py --rates --asb <file>                (lists the rates --rate can take)

Input is the vanilla file from your own 3.0.3 dump (sha256 007beec0...331c). Writes, under --out:
  romfs/AnimationSequence/CharaCommon.root.asb   the edited file, same size as vanilla
  fast-pickup.zip            Atmosphere layout (atmosphere/contents/01006F8002326000/romfs/...), also for Peanuts
  fast-pickup-emulators.zip  one mod folder (fast-pickup/romfs/...) for Eden, Citron, Ryujinx

What it edits (README "How it works"): the animation sequence behind the player command PlayerPickup picks, by the
item's IconPickupType, a Sequential of [Pickup or Pickup_Pluck*, Generic_Putaway]. Generic_Putaway already has a
FrameController (rate 1.0, frames 0-7); its rate becomes --putaway-rate. The Pickup and Pickup_Pluck* animations have
none, so each gets one: an existing FrameController node with that rate, start 0, whole animation, no loop override and
no events of its own (the file has no way to add a node without moving everything after it). The connection block of
each such animation gains a category-7 entry. To keep every node body in place, the block's two offsets point at
existing u32 slots holding the event node index and the FrameController node index; the build checks each slot holds
the value, is not rewritten by the game's enum relocation at load, and lies outside every byte it changes.
Every node, string and section stays where it was, and the file keeps its size, so the vanilla size table fits it.
"""
import argparse, hashlib, os, struct, sys, zipfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from asb407 import Asb, AsbError, T_SKEL, T_EVENT, T_FRAMECTL, BLOCK_AT

VANILLA_SHA = '007beec059be4096420a3be2da6a253bc8a2faa122a74e33ec02bbee28d6331c'
REL = 'AnimationSequence/CharaCommon.root.asb'
TITLE = '01006F8002326000'
COMMAND = 'PlayerPickup'
PICKUP_ANIMS = ('Pickup', 'Pickup_PluckBottom', 'Pickup_PluckUpper')
PUTAWAY_ANIM = 'Generic_Putaway'


def fc_referrers(a):
    """{FrameController node: [(referring node, address of its slot)]} over every node whose block this tool reads."""
    refs = {}
    for i, (t, _) in enumerate(a.nodes):
        if t not in BLOCK_AT:
            continue
        counts, offs, _ = a.block(i)
        k = sum(counts[:7])
        for j in range(counts[7]):
            refs.setdefault(a.u32(offs[k + j]), []).append((i, offs[k + j]))
    return refs


def neutral_fcs(a):
    """{rate: node} of FrameControllers that only set a rate: start 0, end -1 (whole animation), loop mode 0, every
    other field as in the commonest FrameController of that shape (loop count -1, no freeze), and no connections."""
    from collections import Counter
    cands = []
    for i, (t, body) in enumerate(a.nodes):
        f = a.fc_fields(i)
        if not f or f[1] != 0.0 or f[2] != -1.0 or f[3] != 0:
            continue
        counts, _, blk = a.block(i)
        if blk != body + 0x5C or any(counts):
            continue
        cands.append((round(f[0], 4), i, f[4][8:]))
    common = Counter(rest for r, _, rest in cands).most_common(1)
    if not common:
        return {}
    out = {}
    for r, i, rest in cands:
        if rest == common[0][0] and r != 1.0:
            out.setdefault(r, i)
    return out


def plan(a, rate, putaway_rate):
    """The edits as (address, bytes) plus a summary; raises AsbError if the file is not shaped as expected."""
    roots = a.commands.get(COMMAND)
    if not roots or len(roots) != 1:
        raise AsbError(f'command {COMMAND} not found once')
    reach = a.walk(roots[0])
    picks = [i for i in reach if a.nodes[i][0] == T_SKEL and a.anim_name(i) in PICKUP_ANIMS]
    puts = [i for i in reach if a.nodes[i][0] == T_SKEL and a.anim_name(i) == PUTAWAY_ANIM]
    if sorted({a.anim_name(i) for i in picks}) != sorted(PICKUP_ANIMS) or not puts:
        raise AsbError(f'{COMMAND} does not reach the expected animations')
    refs = fc_referrers(a)
    fcs = neutral_fcs(a)
    if round(rate, 4) not in fcs:
        raise AsbError(f'no rate-only FrameController with rate {rate}; --rates lists them')
    fc = fcs[round(rate, 4)]
    fc_slot = refs[fc][0][1]  # the slot an animation that already uses this FrameController reads it from
    if fc_slot in a.enum_addrs:
        raise AsbError('the FrameController slot is an enum relocation target')
    edits, changed = [], set()

    def edit(addr, data):
        edits.append((addr, data))
        changed.update(range(addr, addr + len(data)))

    # Generic_Putaway's own FrameController: one literal rate float.
    put_fcs = set()
    for i in puts:
        links = a.links(i)
        if len(links.get(7, [])) != 1:
            raise AsbError(f'{PUTAWAY_ANIM} node {i} has no single FrameController')
        put_fcs.add(links[7][0])
    for f in sorted(put_fcs):
        ff = a.fc_fields(f)
        if not ff or ff[0] != 1.0:
            raise AsbError(f'FrameController {f} of {PUTAWAY_ANIM} is not a literal rate 1.0')
        if any(a.anim_name(r) != PUTAWAY_ANIM for r, _ in refs[f]):
            raise AsbError(f'FrameController {f} is shared with other animations')
        edit(a.nodes[f][1] + 4, struct.pack('<f', putaway_rate))
    # Pickup animations: add the FrameController to the connection block, in place.
    skel_edits = []
    for i in picks:
        counts, offs, blk = a.block(i)
        if counts != [0, 0, 0, 0, 0, 0, 1, 0]:
            raise AsbError(f'{a.anim_name(i)} node {i}: expected one event and no FrameController, got {counts}')
        ev = a.u32(offs[0])
        if a.nodes[ev][0] != T_EVENT:
            raise AsbError(f'node {i}: its event entry is not an Event node')
        skel_edits.append((i, blk, ev))
        edit(blk + 12, bytes([1, 0, 1, 1]))
        edit(blk + 16, bytes(8))  # placeholder, the two offsets are filled below
    bodies = [b for _, b in a.nodes if b]
    lo, hi = min(bodies), max(bodies)
    words = struct.unpack_from(f'<{len(a.b) // 4}I', a.b)

    def slot_for(value):
        """An aligned u32 holding value inside the node bodies, outside every edit, not an enum relocation target."""
        for k in range(lo // 4, hi // 4 + 64):
            o = 4 * k
            if words[k] == value and o not in a.enum_addrs and not changed & set(range(o, o + 4)):
                return o
        raise AsbError(f'no free slot holds {value}')

    if fc_slot in changed:
        raise AsbError('the FrameController slot lies in an edited range')
    out = []
    for i, blk, ev in skel_edits:
        # Nothing else may point at the slots this rewrite takes over (only the block's own first offset does).
        own = {blk + 16, blk + 20}
        bad = [4 * k for k, w in enumerate(words) if w in own and 4 * k != blk + 16]
        if bad:
            raise AsbError(f'{bad[0]:#x} points into node {i}\'s connection slots')
        ev_slot = slot_for(ev)
        edits[:] = [(ad, d) for ad, d in edits if ad != blk + 16]
        edit(blk + 16, struct.pack('<II', ev_slot, fc_slot))
        out.append((i, a.anim_name(i), ev, ev_slot))
    return edits, {'fc': fc, 'fc_slot': fc_slot, 'put_fcs': sorted(put_fcs), 'picks': out}


def apply(data, edits):
    b = bytearray(data)
    for addr, d in edits:
        b[addr:addr + len(d)] = d
    return bytes(b)


def check(data):
    """Re-read an edited file: each pickup animation links its event and a rate-only FrameController."""
    a = Asb(data)
    reach = a.walk(a.commands[COMMAND][0])
    res = {}
    for i in reach:
        if a.nodes[i][0] != T_SKEL or a.anim_name(i) not in PICKUP_ANIMS + (PUTAWAY_ANIM,):
            continue
        links = a.links(i)
        fc = links.get(7, [None])[0]
        res[i] = (a.anim_name(i), [a.nodes[e][0] for e in links.get(6, [])],
                  a.fc_fields(fc)[0] if fc is not None else None)
    return res


def main():
    p = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    p.add_argument('--asb')
    p.add_argument('--romfs')
    p.add_argument('--out', default='out')
    p.add_argument('--rate', type=float, default=2.0)
    p.add_argument('--putaway-rate', type=float, default=2.0)
    p.add_argument('--check')
    p.add_argument('--rates', action='store_true')
    a = p.parse_args()
    if a.check:
        for i, (nm, evs, r) in check(open(a.check, 'rb').read()).items():
            print(f'node {i} {nm}: events {len(evs)}, rate {r if r is not None else "none (1.0)"}')
        return
    src = a.asb or (a.romfs and os.path.join(a.romfs, *REL.split('/')))
    if not src:
        p.error('give --asb or --romfs')
    data = open(src, 'rb').read()
    sha = hashlib.sha256(data).hexdigest()
    if sha != VANILLA_SHA:
        print(f'note: {src} is not vanilla 3.0.3 (sha256 {sha[:16]}...); building from its own shape')
    asb = Asb(data)
    if a.rates:
        print('rates:', ', '.join(str(r) for r in sorted(neutral_fcs(asb))))
        return
    edits, info = plan(asb, a.rate, a.putaway_rate)
    new = apply(data, edits)
    assert len(new) == len(data)
    res = check(new)
    for i, (nm, evs, r) in res.items():
        want = a.putaway_rate if nm == PUTAWAY_ANIM else a.rate
        if evs != [T_EVENT] * len(evs) or not evs or r is None or abs(r - want) > 1e-3:
            raise SystemExit(f'check failed on node {i} {nm}: events {evs}, rate {r}')
    # Every node but the edited ones reads back the same.
    old, newa = Asb(data), Asb(new)
    for i in range(len(old.nodes)):
        if old.nodes[i][0] in BLOCK_AT and i not in res and old.links(i) != newa.links(i):
            raise SystemExit(f'node {i} changed')
    nbytes = sum(len(d) for _, d in edits)
    print(f'{len(info["picks"])} pickup animations get FrameController {info["fc"]} (rate {a.rate}), '
          f'putaway FrameController {info["put_fcs"]} rate {a.putaway_rate}; {nbytes} bytes in {len(edits)} edits')
    for i, nm, ev, slot in info['picks']:
        print(f'  node {i} {nm}: event {ev} read from {slot:#x}, FrameController from {info["fc_slot"]:#x}')
    os.makedirs(os.path.join(a.out, 'romfs', 'AnimationSequence'), exist_ok=True)
    dst = os.path.join(a.out, 'romfs', *REL.split('/'))
    open(dst, 'wb').write(new)
    for name, prefix in (('fast-pickup.zip', f'atmosphere/contents/{TITLE}/romfs/'),
                         ('fast-pickup-emulators.zip', 'fast-pickup/romfs/')):
        with zipfile.ZipFile(os.path.join(a.out, name), 'w', zipfile.ZIP_DEFLATED) as z:
            z.writestr(prefix + REL, new)
    print(f'wrote {dst} (sha256 {hashlib.sha256(new).hexdigest()[:16]}...), fast-pickup.zip, '
          f'fast-pickup-emulators.zip')


if __name__ == '__main__':
    try:
        main()
    except AsbError as e:
        raise SystemExit(f'error: {e}')
