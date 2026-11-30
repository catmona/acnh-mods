// Movable rocks for Animal Crossing: New Horizons 3.0.3 (main build ff1d1c05670db6021c85b624a710b963).
// Loads as exefs subsdk8. It writes no game code: at DT_INIT it wraps one GOT slot in main's data (the controller
// read, called every frame) and chains to the old pointer. Rocks stay vanilla: without fruit a shovel or axe hits them.
//   - Pick-up: when a rock tile vanishes from the island while the local player's fruit-power counter drops (the
//     vanilla fruit-powered rock break), the module gives the matching GardenEditStone item through the game's own
//     pocket add (main+0x25738b0, called through a computed pointer), stamped with today's game day.
//   - Plant: GardenEditStone items read as Kind_Tree (item kind cache), so the pocket offers Plant; each rock row's
//     BuryItem is its item, so the plant lookup finds the rock. At max_rocks rocks they read as their own kind again.
//   - Day change (5 AM, like the island's own rock refill): stamped rock items from an earlier day are removed from
//     every player's pockets and home storage. Unstamped ones (from elsewhere) are left alone.
// Settings: content:/movable-rocks.ini (romfs), read once the tables are loaded.

typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef unsigned long long u64;
typedef long long s64;
typedef signed char s8;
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
#define FG_BURY           20          // FgMainParam u16 BuryItem (CRCPedia 0x6ac5a6df): the item that plants as this object
#define FG_ID             44          // u16: this row's field item id
#define TREE_REF_ITEM     2799        // PltOak4, a Kind_Tree item: its cached kind is the value to copy

// Players and their items (static reads of 0x25738b0, 0x2573a50, 0x257c230, 0x257bfc0, 0x221de88, 0x221e380).
#define F_POCKET_ADD      0x25738b0   // bool (const PlayerId*, const Item*, 1, NULL): the add the game's own gives use
#define F_PLAYER_DATA     0x24830c0   // void *(player manager, const PlayerId*, 1): a player's data, 0 if none
#define G_PLAYER_MGR      0x54021a0   // u64: the player manager (GOT 0x4ab4f78)
#define G_SAVE_ROOT       0x5474040   // u64: save root; [root+0x20] = the current player's item holder
#define G_PLAYER_INFO     0x53ee400   // u64: per-player runtime info, 0x13f0 bytes each (GOT 0x4ab4fb8)
#define G_MAIN_PID        0x538e168   // u8: the player id the game falls back to offline (0x2235d54; GOT 0x4ab5038)
#define PI_STRIDE         0x13f0
#define PI_FRUIT          8           // s32 fruit-power count 0..10 (eating adds, 0x221e35c; a powered break takes 1, 0x221e478)
#define PI_VALID_A        0x13d4      // u8, u8: both set for a player that is there
#define PI_VALID_B        0x13d6
#define PD_HOLDER         0x194b0     // player data + this = the player's item holder h (if [h+8] is 0 the game uses the root's)
#define H_POCKETS         0x78        // pockets = [h+0x78] + [h+0x80]
#define H_POCKETS_GATE    0x98
#define H_STORAGE         0x158       // home storage = [h+0x158] + [h+0x160]
#define H_STORAGE_GATE    0x178
#define POCKETS_SIZE      0x17c       // pocket 2 slots +0 (count u32 +0xa0), pocket 1 slots +0xb8 (count u32 +0x158)
#define STORAGE_SIZE      0x11944     // slots +0, capacity u32 +0x11940, at most 9000
#define STORAGE_MAX       9000
#define ITEM_EMPTY        0xfffe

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

// ---- sdk imports (all also imported by main, so every loader resolves them) ----
typedef struct { void *h; } FileHandle;
EXPORT u32 _ZN2nn2fs8OpenFileEPNS0_10FileHandleEPKci(FileHandle *out, const char *path, int mode);
EXPORT u32 _ZN2nn2fs11GetFileSizeEPlNS0_10FileHandleE(s64 *out, FileHandle h);
EXPORT u32 _ZN2nn2fs8ReadFileENS0_10FileHandleElPvm(FileHandle h, s64 off, void *buf, u64 size);
EXPORT void _ZN2nn2fs9CloseFileENS0_10FileHandleE(FileHandle h);
EXPORT void *_ZN2nn2os16GetCurrentThreadEv(void);
typedef struct { s64 t; } PosixTime;
typedef struct { short year; s8 month, day, hour, minute, second; s8 pad; } CalendarTime;
typedef struct { u8 b[0x20]; } CalendarAdditionalInfo;   // 0x18 in the sdk; room to spare
EXPORT u32 _ZN2nn4time23StandardUserSystemClock14GetCurrentTimeEPNS0_9PosixTimeE(PosixTime *out);
EXPORT u32 _ZN2nn4time14ToCalendarTimeEPNS0_12CalendarTimeEPNS0_22CalendarAdditionalInfoERKNS0_9PosixTimeE(
    CalendarTime *out, CalendarAdditionalInfo *info, const PosixTime *t);

