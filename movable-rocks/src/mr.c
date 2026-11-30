// Movable rocks for Animal Crossing: New Horizons 3.0.3 (main build ff1d1c05670db6021c85b624a710b963).
// Loads as exefs subsdk8. It writes no game code: at DT_INIT it wraps one GOT slot in main's data (the controller
// read, called every frame) and chains to the old pointer. Once the game has loaded its tables it edits them in memory:
//   - FgMainParam: each rock row (StoneA..E) gets a dig item, the matching vanilla GardenEditStone item, like a tree.
//   - The item kind cache: the GardenEditStone items read as Kind_Tree, so the pocket offers Plant; while the island
//     already holds max_rocks rocks they read as their own kind again and cannot be planted.
// Settings: content:/movable-rocks.ini (romfs), read once the tables are loaded.

typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef unsigned long long u64;
typedef long long s64;
#define EXPORT __attribute__((visibility("default")))
#define NOINLINE __attribute__((noinline))

// ---- main offsets (3.0.3) ----
#define OFF_EXPORT        0x320       // nndetailRoGetRoDataStart, a main export
#define OFF_CHECKSTR      0x3f86dea   // "FgMainParam.bcsv" in main's rodata: checks the base and the game version
#define GOT_NPAD_FULL     0x4ae1260   // nn::hid::GetNpadStates(NpadFullKeyState*, int, const u32&), PLT 0x3f05550
#define G_FGMAIN          0x5050358   // main global: the FgMainParam table object (its class's file name method 0x1143d64
                                      // returns "FgMainParam.bcsv"; vtables 0x4887fd0, 0x4888028, set in 0x1130d30)
#define GOT_ITEMPARAM     0x4ac0428   // &g_itemparam; [g_itemparam] = ItemParam table (code 0x21f5d7c)
#define GOT_KINDCACHE     0x4ac00c8   // kind cache {u32 count; u16 *kinds at +8}, by ItemParam row (code 0x21f5e0c)
// A loaded table: +0x1d8 u32 count, +0x1e0 row pointer array by (id - min id), +0x1f8 u16 min id.
// A row's first u32 is its offset back to the bcsv header.
#define FG_ROW_LEN        244
#define IP_ROW_LEN        548
// FgMainParam columns (names from CRCPedia's FgMainParam page; rocks have 0xfffe in all three):
#define FG_DIG_A          20          // u16 BuryItem 0x6ac5a6df: the item that plants as this object (PltTreeOak0: PltOak0)
#define FG_DIG_B          22          // u16 a BuryItem variant 0xd59ff85e (PltTreeOak0: SeedOak)
#define FG_DIG_C          28          // u16 DigItem 0xf4678f13: the item a shovel dig gives (PltTreeOak0: PltOak0)
#define FG_ID             44          // u16: this row's field item id
#define TREE_REF_ITEM     2799        // PltOak4, a Kind_Tree item: its cached kind is the value to copy

#define NROCK 5
static const u16 ROCK_FG[NROCK]   = { 0xeb12, 0xeb13, 0xeb16, 0xeb15, 0xeb14 };  // StoneA, B, C, D, E
static const u16 ROCK_ITEM[NROCK] = { 14136, 1142, 1144, 1146, 1147 };           // GardenEditStone, B, C, D, E

// ---- freestanding helpers ----
__attribute__((visibility("hidden"))) void *memcpy(void *d, const void *s, unsigned long n) { u8 *a = d; const u8 *b = s; while (n--) *a++ = *b++; return d; }
__attribute__((visibility("hidden"))) void *memset(void *d, int c, unsigned long n) { u8 *a = d; while (n--) *a++ = (u8)c; return d; }
static int streq_n(const char *a, const char *b, unsigned n) { while (n--) if (*a++ != *b++) return 0; return 1; }

static void dbg(const char *s) {
    u64 n = 0; while (s[n]) n++;
    register const char *x0 __asm__("x0") = s;
    register u64 x1 __asm__("x1") = n;
    __asm__ volatile("svc #0x27" : "+r"(x0) : "r"(x1) : "memory");   // svcOutputDebugString
}
static char *put_s(char *p, const char *s) { while (*s) *p++ = *s++; return p; }
static char *put_x(char *p, u64 v) {
    char t[16]; int n = 0;
    do { t[n++] = "0123456789abcdef"[v & 15]; v >>= 4; } while (v);
    *p++ = '0'; *p++ = 'x'; while (n) *p++ = t[--n]; return p;
}
static void log2(const char *a, u64 v, const char *b, u64 w) {
    char buf[160]; char *p = put_s(buf, "[movable-rocks] "); p = put_s(p, a); p = put_x(p, v);
    if (b) { p = put_s(p, b); p = put_x(p, w); }
    *p = 0; dbg(buf);
}

