// Movable rocks for Animal Crossing: New Horizons 3.0.3 (main build ff1d1c05670db6021c85b624a710b963).
// Loads as exefs subsdk8, next to one IPS (tools/build.py writes both). At DT_INIT it wraps one GOT slot in main's
// data (the controller read, called every frame) and chains to the old pointer.
//   - Dig-up: the IPS turns one branch of the shovel's tile check (main+0x21f7e14, the fruit-powered rock test) into a
//     jump to a trampoline in main's padding. With the gate byte (main bss slack) set it takes the tree's powered dig-up
//     branch, else the vanilla powered break. The game then runs its own dig, hold-up and put-away and spends the fruit;
//     every rock row's DigItem is the rock item GardenEditStone (14136, "rock"), so that is what the dig gives (the game
//     would refuse it, as its kind isn't pocketable: the IPS also makes the shared pocketable check answer yes for the
//     five GardenEditStone ids only). Without fruit a shovel hits the rock as vanilla. The module sets the gate each
//     frame: own island (fields+0x200 == 0) and one player present.
//   - Plant: while planting is on, one rock row's BuryItem is the rock item, so the pocket's Plant finds that rock
//     shape (the kind already allows burying); the row moves on after each plant. Off (max_rocks rocks, not the own
//     island, or more than one player): the rows get their own BuryItem back, so no rock can come out of the item.
//     The ids B-E (1142-1147, placeholder names) are never given; test builds gave them, and the day change removes them.
//   - Day change (5 AM, like the island's own rock refill): every GardenEditStone item is removed from every player's
//     pockets and home storage (vanilla never gives one). The day is checked while the game runs: a rock item kept
//     while the game was closed over 5 AM stays until the next day change the module sees.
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
#define GOT_NPAD0         0x4ae1258   // nn::hid::GetNpadStates GOT slots: JoyDual, FullKey (PLT 0x3f05550), JoyLeft, JoyRight, Handheld
#define NPAD_N            5
// Tables. A loaded table: +0x1d8 u32 count, +0x1e0 row pointer array by (id - min id), +0x1f8 u16 min id; a row's
// first u32 is its offset back to the bcsv header.
#define G_FGMAIN          0x5050358   // the FgMainParam table object (its file name method 0x1143d64; set in 0x1130d30)
#define GOT_ITEMPARAM     0x4ac0428   // &g_itemparam; [g_itemparam] = the ItemParam table (0x21f5d7c)
#define TBL_COUNT         0x1d8
#define TBL_ROWS          0x1e0
#define TBL_MIN_ID        0x1f8
#define FG_ROW_LEN        244
#define IP_ROW_LEN        548
#define FG_BURY           20          // FgMainParam u16 BuryItem (CRCPedia 0x6ac5a6df): the item that plants as this object
#define FG_DIG            28          // FgMainParam u16 DigItem: what a dig-up gives (only reader 0x113c9b0 <- 0x114c54c)
#define FG_ID             44          // FgMainParam u16: the row's field item id
#define IP_ID             280         // ItemParam u16: the row's item id
#define IP_MENUICON       132         // ItemParam u32 (0x348d7b06): crc32 of the pocket icon's name (ItemMenuIcon.bcsv);
                                      // unknown names fall back to index 0, "Leaf" (the rock rows hold crc32("Leaf"))
#define GOT_MENUICON      0x4ac00f0   // &cache: u32 count, u64 data at +8: one u16 icon index per ItemParam row index,
                                      // built at load (0x1968da0) from IP_MENUICON; read by 0x19f43a0 (0x19f4844-0x19f486c)
