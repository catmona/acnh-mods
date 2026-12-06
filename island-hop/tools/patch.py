"""Island hop: builds the mod from the user's own ACNH 3.0.3 files (git carries no game files).

    py island-hop/tools/patch.py <romfs> <out dir> [--mods <mod romfs> ...] [--free]

<romfs> is a 3.0.3 romfs dump (or any folder holding the files below). --mods lists the romfs folders of other mods in
their load order, first one first; for each file the patcher takes the first mod that has it, else <romfs>, so the
patch goes on the copy the game would load (Peanuts and Atmosphere both take a whole file from one place). Files read:

    EventFlow/SNPC_doc_50_MysteryTour.bfevfl       Wilbur on a mystery island
    Message/TalkSNpc_<lang>.sarc.zs                 every language found (Wilbur's lines; new text is English)
    System/Resource/ResourceSizeTable.srsizetable   the size table

Writes <out>/romfs/ (the same paths, edited), <out>/island-hop.zip (atmosphere/contents/01006F8002326000/romfs/, for
Peanuts and Atmosphere) and <out>/island-hop-emulators.zip (island-hop/romfs/, for Ryujinx and the yuzu family).

What changes: Wilbur's "do you require assistance?" gets a fourth choice, "Another island!", before "Never mind.".
It checks for a Nook Miles Ticket, asks to confirm, takes the ticket and flies to a new mystery island the way
Orville's counter does (tour count and rare-island flag included; the home save Orville makes is left out, since
the game doesn't save while you're on a tour). --free skips the ticket. "I'm ready to go home." works as before.
Needs: dotnet 8 (the outfit swap's msgtool writes the message archives and the size table), zstandard.
"""
import os, shutil, struct, subprocess, sys, tempfile, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import evfl

TID = '01006F8002326000'
FLOW = 'EventFlow/SNPC_doc_50_MysteryTour.bfevfl'
RSTB = 'System/Resource/ResourceSizeTable.srsizetable'
MSBT = 'doc/SP_doc_51_MysteryTour.msbt'
MSGID = 'TalkSNpc/doc/SP_doc_51_MysteryTour:'
MSGTOOL = os.path.join(HERE, '..', '..', 'outfit-swap', 'tools', 'msgtool')
TICKET = 5851   # Nook Miles Ticket, the item Orville's flow checks and deletes
VANILLA_SIZE = 12184

# (label, text, attributes copied from)
MESSAGES = [
    ('002', '=keep', '042'),   # the prompt's attribute is its choice count; 042 is Wilbur's own 4-choice prompt
    ('002_d', '=from:002_c', '002_c'),            # the old third choice moves to fourth, in each language's words
    ('002_c', 'Another island!', '002_c'),
    ('031', 'Another mystery island? Roger!\nThat flight plan runs one Nook\nMiles Ticket. Ready for takeoff?', '003'),
    ('031_a', "Let's go!", '003_a'),
    ('031_b', 'No, wait...', '003_b'),
    ('032', 'Negative, civilian. No Nook Miles\nTicket, no flight plan. You can\npick one up back home.', '013'),
    ('033', 'Roger! Wheels up for parts\nunknown. Hold on to your hat!', '004'),
]
FREE_031 = 'Another mystery island? Roger!\nReady for takeoff?'

I, B, F, S = evfl.C_INT, evfl.C_BOOL, evfl.C_FLOAT, evfl.C_STR