// ---- nn::fs, imported from the sdk ----
typedef struct { void *h; } FileHandle;
EXPORT u32 _ZN2nn2fs8OpenFileEPNS0_10FileHandleEPKci(FileHandle *out, const char *path, int mode);
EXPORT u32 _ZN2nn2fs11GetFileSizeEPlNS0_10FileHandleE(s64 *out, FileHandle h);
EXPORT u32 _ZN2nn2fs8ReadFileENS0_10FileHandleElPvm(FileHandle h, s64 off, void *buf, u64 size);
EXPORT void _ZN2nn2fs9CloseFileENS0_10FileHandleE(FileHandle h);

// max_rocks 0 (the default): the island's own count, the most rocks seen on it since the game started, at least
// VANILLA_ROCKS. A plant is refused at the cap, so planting never raises what was seen.
#define VANILLA_ROCKS 6
static int cfg_enabled = 1, cfg_max_rocks = 0;
static int g_seen_max;
static int cfg_kind_swap = 1;   // test switch, not in the shipped ini: 0 leaves the rock items' kind alone (no Plant)

static int parse_int(const char *p, int def) {
    while (*p == ' ' || *p == '\t' || *p == '=') p++;
    if (streq_n(p, "true", 4) || streq_n(p, "yes", 3) || streq_n(p, "on", 2)) return 1;
    if (streq_n(p, "false", 5) || streq_n(p, "no", 2) || streq_n(p, "off", 3)) return 0;
    if (*p < '0' || *p > '9') return def;
    int v = 0; while (*p >= '0' && *p <= '9') v = v * 10 + (*p++ - '0');
    return v;
}
static void read_ini(void) {
    static char buf[2048];
    FileHandle h;
    if (_ZN2nn2fs8OpenFileEPNS0_10FileHandleEPKci(&h, "content:/movable-rocks.ini", 1)) { dbg("[movable-rocks] no ini, defaults"); return; }
    s64 size = 0;
    if (_ZN2nn2fs11GetFileSizeEPlNS0_10FileHandleE(&size, h) == 0 && size > 0) {
        if (size > (s64)sizeof buf - 1) size = sizeof buf - 1;
        if (_ZN2nn2fs8ReadFileENS0_10FileHandleElPvm(h, 0, buf, (u64)size) == 0) {
            buf[size] = 0;
            for (char *p = buf; *p; p++) if (*p >= 'A' && *p <= 'Z') *p += 'a' - 'A';   // keys and values any case
            for (char *p = buf; *p;) {
                while (*p == ' ' || *p == '\t' || *p == '\r' || *p == '\n') p++;
                if (streq_n(p, "enabled", 7)) cfg_enabled = parse_int(p + 7, 1);
                else if (streq_n(p, "max_rocks", 9)) cfg_max_rocks = parse_int(p + 9, 0);
                else if (streq_n(p, "kind_swap", 9)) cfg_kind_swap = parse_int(p + 9, 1);
                while (*p && *p != '\n') p++;
            }
        }
    }
    _ZN2nn2fs9CloseFileENS0_10FileHandleE(h);
}

// ---- game tables ----
static u64 g_main;
static u64 rd64(u64 a) { return *(volatile u64 *)a; }

static u8 *row_of(u64 t, u32 id) {
    u32 min = *(volatile u16 *)(t + 0x1f8), n = *(volatile u32 *)(t + 0x1d8);
    if (id < min || id - min >= n) return 0;
    u64 rows = rd64(t + 0x1e0);
    return rows ? (u8 *)rd64(rows + 8ull * (id - min)) : 0;
}
static u8 *hdr_of(u8 *row) { u32 o = *(u32 *)row; return o ? row - o : 0; }
static u32 row_len(u8 *row) { u8 *h = hdr_of(row); return h ? *(u32 *)(h + 4) : 0; }
static int row_index(u8 *row) {   // as the game computes it (0x21f5dc4-0x21f5e04)
    u8 *h = hdr_of(row); if (!h) return -1;
    u32 len = *(u32 *)(h + 4); u16 nf = *(u16 *)(h + 8);
    u8 *d = h + 8ull * nf + (h[0xa] ? 0x1c : 0xc);
    if (!len || row < d) return -1;
    return (int)((u64)(row - d) / len);
}