// max_rocks 0 (the default): the island's own count, the most rocks seen on it since the game started, at least
// VANILLA_ROCKS. A plant is refused at the cap, so planting never raises what was seen.
#define VANILLA_ROCKS 6
static int cfg_enabled = 1, cfg_max_rocks = 0;
static int g_seen_max;
static int cfg_kind_swap = 1;     // test switch, not in the shipped ini: 0 leaves the rock items' kind alone (no Plant)
static int cfg_any_thread = 0;    // test switch, not in the shipped ini: 1 changes pockets from any thread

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
                else if (streq_n(p, "any_thread", 10)) cfg_any_thread = parse_int(p + 10, 0);
                while (*p && *p != '\n') p++;
            }
        }
    }
    _ZN2nn2fs9CloseFileENS0_10FileHandleE(h);
}

// ---- game tables ----
static u64 g_main;
static u64 rd64(u64 a) { return *(volatile u64 *)a; }
static u32 rd32(u64 a) { return *(volatile u32 *)a; }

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
    u32 nk = *(volatile u32 *)kc; u16 *kinds = (u16 *)rd64(kc + 8);
    if (!nk || !kinds || !*(volatile u32 *)(fg + 0x1d8) || !*(volatile u32 *)(ip + 0x1d8)) return 0;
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
        u8 *it = row_of(ip, ROCK_ITEM[i]);
        if (!it) FAIL(7, i);
        if (row_len(it) != IP_ROW_LEN) FAIL(8, ((u64)i << 32) | row_len(it));
        if (*(u16 *)(it + 280) != ROCK_ITEM[i]) FAIL(9, ((u64)i << 32) | *(u16 *)(it + 280));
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
static int rock_index_fg(u16 id) { for (int i = 0; i < NROCK; i++) if (ROCK_FG[i] == id) return i; return -1; }
static int is_rock_item(u16 id) { for (int i = 0; i < NROCK; i++) if (ROCK_ITEM[i] == id) return 1; return 0; }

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

#define MAX_TRACK 64
typedef struct { u32 tile; u16 id; } RockTile;
typedef struct { u64 store; u32 w, h; int n, over; RockTile r[MAX_TRACK]; } Scan;
// Fills s with the rocks on the island now (tile = y * w + x). Returns the count, or -1 while unknown (no island
// loaded; planting is then allowed). s->over: more rocks than MAX_TRACK (only the first are tracked).
static int scan_rocks(Scan *s) {
    s->n = 0; s->over = 0; s->store = 0;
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
            if (id >= 0xeb12 && id <= 0xeb16) {   // StoneA-E
                if (s->n < MAX_TRACK) { s->r[s->n].tile = y * w + x; s->r[s->n].id = id; s->n++; } else s->over = 1;
                n++;
            }
        }
    s->store = st; s->w = w; s->h = h;
    return n;
}

static void set_plantable(int on) {
    if (!cfg_kind_swap) return;
    for (int i = 0; i < NROCK; i++) g_kinds[g_rock_kind_idx[i]] = on ? g_tree_kind : g_rock_kind_own[i];
}

// ---- players ----
static u64 player_info(int idx) { u64 b = rd64(g_main + G_PLAYER_INFO); return b ? b + (u64)idx * PI_STRIDE : 0; }
static int player_there(int idx) {
    u64 p = player_info(idx);
    return p && *(volatile u8 *)(p + PI_VALID_A) && *(volatile u8 *)(p + PI_VALID_B);
}
// The local player: the id the game uses offline (main+0x538e168), else the first player that is there; -1 if none.
static int local_player(void) {
    int i = *(volatile u8 *)(g_main + G_MAIN_PID);
    if (i < 8 && player_there(i)) return i;
    for (i = 0; i < 8; i++) if (player_there(i)) return i;
    return -1;
}
static int fruit_of(int idx) { u64 p = player_info(idx); return p ? (int)rd32(p + PI_FRUIT) : -1; }

static void *g_init_thread;
static int main_thread_ok(void) {
    return cfg_any_thread || (g_init_thread && _ZN2nn2os16GetCurrentThreadEv() == g_init_thread);
}

// ---- the game day: the local date of (now - 5 h), as days since 2020-01-01; -1 if the clock can't be read ----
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