#define MENUICON_N        0x26a       // icon indexes at or past this read as 0 (0x19f4870)
#define STONE_ITEM        2502        // DIYStone, "stone": its icon (OreStone) is the one the rock item shows
// The island's field items (the game's tile read 0x195033c -> 0x11e4f58): fields = [[main+GOT_FIELDS]], main field
// map at fields+0x1f8, item layer 0 at map+0xd0; the layer's object at +0x28: vt[0] = tile store, vt[2] = ready.
// Store: vt[3] width, vt[4] height, vt[5](x, y) byte offset into the items at [store+8], 8 bytes each, u16 id first.
#define GOT_FIELDS        0x4ab27a8
#define FIELDS_MAIN       0x1f8
#define MAP_LAYER0        0xd0
#define LAYER_HOLDER      0x28
#define STORE_ITEMS       8
#define FIELDS_PLACE      0x200       // u32: 0 on the player's own island (R11a; readers 0x845c80, 0x87bf30, 0x21e5120)
// Players (0x2573a50, 0x24830c0, 0x2235d54)
#define F_PLAYER_DATA     0x24830c0   // void *(player manager, const PlayerId*, 1): a player's data, 0 if none
#define G_PLAYER_MGR      0x54021a0   // u64: the player manager (GOT 0x4ab4f78)
#define G_SAVE_ROOT       0x5474040   // u64: save root; [root+0x20] = the default item holder (0x2573a50)
#define G_PLAYER_INFO     0x53ee400   // u64: per-player runtime info, PI_STRIDE bytes each (GOT 0x4ab4fb8)
#define G_MAIN_PID        0x538e168   // u8: the player id the game falls back to offline (0x2235d54; GOT 0x4ab5038)
#define PI_STRIDE         0x13f0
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

// The IPS words (tools/build.py writes this header with the IPS: IPS_N words {main offset, word}, and GATE_OFF, the
// gate byte's main offset). The gate is written only when every word is in main, so without the IPS nothing changes.
#include "mr_ips.h"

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
// The day changes this many minutes after local midnight: 300 = 5 AM, the game's own. Test switch `day_start`, not in
// the shipped ini: set it a few minutes ahead to see a day change without moving the clock.
static int cfg_day_start = 300;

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
                else if (streq_n(p, "day_start", 9)) cfg_day_start = parse_int(p + 9, 300);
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

static u64 fg_table(void) { return rd64(g_main + G_FGMAIN); }
static u64 ip_table(void) { return rd64(rd64(g_main + GOT_ITEMPARAM)); }