static u64 fg_table(void) { return rd64(g_main + G_FGMAIN); }
static u64 ip_table(void) { u64 g = rd64(g_main + GOT_ITEMPARAM); return g ? rd64(g) : 0; }

static u16 *g_kinds; static u32 g_nkinds;
static int g_rock_kind_idx[NROCK];
static u16 g_rock_kind_own[NROCK], g_tree_kind;

// Field object kinds: like items, the game caches each FgMainParam row's kind (by row index) and decides what a tool
// does to a field object from it (0x113db50 reads it; the shovel's target query 0x127d05c branches on it). A rock's
// kind says "hit it". Rocks get the kind of an oak sapling (PltTreeOak0, 0xea65): saplings dig up with a shovel
// without fruit and can't be chopped. The globals hold the cache's count and the pointer to its heap array.
#define G_FGKIND_N        0x50503b8   // u32 count
#define G_FGKIND          0x50503c0   // u16 *kinds
#define SAPLING_FG        0xea65
static u16 *g_fgkinds; static int g_rock_fgk_idx[NROCK]; static u16 g_rock_fgk_own[NROCK], g_sapling_fgk;
static u8 *g_fgrow[NROCK];
static u64 g_why;   // the value behind the last failed check, for the log
#define FAIL(code, v) do { g_why = (u64)(v); return -(code); } while (0)
// All tables there and shaped as expected, the kind values found: 1. Not yet: 0. A check failed: -code (g_why says
// what it saw); the caller retries for a while, since a table can be half filled while it loads. Writes nothing.
static int setup_tables(void) {
    u64 fg = fg_table(), ip = ip_table(), kc = rd64(g_main + GOT_KINDCACHE);
    if (!fg || !ip || !kc) return 0;
    u32 nk = *(volatile u32 *)kc; u16 *kinds = (u16 *)rd64(kc + 8);
    if (!nk || !kinds || !*(volatile u32 *)(fg + 0x1d8) || !*(volatile u32 *)(ip + 0x1d8)) return 0;
    u32 nfk = *(volatile u32 *)(g_main + G_FGKIND_N); u16 *fk = (u16 *)rd64(g_main + G_FGKIND);
    if (!nfk || !fk) return 0;
    u8 *sap = row_of(fg, SAPLING_FG);
    if (!sap || row_len(sap) != FG_ROW_LEN || *(u16 *)(sap + FG_ID) != SAPLING_FG) FAIL(11, sap ? row_len(sap) : 0);
    int si = row_index(sap); if (si < 0 || (u32)si >= nfk) FAIL(12, ((u64)(u32)si << 32) | nfk);
    u8 *tree = row_of(ip, TREE_REF_ITEM);
    if (!tree) FAIL(1, *(volatile u32 *)(ip + 0x1d8));
    if (row_len(tree) != IP_ROW_LEN) FAIL(2, row_len(tree));
    int ti = row_index(tree); if (ti < 0 || (u32)ti >= nk) FAIL(3, ((u64)(u32)ti << 32) | nk);
    for (int i = 0; i < NROCK; i++) {
        u8 *f = row_of(fg, ROCK_FG[i]);
        if (!f) FAIL(4, ((u64)i << 32) | *(volatile u32 *)(fg + 0x1d8));
        if (row_len(f) != FG_ROW_LEN) FAIL(5, ((u64)i << 32) | row_len(f));
        if (*(u16 *)(f + FG_ID) != ROCK_FG[i]) FAIL(6, ((u64)i << 32) | *(u16 *)(f + FG_ID));
        g_fgrow[i] = f;
        int fi = row_index(f); if (fi < 0 || (u32)fi >= nfk) FAIL(13, ((u64)(u32)fi << 32) | nfk);
        g_rock_fgk_idx[i] = fi; g_rock_fgk_own[i] = fk[fi];
        u8 *it = row_of(ip, ROCK_ITEM[i]);
        if (!it) FAIL(7, i);
        if (row_len(it) != IP_ROW_LEN) FAIL(8, ((u64)i << 32) | row_len(it));
        if (*(u16 *)(it + 280) != ROCK_ITEM[i]) FAIL(9, ((u64)i << 32) | *(u16 *)(it + 280));
        int k = row_index(it); if (k < 0 || (u32)k >= nk) FAIL(10, ((u64)(u32)k << 32) | nk);
        g_rock_kind_idx[i] = k; g_rock_kind_own[i] = kinds[k];
    }
    g_kinds = kinds; g_nkinds = nk; g_tree_kind = kinds[ti];
    g_fgkinds = fk; g_sapling_fgk = fk[si];
    return 1;
}
static void patch_rows(void) {
    for (int i = 0; i < NROCK; i++) {
        *(u16 *)(g_fgrow[i] + FG_DIG_A) = ROCK_ITEM[i];
        *(u16 *)(g_fgrow[i] + FG_DIG_B) = ROCK_ITEM[i];
        *(u16 *)(g_fgrow[i] + FG_DIG_C) = ROCK_ITEM[i];
        g_fgkinds[g_rock_fgk_idx[i]] = g_sapling_fgk;
    }
    log2("rock rows patched; tree kind ", g_tree_kind, " rock item kind ", g_rock_kind_own[0]);
    log2("rock field kind ", g_rock_fgk_own[0], " now sapling field kind ", g_sapling_fgk);
}

