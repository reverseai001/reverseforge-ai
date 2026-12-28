// Original fixture. One source, four builds chosen by a define.
using BepInEx; using HarmonyLib; using Demo;
#if CORE
[BepInPlugin("rf.core", "Core", "1.2.0")] public class Core : BaseUnityPlugin { }
#elif OLDCORE
[BepInPlugin("rf.core", "Core", "1.1")] public class Core : BaseUnityPlugin { }
#elif ADDON
[BepInPlugin("rf.addon", "Addon", "0.3.0"), BepInDependency("rf.core", "1.2.0"), BepInDependency("rf.extra", BepInDependency.DependencyFlags.SoftDependency), BepInProcess("Demo.exe")] public class Addon : Shared { }
public abstract class Shared : BaseUnityPlugin { }
[HarmonyPatch(typeof(Player))] public static class Patches {
    [HarmonyPatch(nameof(Player.Hit)), HarmonyPostfix] public static void After() { }
    [HarmonyPatch("Jump")] public static class Inner { public static void Prefix() { } }
}
#else
[BepInPlugin("rf.other", "Other", "2.0.0"), BepInDependency("rf.missing"), BepInIncompatibility("rf.none")] public class Other : BaseUnityPlugin { }
[BepInPlugin("rf.third", "Third", "1.0.0")] public class Third : BaseUnityPlugin { }
[BepInPlugin("bad id!", "Bad", "1.0.0")] public class Bad : BaseUnityPlugin { }
public class Forgotten : BaseUnityPlugin { }
[HarmonyPatch(typeof(Player), "Hit", new[] { typeof(int) })] public static class HitPatch { [HarmonyTranspiler] public static object Change(object code) { return code; } }
#endif
