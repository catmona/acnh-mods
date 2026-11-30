// Movable rocks for Animal Crossing: New Horizons 3.0.3 (main build ff1d1c05670db6021c85b624a710b963).
// Loads as exefs subsdk8. It writes no game code: at DT_INIT it wraps one GOT slot in main's data (the controller
// read, called every frame) and chains to the old pointer. Rocks stay vanilla: without fruit a shovel or axe hits them.
//   - Pick-up: when a rock tile vanishes from the island while the local player's fruit-power counter drops (the
//     vanilla fruit-powered rock break), the module gives the matching GardenEditStone item through the game's own
//     pocket add (called through a computed pointer), stamped with today's game day.
//   - Plant: GardenEditStone items read as Kind_Tree (item kind cache), so the pocket offers Plant; each rock row's
//     BuryItem is its item, so the plant lookup finds the rock. At max_rocks rocks they read as their own kind again.
//   - Day change (5 AM, like the island's own rock refill): stamped rock items from an earlier day are removed from
//     every player's pockets and home storage. Unstamped ones (from elsewhere) are left alone.
// Cost: the island walk is split over 8 hook calls (one slice of rows every 2nd call); see the README for measurements
// (ini `debug = 1` logs the max and average per minute).
// Settings: content:/movable-rocks.ini (romfs), read once the tables are loaded.

typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef unsigned long long u64;
typedef long long s64;
typedef signed char s8;
#define EXPORT __attribute__((visibility("default")))
#define NOINLINE __attribute__((noinline))

// ======== main offsets (3.0.3); each with the code it was read from ========
// Module and version
#define OFF_EXPORT        0x320       // nndetailRoGetRoDataStart, a main export: main's base
#define OFF_CHECKSTR      0x3f86dea   // "FgMainParam.bcsv" in main's rodata: checks the base and the game version
#define MAIN_TEXT_END     0x3f07000   // end of main's code (vtable methods must be below it)
#define MAIN_END          0x5a05a18   // end of main's data + bss (vtables must be in [MAIN_TEXT_END, MAIN_END))
// The hook
#define GOT_NPAD_FULL     0x4ae1260   // nn::hid::GetNpadStates(NpadFullKeyState*, int, const u32&), PLT 0x3f05550
// Tables. A loaded table: +0x1d8 u32 count, +0x1e0 row pointer array by (id - min id), +0x1f8 u16 min id; a row's
// first u32 is its offset back to the bcsv header.
#define G_FGMAIN          0x5050358   // the FgMainParam table object (its file name method 0x1143d64; set in 0x1130d30)
#define GOT_ITEMPARAM     0x4ac0428   // &g_itemparam; [g_itemparam] = the ItemParam table (0x21f5d7c)
#define GOT_KINDCACHE     0x4ac00c8   // item kind cache {u32 count; u16 *kinds at +8}, by ItemParam row (0x21f5e0c)
#define TBL_COUNT         0x1d8
#define TBL_ROWS          0x1e0
#define TBL_MIN_ID        0x1f8
#define FG_ROW_LEN        244
#define IP_ROW_LEN        548
#define FG_BURY           20          // FgMainParam u16 BuryItem (CRCPedia 0x6ac5a6df): the item that plants as this object
#define FG_ID             44          // FgMainParam u16: the row's field item id
#define IP_ID             280         // ItemParam u16: the row's item id
#define TREE_REF_ITEM     2799        // PltOak4, a Kind_Tree item: its cached kind is the value to copy
// The island's field items (the game's tile read 0x195033c -> 0x11e4f58): fields = [[main+GOT_FIELDS]], main field
// map at fields+0x1f8, item layer 0 at map+0xd0; the layer's object at +0x28: vt[0] = tile store, vt[2] = ready.
// Store: vt[3] width, vt[4] height, vt[5](x, y) byte offset into the items at [store+8], 8 bytes each, u16 id first.
#define GOT_FIELDS        0x4ab27a8
#define FIELDS_MAIN       0x1f8
#define MAP_LAYER0        0xd0
#define LAYER_HOLDER      0x28
#define STORE_ITEMS       8
// Players (0x25738b0, 0x2573a50, 0x24830c0, 0x2235d54, 0x221de88, 0x221e380)
// The PlayerId add 0x25738b0 -> 0x2573a50 refuses every player in play (its filter 0x2407c6c mode 2 is the in-play
// bit mask [mgr+0x431fc0]), so it can't give to the player who broke the rock (round 11b). Its core is used instead:
#define F_POCKET_PUT      0x26faa50   // bool (pockets base, const Item*, u8 *page out, u32 *slot out, NULL): the pockets'
                                      // own add (stacks, keeps to the unlocked slots); 0x2573a50 calls it inside the gate
#define F_PLAYER_DATA     0x24830c0   // void *(player manager, const PlayerId*, 1): a player's data, 0 if none
#define G_PLAYER_MGR      0x54021a0   // u64: the player manager (GOT 0x4ab4f78)
#define G_SAVE_ROOT       0x5474040   // u64: save root; [root+0x20] = the default item holder (0x2573a50)
#define G_PLAYER_INFO     0x53ee400   // u64: per-player runtime info, PI_STRIDE bytes each (GOT 0x4ab4fb8)
#define G_MAIN_PID        0x538e168   // u8: the player id the game falls back to offline (0x2235d54; GOT 0x4ab5038)
#define PI_STRIDE         0x13f0
#define PI_FRUIT          8           // s32 fruit power 0..10 (eating adds, 0x221e35c; a powered break takes 1, 0x221e478)
#define PI_VALID_A        0x13d4      // u8, u8: both set for a player that is there
#define PI_VALID_B        0x13d6
#define ROOT_HOLDER       0x20
#define PD_HOLDER         0x194b0     // player data + this = the player's item holder h (if [h+8] is 0 the game uses the root's)
// Item holder h (0x2573a50 pockets, 0x257c230 / 0x257bfc0 home storage). Each region = [h+R] + [h+R+8]; its gate
// object g = [h+G]: write lock [g+0x10] vt[0] (bool), change notice [g+0x20] vt[4](&{[h+R], [h+R+8], size}),
// unlock [g+0x18] vt[0] (only if the lock said true).
#define H_POCKETS         0x78
#define H_POCKETS_GATE    0x98
#define H_STORAGE         0x158
#define H_STORAGE_GATE    0x178
#define GATE_LOCK         0x10
#define GATE_UNLOCK       0x18
#define GATE_NOTICE       0x20
#define POCKETS_SIZE      0x17c       // pocket 2 slots +0 (count u32 +0xa0), pocket 1 slots +0xb8 (count u32 +0x158)
#define POCKET2_COUNT     0xa0
#define POCKET1_SLOTS     0xb8
#define POCKET1_COUNT     0x158
#define POCKET_MAX        20
#define STORAGE_SIZE      0x11944     // slots +0, capacity u32 +0x11940, at most 9000
#define STORAGE_COUNT     0x11940
#define STORAGE_MAX       9000
#define ITEM_EMPTY        0xfffe

