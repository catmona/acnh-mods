"""Minimal reader for ACNH's AnimationSequence binary (ASB version 0x407, ACNH 3.0.3), enough to find and patch nodes.

Layout as read from 3.0.3's AnimationSequence/CharaCommon.root.asb (all little endian, offsets absolute in the file
unless noted; names follow the 0x410/0x417 docs at epd.zeldamods.org/wiki/ASB and github.com/dt-12345/asb):
  header 0x68 bytes: +0x08 name (pool offset), +0x0C command count, +0x10 node count, +0x14 event count,
    +0x20 blackboard, +0x24 string pool, +0x28 enum relocation table, +0x50 string pool size.
  commands from 0x68, 0x28 each: +0 name, +4 Property<float>, +0xC Property<bool>, +0x14 GUID, +0x24 u32 root node.
  nodes after the commands, 0x24 each: +0 u16 type, +2 u8, +3 u8, +4 tag array, +8 u32 body offset, ..., +0x14 GUID.
  Property<T>: s32 flags (top bit set = not a literal: blackboard, expression, command data), then the 4-byte value.
  A node body is the type's fields, then a connection block: 8 (u8 count, u8 base) pairs whose bases are running
  sums, then one u32 offset per entry. Category 0 = children, 6 = attached Event nodes, 7 = attached FrameController
  nodes. A category 6/7 entry is a u32 node index; a child entry is the type's own record ending in a u32 node index.
  enum relocation table: u32 count, then (u32 address, u32 class name, u32 value name); the game writes the enum's
    value to the address when it loads the file, so those addresses are not constant.
"""
import struct

T_FLOATSEL, T_STRSEL, T_SKEL, T_STATE, T_BLEND1D, T_SEQ, T_INTSEL, T_SIMUL, T_EVENT, T_MATANIM, T_FRAMECTL = \
    1, 2, 3, 4, 6, 7, 8, 9, 10, 11, 12
TYPE_NAMES = {1: 'FloatSelector', 2: 'StringSelector', 3: 'SkeletalAnimation', 4: 'State', 6: 'OneDimensionalBlender',
              7: 'Sequential', 8: 'IntSelector', 9: 'Simultaneous', 10: 'Event', 11: 'MaterialAnimation',
              12: 'FrameController', 13: 'DummyAnimation', 14: 'RandomSelector', 16: 'PreviousTagSelector',
              17: 'BonePositionSelector', 18: 'BoneVisibilityAnimation', 19: 'InitialFrame', 20: 'BoneBlender',
              21: 'BoolSelector', 23: 'SubtractAnimation'}
# Where the connection block starts in a body, for the types this tool walks (checked over every node of each type in
# 3.0.3's CharaCommon.root.asb: the block's bases add up and its first offset points just past the offset array).
# 528 of 582 FrameControllers have the block at 0x5C, the other 54 (one Property<float> fewer) at 0x54.
BLOCK_AT = {T_FLOATSEL: 0x14, T_STRSEL: 0x14, T_SKEL: 0x2C, T_BLEND1D: 0x0C, T_SEQ: 0x24, T_INTSEL: 0x14,
            T_SIMUL: 0x0C, T_FRAMECTL: (0x5C, 0x54)}
# Bytes before the u32 node index in one child entry (selectors carry their condition first).
CHILD_LEAD = {T_FLOATSEL: 16, T_STRSEL: 8, T_INTSEL: 8, T_BLEND1D: 16}


class AsbError(Exception):
    pass