// ---- rocks on the island ----
// The game's own tile read (0x195033c -> 0x11e4f58): fields = [[main+GOT_FIELDS]]; the main field's map is at
// fields+0x1f8; its item layers are at map+0xc8+layer*16 (pointer at +8). A layer holds at +0x28 an object whose
// vt[0] gives the tile store and vt[2] says whether it is ready. The store's vt[3] is the width, vt[4] the height,
// vt[5](x, y) a byte offset into the items at [store+8], 8 bytes each, u16 id first.
#define GOT_FIELDS        0x4ab27a8
#define FIELDS_MAIN       0x1f8
#define MAP_LAYER0        0xd0
#define LAYER_HOLDER      0x28
#define MAIN_TEXT_END     0x3f07000
#define MAIN_END          0x5a05a18

typedef u64 (*vfn0)(u64);
typedef u64 (*vfn2)(u64, u32, u32);
static int in_main(u64 a, u64 lo, u64 hi) { return a >= g_main + lo && a < g_main + hi; }
// The method in vtable slot `slot` of obj, or 0 unless the vtable is in main's data and the method in main's code.
static u64 vmethod(u64 obj, int slot) {
    u64 vt = rd64(obj);
    if (!in_main(vt, MAIN_TEXT_END, MAIN_END)) return 0;
    u64 f = rd64(vt + 8ull * slot);
    return in_main(f, 0, MAIN_TEXT_END) ? f : 0;
}

// Rocks on the island now, or -1 while unknown (no island loaded; planting is then allowed).
static int field_rock_count(void) {
    u64 g = rd64(g_main + GOT_FIELDS); if (!g) return -1;
    u64 fields = rd64(g); if (!fields) return -1;
    u64 map = rd64(fields + FIELDS_MAIN); if (!map) return -1;
    u64 layer = rd64(map + MAP_LAYER0); if (!layer) return -1;
    u64 holder = layer + LAYER_HOLDER;
    u64 f_store = vmethod(holder, 0), f_ready = vmethod(holder, 2);
    if (!f_store || !f_ready || !(((vfn0)f_ready)(holder) & 1)) return -1;
    u64 st = ((vfn0)f_store)(holder); if (!st) return -1;
    u64 f_w = vmethod(st, 3), f_h = vmethod(st, 4), f_off = vmethod(st, 5);
    if (!f_w || !f_h || !f_off) return -1;
    u32 w = (u32)((vfn0)f_w)(st), h = (u32)((vfn0)f_h)(st);
    u64 items = rd64(st + 8);
    if (!w || !h || w > 2048 || h > 2048 || !items) return -1;
    vfn2 off = (vfn2)f_off;
    // The store is a plain grid: read it straight when the offsets are linear in x and y (checked at the corners and
    // the middle), else ask the store for each tile.
    s64 o0 = (s64)off(st, 0, 0), dx = (s64)off(st, 1 % w, 0) - o0, dy = (s64)off(st, 0, 1 % h) - o0;
    int linear = (s64)off(st, w - 1, h - 1) == o0 + dx * (w - 1) + dy * (h - 1)
              && (s64)off(st, w / 2, h / 3) == o0 + dx * (w / 2) + dy * (h / 3)
              && (s64)off(st, w - 1, 0) == o0 + dx * (w - 1);
    int n = 0;
    for (u32 y = 0; y < h; y++)
        for (u32 x = 0; x < w; x++) {
            s64 o = linear ? o0 + dx * x + dy * y : (s64)off(st, x, y);
            u16 id = *(volatile u16 *)(items + o);
            if (id >= 0xeb12 && id <= 0xeb16) n++;   // StoneA-E
        }
    return n;
}

static void set_plantable(int on) {
    if (!cfg_kind_swap) return;
    for (int i = 0; i < NROCK; i++) g_kinds[g_rock_kind_idx[i]] = on ? g_tree_kind : g_rock_kind_own[i];
}

