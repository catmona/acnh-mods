// msgtool: adds our message labels to the user's own ACNH message archives and raises their size-table entries.
// It reads and writes with AeonSake.NintendoTools, the library the ACNH Mod Manager (HeavenTool) merges with, and
// writes SARCs with the Mod Manager's alignment table and zstd level, so the output is what the Mod Manager would make.
//
// usage: msgtool <romfs in> <romfs out> <spec.tsv>
//   spec lines (tab separated): <archive glob, e.g. Message/String_*.sarc.zs> <msbt member> <label> <text> <attribute-from label or ->
//   in <text>, "\n" is a line break and "\\" a backslash; the text "=keep" keeps an existing label's text, and
//   "=from:<label>" takes that label's text as it is at that line (lines apply in order), so a moved line keeps each
//   language's own wording.
//   For an existing label, a given attribute-from label also copies its attributes (in ACNH talk text a prompt's
//   attribute holds its choice count: 2 x (choices - 1)).
// For every archive the globs match it writes <romfs out>/<same path> with each label added (or its text replaced), then
// <romfs out>/System/Resource/ResourceSizeTable.srsizetable: the input table with each written file's entry raised
// to the RSTB Fixer rule (messages: size rounded up to 32, plus 512; entries are only raised, never lowered).
// It prints one line per file: path, decompressed size, old and new size-table entry.
using System.Text;
using AeonSake.NintendoTools.Compression.Yaz0;
using AeonSake.NintendoTools.Compression.Zstd;
using AeonSake.NintendoTools.FileFormats;
using AeonSake.NintendoTools.FileFormats.Msbt;
using AeonSake.NintendoTools.FileFormats.Sarc;

if (args.Length != 3)
{
    Console.Error.WriteLine("usage: msgtool <romfs in> <romfs out> <spec.tsv>");
    return 2;
}
var (inDir, outDir, specPath) = (args[0], args[1], args[2]);

// "=size<TAB><romfs path, no .zs><TAB><decompressed size>" lines only raise that file's size-table entry (a file the
// caller wrote itself, e.g. an event flow).
var lines = File.ReadAllLines(specPath).Where(l => l.Length > 0 && !l.StartsWith('#')).ToList();
var extraSizes = lines.Where(l => l.StartsWith("=size\t")).Select(l => l.Split('\t')).ToDictionary(f => f[1], f => long.Parse(f[2]));
var specs = lines.Where(l => !l.StartsWith("=size\t")).Select(l =>
{
    var f = l.Split('\t');
    if (f.Length != 5) throw new Exception($"spec line needs 5 fields: {l}");
    return (Glob: f[0], Member: f[1], Label: f[2], Text: Unescape(f[3]), AttrFrom: f[4]);
}).ToList();

var byArchive = new SortedDictionary<string, List<(string Member, string Label, string Text, string AttrFrom)>>(StringComparer.Ordinal);
foreach (var s in specs)
{
    var dir = Path.GetDirectoryName(s.Glob)!.Replace('\\', '/');
    var hits = Directory.GetFiles(Path.Combine(inDir, dir), Path.GetFileName(s.Glob)).Select(p => dir + "/" + Path.GetFileName(p)).ToList();
    if (hits.Count == 0) throw new Exception($"no file matches {s.Glob} in {inDir}");
    foreach (var h in hits)
    {
        if (!byArchive.TryGetValue(h, out var l)) byArchive[h] = l = [];
        l.Add((s.Member, s.Label, s.Text, s.AttrFrom));
    }
}

var sizes = new Dictionary<string, long>(StringComparer.Ordinal);
foreach (var (rel, edits) in byArchive)
{
    var raw = Unzstd(File.ReadAllBytes(Path.Combine(inDir, rel)));
    var sarc = new SarcFileReader().Read(new MemoryStream(raw));
    foreach (var e in edits)
    {
        var content = sarc.Files.FirstOrDefault(f => f.Name == e.Member) ?? throw new Exception($"{rel}: no member {e.Member}");
        var msbt = new MsbtFileReader().Read(new MemoryStream(content.Data));
        if (!msbt.HasLbl1) throw new Exception($"{rel}:{e.Member} has no labels");
        var old = msbt.Messages.FirstOrDefault(m => m.Label == e.Label);
        var text = e.Text;
        if (text.StartsWith("=from:"))
            text = (msbt.Messages.FirstOrDefault(m => m.Label == text[6..]) ?? throw new Exception($"{rel}:{e.Member} has no label {text[6..]}")).Text;
        var keep = text == "=keep";
        if (keep && old == null) throw new Exception($"{rel}:{e.Member} has no label {e.Label} to keep");
        if (old != null)
        {
            if (!keep) old.Text = text;
            if (e.AttrFrom != "-")
            {
                var src = msbt.Messages.FirstOrDefault(m => m.Label == e.AttrFrom) ?? throw new Exception($"{rel}:{e.Member} has no label {e.AttrFrom}");
                (old.Attribute, old.AttributeData, old.StyleIndex) = (src.Attribute, src.AttributeData, src.StyleIndex);
            }
        }
        else
        {
            var msg = new MsbtMessage { Label = e.Label, Text = text };
            if (e.AttrFrom != "-")
            {
                var src = msbt.Messages.FirstOrDefault(m => m.Label == e.AttrFrom) ?? throw new Exception($"{rel}:{e.Member} has no label {e.AttrFrom}");
                msg.Attribute = src.Attribute;
                msg.AttributeData = src.AttributeData;
                msg.StyleIndex = src.StyleIndex;
            }
            msbt.Messages.Add(msg);
        }
        var ms = new MemoryStream();
        new MsbtFileWriter().Write(msbt, ms);
        content.Data = ms.ToArray();
        // read it back: the label holds our text
        var back = new MsbtFileReader().Read(new MemoryStream(content.Data)).Messages.Single(m => m.Label == e.Label);
        if (!keep && back.Text != text) throw new Exception($"{rel}:{e.Member}:{e.Label} reads back as {back.Text}");
    }
    var outSarc = new MemoryStream();
    new SarcFileWriter { Alignment = ModManagerAlignment() }.Write(sarc, outSarc);
    var dec = outSarc.ToArray();
    var comp = new MemoryStream();
    new ZstdCompressor { CompressionLevel = 19 }.Compress(new MemoryStream(dec), comp);
    var dst = Path.Combine(outDir, rel);
    Directory.CreateDirectory(Path.GetDirectoryName(dst)!);
    File.WriteAllBytes(dst, comp.ToArray());
    sizes[rel.EndsWith(".zs") ? rel[..^3] : rel] = dec.Length;
}

