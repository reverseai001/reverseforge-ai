// Models, skeletons and animations out of a cooked game of Unreal, by CUE4Parse (Apache-2.0). A program of its own: the engine of ReverseForge starts it and reads what it wrote.
//
//   unreal-models PAKS --game GAME_UE5_8 --out FOLDER [--mappings FILE.usmap] [--global FILE.utoc] [--container FILE] [--only TEXT] [--exact PATH] [--first] [--list] [--textures] [--keys]
//
// FOLDER/models.json says what every asset holds and which files were written: .glb for meshes, .usda for animations. With --textures it also tells every level of each flat texture: its size and the SHA-256 of its pixels as they are stored. With --keys it tells how each skeleton rests and every key of an animation as it is stored. It opens no encrypted container and fetches nothing.
using System.Text.Json;
using CUE4Parse.FileProvider;
using CUE4Parse.FileProvider.Objects;
using CUE4Parse.MappingsProvider.Usmap;
using CUE4Parse.UE4.Assets.Exports;
using CUE4Parse.UE4.Assets.Exports.Animation;
using CUE4Parse.UE4.Assets.Exports.SkeletalMesh;
using CUE4Parse.UE4.Assets.Exports.StaticMesh;
using CUE4Parse.UE4.Assets.Exports.Texture;
using CUE4Parse.UE4.Objects.Core.Math;
using CUE4Parse.UE4.Versions;
using CUE4Parse_Conversion;
using CUE4Parse_Conversion.Animations;
using CUE4Parse_Conversion.Options;
using Serilog;
using Serilog.Core;
using Serilog.Events;

string? Told(string name) { var i = Array.IndexOf(args, name); return i >= 0 && i + 1 < args.Length ? args[i + 1] : null; }
var output = Told("--out");
if (args.Length < 1 || output is null || !Enum.TryParse<EGame>(Told("--game"), out var game))
{
    Console.Error.WriteLine("unreal-models PAKS --game GAME_UE5_8 --out FOLDER [--mappings FILE.usmap] [--only TEXT] [--list]");
    return 2;
}
var only = Told("--only") ?? "";
var list = args.Contains("--list");
var textures = args.Contains("--textures");
var keys = args.Contains("--keys");
var exact = Told("--exact");
var container = Told("--container");
var quality = args.Contains("--first") ? EMeshQuality.Highest : EMeshQuality.All;
Directory.CreateDirectory(output);
// CUE4Parse goes on after an error and only notes it. What it noted belongs to the asset that is being read.
var notes = new Notes();
Log.Logger = new LoggerConfiguration().MinimumLevel.Warning().WriteTo.Sink(notes).CreateLogger();
using var provider = new DefaultFileProvider(args[0], SearchOption.AllDirectories, new VersionContainer(game), StringComparer.OrdinalIgnoreCase);
if (Told("--mappings") is { } mappings) provider.MappingsContainer = new FileUsmapTypeMappingsProvider(mappings);
provider.Initialize();
if (Told("--global") is { } shared) provider.RegisterVfs(shared);
var mounted = provider.Mount();
provider.PostMount();