#define NROCK 5
static const u16 ROCK_FG[NROCK]   = { 0xeb12, 0xeb13, 0xeb16, 0xeb15, 0xeb14 };  // StoneA, B, C, D, E
static const u16 ROCK_ITEM[NROCK] = { 14136, 1142, 1144, 1146, 1147 };           // GardenEditStone, B, C, D, E
#define ROCK_FG_MIN 0xeb12
#define ROCK_FG_MAX 0xeb16

// ======== freestanding helpers ========
__attribute__((visibility("hidden"))) void *memcpy(void *d, const void *s, unsigned long n) { u8 *a = d; const u8 *b = s; while (n--) *a++ = *b++; return d; }
__attribute__((visibility("hidden"))) void *memset(void *d, int c, unsigned long n) { u8 *a = d; while (n--) *a++ = (u8)c; return d; }
static int streq_n(const char *a, const char *b, unsigned n) { while (n--) if (*a++ != *b++) return 0; return 1; }

// svcOutputDebugString. ACNH's npdm grants svc 0x27 (checked in the npdm QoL Enhancements ships), and the module
// ignores its result, so a refused log costs nothing. Release builds log only events (see `debug`).
static void dbg(const char *s) {
    u64 n = 0; while (s[n]) n++;
    register const char *x0 __asm__("x0") = s;
    register u64 x1 __asm__("x1") = n;
    __asm__ volatile("svc #0x27" : "+r"(x0) : "r"(x1) : "memory");
}
static char *put_s(char *p, const char *s) { while (*s) *p++ = *s++; return p; }
static char *put_x(char *p, u64 v) {
    char t[16]; int n = 0;
    do { t[n++] = "0123456789abcdef"[v & 15]; v >>= 4; } while (v);
    *p++ = '0'; *p++ = 'x'; while (n) *p++ = t[--n]; return p;
}
static char *put_d(char *p, u64 v) {
    char t[20]; int n = 0;
    do { t[n++] = (char)('0' + v % 10); v /= 10; } while (v);
    while (n) *p++ = t[--n]; return p;
}
static void log2(const char *a, u64 v, const char *b, u64 w) {
    char buf[160]; char *p = put_s(buf, "[movable-rocks] "); p = put_s(p, a); p = put_x(p, v);
    if (b && *b) { p = put_s(p, b); p = put_x(p, w); }
    *p = 0; dbg(buf);
}
static int cfg_debug;   // ini `debug = 1` (not in the shipped ini): per-scan lines and the cost per minute
#define DLOG(...) do { if (cfg_debug) log2(__VA_ARGS__); } while (0)

// ======== sdk imports (all also imported by main, so every loader resolves them) ========
typedef struct { void *h; } FileHandle;
EXPORT u32 _ZN2nn2fs8OpenFileEPNS0_10FileHandleEPKci(FileHandle *out, const char *path, int mode);
EXPORT u32 _ZN2nn2fs11GetFileSizeEPlNS0_10FileHandleE(s64 *out, FileHandle h);
EXPORT u32 _ZN2nn2fs8ReadFileENS0_10FileHandleElPvm(FileHandle h, s64 off, void *buf, u64 size);
EXPORT void _ZN2nn2fs9CloseFileENS0_10FileHandleE(FileHandle h);
EXPORT void *_ZN2nn2os16GetCurrentThreadEv(void);
EXPORT u64 nnosGetSystemTick(void);
EXPORT s64 nnosGetSystemTickFrequency(void);
typedef struct { s64 t; } PosixTime;
typedef struct { short year; s8 month, day, hour, minute, second; s8 pad; } CalendarTime;
typedef struct { u8 b[0x20]; } CalendarAdditionalInfo;   // 0x18 in the sdk; room to spare
EXPORT u32 _ZN2nn4time23StandardUserSystemClock14GetCurrentTimeEPNS0_9PosixTimeE(PosixTime *out);
EXPORT u32 _ZN2nn4time14ToCalendarTimeEPNS0_12CalendarTimeEPNS0_22CalendarAdditionalInfoERKNS0_9PosixTimeE(
    CalendarTime *out, CalendarAdditionalInfo *info, const PosixTime *t);

// ======== settings ========
// max_rocks 0 (the default): the island's own count, the most rocks seen on it since the game started, at least
// VANILLA_ROCKS. A plant is refused at the cap, so planting never raises what was seen.
#define VANILLA_ROCKS 6
static int cfg_enabled = 1, cfg_max_rocks = 0;
static int cfg_any_thread = 0;    // test switch, not in the shipped ini: 1 changes pockets from any thread
static int cfg_probe = 0;         // test switch, not in the shipped ini: 1 = log-only probe, the module changes nothing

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
                else if (streq_n(p, "debug", 5)) cfg_debug = parse_int(p + 5, 0);
                else if (streq_n(p, "any_thread", 10)) cfg_any_thread = parse_int(p + 10, 0);
                else if (streq_n(p, "probe", 5)) cfg_probe = parse_int(p + 5, 0);
                while (*p && *p != '\n') p++;
            }
        }
    }
    _ZN2nn2fs9CloseFileENS0_10FileHandleE(h);
}

