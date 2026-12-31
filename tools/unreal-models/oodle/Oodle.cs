// CUE4Parse asks a class of this name for content packed with Oodle. This one is ours: it hands the block to ooz (GPL-3.0), when the owner of the
// computer installed it and names it in REVERSEFORGE_OODLE. Without it such content stays unread. Nothing is downloaded.
using System;
using System.Runtime.InteropServices;

namespace OodleSharp;

public static unsafe class OodleDecompressor
{
    private delegate int Ask(byte* packed, int size, byte* plain, nuint length, int fuzz, int crc, int verbose, byte* from, nuint window, void* call, void* data, void* memory, nuint space, int phase);
    private static readonly Ask? Ooz = Load();

    private static Ask? Load()
    {
        var path = Environment.GetEnvironmentVariable("REVERSEFORGE_OODLE");
        return string.IsNullOrEmpty(path) ? null : Marshal.GetDelegateForFunctionPointer<Ask>(NativeLibrary.GetExport(NativeLibrary.Load(path), "Ooz_Decompress"));
    }

    public static bool TryDecompress(ReadOnlySpan<byte> source, Span<byte> destination, out int bytesWritten)
    {
        bytesWritten = 0;
        if (Ooz is null) return false;
        // ooz writes a little past the end
        var room = new byte[destination.Length + 64];
        fixed (byte* a = source, b = room)
            bytesWritten = Ooz(a, source.Length, b, (nuint)destination.Length, 0, 0, 0, null, 0, null, null, null, 0, 0);
        if (bytesWritten != destination.Length) return false;
        room.AsSpan(0, destination.Length).CopyTo(destination);
        return true;
    }
}