static u64 g_fg, g_ip;           // the tables as set up; B5: if any of these moves, the module stops writing
static u8 *g_fgrow[NROCK];
static u16 g_bury_own[NROCK];
static u64 g_why;   // the value behind the last failed check, for the log
#define FAIL(code, v) do { g_why = (u64)(v); return -(code); } while (0)
// All tables there and shaped as expected: 1. Not yet: 0. A check failed: -code (g_why says
// what it saw); the caller retries for a while, since a table can be half filled while it loads. Writes nothing.
static int setup_tables(void) {
    u64 fg = fg_table(), ip = ip_table();
    if (!fg || !ip) return 0;
    if (!rd32(fg + TBL_COUNT) || !rd32(ip + TBL_COUNT)) return 0;
    for (int i = 0; i < NROCK; i++) {
        u8 *f = row_of(fg, ROCK_FG[i]);
        if (!f) FAIL(4, ((u64)i << 32) | rd32(fg + TBL_COUNT));
        if (row_len(f) != FG_ROW_LEN) FAIL(5, ((u64)i << 32) | row_len(f));
        if (*(u16 *)(f + FG_ID) != ROCK_FG[i]) FAIL(6, ((u64)i << 32) | *(u16 *)(f + FG_ID));
        g_fgrow[i] = f; g_bury_own[i] = *(u16 *)(f + FG_BURY);
        u8 *it = row_of(ip, ROCK_ITEM[i]);
        if (!it) FAIL(7, i);
        if (row_len(it) != IP_ROW_LEN) FAIL(8, ((u64)i << 32) | row_len(it));
        if (*(u16 *)(it + IP_ID) != ROCK_ITEM[i]) FAIL(9, ((u64)i << 32) | *(u16 *)(it + IP_ID));
    }
    u8 *st = row_of(ip, STONE_ITEM);
    if (!st || row_len(st) != IP_ROW_LEN || *(u16 *)(st + IP_ID) != STONE_ITEM) FAIL(10, STONE_ITEM);
    g_fg = fg; g_ip = ip;
    return 1;
}
// A row's index in its table as the game's per-row caches count it (0x19f47f8-0x19f4858): header, field list, rows.
static s64 row_index(u8 *row) {
    u8 *h = hdr_of(row);
    if (!h) return -1;
    u32 n = *(u32 *)h, len = *(u32 *)(h + 4);
    u8 *first = h + 8ull * *(u16 *)(h + 8) + (h[0xa] ? 0x1c : 0xc);
    if (!len || row < first || (u64)(row - first) % len) return -1;
    u64 i = (u64)(row - first) / len;
    return i < n ? (s64)i : -1;
}
// The pocket icon: the rock items show the stone's picture instead of the Leaf placeholder. The row's name hash is
// written for any later cache build, and the cache itself (if already built) gets the stone's index. Returns 1 once
// the cache holds it, 0 to try again later (cache not built yet).
static int g_icon_done;
static int icon_patch(void) {
    u8 *st = row_of(g_ip, STONE_ITEM);
    u32 h = *(u32 *)(st + IP_MENUICON);
    for (int i = 0; i < NROCK; i++) *(u32 *)(row_of(g_ip, ROCK_ITEM[i]) + IP_MENUICON) = h;
    u64 c = rd64(g_main + GOT_MENUICON);
    if (!c) return 0;
    u64 data = rd64(c + 8);
    u32 n = rd32(c);
    s64 si = row_index(st);
    if (!data || si < 0 || si >= n) return 0;
    u16 icon = *(volatile u16 *)(data + 2 * si);
    if (!icon) return 0;   // the stone's own entry not filled in yet: try again on a later pass
    if (icon >= MENUICON_N) { log2("menu icon cache not as expected: stone ", icon, "", 0); return 1; }
    int done = 0;
    for (int i = 0; i < NROCK; i++) {
        s64 ri = row_index(row_of(g_ip, ROCK_ITEM[i]));
        if (ri < 0 || ri >= n) continue;
        volatile u16 *e = (volatile u16 *)(data + 2 * ri);
        if (*e == 0 || *e == icon) { *e = icon; done++; }   // only the Leaf fallback (or ours) is replaced
    }
    log2("menu icon: stone's index ", icon, " rock rows ", (u64)done);
    return 1;
}
// B5: the tables can be rebuilt (a reload frees the old ones). Same objects, same arrays, same rows, or stop.
static int tables_same(void) {
    if (fg_table() != g_fg || ip_table() != g_ip) return 0;
    for (int i = 0; i < NROCK; i++) if (row_of(g_fg, ROCK_FG[i]) != g_fgrow[i]) return 0;
    return 1;
}
// Every rock row digs up to the one rock item, GardenEditStone 14136 (named "rock" in every language; the B-E ids
// have untranslated placeholder names).
#define ROCK_DUG 14136
// The release's tables zip (tools/tables.py, for the ACNH Mod Manager) holds both edits: then the loaded tables have
// them and nothing is written. When another mod's table won (or no tables zip is installed), the same cells are set here.
static int icon_in_table(void) {
    u32 h = *(u32 *)(row_of(g_ip, STONE_ITEM) + IP_MENUICON);
    for (int i = 0; i < NROCK; i++) if (*(u32 *)(row_of(g_ip, ROCK_ITEM[i]) + IP_MENUICON) != h) return 0;
    return 1;
}
static void patch_rows(void) {
    int set = 0;
    for (int i = 0; i < NROCK; i++) if (*(u16 *)(g_fgrow[i] + FG_DIG) != ROCK_DUG) { *(u16 *)(g_fgrow[i] + FG_DIG) = ROCK_DUG; set++; }
    log2("DigItem ", ROCK_DUG, set ? " set in memory on rows: " : " from the table, rows set: ", (u64)set);
    // The icon cache is built from the table at load, so a table that holds the stone's icon needs nothing more.
    if (icon_in_table()) { dbg("[movable-rocks] menu icon from the table"); g_icon_done = 1; }
    else g_icon_done = icon_patch();
}
// Planting on: row `row` alone names the rock item as its BuryItem, so a plant gives that row's shape (the converter
// takes the only matching row). pass_end moves it on after each plant, so planted rocks vary in shape like the
// island's own refill. Off (row -1): every row gets its own BuryItem back. The game reads BuryItem from the row on
// every plant lookup, so this takes effect at once.
static void set_plant_row(int row) {
    for (int i = 0; i < NROCK; i++) *(u16 *)(g_fgrow[i] + FG_BURY) = i == row ? ROCK_DUG : g_bury_own[i];
}
static int is_rock_item(u16 id) { for (int i = 0; i < NROCK; i++) if (ROCK_ITEM[i] == id) return 1; return 0; }

