// Original stand-ins with the public BepInEx 5 and Harmony attribute shapes. No loader code.
using System;
namespace BepInEx {
    public class Log { public void LogInfo(object data) { } }
    public abstract class BaseUnityPlugin { protected Log Logger = new Log(); }
    [AttributeUsage(AttributeTargets.Class)] public class BepInPlugin : Attribute { public BepInPlugin(string GUID, string Name, string Version) { } }
    [AttributeUsage(AttributeTargets.Class, AllowMultiple = true)] public class BepInDependency : Attribute {
        [Flags] public enum DependencyFlags { HardDependency = 1, SoftDependency = 2 }
        public BepInDependency(string DependencyGUID, DependencyFlags Flags = DependencyFlags.HardDependency) { }
        public BepInDependency(string DependencyGUID, string MinimumDependencyVersion) { }
    }
    [AttributeUsage(AttributeTargets.Class, AllowMultiple = true)] public class BepInProcess : Attribute { public BepInProcess(string ProcessName) { } }
    [AttributeUsage(AttributeTargets.Class, AllowMultiple = true)] public class BepInIncompatibility : Attribute { public BepInIncompatibility(string IncompatibilityGUID) { } }
}
namespace HarmonyLib {
    [AttributeUsage(AttributeTargets.Class | AttributeTargets.Method, AllowMultiple = true)] public class HarmonyPatch : Attribute { public HarmonyPatch() { } public HarmonyPatch(Type t) { } public HarmonyPatch(string m) { } public HarmonyPatch(Type t, string m) { } public HarmonyPatch(Type t, string m, Type[] a) { } }
    public class HarmonyPostfix : Attribute { }
    public class HarmonyTranspiler : Attribute { }
}
namespace Demo { public class Player { public void Hit(int n) { } public void Jump() { } } }
