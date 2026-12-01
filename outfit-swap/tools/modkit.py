"""A small kit for an ACNH 3.0.3 code module with no compiler: hand assembly (keystone), a subsdk NSO writer and an
IPS32 writer whose hooks live in main's own padding gaps.

How a hook works (layout independent, with or without QoL):
  main+site   b gap1                      (the IPS overwrites the function's first instruction)
  gap1        adrp x16, SLOTS ; ldr x16, [x16, #slot] ; b gap2
  gap2        cbz x16, gap3 ; br x16
  gap3        <the displaced instruction> ; b site+4
The slot sits in main's bss slack (zero at load). Our module's DT_INIT checks the IPS words, then writes the stub
address there. With no module (or a check that fails) the slot stays zero and the site runs as vanilla through gap3.
The stub (build.py stub()) saves x0-x8 and x30, the registers a caller expects at a function's first instruction
besides the callee-saved ones the handler keeps; flags are not kept (no caller expects them across a call). It calls
the handler with a pointer to the saved registers, restores them (a handler may change them) and returns through gap3,
or with `ret` when the handler returns non-zero (the handler replaced the function; it sets regs[0] for the return
value).

Rules this keeps: no data in text (Peanuts' xmod reads every text word as a possible far b/bl), no x18, no adrp across
modules, sites and gaps outside Peanuts' rewritten words and QoL's 151 sites."""
import struct, hashlib, io, zipfile, re

BUILD_ID = 'ff1d1c05670db6021c85b624a710b963'
TITLE = '01006F8002326000'
NNMAIN = 0x5bf190                 # main exports nnMain here: main_base = &nnMain - NNMAIN
SLOTS = 0x5a05c00                 # main bss slack: MOD0 bss ends 0x5a05a18, the image ends 0x5a06000
SLOTS_END = 0x5a06000
PAGE = 0x1000

_ks = None


def ks():
    global _ks
    if _ks is None:
        from keystone import Ks, KS_ARCH_ARM64, KS_MODE_LITTLE_ENDIAN
        _ks = Ks(KS_ARCH_ARM64, KS_MODE_LITTLE_ENDIAN)
    return _ks


def asm(src, base):
    """Assemble plain instructions and labels (no directives: keystone hangs on some). Numeric adrp targets are
    absolute; numeric adr targets are wrong in keystone, so use adrp+add."""
    enc, _ = ks().asm(src, base)
    return bytes(enc)


def word(src, base):
    b = asm(src, base)
    assert len(b) == 4, (src, b.hex())
    return b


def rup(x, a=PAGE):
    return (x + a - 1) // a * a


def mov_imm(reg, v):
    """movz/movk sequence for a 64-bit constant (x reg)."""
    v &= (1 << 64) - 1
    out = [f'movz {reg}, #{v & 0xffff:#x}']
    for sh in (16, 32, 48):
        p = (v >> sh) & 0xffff
        if p: out.append(f'movk {reg}, #{p:#x}, lsl #{sh}')
    return '\n'.join(out)


def addr(reg, off):
    """reg = module base + off (text is assembled at base 0, so absolute adrp targets are module offsets)."""
    return f'adrp {reg}, {off & ~0xfff:#x}\nadd {reg}, {reg}, #{off & 0xfff:#x}'


class Hook:
    def __init__(self, name, site, displaced, gaps, handler):
        self.name, self.site, self.displaced, self.gaps, self.handler = name, site, displaced, gaps, handler


def hook_words(h, i):
    """The IPS records of hook i: [(main offset, bytes)]."""
    g1, g2, g3 = h.gaps
    slot = SLOTS + 8 * i
    assert slot + 8 <= SLOTS_END
    recs = [(h.site, word(f'b {g1:#x}', h.site)),
            (g1, asm(f'adrp x16, {slot & ~0xfff:#x}\nldr x16, [x16, #{slot & 0xfff:#x}]\nb {g2:#x}', g1)),
            (g2, asm(f'cbz x16, {g3:#x}\nbr x16', g2)),
            (g3, word(h.displaced, g3) + word(f'b {h.site + 4:#x}', g3 + 4))]
    return recs