bool Same(string a, string b) => string.Equals(Path.GetFullPath(a), Path.GetFullPath(b), OperatingSystem.IsWindows() ? StringComparison.OrdinalIgnoreCase : StringComparison.Ordinal);
string Plain(string path) => path.Replace('\\', '/').ToLowerInvariant();
object? Box(FBoxSphereBounds? b) => b is null ? null : new { origin = Three(b.Origin), extent = Three(b.BoxExtent) };
float[] Three(FVector v) => [v.X, v.Y, v.Z];
float[] Four(FQuat q) => [q.X, q.Y, q.Z, q.W];
object[]? Rest(FTransform[] pose) => keys ? pose.Select(t => (object)new { translation = Three(t.Translation), rotation = Four(t.Rotation), scale = Three(t.Scale3D) }).ToArray() : null;
// The keys as CUE4Parse unpacks them. A time of its own only where the animation has one; otherwise the keys lie evenly.
object? Keys(UAnimSequence a)
{
    if (!keys || a.CompressedDataStructure is null || a.Skeleton is null || !a.Skeleton.TryLoad<USkeleton>(out var skeleton)) return null;
    var set = skeleton.ConvertAnims(a);
    if (set.Sequences.Count == 0) return null;
    return set.Sequences[0].Tracks.Select((t, bone) => new { bone, t }).Where(x => a.FindTrackForBoneIndex(x.bone) >= 0).Select(x => new { x.bone, translation = x.t.KeyPos.Select(Three).ToArray(), translation_times = x.t.KeyPosTime, rotation = x.t.KeyQuat.Select(Four).ToArray(), rotation_times = x.t.KeyQuatTime, scale = x.t.KeyScale.Select(Three).ToArray(), scale_times = x.t.KeyScaleTime }).ToArray();
}
string Short(Exception e)
{
    while (e.InnerException is not null) e = e.InnerException;
    var text = $"{e.GetType().Name}: {e.Message}".ReplaceLineEndings(" ");
    if (e is NullReferenceException) text += " " + e.StackTrace?.Split('\n')[0].Trim();
    return text.Length > 300 ? text[..300] : text;
}
object? About(UObject x) => x switch
{
    UStaticMesh m => new
    {
        bounds = Box(m.RenderData?.Bounds),
        extended = Box(m.GetOrDefault<FBoxSphereBounds>("ExtendedBounds")),
        materials = m.StaticMaterials.Select(s => s.MaterialSlotName?.Text).ToArray(),
        sockets = m.Sockets.Length,
        nanite = m.RenderData?.NaniteResources is { PageStreamingStates.Length: > 0 },
        levels = m.RenderData?.LODs?.Select(l => new { vertices = l.PositionVertexBuffer?.Verts?.Length ?? 0, triangles = l.Sections.Sum(s => s.NumTriangles), sections = l.Sections.Length, kept = !l.SkipLod }).ToArray()
    },
    USkeletalMesh m => new
    {
        bounds = Box(m.ImportedBounds),
        materials = m.SkeletalMaterials.Select(s => s.MaterialSlotName?.Text).ToArray(),
        bones = m.ReferenceSkeleton.FinalRefBoneInfo.Select(b => new { name = b.Name.Text, parent = b.ParentIndex }).ToArray(),
        levels = m.LODModels?.Select(l => new { vertices = l.NumVertices, triangles = l.Sections.Sum(s => s.NumTriangles), sections = l.Sections.Length, kept = !l.SkipLod }).ToArray(),
        rest = Rest(m.ReferenceSkeleton.FinalRefBonePose)
    },
    USkeleton s => new { bones = s.ReferenceSkeleton.FinalRefBoneInfo.Select(b => new { name = b.Name.Text, parent = b.ParentIndex }).ToArray(), rest = Rest(s.ReferenceSkeleton.FinalRefBonePose) },
    UAnimSequence a => new { frames = a.NumFrames, seconds = a.SequenceLength, packed = a.BoneCodecDDCHandle, form = a.CompressedDataStructure?.ToString(), additive = a.AdditiveAnimType.ToString(), skeleton = a.Skeleton?.Load<USkeleton>()?.GetPathName(), bones = keys ? a.Skeleton?.Load<USkeleton>()?.ReferenceSkeleton.FinalRefBoneInfo.Select(b => new { name = b.Name.Text, parent = b.ParentIndex }).ToArray() : null, rest = keys && a.Skeleton?.Load<USkeleton>() is { } own ? Rest(own.ReferenceSkeleton.FinalRefBonePose) : null, keys = Keys(a) },
    UTexture2D t => new
    {
        format = t.PlatformData.PixelFormat,
        width = t.PlatformData.SizeX,
        height = t.PlatformData.SizeY,
        levels = t.PlatformData.Mips.Select(m => new { width = m.SizeX, height = m.SizeY, sha256 = m.BulkData?.Data is { } d ? Convert.ToHexStringLower(System.Security.Cryptography.SHA256.HashData(d)) : null }).ToArray()
    },
    _ => null
};