// ======== rocks on the island: one pass over the tiles, split into NSLICE slices of rows ========
#define NSLICE 8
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
static int pass_begin(void) {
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
    return 1;
}
// Before each later slice: still the same store and item array (a map change between slices ends the pass).
static int pass_still(void) {
    u64 holder = 0, st = layer_store(&holder);
    return st && holder == g_walk.holder && st == g_walk.store && rd64(st + STORE_ITEMS) == g_walk.items;
}
// Rows [y0, y1): how many rocks they hold.
static int walk_rows(u32 y0, u32 y1) {
    int n = 0; u32 w = g_walk.w; u64 items = g_walk.items;
    for (u32 y = y0; y < y1; y++)
        for (u32 x = 0; x < w; x++) {
            s64 o = g_walk.linear ? g_walk.o0 + g_walk.dx * x + g_walk.dy * y : (s64)g_walk.off(g_walk.store, x, y);
            u16 id = *(volatile u16 *)(items + o);
            n += id >= ROCK_FG_MIN && id <= ROCK_FG_MAX;
        }
    return n;
}

// fields+0x200: 0 on the player's own island; 0xdead while no field is loaded.
static u32 island_place(void) {
    u64 fields = rd64(rd64(g_main + GOT_FIELDS));
    return fields ? rd32(fields + FIELDS_PLACE) : 0xdead;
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
static int players_present(void) { int n = 0; for (int i = 0; i < 8; i++) n += player_there(i); return n; }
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

// ======== the game day: the local date of (now - day start), as days since 2020-01-01; -1 if the clock can't be read ========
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
    t.t -= (s64)cfg_day_start * 60;
    if (_ZN2nn4time14ToCalendarTimeEPNS0_12CalendarTimeEPNS0_22CalendarAdditionalInfoERKNS0_9PosixTimeE(&c, &ai, &t)) return -1;
    if (c.month < 1 || c.month > 12 || c.day < 1 || c.day > 31) return -1;
    int d = days_from_civil(c.year, c.month, c.day) - days_from_civil(2020, 1, 1);
    return d >= 0 && d < 0x10000 ? d : -1;
}

// ======== removing rock items ========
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