class Writer:
    """Appends new structures after the original data (every original byte stays in place) and rewrites the RELT."""

    def __init__(self, data):
        self.f = f = evfl.Flow(data)
        self.b = bytearray(f.d[:f.relt])
        self.slots = set(f.relt_slots())
        self.pool = {}
        o = f.fc + f.u32(f.fc + 4)
        assert f.d[o:o + 4] == b'STR '
        p = o + 0x14
        for _ in range(f.u32(o + 0x10)):
            n = f.u16(p)
            self.pool.setdefault(f.d[p + 2:p + 2 + n].decode(), p)
            p = (p + 2 + n + 1 + 1) & ~1

    def align(self, a=8):
        self.b += bytes(-len(self.b) % a)
        return len(self.b)

    def ptr(self, pos, target):
        struct.pack_into('<Q', self.b, pos, target)
        self.slots.add(pos)

    def string(self, s):
        if s not in self.pool:
            e = s.encode()
            self.align(2)
            self.pool[s] = len(self.b)
            self.b += struct.pack('<H', len(e)) + e + b'\0'
        return self.pool[s]

    def dic(self, names):
        o = self.align()
        nodes = evfl.build_dic(names)
        self.b += b'DIC ' + struct.pack('<I', len(names)) + bytes(0x10 * len(nodes))
        for i, (bit, l, r) in enumerate(nodes):
            struct.pack_into('<IHH', self.b, o + 8 + 0x10 * i, bit, l, r)
            self.ptr(o + 8 + 0x10 * i + 8, self.string(names[i - 1] if i else ''))
        return o

    def container(self, items):
        """items: [(key, kind, value)] in the order of a vanilla container with the same keys."""
        o = self.align()
        self.b += struct.pack('<BBHI', evfl.C_CONT, 0, len(items), 0) + bytes(8 + 8 * len(items))
        self.ptr(o + 8, self.dic([k for k, _, _ in items]))
        for i, (_, kind, v) in enumerate(items):
            it = self.align()
            self.ptr(o + 0x10 + 8 * i, it)
            self.b += struct.pack('<BBHIQ', kind, 0, 1, 0, 0)
            if kind == I: self.b += struct.pack('<iI', v, 0)
            elif kind == B: self.b += struct.pack('<II', 0x80000001 if v else 0, 0)
            elif kind == F: self.b += struct.pack('<fI', v, 0)
            elif kind == S:
                self.b += bytes(8)
                self.ptr(it + 0x10, it + 0x18)
                e = v.encode()
                self.b += struct.pack('<H', len(e)) + e + b'\0'
            else: raise ValueError(kind)
        return o

    def u16s(self, vals):
        o = self.align()
        self.b += struct.pack(f'<{len(vals)}H', *vals)
        return o

    def relt(self):
        # the section covers the data up to its unpadded end: the original's own value while nothing was appended
        end = len(self.b) if len(self.b) > self.f.relt else self.f.u32(self.f.relt + 0x1c)
        o = self.align()
        slots = sorted(self.slots)
        ents, i = [], 0
        while i < len(slots):
            base, mask = slots[i], 0
            while i < len(slots) and slots[i] < base + 256:
                assert (slots[i] - base) % 8 == 0
                mask |= 1 << ((slots[i] - base) // 8)
                i += 1
            ents.append((base, mask))
        self.b += b'RELT' + struct.pack('<III', o, 1, 0) + struct.pack('<QIIII', 0, 0, end, 0, len(ents))
        for base, mask in ents:
            self.b += struct.pack('<II', base, mask)
        struct.pack_into('<I', self.b, 0x18, o)
        struct.pack_into('<I', self.b, 0x1c, len(self.b))
        return bytes(self.b)


def patch_flow(data, free=False):
    w = Writer(data)
    f = w.f
    if f.name != 'SNPC_doc_50_MysteryTour' or any((e['name'] or '').startswith('Hop') for e in f.events):
        raise SystemExit(f'{FLOW}: not a vanilla-shaped Wilbur flow (name {f.name}, or already patched)')
    ev = {e['name']: e for e in f.events}
    # anchors in the 3.0.3 flow, checked so a changed file fails here and not in game
    ask = ev['Event2']
    want = [(0, ev['Event13']['idx']), (1, ev['Event42']['idx']), (2, ev['Event25']['idx'])]
    sysact = f.actors[ask['actor']]
    if ask['type'] != evfl.EV_SWITCH or sysact['queries'][ask['query']] != 'EventFlowQueryGeneralTalkChoice3' or ask['cases'] != want:
        raise SystemExit(f'{FLOW}: Wilbur\'s choice (Event2) is not the 3.0.3 one')
    cancel = ev['Event24']['idx']   # subflow DocCmnCancel: "Belayed and backing off"
    if ev['Event24']['type'] != evfl.EV_SUBFLOW or ev['Event24']['entry'] != 'DocCmnCancel':
        raise SystemExit(f'{FLOW}: Event24 is not the cancel subflow')
    bgm, snd, stage = ev['Event33'], ev['Event36'], ev['Event11']
    npc = ev['Event7']['actor']
    sa = ask['actor']

    # the system actor's action and query lists, grown by what Orville's flow uses
    def grow(kind, names):
        a = f.actors[sa]
        lst = list(a[kind])
        for n in names:
            if n not in lst: lst.append(n)
        o = w.align()
        w.b += bytes(8 * len(lst))
        for i, n in enumerate(lst):
            w.ptr(o + 8 * i, w.string(n))
        w.ptr(a['off'] + (0x18 if kind == 'actions' else 0x20), o)
        struct.pack_into('<H', w.b, a['off'] + (0x30 if kind == 'actions' else 0x32), len(lst))
        tot = f.fc + (0x12 if kind == 'actions' else 0x14)   # the flowchart's total over all actors
        struct.pack_into('<H', w.b, tot, struct.unpack_from('<H', w.b, tot)[0] + len(lst) - len(a[kind]))
        return {n: i for i, n in enumerate(lst)}
    act = grow('actions', ['EventFlowActionDeleteTargetItem', 'EventFlowActionEventFlagSystemAdd',
                           'EventFlowActionSelectMysteryTour', 'EventFlowActionCameraReserveFirstStateCommand'])
    qry = grow('queries', ['EventFlowQueryGeneralTalkChoice4', 'EventFlowQueryHasTargetItem',
                           'EventFlowQueryEventFlagSystemInt'])
    npc_act = {n: i for i, n in enumerate(f.actors[npc]['actions'])}
    stage_old = f.events[stage['idx']]['params']
    if stage_old.get('TargetStage') != 'cFromOutlierToHomeland':
        raise SystemExit(f'{FLOW}: Event11 is not the flight home')

    # new events: (name, builder) in index order after the existing ones
    n0 = f.n_events
    names = ['HopCheckTicket', 'HopNoTicket', 'HopAsk', 'HopChoice', 'HopTakeTicket', 'HopCount', 'HopCountCheck',
             'HopRare', 'HopBye', 'HopSelect', 'HopBgm', 'HopSound', 'HopCamera', 'HopFly']
    if free:
        names.remove('HopCheckTicket'); names.remove('HopNoTicket'); names.remove('HopTakeTicket')
    ix = {n: n0 + i for i, n in enumerate(names)}
    END = 0xffff

    def msg(label, close):
        return w.container([('MessageID', S, MSGID + label), ('IsCloseMessageWindow', B, close)])

    new = {}   # name -> (type, fields)
    if not free:
        new['HopCheckTicket'] = ('switch', sa, qry['EventFlowQueryHasTargetItem'],
                                 w.container([('NeedNum', I, 1), ('ItemUniqueId', I, TICKET)]),
                                 [(0, ix['HopAsk']), (1, ix['HopNoTicket'])])   # 0 = has it, as in the game's flows
        new['HopNoTicket'] = ('action', npc, npc_act['EventFlowActionOpenMessageWindow'], msg('032', False), END)
    new['HopAsk'] = ('action', npc, npc_act['EventFlowActionOpenMessageWindow'], msg('031', False), ix['HopChoice'])
    new['HopChoice'] = ('switch', sa, qry['EventFlowQueryGeneralTalkChoice2'], 0,
                        [(0, ix['HopCount'] if free else ix['HopTakeTicket']), (1, cancel)])
    if not free:
        new['HopTakeTicket'] = ('action', sa, act['EventFlowActionDeleteTargetItem'],
                                w.container([('ItemUniqueId', I, TICKET), ('DeleteNum', I, 1), ('IsPriorityFewItems', B, False)]),
                                ix['HopCount'])
    new['HopCount'] = ('action', sa, act['EventFlowActionEventFlagSystemAdd'],
                       w.container([('AccessKey', S, 'cPlayer:GotoMysteryTour'), ('AddNum', I, 1)]), ix['HopCountCheck'])
    new['HopCountCheck'] = ('switch', sa, qry['EventFlowQueryEventFlagSystemInt'],
                            w.container([('AccessKey', S, 'cPlayer:GotoMysteryTour'), ('Border', I, 5), ('FlagCheckType', I, 3)]),
                            [(0, ix['HopRare']), (1, ix['HopBye'])])
    new['HopRare'] = ('action', sa, act['EventFlowActionEventFlagSystemOn'],
                      w.container([('AccessKey', S, 'cPlayer:EnableGotoRareMysteryTour')]), ix['HopBye'])
    new['HopBye'] = ('action', npc, npc_act['EventFlowActionOpenMessageWindow'], msg('033', True), ix['HopSelect'])
    new['HopSelect'] = ('action', sa, act['EventFlowActionSelectMysteryTour'],
                        w.container([('TourSelectType', I, 0)]), ix['HopBgm'])
    new['HopBgm'] = ('action', sa, bgm['action'], f.ptr(bgm['off'] + 0x10), ix['HopSound'])
    new['HopSound'] = ('action', sa, snd['action'], f.ptr(snd['off'] + 0x10), ix['HopCamera'])
    new['HopCamera'] = ('action', sa, act['EventFlowActionCameraReserveFirstStateCommand'],
                        w.container([('Command', S, 'Talk:doc'), ('DemoTarget', S, ''), ('UseNearCulling', B, False)]),
                        ix['HopFly'])
    # the flight home's container with its keys in the same order, only TargetStage changed (Orville's value)
    kinds = {str: S, float: F, bool: B, int: I}
    new['HopFly'] = ('action', sa, stage['action'],
                     w.container([(k, kinds[type(v)], 'cMysteryTourIsland' if k == 'TargetStage' else v)
                                  for k, v in stage_old.items()]), END)

    # the event array, copied with its pointers, then the new events
    eo = w.align()
    old = f.events_off
    w.b += f.d[old:old + 0x28 * n0]
    for s in [s for s in w.slots if old <= s < old + 0x28 * n0]:
        w.slots.add(s - old + eo)
    w.b += bytes(0x28 * len(names))   # the array stays contiguous; strings and cases go after it
    for k, name in enumerate(names):
        t = new[name]
        o = eo + 0x28 * (n0 + k)
        w.ptr(o, w.string(name))
        if t[0] == 'action':
            _, actor, a, params, nxt = t
            struct.pack_into('<BBHHH', w.b, o + 8, evfl.EV_ACTION, 0, nxt, actor, a)
            if params: w.ptr(o + 0x10, params)
        else:
            _, actor, q, params, cases = t
            struct.pack_into('<BBHHH', w.b, o + 8, evfl.EV_SWITCH, 0, len(cases), actor, q)
            if params: w.ptr(o + 0x10, params)
            co = w.align()
            for v, nx in cases:
                w.b += struct.pack('<II', v, nx)
            w.ptr(o + 0x18, co)
    # Wilbur's choice: four answers, the new one third
    a2 = eo + 0x28 * ask['idx']
    first = ix['HopAsk'] if free else ix['HopCheckTicket']
    co = w.align()
    for v, nx in [(0, want[0][1]), (1, want[1][1]), (2, first), (3, want[2][1])]:
        w.b += struct.pack('<II', v, nx)
    struct.pack_into('<HHH', w.b, a2 + 0xa, 4, sa, qry['EventFlowQueryGeneralTalkChoice4'])
    w.ptr(a2 + 0x18, co)
    w.ptr(f.fc + 0x30, eo)
    struct.pack_into('<H', w.b, f.fc + 0x16, n0 + len(names))
    return w.relt()


def pick(rel, romfs, mods):
    for m in mods:
        p = os.path.join(m, *rel.split('/'))
        if os.path.isfile(p): return p
    p = os.path.join(romfs, *rel.split('/'))
    return p if os.path.isfile(p) else None


def main():
    a = sys.argv[1:]
    free = '--free' in a
    a = [x for x in a if x != '--free']
    mods = []
    if '--mods' in a:
        i = a.index('--mods')
        mods, a = a[i + 1:], a[:i]
    if len(a) != 2:
        sys.exit(__doc__)
    romfs, out = a
    src = pick(FLOW, romfs, mods)
    if not src:
        sys.exit(f'{FLOW}: not found in {romfs} or the mods')
    data = open(src, 'rb').read()
    flow = patch_flow(data, free)
    langs = sorted({fn for d in [romfs] + mods if os.path.isdir(os.path.join(d, 'Message'))
                    for fn in os.listdir(os.path.join(d, 'Message')) if fn.startswith('TalkSNpc_') and fn.endswith('.sarc.zs')})
    if not langs:
        sys.exit('no Message/TalkSNpc_*.sarc.zs found')
    rstb = pick(RSTB, romfs, mods)
    if not rstb:
        sys.exit(f'{RSTB}: not found')
    tmp = tempfile.mkdtemp(prefix='island-hop-')
    try:
        stage_in = os.path.join(tmp, 'in')
        for rel in [RSTB] + ['Message/' + l for l in langs]:
            dst = os.path.join(stage_in, *rel.split('/'))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copyfile(pick(rel, romfs, mods), dst)
        spec = os.path.join(tmp, 'spec.tsv')
        esc = lambda s: s.replace('\\', '\\\\').replace('\n', '\\n')
        with open(spec, 'w', encoding='utf-8', newline='\n') as fh:
            for label, text, attr in MESSAGES:
                if free and label == '031': text = FREE_031
                fh.write(f'Message/TalkSNpc_*.sarc.zs\t{MSBT}\t{label}\t{esc(text)}\t{attr}\n')
            fh.write(f'=size\t{FLOW}\t{len(flow)}\t-\t-\n')
        dll = os.path.join(MSGTOOL, 'bin', 'Release', 'net8.0', 'msgtool.dll')
        # built every run (incremental), so a copy built before a msgtool change is never used
        r = subprocess.run(['dotnet', 'build', '-c', 'Release'], cwd=MSGTOOL, capture_output=True, text=True)
        if r.returncode: sys.exit(f'msgtool build failed:\n{r.stdout}{r.stderr}')
        romfs_out = os.path.join(out, 'romfs')
        shutil.rmtree(romfs_out, ignore_errors=True)
        r = subprocess.run(['dotnet', dll, stage_in, romfs_out, spec], capture_output=True, text=True, encoding='utf-8')
        if r.returncode:
            sys.exit(f'msgtool failed:\n{r.stdout}{r.stderr}')
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    p = os.path.join(romfs_out, *FLOW.split('/'))
    os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, 'wb').write(flow)
    files = sorted(os.path.relpath(os.path.join(dp, fn), romfs_out).replace('\\', '/')
                   for dp, _, fs in os.walk(romfs_out) for fn in fs)
    zp = os.path.join(out, 'island-hop.zip')
    zips = [(zp, f'atmosphere/contents/{TID}/romfs/'),                             # Peanuts, Atmosphere
            (os.path.join(out, 'island-hop-emulators.zip'), 'island-hop/romfs/')]  # Ryujinx, yuzu family
    for path, prefix in zips:
        with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
            for rel in files:   # fixed dates, so the same input gives the same zip
                zi = zipfile.ZipInfo(prefix + rel, (2020, 3, 20, 0, 0, 0))
                zi.compress_type = zipfile.ZIP_DEFLATED
                z.writestr(zi, open(os.path.join(romfs_out, *rel.split('/')), 'rb').read())
    print(f'flow: {src} -> {len(data)} to {len(flow)} bytes{" (free)" if free else ""}')
    print('messages from: ' + ', '.join(pick('Message/' + l, romfs, mods) for l in langs))
    print('size table from: ' + rstb)
    for l in r.stdout.splitlines():
        print('size table: ' + l)
    print(f'wrote {romfs_out}, ' + ' and '.join(p for p, _ in zips))


if __name__ == '__main__':
    main()