// ---- giving and removing ----
typedef struct { u16 id; u8 sys, add; u32 free; } Item;
typedef u32 (*pocket_add_fn)(const u8 *pid, const Item *it, u32 one, void *none);
static int give_rock(int idx, u16 item, int day) {
    u8 pid[8] = { (u8)idx };
    Item it = { item, 0, 0, day >= 0 ? ((u32)STAMP_TAG << 16) | (u32)day : 0 };
    return (int)(((pocket_add_fn)(g_main + F_POCKET_ADD))(pid, &it, 1, 0) & 1);
}

typedef u64 (*vcall0)(u64);
typedef u64 (*vcall1)(u64, void *);
static u64 obj_vm(u64 obj, int slot) { u64 vt = obj ? rd64(obj) : 0; return vt ? rd64(vt + 8ull * slot) : 0; }
// Clears the stale stamped rock items among n slots at base + first (8 bytes each), with the game's own write
// pattern for that region (0x2573a50, 0x257bfc0): write lock [gate+0x10], change notice [gate+0x20] vt[4], unlock
// [gate+0x18]. Returns how many it cleared.
static int clear_stale(u64 h, int hp, int hg, u64 size, u64 first, u32 n, int today) {
    u64 base = rd64(h + hp) + rd64(h + hp + 8);
    u64 slots = base + first;
    int found = 0;
    for (u32 i = 0; i < n; i++) {
        Item *it = (Item *)(slots + 8ull * i);
        if (is_rock_item(it->id) && (it->free >> 16) == STAMP_TAG && (int)(it->free & 0xffff) != today) found++;
    }
    if (!found) return 0;
    u64 gate = rd64(h + hg);
    u64 lk = gate ? rd64(gate + 0x10) : 0, ul = gate ? rd64(gate + 0x18) : 0, nt = gate ? rd64(gate + 0x20) : 0;
    int locked = 0;
    if (lk && obj_vm(lk, 0)) locked = (int)(((vcall0)obj_vm(lk, 0))(lk) & 1);
    if (nt && obj_vm(nt, 4)) { u64 region[3] = { rd64(h + hp), rd64(h + hp + 8), size }; ((vcall1)obj_vm(nt, 4))(nt, region); }
    int done = 0;
    for (u32 i = 0; i < n; i++) {
        Item *it = (Item *)(slots + 8ull * i);
        if (is_rock_item(it->id) && (it->free >> 16) == STAMP_TAG && (int)(it->free & 0xffff) != today) {
            it->id = ITEM_EMPTY; it->sys = 0; it->add = 0; it->free = 0; done++;
        }
    }
    if (locked && ul && obj_vm(ul, 0)) ((vcall0)obj_vm(ul, 0))(ul);
    return done;
}
typedef u64 (*player_data_fn)(u64 mgr, const u8 *pid, u32 one);
// Every player's pockets and home storage (each holder once): remove rock items stamped before today.
static void sweep(int today) {
    u64 seen[9]; int ns = 0;
    u64 root = rd64(g_main + G_SAVE_ROOT), mgr = rd64(g_main + G_PLAYER_MGR);
    for (int i = -1; i < 8; i++) {
        u64 h = 0;
        if (i < 0) h = root ? rd64(root + 0x20) : 0;
        else if (mgr && player_there(i)) {
            u8 pid[8] = { (u8)i };
            u64 pd = ((player_data_fn)(g_main + F_PLAYER_DATA))(mgr, pid, 1);
            if (pd && rd64(pd + PD_HOLDER + 8)) h = pd + PD_HOLDER;
        }
        if (!h) continue;
        int dup = 0; for (int k = 0; k < ns; k++) if (seen[k] == h) dup = 1;
        if (dup) continue;
        seen[ns++] = h;
        int got = 0;
        if (rd64(h + H_POCKETS)) {
            u64 b = rd64(h + H_POCKETS) + rd64(h + H_POCKETS + 8);
            u32 n2 = rd32(b + 0xa0), n1 = rd32(b + 0x158);
            if (n2 > 20) n2 = 20;
            if (n1 > 20) n1 = 20;
            got += clear_stale(h, H_POCKETS, H_POCKETS_GATE, POCKETS_SIZE, 0, n2, today);
            got += clear_stale(h, H_POCKETS, H_POCKETS_GATE, POCKETS_SIZE, 0xb8, n1, today);
        }
        if (rd64(h + H_STORAGE)) {
            u64 c = rd64(h + H_STORAGE) + rd64(h + H_STORAGE + 8);
            u32 n = rd32(c + 0x11940); if (n > STORAGE_MAX) n = STORAGE_MAX;
            got += clear_stale(h, H_STORAGE, H_STORAGE_GATE, STORAGE_SIZE, 0, n, today);
        }
        if (got) log2("day change: rock items removed ", (u64)got, " player ", (u64)(s64)i);
    }
}

