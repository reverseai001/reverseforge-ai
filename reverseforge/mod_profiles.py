"""Planning contracts for authorized mod categories; not compatibility detection."""
PROFILES={
    "texture": (["asset formats and loader mapping","source asset rights","color/alpha/normal semantics"],["visual comparison","load/unload","memory/VRAM"],"batch and release modules available"),
    "qol": (["authorized SDK or source","current input/UI/save behavior","user preferences"],["accessibility","save compatibility","default behavior unchanged"],"original gameplay fixture available"),
    "offline-cheat": (["single-player/offline mode","authorized local mod API","explicit opt-in and reversible settings"],["disabled by default","no network mode","reset and save isolation"],"original practice fixture available"),
    "bugfix": (["reproduction steps","version and logs","authorized code/evidence","expected vs actual behavior"],["failing regression before fix","passing regression after fix","side effects and rollback"],"project ledger and original fixtures available"),
    "dlss": (["authorized renderer source or official integration API","supported graphics API and SDK","render and output color","motion vectors and depth","camera/jitter/exposure data"],["feature availability queried on target","image quality during motion","frame time and fallback"],"official SDK integration requires target"),
    "ray-reconstruction": (["authorized ray-traced renderer and SDK","noisy ray-traced HDR color","motion vectors and linear depth","required material/lighting buffers","renderer integration point"],["feature availability","disocclusion/reflection quality","performance and fallback"],"official SDK integration requires target"),
    "blackwell": (["exact GPU and driver","supported SDK/runtime","renderer baseline and profiling captures","feature support query"],["frame times and latency","VRAM","stability","non-Blackwell fallback"],"requires target GPU/runtime"),
}
def plan(kind,*,authorized):
    if not authorized:raise ValueError("Explicit permission required")
    if kind not in PROFILES:raise ValueError("Unknown mod category")
    req,tests,support=PROFILES[kind]
    return {"kind":kind,"status":"planning","requirements":req,"acceptance_tests":tests,"current_support":support,
            "docs":["https://developer.nvidia.com/rtx/streamline","https://github.com/NVIDIA-RTX/Streamline/blob/main/docs/ProgrammingGuideDLSS_RR.md"] if kind in ("dlss","ray-reconstruction","blackwell") else [],
            "limitations":"No target integration or compatibility claim. Offline cheats only in authorized single-player; no anticheat, online or DRM bypass."}

def practice_demo(*,damage,practice=False,qol=False,offline=True):
    """Original data-only practice fixture; no process attachment or patch."""
    if type(damage) is not int or not 0<=damage<=1000:raise ValueError("Invalid damage")
    if practice and not offline:raise ValueError("Practice modifiers are offline only")
    return {"fixture":"reverseforge-original-practice","health":100 if practice else max(0,100-damage),
            "practice_mode":practice,"qol_skip_repeated_tutorial":qol,"offline":offline}
