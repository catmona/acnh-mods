"""Read ACNH 3.0.3 event flow files (.bfevfl, version 0x0300) and dump them as text.

usage: py evfl.py <file.bfevfl> [...]      prints actors, entry points and every event

The format is the one Breath of the Wild uses: offsets are 64-bit and relative to the file start, listed in a RELT
table at the end (one entry per 32 pointer slots, a bit per slot). This module only reads; patch.py edits by
appending new structures and rewriting the RELT, so every byte of the original file stays where it was.
"""
import struct, sys

EV_ACTION, EV_SWITCH, EV_FORK, EV_JOIN, EV_SUBFLOW = range(5)
EV_NAMES = ['action', 'switch', 'fork', 'join', 'subflow']
C_ARG, C_CONT, C_INT, C_BOOL, C_FLOAT, C_STR, C_WSTR, C_INTA, C_BOOLA, C_FLOATA, C_STRA, C_WSTRA, C_ACTOR = range(13)


class Flow:
    def __init__(self, data):
        self.d = d = bytes(data)
        if d[:8] != b'BFEVFL\0\0' or d[8:10] != b'\0\3':
            raise ValueError('not a version 3 BFEVFL file')
        self.size = self.u32(0x1c)
        self.relt = self.u32(0x18)
        if self.u16(0x20) != 1:
            raise ValueError('expected one flowchart')
        self.fc = fc = self.ptr(self.ptr(0x28))
        if d[fc:fc + 4] != b'EVFL':
            raise ValueError('no EVFL block')
        self.n_actors, self.n_actions, self.n_queries, self.n_events, self.n_entries = struct.unpack_from('<5H', d, fc + 0x10)
        self.name = self.str(self.ptr(fc + 0x20))
        self.actors_off, self.events_off, self.entdic_off, self.entries_off = (self.ptr(fc + 0x28 + 8 * i) for i in range(4))
        self.actors = [self.actor(self.actors_off + 0x38 * i) for i in range(self.n_actors)]
        self.events = [self.event(self.events_off + 0x28 * i, i) for i in range(self.n_events)]
        names = self.dic(self.entdic_off)
        self.entries = []
        for i, nm in enumerate(names):
            o = self.entries_off + 0x20 * i
            nsub, nvar, main = struct.unpack_from('<3H', d, o + 0x18)
            subs = list(struct.unpack_from(f'<{nsub}H', d, self.ptr(o))) if nsub else []
            self.entries.append(dict(name=nm, off=o, main=main, subs=subs, nvar=nvar))

    # primitives
    def u16(self, o): return struct.unpack_from('<H', self.d, o)[0]
    def u32(self, o): return struct.unpack_from('<I', self.d, o)[0]
    def ptr(self, o): return struct.unpack_from('<Q', self.d, o)[0]
    def str(self, o):
        if not o: return None
        n = self.u16(o)
        return self.d[o + 2:o + 2 + n].decode('utf-8')

    def dic(self, o):
        """Names of a ResDic in entry order (the root entry is skipped)."""
        if not o: return []
        assert self.d[o:o + 4] == b'DIC ', hex(o)
        n = self.u32(o + 4)
        return [self.str(self.ptr(o + 8 + 0x10 * i + 8)) for i in range(1, n + 1)]

    def actor(self, o):
        d = self.d
        na, nq, ep = struct.unpack_from('<3H', d, o + 0x30)
        acts = [self.str(self.ptr(self.ptr(o + 0x18) + 8 * i)) for i in range(na)]
        qs = [self.str(self.ptr(self.ptr(o + 0x20) + 8 * i)) for i in range(nq)]
        return dict(off=o, name=self.str(self.ptr(o)), sub=self.str(self.ptr(o + 8)), arg=self.str(self.ptr(o + 0x10)),
                    actions=acts, queries=qs, params=self.container(self.ptr(o + 0x28)), entry=ep)

    def container(self, o):
        """A parameter container as {key: value}."""
        if not o: return None
        d = self.d
        typ, n = d[o], self.u16(o + 2)
        keys = self.dic(self.ptr(o + 8))
        if typ != C_CONT:
            raise ValueError(f'root container type {typ}')
        return {k: self.item(self.ptr(o + 0x10 + 8 * i)) for i, k in enumerate(keys)}

    def item(self, o):
        d = self.d
        typ, n = d[o], self.u16(o + 2)
        p = o + 0x10
        if typ == C_CONT: return self.container(o)
        if typ == C_ARG: return ('arg', self.str(self.ptr(p)))
        if typ == C_INT: return struct.unpack_from('<i', d, p)[0]
        if typ == C_BOOL: return bool(self.u32(p))
        if typ == C_FLOAT: return struct.unpack_from('<f', d, p)[0]
        if typ in (C_STR, C_WSTR): return self.str(self.ptr(p))
        if typ == C_INTA: return list(struct.unpack_from(f'<{n}i', d, p))
        if typ == C_BOOLA: return [bool(x) for x in struct.unpack_from(f'<{n}I', d, p)]
        if typ == C_FLOATA: return list(struct.unpack_from(f'<{n}f', d, p))
        if typ in (C_STRA, C_WSTRA): return [self.str(self.ptr(p + 8 * i)) for i in range(n)]
        if typ == C_ACTOR: return ('actor', self.str(self.ptr(p)), self.str(self.ptr(p + 8)))
        raise ValueError(f'item type {typ} at {o:#x}')

    def event(self, o, idx):
        d = self.d
        e = dict(idx=idx, off=o, name=self.str(self.ptr(o)), type=d[o + 8])
        t = e['type']
        if t == EV_ACTION:
            e['next'], e['actor'], e['action'] = struct.unpack_from('<3H', d, o + 0xa)
            e['params'] = self.container(self.ptr(o + 0x10))
        elif t == EV_SWITCH:
            ncase, e['actor'], e['query'] = struct.unpack_from('<3H', d, o + 0xa)
            e['params'] = self.container(self.ptr(o + 0x10))
            co = self.ptr(o + 0x18)
            e['cases'] = [struct.unpack_from('<IH', d, co + 8 * i) for i in range(ncase)]
            e['cases'] = [(v, nx) for v, nx in e['cases']]
        elif t == EV_FORK:
            nf, e['join'] = struct.unpack_from('<2H', d, o + 0xa)
            e['forks'] = list(struct.unpack_from(f'<{nf}H', d, self.ptr(o + 0x10)))
        elif t == EV_JOIN:
            e['next'] = self.u16(o + 0xa)
        elif t == EV_SUBFLOW:
            e['next'] = self.u16(o + 0xa)
            e['params'] = self.container(self.ptr(o + 0x10))
            e['flow'], e['entry'] = self.str(self.ptr(o + 0x18)), self.str(self.ptr(o + 0x20))
        return e

    def relt_slots(self):
        """File offsets of every pointer the RELT lists."""
        o = self.relt
        assert self.d[o:o + 4] == b'RELT'
        nsec = self.u32(o + 8)
        sec = o + 0x10
        out = []
        for s in range(nsec):
            first, count = struct.unpack_from('<II', self.d, sec + 0x18 * s + 0x10)
            base = struct.unpack_from('<I', self.d, sec + 0x18 * s + 8)[0]
            ent = sec + 0x18 * nsec
            for k in range(first, first + count):
                off, mask = struct.unpack_from('<II', self.d, ent + 8 * k)
                out += [base + off + 8 * b for b in range(32) if mask >> b & 1]
        return out