def ips32(recs):
    out = b'IPS32'
    for off, d in sorted(recs):
        out += struct.pack('>IH', off + 0x100, len(d)) + d
    return out + b'EEOF'


class Module:
    """Layout: text [0, TEXT), ro [TEXT, TEXT+ro), data, bss. Text is assembled last; init sits at text+8."""
    # every segment is a fixed reserve, so the module's size never changes between builds: Peanuts' xmod layout
    # (and with it main's rewrite key) stays the same and a round rebuilds only this module (acnh-mod-fast-iter a2)
    def __init__(self, text_max=0x10000, ro_max=0x4000, data_max=0x1000, bss_max=0x1000):
        self.text_max, self.ro_max, self.data_max, self.bss_max = text_max, ro_max, data_max, bss_max
        self.data_vars = {}       # name -> (size)
        self.bss_vars = {}
        self.strings = {}
        self.addr = {}
        self.str_addr = {}
        self.var('got_nnmain', 8)
        self.var('main_base', 8)

    def var(self, name, size, bss=False):
        (self.bss_vars if bss else self.data_vars)[name] = size

    def s(self, text):
        """Address of a C string in ro, or of raw bytes (8-aligned, as given: tables, UTF-16 text) when `text` is
        bytes. 0 until layout; generate the text twice. All data goes here, never into text (rules above)."""
        self.strings.setdefault(text, None)
        return self.str_addr.get(text, 0)

    def a(self, name):
        return self.addr.get(name, 0)

    def layout(self, hooks):
        for i, h in enumerate(hooks): self.var(f'ret_{i}', 8)
        TEXT = self.text_max
        ro = bytearray()
        mod0 = 0
        ro += b'\0' * 0x20                                     # MOD0 (0x1c bytes), filled below
        dyn_off = len(ro); ro += b'\0' * (16 * 12)
        hash_off = len(ro); ro += struct.pack('<5I', 1, 2, 0, 0, 0); ro += b'\0' * 4
        sym_off = len(ro)
        ro += b'\0' * 24
        ro += struct.pack('<IBBHQQ', 1, 0x12, 0, 0, 0, 0)       # nnMain, GLOBAL FUNC, undefined
        str_off = len(ro); dynstr = b'\0nnMain\0'; ro += dynstr  # strtab right after symtab: Peanuts nsym = 2
        while len(ro) % 8: ro += b'\0'
        rela_off = len(ro); ro += b'\0' * 24
        self.str_addr = {}
        for s in self.strings:
            if isinstance(s, bytes):
                while len(ro) % 8: ro += b'\0'
            self.str_addr[s] = TEXT + len(ro); ro += s if isinstance(s, bytes) else s.encode() + b'\0'
        # Peanuts maps modules in 16 KiB pages and seals [0, round_up_16K(text end)) read+execute: every segment
        # starts on a 16 KiB boundary (text_max is a multiple of 0x4000)
        assert TEXT % 0x4000 == 0
        assert len(ro) <= self.ro_max and self.ro_max % 0x4000 == 0, f'ro {len(ro):#x} > {self.ro_max:#x}'
        RO = TEXT; DATA = TEXT + self.ro_max
        self.addr = {}
        o = DATA
        for n, sz in self.data_vars.items():
            o = (o + 7) // 8 * 8; self.addr[n] = o; o += sz
        assert o <= DATA + self.data_max, f'data {o - DATA:#x} > {self.data_max:#x}'
        DATA_END = DATA + self.data_max
        o = DATA_END
        self.addr['module_object'] = o; o += 0x100
        for n, sz in self.bss_vars.items():
            o = (o + 15) // 16 * 16; self.addr[n] = o; o += sz
        assert o <= DATA_END + self.bss_max, f'bss {o - DATA_END:#x} > {self.bss_max:#x}'
        BSS_END = DATA_END + self.bss_max
        self.seg = dict(text=(0, TEXT), ro=(RO, DATA - RO), data=(DATA, DATA_END - DATA), bss=BSS_END - DATA_END)
        a = lambda x: RO + x
        mod0_abs = a(mod0)
        dyn = [(6, a(sym_off)), (5, a(str_off)), (10, len(dynstr)), (11, 24), (4, a(hash_off)),
               (7, a(rela_off)), (8, 24), (9, 24), (12, 8), (0, 0)]
        for k, (t, v) in enumerate(dyn): struct.pack_into('<qQ', ro, dyn_off + 16 * k, t, v)
        struct.pack_into('<QQq', ro, rela_off, self.addr['got_nnmain'], (1 << 32) | 1025, 0)   # GLOB_DAT nnMain
        struct.pack_into('<4s6i', ro, mod0, b'MOD0', a(dyn_off) - mod0_abs, DATA_END - mod0_abs,
                         BSS_END - mod0_abs, 0, 0, self.addr['module_object'] - mod0_abs)
        self.ro = bytes(ro).ljust(DATA - RO, b'\0')
        self.mod0 = mod0_abs

    def build(self, text_src, data_init=None):
        """text_src starts at text+8 and must begin with the init function."""
        data = re.findall(r'^\s*(\.(?!balign\b)[a-z0-9]+)', text_src, re.M)
        assert not data, f'data directive(s) in text: {sorted(set(data))}; put tables and text in ro with Module.s'
        body = asm(text_src, 8)
        text = asm('b 8', 0) + struct.pack('<I', self.mod0) + body
        assert len(text) <= self.text_max, f'text {len(text):#x} > {self.text_max:#x}'
        self.text = text.ljust(self.text_max, b'\0')
        dbase, dsize = self.seg['data']
        data = bytearray(dsize)
        for n, v in (data_init or {}).items():
            struct.pack_into('<Q', data, self.addr[n] - dbase, v)
        self.data = bytes(data)
        return self

    def nso(self):
        import lz4.block
        segs = [(0, self.text), (self.seg['ro'][0], self.ro), (self.seg['data'][0], self.data)]
        comp = [lz4.block.compress(s, store_size=False) for _, s in segs]
        hdr = bytearray(0x100)
        hdr[0:4] = b'NSO0'
        struct.pack_into('<I', hdr, 0xC, 0b111)
        foff = 0x100
        for i, ((moff, s), c) in enumerate(zip(segs, comp)):
            struct.pack_into('<III', hdr, 0x10 + 0x10 * i, foff, moff, len(s))
            struct.pack_into('<I', hdr, 0x60 + 4 * i, len(c))
            hdr[0xA0 + 0x20 * i:0xC0 + 0x20 * i] = hashlib.sha256(s).digest()
            foff += len(c)
        struct.pack_into('<I', hdr, 0x3C, self.seg['bss'])
        hdr[0x40:0x60] = hashlib.sha256(self.text + self.ro + self.data).digest()
        return bytes(hdr) + b''.join(comp)

    def image(self):
        return self.text + self.ro + self.data