// Probe: the dig-up path (0x23c43c4 -> 0x22273f8, which reads DigItem through 0x114c4c0) runs only while bit 32 of a
// per-index 64-bit flag word is set: index = the s16 at [[main+0x4ab6298]] (-1: off), words at [[main+0x4ac39f8]]
// (index 0x100 and up read word 0). Otherwise the dug field object itself is handed on as the item.
#define GOT_GATE_IDX      0x4ab6298
#define GOT_GATE_BITS     0x4ac39f8
static u64 gate_state(void) {
    u64 pi = rd64(g_main + GOT_GATE_IDX), pb = rd64(g_main + GOT_GATE_BITS);
    if (!pi || !pb) return 0xdead;
    s64 idx = *(volatile short *)pi;
    if (idx == -1) return 0xffff;
    u64 w = pb + ((u64)idx < 0x100 ? 8ull * (u64)idx : 0);
    return ((u64)(u16)idx << 16) | (*(volatile u32 *)(w + 4) & 1);
}

// ---- the per-frame hook ----
typedef u64 (*npad_fn)(void *, s64, const void *);
static npad_fn g_npad_orig;
static int g_state;           // 0 waiting for the tables, 1 running, -1 off
static u32 g_calls, g_busy, g_fails;
static int g_plantable = -1, g_rocks = -2;

static NOINLINE void tick(void) {
    if (g_state < 0 || (++g_calls & 15)) return;
    if (__atomic_exchange_n(&g_busy, 1, __ATOMIC_ACQUIRE)) return;
    if (g_state == 0) {
        int r = setup_tables();
        if (r < 0) {   // retry 1200 checks (about 10 min at ACNH's 30 fps, half that at 60): the title screen may come
                       // before the tables are whole. Log each new failure (code or value changed) and the last one.
            static u64 last;
            u64 now = ((u64)-r << 48) ^ g_why;
            if (g_fails++ == 0 || now != last) log2("table check failed: code ", (u64)-r, " saw ", g_why);
            last = now;
            if (g_fails >= 1200) { log2("tables not as expected: off; code ", (u64)-r, " saw ", g_why); g_state = -1; }
        } else if (r > 0) {
            if (g_fails) log2("tables fine after failed checks: ", g_fails, "", 0);
            read_ini();
            log2("enabled ", (u64)cfg_enabled, " max_rocks ", (u64)cfg_max_rocks);
            if (!cfg_kind_swap) dbg("[movable-rocks] test: kind_swap 0, rock items keep their kind");
            if (!cfg_enabled) { dbg("[movable-rocks] off by ini"); g_state = -1; }
            else { patch_rows(); g_state = 1; }
        }
    }
    if (g_state == 1 && (g_calls & 63) == 0) {   // about once a second
        int n = field_rock_count();
        if (n > g_seen_max) { g_seen_max = n; if (!cfg_max_rocks) log2("most rocks seen ", (u64)n, "", 0); }
        int cap = cfg_max_rocks ? cfg_max_rocks : (g_seen_max > VANILLA_ROCKS ? g_seen_max : VANILLA_ROCKS);
        int on = n < 0 || n < cap;
        if (on != g_plantable || n != g_rocks) {
            if (on != g_plantable) set_plantable(on);
            g_plantable = on; g_rocks = n;
            log2("plantable ", (u64)on, " rocks ", (u64)(s64)n);
            log2("cap ", (u64)cap, "", 0);
            log2("dig gate (index << 16 | bit) ", gate_state(), "", 0);
        }
    }
    __atomic_store_n(&g_busy, 0, __ATOMIC_RELEASE);
}
static u64 npad_hook(void *states, s64 count, const void *id) {
    u64 r = g_npad_orig(states, count, id);
    tick();
    return r;
}

// ---- DT_INIT ----
extern EXPORT char nndetailRoGetRoDataStart[];
__attribute__((visibility("hidden"))) void mr_init(void) {
    u64 base = (u64)nndetailRoGetRoDataStart - OFF_EXPORT;
    if (!streq_n((const char *)(base + OFF_CHECKSTR), "FgMainParam.bcsv", 17)) { dbg("[movable-rocks] not ACNH 3.0.3 main: off"); return; }
    g_main = base;
    u64 *slot = (u64 *)(base + GOT_NPAD_FULL);
    if (!*slot) { dbg("[movable-rocks] npad slot empty: off"); return; }
    g_npad_orig = (npad_fn)*slot;
    *slot = (u64)npad_hook;
    log2("main ", base, " npad was ", (u64)g_npad_orig);
}