// ---- the per-frame hook ----
typedef u64 (*npad_fn)(void *, s64, const void *);
static npad_fn g_npad_orig;
static int g_state;           // 0 waiting for the tables, 1 running, -1 off
static u32 g_calls, g_busy, g_fails, g_scans;
static int g_plantable = -1, g_rocks = -2;
static Scan g_prev, g_now;
static int g_prev_ok;
#define MAX_PEND 8
#define PEND_SCANS 6              // a vanished rock and a fruit drop pair up within this many scans (about 3 s)
static struct { u16 id; u32 tile, when; } g_pend[MAX_PEND];
static int g_npend;
static int g_credits; static u32 g_credit_when;
static int g_fruit_idx = -2, g_fruit = -1;
static int g_day = -2, g_thread_logged;

static void forget_breaks(void) { g_npend = 0; g_credits = 0; }

// Rocks on the previous scan that are gone now (same map): breaks waiting for a fruit drop.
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
        log2("rock tile gone ", t, " id ", g_prev.r[i].id);
    }
}
static void track_fruit(void) {
    int idx = local_player(), f = idx >= 0 ? fruit_of(idx) : -1;
    if (idx != g_fruit_idx) { log2("local player ", (u64)(s64)idx, " fruit ", (u64)(s64)f); g_fruit_idx = idx; g_fruit = f; return; }
    if (f >= 0 && g_fruit >= 0 && f < g_fruit) {
        g_credits += g_fruit - f; g_credit_when = g_scans;
        log2("fruit power dropped to ", (u64)f, " credits ", (u64)g_credits);
    } else if (f != g_fruit) log2("fruit power ", (u64)(s64)f, "", 0);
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
        log2("rock gone with no fruit drop: no item, tile ", g_pend[0].tile, "", 0);
        for (int k = 1; k < g_npend; k++) g_pend[k - 1] = g_pend[k];
        g_npend--;
    }
    if (g_credits && g_scans - g_credit_when > PEND_SCANS) g_credits = 0;
}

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
            if (cfg_any_thread) dbg("[movable-rocks] test: any_thread 1, pockets change from any thread");
            if (!cfg_enabled) { dbg("[movable-rocks] off by ini"); g_state = -1; }
            else { patch_rows(); g_state = 1; }
        }
    }
    if (g_state == 1) {   // every 16 calls: about 2 scans a second at 30 fps
        if (!tables_same()) {
            dbg("[movable-rocks] game tables moved (reloaded): off, no more writes");
            g_state = -1; __atomic_store_n(&g_busy, 0, __ATOMIC_RELEASE); return;
        }
        if (!g_thread_logged) {
            g_thread_logged = 1;
            log2("hook thread ", (u64)_ZN2nn2os16GetCurrentThreadEv(), " init thread ", (u64)g_init_thread);
        }
        g_scans++;
        int n = scan_rocks(&g_now);
        if (n < 0) { g_prev_ok = 0; forget_breaks(); }
        else {
            find_breaks();
            track_fruit();
            match_breaks();
            g_prev = g_now; g_prev_ok = 1;
        }
        // B4: the cap is checked on every scan, so a plant at the cap - 1 turns Plant off within half a second.
        if (n > g_seen_max) { g_seen_max = n; if (!cfg_max_rocks) log2("most rocks seen ", (u64)n, "", 0); }
        int cap = cfg_max_rocks ? cfg_max_rocks : (g_seen_max > VANILLA_ROCKS ? g_seen_max : VANILLA_ROCKS);
        int on = n < 0 || n < cap;
        if (on != g_plantable || n != g_rocks) {
            if (on != g_plantable) set_plantable(on);
            g_plantable = on; g_rocks = n;
            log2("plantable ", (u64)on, " rocks ", (u64)(s64)n);
            log2("cap ", (u64)cap, "", 0);
        }
        // Day change: every 16 scans (about 8 s) and on each island load, remove stale stamped rock items.
        if (n >= 0 && ((g_scans & 15) == 0 || g_day == -2) && main_thread_ok()) {
            int d = game_day();
            if (d != g_day) log2("game day ", (u64)(s64)d, " was ", (u64)(s64)g_day);
            g_day = d;
            if (d >= 0) sweep(d);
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
    // DT_INIT runs on the thread that goes on to run nnMain (Peanuts: inside nn::init::Start, loader.c:1217), the
    // game's main thread. Pockets are changed only from it.
    g_init_thread = _ZN2nn2os16GetCurrentThreadEv();
    u64 *slot = (u64 *)(base + GOT_NPAD_FULL);
    if (!*slot) { dbg("[movable-rocks] npad slot empty: off"); return; }
    g_npad_orig = (npad_fn)*slot;
    *slot = (u64)npad_hook;
    log2("main ", base, " npad was ", (u64)g_npad_orig);
}