def check_main(img, hooks, changed=(), avoid=()):
    """img: the user's decompressed main. Every site holds its displaced instruction, every gap is zero, and none
    is a word Peanuts rewrites or another mod's site."""
    bad = []
    used = set()
    for h in hooks:
        if img[h.site:h.site + 4] != word(h.displaced, h.site):
            bad.append(f'{h.name}: main+{h.site:#x} is {img[h.site:h.site+4].hex()}, not "{h.displaced}"')
        for g in h.gaps:
            if img[g:g + 12] != b'\0' * 12: bad.append(f'{h.name}: gap main+{g:#x} is not zero')
            if g in used: bad.append(f'{h.name}: gap main+{g:#x} used twice')
            used.add(g)
        for a in [h.site] + [g + 4 * k for g in h.gaps for k in range(3)]:
            if a in changed: bad.append(f'{h.name}: main+{a:#x} is rewritten by Peanuts')
            if a in avoid: bad.append(f'{h.name}: main+{a:#x} is another mod\'s site')
    return bad


def zipfile_bytes(entries):
    bio = io.BytesIO()
    with zipfile.ZipFile(bio, 'w', zipfile.ZIP_STORED) as z:
        for name, data in entries:      # a fixed date, so the same build gives the same zip
            z.writestr(zipfile.ZipInfo(name, date_time=(2020, 3, 20, 0, 0, 0)), data)
    return bio.getvalue()