static int stale(const Item *it) { return is_rock_item(it->id); }
// Clears the rock items among n slots at the region's base + first, inside the region's gate. Only reads unless one
// is there. Returns how many.
static int clear_stale(u64 h, int reg, int gate_off, u64 size, u64 first, u32 n) {
    u64 p0 = rd64(h + reg), p1 = rd64(h + reg + 8);
    if (!p0) return 0;
    u64 slots = p0 + p1 + first;
    int found = 0;
    for (u32 i = 0; i < n; i++) found += stale((Item *)(slots + 8ull * i));
    Gate g;
    if (!found || !gate_of(h, gate_off, &g)) return 0;
    int locked = gate_open(&g, h, reg, size);
    int done = 0;
    for (u32 i = 0; i < n; i++) {
        Item *it = (Item *)(slots + 8ull * i);
        if (stale(it)) { it->id = ITEM_EMPTY; it->sys = 0; it->add = 0; it->free = 0; done++; }
    }
    gate_close(&g, locked);
    return done;
}
static int sweep_pockets(u64 h) {
    u64 p0 = rd64(h + H_POCKETS);
    if (!p0) return 0;
    u64 b = p0 + rd64(h + H_POCKETS + 8);
    u32 n2 = rd32(b + POCKET2_COUNT), n1 = rd32(b + POCKET1_COUNT);
    if (n2 > POCKET_MAX) n2 = POCKET_MAX;
    if (n1 > POCKET_MAX) n1 = POCKET_MAX;
    return clear_stale(h, H_POCKETS, H_POCKETS_GATE, POCKETS_SIZE, 0, n2)
         + clear_stale(h, H_POCKETS, H_POCKETS_GATE, POCKETS_SIZE, POCKET1_SLOTS, n1);
}
static int sweep_storage(u64 h) {
    u64 p0 = rd64(h + H_STORAGE);
    if (!p0) return 0;
    u32 n = rd32(p0 + rd64(h + H_STORAGE + 8) + STORAGE_COUNT);
    if (n > STORAGE_MAX) n = STORAGE_MAX;
    return clear_stale(h, H_STORAGE, H_STORAGE_GATE, STORAGE_SIZE, 0, n);
}
// Every player's pockets and home storage (each holder once): remove every rock item.
static void sweep_all(void) {
    u64 seen[9]; int ns = 0;
    for (int i = -1; i < 8; i++) {
        u64 h = holder_of(i);
        if (!h) continue;
        int dup = 0; for (int k = 0; k < ns; k++) if (seen[k] == h) dup = 1;
        if (dup) continue;
        seen[ns++] = h;
        int got = sweep_pockets(h) + sweep_storage(h);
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

// ======== the dig-up gate: one byte in main's bss slack that the IPS trampoline reads ========
static int g_ips;                 // 1 once every IPS word was found in main
static u64 g_gate_key = ~0ull;
static int ips_there(void) {
    for (int i = 0; i < IPS_N; i++) if (rd32(g_main + IPS_W[i].off) != IPS_W[i].word) return 0;
    return 1;
}
static void gate_set(int on) { if (g_ips) *(volatile u8 *)(g_main + GATE_OFF) = (u8)(on != 0); }
// Each tick: own island and exactly one player present. The game itself checks the shovel (the trampoline is on the
// shovel's tile check only) and the fruit power (the branch it replaces).
static void gate_update(void) {
    u32 place = island_place();
    int present = players_present();
    int on = place == 0 && present == 1;
    u64 key = (u64)place << 16 | (u64)(present & 0xff) << 8 | (u64)on;
    if (key == g_gate_key) return;
    int first = g_gate_key == ~0ull, was = (int)(g_gate_key & 1);
    if (first || on != was) gate_set(on);
    if (first || on != was || cfg_debug) log2("dig-up gate ", (u64)on, " place ", place);
    if (cfg_debug) log2("players present ", (u64)present, " ips ", (u64)g_ips);
    g_gate_key = key;
}

// ======== the per-frame hook ========
typedef u64 (*npad_fn)(void *, s64, const void *);
// Imported from the sdk module, as main imports them (main's GOT slots below).
EXPORT int _ZN2nn3hid13GetNpadStatesEPNS0_16NpadJoyDualStateEiRKj(void *, int, const u32 *);
EXPORT int _ZN2nn3hid13GetNpadStatesEPNS0_16NpadFullKeyStateEiRKj(void *, int, const u32 *);
EXPORT int _ZN2nn3hid13GetNpadStatesEPNS0_16NpadJoyLeftStateEiRKj(void *, int, const u32 *);
EXPORT int _ZN2nn3hid13GetNpadStatesEPNS0_17NpadJoyRightStateEiRKj(void *, int, const u32 *);
EXPORT int _ZN2nn3hid13GetNpadStatesEPNS0_17NpadHandheldStateEiRKj(void *, int, const u32 *);

static int g_state;           // 0 waiting for the tables, 1 running, -1 off
static u32 g_busy, g_fails, g_scans, g_setup_wait;
static int g_plantable = -1, g_rocks = -2, g_pocket_rocks = -1;
static int g_prev_ok, g_slice, g_pass_n, g_pass_wait;
static int g_day = -2, g_thread_logged;

// Debug only: rock items in the local player's pockets, logged when the count changes (a dig adds one).
static void count_pocket_rocks(void) {
    int idx = local_player();
    u64 h = idx >= 0 ? holder_of(idx) : 0, p0 = h ? rd64(h + H_POCKETS) : 0;
    if (!p0) return;
    u64 b = p0 + rd64(h + H_POCKETS + 8);
    u32 n2 = rd32(b + POCKET2_COUNT), n1 = rd32(b + POCKET1_COUNT);
    if (n2 > POCKET_MAX) n2 = POCKET_MAX;
    if (n1 > POCKET_MAX) n1 = POCKET_MAX;
    int n = 0; u16 last = 0;
    for (u32 i = 0; i < n2; i++) { u16 id = *(volatile u16 *)(b + 8ull * i); if (is_rock_item(id)) { n++; last = id; } }
    for (u32 i = 0; i < n1; i++) { u16 id = *(volatile u16 *)(b + POCKET1_SLOTS + 8ull * i); if (is_rock_item(id)) { n++; last = id; } }
    if (n != g_pocket_rocks) { log2("rock items in the pockets ", (u64)n, " item ", last); g_pocket_rocks = n; }
}

// After each whole pass (n rocks, or -1 with no island): the cap, the day change.
static void pass_end(int n) {
    g_scans++;
    if (!g_icon_done) g_icon_done = icon_patch();
    int loaded = n >= 0 && !g_prev_ok;
    g_prev_ok = n >= 0;
    // B4: the cap is checked after every pass, so a plant at the cap - 1 turns planting off within half a second.
    // Only the player's own island counts toward the cap, and rock items can be planted only there.
    static int seen_max;
    int own = island_place() == 0;
    if (own && n > seen_max) { seen_max = n; if (!cfg_max_rocks) DLOG("most rocks seen ", (u64)n, "", 0); }
    int cap = cfg_max_rocks ? cfg_max_rocks : (seen_max > VANILLA_ROCKS ? seen_max : VANILLA_ROCKS);
    // n is -1 while the island's tiles can't be read: on the own island the last answer stands, so a full island
    // doesn't offer Plant for that moment.
    int on = own && players_present() == 1 && (n < 0 ? g_plantable >= 0 : n < cap);
    // The planting row follows the rock count and the day: each plant (or refill) moves it to the next shape.
    int row = !on ? -1 : n < 0 ? g_plantable : (int)(((u32)n + (u32)(g_day > 0 ? g_day : 0)) % NROCK);
    if (row != g_plantable) {
        set_plant_row(row);
        if ((row < 0) != (g_plantable < 0)) log2("plantable ", (u64)(row >= 0), " cap ", (u64)cap);
        DLOG("plant row ", (u64)(s64)row, "", 0);
        g_plantable = row;
    }
    if (n != g_rocks) { g_rocks = n; DLOG("rocks ", (u64)(s64)n, 0, 0); }
    if (n < 0 || !main_thread_ok()) return;
    if (cfg_debug) count_pocket_rocks();
    // Day change: the day is read on each island load and every 16 passes (about 8 s). A day other than the last one
    // seen sweeps every holder; the first day seen only sets it, so a reload on the same day keeps the rock items.
    if (loaded || (g_scans & 15) == 0) {
        int d = game_day();
        if (d >= 0 && d != g_day) {
            DLOG("game day ", (u64)(s64)d, " was ", (u64)(s64)g_day);
            if (g_day >= 0) {
                u64 t0 = t_now();
                sweep_all();
                if (cfg_debug) cost_add(&c_sweep, t_now() - t0);
            }
            g_day = d;
        }
    }
}
// One slice of the pass: the first slice starts it, each slice walks NSLICE-th of the rows, the last ends it.
static void step(void) {
    if (g_slice == 0) {
        if (!tables_same()) {
            // Planting off first where our rows are still the game's (only ItemParam moved); freed rows are not written.
            int fg_same = fg_table() == g_fg;
            for (int i = 0; fg_same && i < NROCK; i++) if (row_of(g_fg, ROCK_FG[i]) != g_fgrow[i]) fg_same = 0;
            if (fg_same) set_plant_row(-1);
            dbg("[movable-rocks] game tables moved (reloaded): off, no more writes");
            gate_set(0); g_state = -1; return;
        }
        if (g_pass_wait) { g_pass_wait--; return; }
        if (!pass_begin()) { pass_end(-1); g_pass_wait = NSLICE - 1; return; }   // no island: once a pass
        g_pass_n = 0;
    } else if (!pass_still()) { g_slice = 0; pass_end(-1); return; }
    u32 h = g_walk.h, y0 = h * (u32)g_slice / NSLICE, y1 = h * (u32)(g_slice + 1) / NSLICE;
    g_pass_n += walk_rows(y0, y1);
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
                if (cfg_debug) dbg("[movable-rocks] debug 1: per-pass lines, gate inputs, pocket rocks, cost per minute");
                if (cfg_any_thread) dbg("[movable-rocks] test: any_thread 1, pockets change from any thread");
                if (!cfg_enabled) { dbg("[movable-rocks] off by ini"); g_state = -1; }
                else {
                    g_ips = ips_there();
                    if (!g_ips) dbg("[movable-rocks] IPS not in main: no dig-up (plant and the day sweep still run)");
                    patch_rows(); g_state = 1;
                }
            }
        }
    } else if (g_state == 1) {
        if (!g_thread_logged) {
            g_thread_logged = 1;
            log2("hook thread ", (u64)_ZN2nn2os16GetCurrentThreadEv(), " init thread ", (u64)g_init_thread);
        }
        int first = g_slice == 0;
        gate_update();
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

// The game reads each pad with the GetNpadStates of its style (main 0x37ab234): JoyDual, FullKey, JoyLeft, JoyRight,
// Handheld, whose GOT slots sit 8 bytes apart from GOT_NPAD0. All five are wrapped, each with its own original, so the
// tick runs in handheld mode and with Joy-Cons too. The tick is paced by time (TICK_MS), not by calls, so the cost is
// the same at 30 or 60 fps, with one pad or four, and when another mod adds its own pad reads.
#define TICK_MS 33
static npad_fn g_npad_orig_n[NPAD_N];
static u64 g_tick_step, g_tick_next;
static inline void maybe_tick(void) {
    if (g_state < 0) return;
    u64 now = (u64)nnosGetSystemTick();
    if ((s64)(now - g_tick_next) < 0) return;
    g_tick_next = now + g_tick_step;
    g_calls_min++;
    tick();
}
#define NPAD_HOOK(i) \
    static u64 npad_hook##i(void *s, s64 c, const void *id) { u64 r = g_npad_orig_n[i](s, c, id); maybe_tick(); return r; }
NPAD_HOOK(0) NPAD_HOOK(1) NPAD_HOOK(2) NPAD_HOOK(3) NPAD_HOOK(4)

// ======== DT_INIT ========
extern EXPORT char nndetailRoGetRoDataStart[];
__attribute__((visibility("hidden"))) void mr_init(void) {
    u64 base = (u64)nndetailRoGetRoDataStart - OFF_EXPORT;
    if (!streq_n((const char *)(base + OFF_CHECKSTR), "FgMainParam.bcsv", 17)) { dbg("[movable-rocks] not ACNH 3.0.3 main: off"); return; }
    // The update guard: every piece of main the mod relies on must match 3.0.3 (tools/build.py FINGERPRINTS), so a
    // changed game, or another mod's patch at one of them, leaves the game untouched.
    for (int i = 0; i < FP_N; i++) {
        const u8 *c = (const u8 *)(base + FP_W[i].off);
        u32 h = 0x811c9dc5u;
        for (int j = 0; j < 20; j++) h = (h ^ c[j]) * 0x01000193u;
        if (h != FP_W[i].fnv) { g_main = base; log2("game code not as expected at main+", FP_W[i].off, ": off; fingerprint ", h); g_main = 0; return; }
    }
    g_main = base;
    // DT_INIT runs on the thread that goes on to run nnMain (Peanuts: inside nn::init::Start, loader.c:1217), the
    // game's main thread. Pockets are changed only from it.
    g_init_thread = _ZN2nn2os16GetCurrentThreadEv();
    g_tick_step = (u64)nnosGetSystemTickFrequency() * TICK_MS / 1000;
    npad_fn hooks[NPAD_N] = { npad_hook0, npad_hook1, npad_hook2, npad_hook3, npad_hook4 };
    // The real functions, through our own imports (data relocations: always bound at load). The console's loader
    // (rtld, on a Switch and on emulators that run it: Ryujinx, the yuzu family) binds main's calls lazily: until the
    // first call a slot holds main's PLT0, the resolver entry, which then writes the function into the slot and would
    // drop the wrapper. Peanuts binds every slot at load. A slot that points into main's code is that stub: wrap it
    // with the import instead. Anything else (the function, or another mod's wrapper) is chained as it is.
    static const npad_fn real[NPAD_N] = {
        (npad_fn)_ZN2nn3hid13GetNpadStatesEPNS0_16NpadJoyDualStateEiRKj,
        (npad_fn)_ZN2nn3hid13GetNpadStatesEPNS0_16NpadFullKeyStateEiRKj,
        (npad_fn)_ZN2nn3hid13GetNpadStatesEPNS0_16NpadJoyLeftStateEiRKj,
        (npad_fn)_ZN2nn3hid13GetNpadStatesEPNS0_17NpadJoyRightStateEiRKj,
        (npad_fn)_ZN2nn3hid13GetNpadStatesEPNS0_17NpadHandheldStateEiRKj };
    int wrapped = 0, lazy = 0;
    for (int i = 0; i < NPAD_N; i++) {
        u64 *slot = (u64 *)(base + GOT_NPAD0 + 8ull * i);
        u64 v = *slot;
        if (!v || (v >= base && v < base + MAIN_TEXT_END)) { v = (u64)real[i]; lazy++; }
        if (!v) continue;
        g_npad_orig_n[i] = (npad_fn)v;
        *slot = (u64)hooks[i];
        wrapped++;
    }
    if (!wrapped) { dbg("[movable-rocks] npad slots empty: off"); return; }
    log2("main ", base, " npad slots wrapped ", (u64)wrapped);
    log2("npad slots unbound ", (u64)lazy, " of ", (u64)NPAD_N);
}