// ======== reads ========
static u64 g_main;
static u64 rd64(u64 a) { return a ? *(volatile u64 *)a : 0; }
static u32 rd32(u64 a) { return a ? *(volatile u32 *)a : 0; }
static int in_main(u64 a, u64 lo, u64 hi) { return a >= g_main + lo && a < g_main + hi; }
// The method in vtable slot `slot` of obj, or 0 unless obj is set, its vtable is in main's data and the method in
// main's code. Every virtual call the module makes goes through this.
static u64 vmethod(u64 obj, int slot) {
    if (!obj) return 0;
    u64 vt = rd64(obj);
    if (!in_main(vt, MAIN_TEXT_END, MAIN_END)) return 0;
    u64 f = rd64(vt + 8ull * slot);
    return in_main(f, 0, MAIN_TEXT_END) ? f : 0;
}
typedef u64 (*vfn0)(u64);
typedef u64 (*vfn1p)(u64, void *);
typedef u64 (*vfn2)(u64, u32, u32);

// ======== game tables ========
static u8 *row_of(u64 t, u32 id) {
    if (!t) return 0;
    u32 min = *(volatile u16 *)(t + TBL_MIN_ID), n = rd32(t + TBL_COUNT);
    if (id < min || id - min >= n) return 0;
    u64 rows = rd64(t + TBL_ROWS);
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
static u64 ip_table(void) { return rd64(rd64(g_main + GOT_ITEMPARAM)); }
static u64 kind_cache(void) { return rd64(g_main + GOT_KINDCACHE); }

static u64 g_fg, g_ip, g_kc;     // the tables as set up; B5: if any of these moves, the module stops writing
static u16 *g_kinds; static u32 g_nkinds;
static int g_rock_kind_idx[NROCK];
static u16 g_rock_kind_own[NROCK], g_tree_kind;
static u8 *g_fgrow[NROCK];
static u64 g_why;   // the value behind the last failed check, for the log
#define FAIL(code, v) do { g_why = (u64)(v); return -(code); } while (0)
// All tables there and shaped as expected, the kind values found: 1. Not yet: 0. A check failed: -code (g_why says
// what it saw); the caller retries for a while, since a table can be half filled while it loads. Writes nothing.
static int setup_tables(void) {
    u64 fg = fg_table(), ip = ip_table(), kc = kind_cache();
    if (!fg || !ip || !kc) return 0;
    u32 nk = rd32(kc); u16 *kinds = (u16 *)rd64(kc + 8);
    if (!nk || !kinds || !rd32(fg + TBL_COUNT) || !rd32(ip + TBL_COUNT)) return 0;
    u8 *tree = row_of(ip, TREE_REF_ITEM);
    if (!tree) FAIL(1, rd32(ip + TBL_COUNT));
    if (row_len(tree) != IP_ROW_LEN) FAIL(2, row_len(tree));
    int ti = row_index(tree); if (ti < 0 || (u32)ti >= nk) FAIL(3, ((u64)(u32)ti << 32) | nk);
    for (int i = 0; i < NROCK; i++) {
        u8 *f = row_of(fg, ROCK_FG[i]);
        if (!f) FAIL(4, ((u64)i << 32) | rd32(fg + TBL_COUNT));
        if (row_len(f) != FG_ROW_LEN) FAIL(5, ((u64)i << 32) | row_len(f));
        if (*(u16 *)(f + FG_ID) != ROCK_FG[i]) FAIL(6, ((u64)i << 32) | *(u16 *)(f + FG_ID));
        g_fgrow[i] = f;
        u8 *it = row_of(ip, ROCK_ITEM[i]);
        if (!it) FAIL(7, i);
        if (row_len(it) != IP_ROW_LEN) FAIL(8, ((u64)i << 32) | row_len(it));
        if (*(u16 *)(it + IP_ID) != ROCK_ITEM[i]) FAIL(9, ((u64)i << 32) | *(u16 *)(it + IP_ID));
        int k = row_index(it); if (k < 0 || (u32)k >= nk) FAIL(10, ((u64)(u32)k << 32) | nk);
        g_rock_kind_idx[i] = k; g_rock_kind_own[i] = kinds[k];
    }
    g_kinds = kinds; g_nkinds = nk; g_tree_kind = kinds[ti];
    g_fg = fg; g_ip = ip; g_kc = kc;
    return 1;
}
// B5: the tables can be rebuilt (a reload frees the old ones). Same objects, same arrays, same rows, or stop.
static int tables_same(void) {
    if (fg_table() != g_fg || ip_table() != g_ip || kind_cache() != g_kc) return 0;
    if ((u16 *)rd64(g_kc + 8) != g_kinds || rd32(g_kc) != g_nkinds) return 0;
    for (int i = 0; i < NROCK; i++) if (row_of(g_fg, ROCK_FG[i]) != g_fgrow[i]) return 0;
    return 1;
}
static void patch_rows(void) {
    for (int i = 0; i < NROCK; i++) *(u16 *)(g_fgrow[i] + FG_BURY) = ROCK_ITEM[i];
    log2("rock rows patched (BuryItem); tree kind ", g_tree_kind, " rock item kind ", g_rock_kind_own[0]);
}
static void set_plantable(int on) {
    for (int i = 0; i < NROCK; i++) g_kinds[g_rock_kind_idx[i]] = on ? g_tree_kind : g_rock_kind_own[i];
}
static int rock_index_fg(u16 id) { for (int i = 0; i < NROCK; i++) if (ROCK_FG[i] == id) return i; return -1; }
static int is_rock_item(u16 id) { for (int i = 0; i < NROCK; i++) if (ROCK_ITEM[i] == id) return 1; return 0; }

// ======== rocks on the island: one pass over the tiles, split into NSLICE slices of rows ========
#define NSLICE 8
#define MAX_TRACK 64
typedef struct { u32 tile; u16 id; } RockTile;
typedef struct { u64 store; u32 w, h; int n, over; RockTile r[MAX_TRACK]; } Scan;
static struct { u64 holder, store, items; u32 w, h; int linear; s64 o0, dx, dy; vfn2 off; } g_walk;

// The tile store of the island's item layer 0 and the object holding it, or 0 while there is none or it isn't ready.
static u64 layer_store(u64 *holder_out) {
    u64 map = rd64(rd64(rd64(g_main + GOT_FIELDS)) + FIELDS_MAIN);
    u64 layer = rd64(map ? map + MAP_LAYER0 : 0);
    if (!layer) return 0;
    u64 holder = layer + LAYER_HOLDER;
    u64 f_store = vmethod(holder, 0), f_ready = vmethod(holder, 2);
    if (!f_store || !f_ready || !(((vfn0)f_ready)(holder) & 1)) return 0;
    *holder_out = holder;
    return ((vfn0)f_store)(holder);
}
// Starts a pass: the store's size and item array, and whether its offsets are linear in x and y (checked at the
// corners and the middle; then the walk reads the grid straight, else it asks the store for each tile).
static int pass_begin(Scan *s) {
    u64 holder = 0, st = layer_store(&holder);
    if (!st) return 0;
    u64 f_w = vmethod(st, 3), f_h = vmethod(st, 4), f_off = vmethod(st, 5);
    if (!f_w || !f_h || !f_off) return 0;
    u32 w = (u32)((vfn0)f_w)(st), h = (u32)((vfn0)f_h)(st);
    u64 items = rd64(st + STORE_ITEMS);
    if (!w || !h || w > 2048 || h > 2048 || !items) return 0;
    vfn2 off = (vfn2)f_off;
    s64 o0 = (s64)off(st, 0, 0), dx = (s64)off(st, 1 % w, 0) - o0, dy = (s64)off(st, 0, 1 % h) - o0;
    g_walk.linear = (s64)off(st, w - 1, h - 1) == o0 + dx * (w - 1) + dy * (h - 1)
                 && (s64)off(st, w / 2, h / 3) == o0 + dx * (w / 2) + dy * (h / 3)
                 && (s64)off(st, w - 1, 0) == o0 + dx * (w - 1);
    g_walk.holder = holder; g_walk.store = st; g_walk.items = items; g_walk.w = w; g_walk.h = h;
    g_walk.o0 = o0; g_walk.dx = dx; g_walk.dy = dy; g_walk.off = off;
    s->n = 0; s->over = 0; s->store = st; s->w = w; s->h = h;
    return 1;
}
// Before each later slice: still the same store and item array (a map change between slices ends the pass).
static int pass_still(void) {
    u64 holder = 0, st = layer_store(&holder);
    return st && holder == g_walk.holder && st == g_walk.store && rd64(st + STORE_ITEMS) == g_walk.items;
}
// Rows [y0, y1): appends the rocks (tile = y * w + x, in tile order) and returns how many it saw.
static int walk_rows(Scan *s, u32 y0, u32 y1) {
    int n = 0; u32 w = g_walk.w; u64 items = g_walk.items;
    for (u32 y = y0; y < y1; y++)
        for (u32 x = 0; x < w; x++) {
            s64 o = g_walk.linear ? g_walk.o0 + g_walk.dx * x + g_walk.dy * y : (s64)g_walk.off(g_walk.store, x, y);
            u16 id = *(volatile u16 *)(items + o);
            if (id >= ROCK_FG_MIN && id <= ROCK_FG_MAX) {
                if (s->n < MAX_TRACK) { s->r[s->n].tile = y * w + x; s->r[s->n].id = id; s->n++; } else s->over = 1;
                n++;
            }
        }
    return n;
}

// ======== players ========
static u64 player_info(int idx) { u64 b = rd64(g_main + G_PLAYER_INFO); return b ? b + (u64)idx * PI_STRIDE : 0; }
static int player_there(int idx) {
    u64 p = player_info(idx);
    return p && *(volatile u8 *)(p + PI_VALID_A) && *(volatile u8 *)(p + PI_VALID_B);
}
// The local player: the id the game uses offline (main+G_MAIN_PID), else the first player that is there; -1 if none.
static int local_player(void) {
    int i = *(volatile u8 *)(g_main + G_MAIN_PID);
    if (i < 8 && player_there(i)) return i;
    for (i = 0; i < 8; i++) if (player_there(i)) return i;
    return -1;
}
static int fruit_of(int idx) { u64 p = player_info(idx); return p ? (int)rd32(p + PI_FRUIT) : -1; }
typedef u64 (*player_data_fn)(u64 mgr, const u8 *pid, u32 one);
// Player idx's item holder as the game picks it (0x2573a50), or the root's for idx -1; 0 if none.
static u64 holder_of(int idx) {
    u64 root = rd64(g_main + G_SAVE_ROOT);
    u64 root_h = root ? rd64(root + ROOT_HOLDER) : 0;
    if (idx < 0) return root_h;
    u64 mgr = rd64(g_main + G_PLAYER_MGR);
    if (!mgr || !player_there(idx)) return 0;
    u8 pid[8] = { (u8)idx };
    u64 pd = ((player_data_fn)(g_main + F_PLAYER_DATA))(mgr, pid, 1);
    if (!pd) return 0;
    return rd64(pd + PD_HOLDER + 8) ? pd + PD_HOLDER : root_h;
}

static void *g_init_thread;
static int main_thread_ok(void) {
    return cfg_any_thread || (g_init_thread && _ZN2nn2os16GetCurrentThreadEv() == g_init_thread);
}

// ======== the game day: the local date of (now - 5 h), as days since 2020-01-01; -1 if the clock can't be read ========
static int days_from_civil(int y, int m, int d) {   // H. Hinnant's algorithm, days since 1970-01-01
    y -= m <= 2;
    int era = (y >= 0 ? y : y - 399) / 400;
    int yoe = y - era * 400;
    int doy = (153 * (m + (m > 2 ? -3 : 9)) + 2) / 5 + d - 1;
    int doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    return era * 146097 + doe - 719468;
}
static int game_day(void) {
    PosixTime t; CalendarTime c; CalendarAdditionalInfo ai;
    if (_ZN2nn4time23StandardUserSystemClock14GetCurrentTimeEPNS0_9PosixTimeE(&t)) return -1;
    t.t -= 5 * 3600;
    if (_ZN2nn4time14ToCalendarTimeEPNS0_12CalendarTimeEPNS0_22CalendarAdditionalInfoERKNS0_9PosixTimeE(&c, &ai, &t)) return -1;
    if (c.month < 1 || c.month > 12 || c.day < 1 || c.day > 31) return -1;
    int d = days_from_civil(c.year, c.month, c.day) - days_from_civil(2020, 1, 1);
    return d >= 0 && d < 0x10000 ? d : -1;
}
// A given rock item carries STAMP_TAG << 16 | day in its u32 FreeParam (item +4); vanilla rock items have 0 there.
#define STAMP_TAG 0x4d52   // "MR"

// ======== giving and removing ========
typedef struct { u16 id; u8 sys, add; u32 free; } Item;
// A region's gate, checked before any write: the game's write pattern is lock, change notice, write, unlock if locked.
typedef struct { u64 lk, ul, nt, f_lk, f_ul, f_nt; } Gate;
static int gate_of(u64 h, int gate_off, Gate *g) {
    u64 gate = rd64(h + gate_off);
    g->lk = gate ? rd64(gate + GATE_LOCK) : 0;
    g->ul = gate ? rd64(gate + GATE_UNLOCK) : 0;
    g->nt = gate ? rd64(gate + GATE_NOTICE) : 0;
    g->f_lk = vmethod(g->lk, 0); g->f_ul = vmethod(g->ul, 0); g->f_nt = vmethod(g->nt, 4);
    if (g->f_lk && g->f_ul && g->f_nt) return 1;
    log2("item gate not as expected: no write, gate ", gate, "", 0);
    return 0;
}
static int gate_open(const Gate *g, u64 h, int reg, u64 size) {
    int locked = (int)(((vfn0)g->f_lk)(g->lk) & 1);
    u64 region[3] = { rd64(h + reg), rd64(h + reg + 8), size };
    ((vfn1p)g->f_nt)(g->nt, region);
    return locked;
}
static void gate_close(const Gate *g, int locked) { if (locked) ((vfn0)g->f_ul)(g->ul); }

typedef u32 (*pocket_put_fn)(u64 pockets, const Item *it, u8 *page, u32 *slot, void *none);
static int give_rock(int idx, u16 item, int day) {
    u64 h = holder_of(idx);
    u64 p0 = h ? rd64(h + H_POCKETS) : 0;
    Gate g;
    if (!p0 || !gate_of(h, H_POCKETS_GATE, &g)) return 0;
    Item it = { item, 0, 0, day >= 0 ? ((u32)STAMP_TAG << 16) | (u32)day : 0 };
    u8 page = 0xff; u32 slot = 0xffffffff;
    int locked = gate_open(&g, h, H_POCKETS, POCKETS_SIZE);
    int ok = (int)(((pocket_put_fn)(g_main + F_POCKET_PUT))(p0 + rd64(h + H_POCKETS + 8), &it, &page, &slot, 0) & 1);
    gate_close(&g, locked);
    return ok;
}
static int stale(const Item *it, int today) {
    return is_rock_item(it->id) && (it->free >> 16) == STAMP_TAG && (int)(it->free & 0xffff) != today;
}
// Clears the stale stamped rock items among n slots at the region's base + first, inside the region's gate.
// Only reads unless one is there. Returns how many.
static int clear_stale(u64 h, int reg, int gate_off, u64 size, u64 first, u32 n, int today) {
    u64 p0 = rd64(h + reg), p1 = rd64(h + reg + 8);
    if (!p0) return 0;
    u64 slots = p0 + p1 + first;
    int found = 0;
    for (u32 i = 0; i < n; i++) found += stale((Item *)(slots + 8ull * i), today);
    Gate g;
    if (!found || !gate_of(h, gate_off, &g)) return 0;
    int locked = gate_open(&g, h, reg, size);
    int done = 0;
    for (u32 i = 0; i < n; i++) {
        Item *it = (Item *)(slots + 8ull * i);
        if (stale(it, today)) { it->id = ITEM_EMPTY; it->sys = 0; it->add = 0; it->free = 0; done++; }
    }
    gate_close(&g, locked);
    return done;
}
static int sweep_pockets(u64 h, int today) {
    u64 p0 = rd64(h + H_POCKETS);
    if (!p0) return 0;
    u64 b = p0 + rd64(h + H_POCKETS + 8);
    u32 n2 = rd32(b + POCKET2_COUNT), n1 = rd32(b + POCKET1_COUNT);
    if (n2 > POCKET_MAX) n2 = POCKET_MAX;
    if (n1 > POCKET_MAX) n1 = POCKET_MAX;
    return clear_stale(h, H_POCKETS, H_POCKETS_GATE, POCKETS_SIZE, 0, n2, today)
         + clear_stale(h, H_POCKETS, H_POCKETS_GATE, POCKETS_SIZE, POCKET1_SLOTS, n1, today);
}
static int sweep_storage(u64 h, int today) {
    u64 p0 = rd64(h + H_STORAGE);
    if (!p0) return 0;
    u32 n = rd32(p0 + rd64(h + H_STORAGE + 8) + STORAGE_COUNT);
    if (n > STORAGE_MAX) n = STORAGE_MAX;
    return clear_stale(h, H_STORAGE, H_STORAGE_GATE, STORAGE_SIZE, 0, n, today);
}
// Every player's pockets and home storage (each holder once): remove rock items stamped before today.
static void sweep_all(int today) {
    u64 seen[9]; int ns = 0;
    for (int i = -1; i < 8; i++) {
        u64 h = holder_of(i);
        if (!h) continue;
        int dup = 0; for (int k = 0; k < ns; k++) if (seen[k] == h) dup = 1;
        if (dup) continue;
        seen[ns++] = h;
        int got = sweep_pockets(h, today) + sweep_storage(h, today);
        if (got) log2("day change: rock items removed ", (u64)got, " player ", (u64)(s64)i);
    }
}

// ======== cost (debug only): ticks per hook slice, per pass, per sweep; logged once a minute ========
typedef struct { u64 max, sum; u32 n; } Cost;
static Cost c_slice, c_pass, c_sweep;
static u64 g_freq, g_minute_end, g_pass_ticks;
static u32 g_calls_min;
static u64 t_now(void) { return cfg_debug ? nnosGetSystemTick() : 0; }
static void cost_add(Cost *c, u64 t) { if (t > c->max) c->max = t; c->sum += t; c->n++; }
static u64 us(u64 ticks) { return g_freq ? ticks * 1000000ull / (u64)g_freq : 0; }
static void cost_line(const char *what, Cost *c) {
    char buf[160]; char *p = put_s(buf, "[movable-rocks] cost/min "); p = put_s(p, what);
    p = put_s(p, ": n "); p = put_d(p, c->n); p = put_s(p, " max us "); p = put_d(p, us(c->max));
    p = put_s(p, " avg us "); p = put_d(p, c->n ? us(c->sum / c->n) : 0); *p = 0; dbg(buf);
    c->max = c->sum = 0; c->n = 0;
}
static void cost_minute(u64 now) {
    if (!g_freq) { g_freq = (u64)nnosGetSystemTickFrequency(); g_minute_end = now + g_freq * 60; return; }
    if (now < g_minute_end) return;
    g_minute_end = now + g_freq * 60;
    char buf[80]; char *p = put_s(buf, "[movable-rocks] cost/min hook calls "); p = put_d(p, g_calls_min); *p = 0; dbg(buf);
    g_calls_min = 0;
    cost_line("slice", &c_slice); cost_line("pass", &c_pass); cost_line("sweep", &c_sweep);
}

// ======== probe (test only, ini `probe = 1`): log-only, writes nothing in the game ========
// Finds the values the own-island / alone / shovel gate will read (round R11a). Once a second it logs the place
// candidates and the 8 present bytes when they change, and diffs four blocks word by word, logging a word that
// changes after at least PROBE_QUIET quiet probes (a counter that ticks every probe goes silent after its first line).
#define GOT_SESSION       0x4ab27d0   // [[main+this]] + 0x476: u8, below 2 = single-player path in 0x2482d8c (candidate)
#define FIELDS_PLACE      0x200       // u32 in the fields object: 0 = a main island field? (0x21e5120, 0x845c80)
#define PROBE_QUIET 8
typedef struct { const char *name; u32 len; } ProbeBlk;
static const ProbeBlk PB[4] = { { "fields", 0x300 }, { "info", PI_STRIDE }, { "mgr", 0x740 }, { "sess", 0x100 } };
#define PROBE_WORDS ((0x300 + PI_STRIDE + 0x740 + 0x100) / 4)
static u32 g_pv[PROBE_WORDS]; static u8 g_page[PROBE_WORDS];
static u64 g_pbase[4];
static u64 g_place_last = ~0ull, g_there_last = ~0ull;
static u32 g_probe_n;
static void probe_bases(u64 *b) {
    u64 fields = rd64(rd64(g_main + GOT_FIELDS));
    int idx = *(volatile u8 *)(g_main + G_MAIN_PID); if (idx >= 8) idx = 0;
    u64 mgr = rd64(g_main + G_PLAYER_MGR), sess = rd64(rd64(g_main + GOT_SESSION));
    b[0] = fields; b[1] = player_info(idx); b[2] = mgr ? mgr + 0x20 + (u64)idx * 0x740 : 0; b[3] = sess ? sess + 0x400 : 0;
}
static void probe(void) {
    g_probe_n++;
    u64 fields = rd64(rd64(g_main + GOT_FIELDS));
    u64 place = fields ? ((u64)rd32(fields + FIELDS_PLACE) << 48) ^ rd64(fields + FIELDS_MAIN) : ~1ull;
    if (place != g_place_last || (g_probe_n & 63) == 0) {
        g_place_last = place;
        log2("probe place fields+0x200 ", fields ? rd32(fields + FIELDS_PLACE) : 0xdead, " map ", fields ? rd64(fields + FIELDS_MAIN) : 0);
    }
    u64 info = rd64(g_main + G_PLAYER_INFO), sess = rd64(rd64(g_main + GOT_SESSION));
    u64 there = 0;
    for (int i = 0; i < 8 && info; i++) {
        u64 p = info + (u64)i * PI_STRIDE;
        there |= (u64)(*(volatile u8 *)(p + PI_VALID_A) ? 1 : 0) << i | (u64)(*(volatile u8 *)(p + PI_VALID_B) ? 1 : 0) << (8 + i);
    }
    there |= (u64)(sess ? *(volatile u8 *)(sess + 0x476) : 0xff) << 16;
    if (there != g_there_last) {
        g_there_last = there;
        log2("probe there 13d4 bits ", there & 0xff, " 13d6 bits ", (there >> 8) & 0xff);
        log2("probe sess+0x476 ", (there >> 16) & 0xff, " pid byte ", *(volatile u8 *)(g_main + G_MAIN_PID));
    }
    u64 b[4]; probe_bases(b);
    u32 w = 0; int lines = 0;
    for (int k = 0; k < 4; k++) {
        u32 n = PB[k].len / 4;
        if (b[k] != g_pbase[k]) {   // a new block (load, flight): take it as the new baseline
            log2("probe block moved ", (u64)k, " to ", b[k]);
            g_pbase[k] = b[k];
            for (u32 i = 0; i < n; i++) { g_pv[w + i] = b[k] ? rd32(b[k] + 4ull * i) : 0; g_page[w + i] = 0; }
            w += n; continue;
        }
        for (u32 i = 0; i < n && b[k]; i++) {
            u32 v = rd32(b[k] + 4ull * i);
            if (v != g_pv[w + i]) {
                if (g_page[w + i] >= PROBE_QUIET && lines < 24) {
                    char buf[160]; char *p = put_s(buf, "[movable-rocks] probe diff "); p = put_s(p, PB[k].name);
                    p = put_s(p, "+"); p = put_x(p, 4ull * i); p = put_s(p, " "); p = put_x(p, g_pv[w + i]);
                    p = put_s(p, " -> "); p = put_x(p, v); *p = 0; dbg(buf); lines++;
                }
                g_pv[w + i] = v; g_page[w + i] = 0;
            } else if (g_page[w + i] < 255) g_page[w + i]++;
        }
        w += n;
    }
}

// ======== the per-frame hook ========
typedef u64 (*npad_fn)(void *, s64, const void *);
static npad_fn g_npad_orig;
static int g_state;           // 0 waiting for the tables, 1 running, -1 off
static u32 g_calls, g_busy, g_fails, g_scans, g_setup_wait;
static int g_plantable = -1, g_rocks = -2;
static Scan g_prev, g_now;
static int g_prev_ok, g_slice, g_pass_n, g_pass_wait;
#define MAX_PEND 8
#define PEND_SCANS 6              // a vanished rock and a fruit drop pair up within this many passes (about 3 s)
static struct { u16 id; u32 tile, when; } g_pend[MAX_PEND];
static int g_npend;
static int g_credits; static u32 g_credit_when;
static int g_fruit_idx = -2, g_fruit = -1;
static int g_day = -2, g_thread_logged;

static void forget_breaks(void) { g_npend = 0; g_credits = 0; }

// Rocks on the previous pass that are gone now (same map): breaks waiting for a fruit drop.
static void find_breaks(void) {
    if (!g_prev_ok || g_prev.store != g_now.store || g_prev.w != g_now.w || g_prev.h != g_now.h) return;
    int j = 0;
    for (int i = 0; i < g_prev.n; i++) {
        u32 t = g_prev.r[i].tile;
        while (j < g_now.n && g_now.r[j].tile < t) j++;
        if (j < g_now.n && g_now.r[j].tile == t) continue;
        // Over MAX_TRACK rocks now: only the lowest tiles are listed, so a rock past the last listed tile may be there.
        if (g_now.over && g_now.n && t > g_now.r[g_now.n - 1].tile) continue;
        if (g_npend < MAX_PEND) {
            g_pend[g_npend].id = g_prev.r[i].id; g_pend[g_npend].tile = t; g_pend[g_npend].when = g_scans; g_npend++;
        }
        DLOG("rock tile gone ", t, " id ", g_prev.r[i].id);
    }
}
static void track_fruit(void) {
    int idx = local_player(), f = idx >= 0 ? fruit_of(idx) : -1;
    if (idx != g_fruit_idx) { log2("local player ", (u64)(s64)idx, " fruit ", (u64)(s64)f); g_fruit_idx = idx; g_fruit = f; return; }
    if (f >= 0 && g_fruit >= 0 && f < g_fruit) {
        g_credits += g_fruit - f; g_credit_when = g_scans;
        DLOG("fruit power dropped to ", (u64)f, " credits ", (u64)g_credits);
    } else if (f != g_fruit) DLOG("fruit power ", (u64)(s64)f, 0, 0);
    g_fruit = f;
}
static void match_breaks(void) {
    while (g_credits > 0 && g_npend > 0) {
        int idx = g_fruit_idx; u16 fg = g_pend[0].id; u32 tile = g_pend[0].tile;
        for (int k = 1; k < g_npend; k++) g_pend[k - 1] = g_pend[k];
        g_npend--; g_credits--;
        int ri = rock_index_fg(fg);
        if (ri < 0 || idx < 0) continue;
        if (!main_thread_ok()) { log2("not the main thread: no pick-up of tile ", tile, "", 0); continue; }
        int day = game_day();
        if (give_rock(idx, ROCK_ITEM[ri], day)) log2("picked up item ", ROCK_ITEM[ri], " from tile ", tile);
        else log2("pockets full or add refused: rock lost, item ", ROCK_ITEM[ri], " tile ", tile);
        if (day < 0) dbg("[movable-rocks] no game day: the item is not stamped and will not vanish");
    }
    // Unpaired for too long: a rock gone without fruit (not a vanilla break), or fruit used on something else.
    while (g_npend > 0 && g_scans - g_pend[0].when > PEND_SCANS) {
        DLOG("rock gone with no fruit drop: no item, tile ", g_pend[0].tile, "", 0);
        for (int k = 1; k < g_npend; k++) g_pend[k - 1] = g_pend[k];
        g_npend--;
    }
    if (g_credits && g_scans - g_credit_when > PEND_SCANS) g_credits = 0;
}

// After each whole pass (n rocks, or -1 with no island): breaks, the cap, the day change.
static void pass_end(int n) {
    g_scans++;
    int loaded = n >= 0 && !g_prev_ok;
    if (n < 0) { g_prev_ok = 0; forget_breaks(); }
    else {
        find_breaks();
        track_fruit();
        match_breaks();
        g_prev = g_now; g_prev_ok = 1;
    }
    // B4: the cap is checked after every pass, so a plant at the cap - 1 turns Plant off within half a second.
    static int seen_max;
    if (n > seen_max) { seen_max = n; if (!cfg_max_rocks) DLOG("most rocks seen ", (u64)n, "", 0); }
    int cap = cfg_max_rocks ? cfg_max_rocks : (seen_max > VANILLA_ROCKS ? seen_max : VANILLA_ROCKS);
    int on = n < 0 || n < cap;
    if (on != g_plantable) { set_plantable(on); g_plantable = on; log2("plantable ", (u64)on, " cap ", (u64)cap); }
    if (n != g_rocks) { g_rocks = n; DLOG("rocks ", (u64)(s64)n, 0, 0); }
    if (n < 0 || !main_thread_ok()) return;
    // Day change: the day is read on each island load and every 16 passes (about 8 s); a new day (or a load) sweeps
    // every holder. In between, the local player's pockets (40 slots) are checked each pass, which catches a stale
    // rock picked up from the ground.
    if (loaded || (g_scans & 15) == 0) {
        int d = game_day();
        if (loaded || d != g_day) {
            DLOG("game day ", (u64)(s64)d, " was ", (u64)(s64)g_day);
            g_day = d;
            if (d >= 0) {
                u64 t0 = t_now();
                sweep_all(d);
                if (cfg_debug) cost_add(&c_sweep, t_now() - t0);
            }
            return;
        }
    }
    if (g_day >= 0 && g_fruit_idx >= 0) {
        u64 h = holder_of(g_fruit_idx);
        int got = h ? sweep_pockets(h, g_day) : 0;
        if (got) log2("stale rock items removed from the pockets: ", (u64)got, "", 0);
    }
}
// One slice of the pass: the first slice starts it, each slice walks NSLICE-th of the rows, the last ends it.
static void step(void) {
    if (g_slice == 0) {
        if (!tables_same()) { dbg("[movable-rocks] game tables moved (reloaded): off, no more writes"); g_state = -1; return; }
        if (g_pass_wait) { g_pass_wait--; return; }
        if (!pass_begin(&g_now)) { pass_end(-1); g_pass_wait = NSLICE - 1; return; }   // no island: once a pass
        g_pass_n = 0;
    } else if (!pass_still()) { g_slice = 0; pass_end(-1); return; }
    u32 h = g_walk.h, y0 = h * (u32)g_slice / NSLICE, y1 = h * (u32)(g_slice + 1) / NSLICE;
    g_pass_n += walk_rows(&g_now, y0, y1);
    if (++g_slice == NSLICE) { g_slice = 0; pass_end(g_pass_n); }
}
static NOINLINE void tick(void) {
    if (__atomic_exchange_n(&g_busy, 1, __ATOMIC_ACQUIRE)) return;
    u64 t0 = t_now();
    if (g_state == 0) {
        if ((g_setup_wait++ & 7) == 0) {   // the setup check every 16 hook calls
            int r = setup_tables();
            if (r < 0) {   // retry 1200 checks (about 10 min at ACNH's 30 fps): the title screen may come before the
                           // tables are whole. Log each new failure (code or value changed) and the last one.
                static u64 last;
                u64 now = ((u64)-r << 48) ^ g_why;
                if (g_fails++ == 0 || now != last) log2("table check failed: code ", (u64)-r, " saw ", g_why);
                last = now;
                if (g_fails >= 1200) { log2("tables not as expected: off; code ", (u64)-r, " saw ", g_why); g_state = -1; }
            } else if (r > 0) {
                if (g_fails) log2("tables fine after failed checks: ", g_fails, "", 0);
                read_ini();
                log2("enabled ", (u64)cfg_enabled, " max_rocks ", (u64)cfg_max_rocks);
                if (cfg_debug) dbg("[movable-rocks] debug 1: per-pass lines and cost per minute");
                if (cfg_any_thread) dbg("[movable-rocks] test: any_thread 1, pockets change from any thread");
                if (!cfg_enabled) { dbg("[movable-rocks] off by ini"); g_state = -1; }
                else if (cfg_probe) { dbg("[movable-rocks] probe 1: log only, no row patch, no give, no sweep"); g_state = 2; }
                else { patch_rows(); g_state = 1; }
            }
        }
    } else if (g_state == 2) {
        if ((g_calls & 31) == 0) probe();   // tick runs every 2nd hook call: a probe every 32 calls, about once a second
    } else if (g_state == 1) {
        if (!g_thread_logged) {
            g_thread_logged = 1;
            log2("hook thread ", (u64)_ZN2nn2os16GetCurrentThreadEv(), " init thread ", (u64)g_init_thread);
        }
        int first = g_slice == 0;
        step();
        if (cfg_debug) {
            u64 t1 = t_now(), dt = t1 - t0;
            cost_add(&c_slice, dt);
            if (first) g_pass_ticks = 0;
            g_pass_ticks += dt;
            if (g_slice == 0 && !first) cost_add(&c_pass, g_pass_ticks);
            cost_minute(t1);
        }
    }
    __atomic_store_n(&g_busy, 0, __ATOMIC_RELEASE);
}
// Called several times a frame. With nothing due (every other call, or the module off) it is a counter and a return.
static u64 npad_hook(void *states, s64 count, const void *id) {
    u64 r = g_npad_orig(states, count, id);
    if (g_state >= 0 && (++g_calls & 1) == 0) { g_calls_min++; tick(); }
    return r;
}

// ======== DT_INIT ========
extern EXPORT char nndetailRoGetRoDataStart[];
__attribute__((visibility("hidden"))) void mr_init(void) {
    u64 base = (u64)nndetailRoGetRoDataStart - OFF_EXPORT;
    if (!streq_n((const char *)(base + OFF_CHECKSTR), "FgMainParam.bcsv", 17)) { dbg("[movable-rocks] not ACNH 3.0.3 main: off"); return; }
    g_main = base;
    // DT_INIT runs on the thread that goes on to run nnMain (Peanuts: inside nn::init::Start, loader.c:1217), the
    // game's main thread. Pockets are changed only from it.
    g_init_thread = _ZN2nn2os16GetCurrentThreadEv();
    u64 *slot = (u64 *)(base + GOT_NPAD_FULL);
    if (!*slot) { dbg("[movable-rocks] npad slot empty: off"); return; }
    g_npad_orig = (npad_fn)*slot;
    *slot = (u64)npad_hook;
    log2("main ", base, " npad was ", (u64)g_npad_orig);
}