var rows = new List<object>();
var bad = new List<object>();
int opened = 0;
var classes = new SortedDictionary<string, int>();
// a mod may hold a file that the game has too: with --container it is the one of that container
IEnumerable<GameFile> all = provider.Files.Values;
if (container is not null)
{
    var from = provider.MountedVfs.Where(v => Same(v.Path, container)).ToArray();
    if (from.Length == 0) { Console.Error.WriteLine("this container could not be opened; it may be encrypted"); return 3; }
    all = from.SelectMany(v => v.Files.Values);
}
foreach (var file in all.Where(f => f.Extension is "uasset" && (exact is null || Plain(f.Path) == Plain(exact)) && f.Path.Contains(only, StringComparison.OrdinalIgnoreCase)).DistinctBy(f => f.Path).OrderBy(f => f.Path, StringComparer.Ordinal).ToArray())
{
    CUE4Parse.UE4.Assets.IPackage package;
    notes.Lines.Clear();
    try { package = provider.LoadPackage(file); opened++; }
    catch (Exception e) { bad.Add(new { path = file.Path, error = Short(e) }); continue; }
    for (var i = 0; i < package.ExportsLazy.Length; i++)
    {
        UObject one;
        try { one = package.ExportsLazy[i].Value; }
        catch (Exception e) { bad.Add(new { path = file.Path, export = i, error = Short(e) }); continue; }
        classes[one.ExportType] = classes.GetValueOrDefault(one.ExportType) + 1;
        if (one is not (UStaticMesh or USkeletalMesh or USkeleton or UAnimSequence) && !(textures && one is UTexture2D)) continue;
        string[] files = [];
        string? error = null;
        object? about = null;
        try
        {
            about = About(one);
            if (!list && one is not (USkeleton or UTexture2D))
            {
                var session = new ExportSession { MaxDegreeOfParallelism = 1 };
                session.Add(one);
                // glTF for meshes; this program writes animations only in its other forms
                var form = one is UAnimSequence ? EMeshFormat.USD : EMeshFormat.Gltf2;
                var done = await session.RunAsync(output, new ExportOptions(meshFormat: form, meshQuality: quality, exportMaterials: false, socketFormat: ESocketFormat.None));
                files = done.SelectMany(r => r.DiskFilePaths ?? []).Select(f => Path.GetRelativePath(output, f).Replace('\\', '/')).Order(StringComparer.Ordinal).ToArray();
                if (done.FirstOrDefault(r => !r.Success)?.Error is { } wrong) error = Short(wrong);
            }
        }
        catch (Exception e) { error = Short(e); }
        rows.Add(new { path = file.Path, name = one.Name, kind = one.ExportType, about, files, error, notes = error is null ? null : notes.Lines.Take(4).ToArray() });
    }
}
File.WriteAllText(Path.Combine(output, "models.json"), JsonSerializer.Serialize(new { game = game.ToString(), mounted, files = provider.Files.Count, closed = provider.UnloadedVfs.Count(v => v.IsEncrypted), opened, classes, models = rows, not_read = bad }, new JsonSerializerOptions { WriteIndented = true, NumberHandling = System.Text.Json.Serialization.JsonNumberHandling.AllowNamedFloatingPointLiterals }));
Console.WriteLine($"{rows.Count} assets, {bad.Count} not read, {opened} packages opened, {mounted} containers");
return 0;

sealed class Notes : ILogEventSink
{
    public readonly List<string> Lines = [];
    public void Emit(LogEvent e)
    {
        var x = e.Exception;
        while (x?.InnerException is not null) x = x.InnerException;
        var text = (e.RenderMessage() + (x is null ? "" : $" | {x.GetType().Name}: {x.Message} {x.StackTrace?.Split('\n')[0].Trim()}")).ReplaceLineEndings(" ");
        lock (Lines) Lines.Add(text.Length > 400 ? text[..400] : text);
    }
}