def _bit(s, i):
    c = i >> 3
    return (s[-c - 1] >> (i & 7)) & 1 if c < len(s) else 0


def build_dic(names):
    """ResDic nodes [(bit, left, right)] for names in entry order; node 0 is the root (bit 0xffffffff)."""
    keys = [b''] + [n.encode() for n in names]
    bit, child = [-1], [[0, 0]]
    for k in range(1, len(keys)):
        key = keys[k]
        prev, cur = 0, child[0][0]
        while bit[prev] < bit[cur]:
            prev, cur = cur, child[cur][_bit(key, bit[cur])]
        other = keys[cur]
        b = next(i for i in range(max(len(key), len(other)) * 8) if _bit(key, i) != _bit(other, i))
        prev, cur = 0, child[0][0]
        while bit[prev] < bit[cur] < b:
            prev, cur = cur, child[cur][_bit(key, bit[cur])]
        bit.append(b)
        nb = _bit(key, b)
        child.append([k, cur] if nb == 0 else [cur, k])
        if prev == 0: child[0][0] = k
        else: child[prev][_bit(key, bit[prev])] = k
    return [(b & 0xffffffff, l, r) for b, (l, r) in zip(bit, child)]


def label(f, i):
    if i == 0xffff: return 'END'
    return f'{i}:{f.events[i]["name"]}'


def describe(f, e):
    t = e['type']
    s = f'[{e["idx"]}] {e["name"]} {EV_NAMES[t]}'
    if t == EV_ACTION:
        a = f.actors[e['actor']]
        s += f' {a["name"]}{"/" + a["sub"] if a["sub"] else ""}.{a["actions"][e["action"]]} {e["params"] or ""} -> {label(f, e["next"])}'
    elif t == EV_SWITCH:
        a = f.actors[e['actor']]
        s += f' {a["name"]}{"/" + a["sub"] if a["sub"] else ""}.{a["queries"][e["query"]]} {e["params"] or ""}'
        s += ''.join(f'\n      case {v} -> {label(f, nx)}' for v, nx in e['cases'])
    elif t == EV_FORK:
        s += f' forks {[label(f, x) for x in e["forks"]]} join {label(f, e["join"])}'
    elif t == EV_JOIN:
        s += f' -> {label(f, e["next"])}'
    elif t == EV_SUBFLOW:
        s += f' {e["flow"] or "(this)"}::{e["entry"]} {e["params"] or ""} -> {label(f, e["next"])}'
    return s


def dump(f):
    print(f'flow {f.name}: {f.n_actors} actors, {f.n_events} events, {f.n_entries} entry points, size {f.size}')
    for i, a in enumerate(f.actors):
        print(f'  actor {i} {a["name"]}/{a["sub"]} arg={a["arg"]} params={a["params"]} entry={a["entry"]}')
        print(f'    actions {a["actions"]}')
        print(f'    queries {a["queries"]}')
    for en in f.entries:
        print(f'  entry {en["name"]} -> {label(f, en["main"])}')
    for e in f.events:
        print('  ' + describe(f, e))


if __name__ == '__main__':
    for p in sys.argv[1:]:
        print('#', p)
        dump(Flow(open(p, 'rb').read()))