foreach (var (k, n) in extraSizes) sizes[k] = n;

// size table (RSTC: magic, u32 crc count, u32 name count, {crc32, size, dlc} x n, {char[128] name, size, dlc} x m)
const string RstbPath = "System/Resource/ResourceSizeTable.srsizetable";
var rstbIn = File.ReadAllBytes(Path.Combine(inDir, RstbPath));
var rstb = Yaz0Decompressor.CanDecompressStatic(new MemoryStream(rstbIn)) ? Unyaz0(rstbIn) : rstbIn;
if (Encoding.ASCII.GetString(rstb, 0, 4) != "RSTC") throw new Exception("size table is not RSTC");
var crcCount = BitConverter.ToInt32(rstb, 4);
var nameCount = BitConverter.ToInt32(rstb, 8);
foreach (var (key, n) in sizes.OrderBy(k => k.Key, StringComparer.Ordinal))
{
    var want = key.StartsWith("Message/") ? (n + 31) / 32 * 32 + 512 : n + 416 + 32;
    int at = -1;
    for (int i = 0; i < nameCount && at < 0; i++)
    {
        var o = 12 + 12 * crcCount + 136 * i;
        if (Encoding.ASCII.GetString(rstb, o, 128).TrimEnd('\0') == key) at = o + 128;
    }
    var crc = Crc32(Encoding.ASCII.GetBytes(key));
    for (int i = 0; i < crcCount && at < 0; i++)
        if (BitConverter.ToUInt32(rstb, 12 + 12 * i) == crc) at = 12 + 12 * i + 4;
    if (at < 0) throw new Exception($"size table has no entry for {key}");
    var old = BitConverter.ToUInt32(rstb, at);
    if (want > old) BitConverter.GetBytes((uint)want).CopyTo(rstb, at);
    Console.WriteLine($"{key}\t{n}\t{old}\t{Math.Max(old, want)}");
}
var rstbOut = new MemoryStream();
new Yaz0Compressor().Compress(new MemoryStream(rstb), rstbOut);
Directory.CreateDirectory(Path.Combine(outDir, "System/Resource"));
File.WriteAllBytes(Path.Combine(outDir, RstbPath), rstbOut.ToArray());
return 0;

static string Unescape(string s)
{
    var sb = new StringBuilder();
    for (int i = 0; i < s.Length; i++)
    {
        if (s[i] == '\\' && i + 1 < s.Length) { i++; sb.Append(s[i] == 'n' ? '\n' : s[i]); }
        else sb.Append(s[i]);
    }
    return sb.ToString();
}

static byte[] Unzstd(byte[] b)
{
    var o = new MemoryStream();
    new ZstdDecompressor().Decompress(new MemoryStream(b), o);
    return o.ToArray();
}

static byte[] Unyaz0(byte[] b)
{
    var o = new MemoryStream();
    new Yaz0Decompressor().Decompress(new MemoryStream(b), o);
    return o.ToArray();
}

static uint Crc32(byte[] data)
{
    uint c = 0xffffffff;
    foreach (var x in data)
    {
        c ^= x;
        for (int k = 0; k < 8; k++) c = (c >> 1) ^ (0xedb88320u & (uint)-(int)(c & 1));
    }
    return ~c;
}

// HeavenTool.ModManager/FileTypes/SARC.cs SaveFile: the alignments the Mod Manager writes SARCs with
static AlignmentTable ModManagerAlignment()
{
    var t = new AlignmentTable { Default = 0x08 };
    (string, int)[] ext = [(".bgenv", 0x04), (".bfcpx", 0x10), (".bflan", 0x10), (".bflyt", 0x10), (".bushvt", 0x10),
        (".glsl", 0x10), (".byml", 0x20), (".pbc", 0x80), (".belnk", 0x100), (".msbt", 0x100), (".barslist", 0x100),
        (".bnsh", 0x1000), (".bntx", 0x1000), (".sharcb", 0x1000), (".arc", 0x2000), (".baglmf", 0x2000),
        (".bffnt", 0x2000), (".bfotf", 0x2000), (".bfres", 0x2000), (".bfsha", 0x2000), (".bfttf", 0x2000),
        (".bphcw", 0x2000), (".bphlik", 0x2000), (".genvb", 0x2000), (".genvres", 0x2000), (".phive", 0x2000),
        (".ptcl", 0x4000)];
    foreach (var (e, a) in ext) t.Add(e, a);
    return t;
}