class Asb:
    def __init__(self, data):
        self.b = bytes(data)
        b = self.b
        if b[:4] != b'ASB ':
            raise AsbError('not an ASB file')
        self.version = self.u32(4)
        if self.version != 0x407:
            raise AsbError(f'ASB version {self.version:#x}, this tool reads 0x407 (ACNH) only')
        self.ncmd, self.nnode = self.u32(0x0C), self.u32(0x10)
        self.pool, self.pool_size = self.u32(0x24), self.u32(0x50)
        if self.pool + self.pool_size != len(b):
            raise AsbError('string pool does not end the file')
        self.node_base = 0x68 + 0x28 * self.ncmd
        self.commands = {}
        for i in range(self.ncmd):
            o = 0x68 + 0x28 * i
            self.commands.setdefault(self.str(self.u32(o)), []).append(self.u32(o + 0x24))
        self.nodes = []
        for i in range(self.nnode):
            o = self.node_base + 0x24 * i
            self.nodes.append((struct.unpack_from('<H', b, o)[0], self.u32(o + 8)))
        if self.node_base + 0x24 * self.nnode != self.u32(0x30):
            raise AsbError('node array does not end where the event section starts')
        er = self.u32(0x28)
        self.enum_addrs = {self.u32(er + 4 + 12 * i) for i in range(self.u32(er))}

    def u32(self, o):
        return struct.unpack_from('<I', self.b, o)[0]

    def str(self, off):
        a = self.pool + off
        return self.b[a:self.b.index(b'\0', a)].decode('latin1')

    def node_off(self, i):
        return self.node_base + 0x24 * i

    def block(self, i):
        """(counts[8], offsets[], block address) of node i's connection block; raises if it doesn't check out."""
        t, body = self.nodes[i]
        if t not in BLOCK_AT:
            raise AsbError(f'node {i}: no known block offset for type {t}')
        cands = BLOCK_AT[t] if isinstance(BLOCK_AT[t], tuple) else (BLOCK_AT[t],)
        for at in cands:
            r = self._block_at(body + at, strict=len(cands) > 1)
            if r:
                return r
        raise AsbError(f'node {i}: no connection block at {", ".join(hex(body + c) for c in cands)}')

    def _block_at(self, a, strict):
        """strict: also require the first offset to point just past the offset array (as the game's own files do),
        to tell candidate places apart. The game itself only follows the offsets."""
        cs = self.b[a:a + 16]
        counts, base = [], 0
        for k in range(8):
            if cs[2 * k + 1] != base:
                return None
            counts.append(cs[2 * k])
            base += cs[2 * k]
        offs = list(struct.unpack_from(f'<{base}I', self.b, a + 16))
        if base and strict and offs[0] != a + 16 + 4 * base:
            return None
        if any(not 0 < o <= len(self.b) - 4 for o in offs):
            return None
        return counts, offs, a

    def links(self, i):
        """{category: [node index, ...]} of node i (children in category 0)."""
        t, _ = self.nodes[i]
        counts, offs, _ = self.block(i)
        out, k = {}, 0
        for cat in range(8):
            for _ in range(counts[cat]):
                o = offs[k]
                out.setdefault(cat, []).append(self.u32(o + (CHILD_LEAD.get(t, 0) if cat == 0 else 0)))
                k += 1
        return out

    def anim_name(self, i):
        t, body = self.nodes[i]
        if t not in (T_SKEL, T_MATANIM):
            return None
        flags, off = struct.unpack_from('<iI', self.b, body)
        return self.str(off) if flags >= 0 else None

    def fc_fields(self, i):
        """FrameController: (rate, start, end, loop mode, raw fields) when rate/start/end are literals, else None."""
        t, body = self.nodes[i]
        if t != T_FRAMECTL:
            return None
        w = struct.unpack_from('<8I', self.b, body)
        if w[0] or w[2] or w[4]:
            return None
        f = struct.unpack_from('<8f', self.b, body)
        return f[1], f[3], f[5], w[7], self.b[body:body + 0x5C]

    def walk(self, root):
        """Every node reachable from root through children (category 0), root first, no repeats."""
        seen, order, todo = set(), [], [root]
        while todo:
            i = todo.pop(0)
            if i in seen:
                continue
            seen.add(i)
            order.append(i)
            t, _ = self.nodes[i]
            if t in BLOCK_AT:
                todo += self.links(i).get(0, [])
        return order
