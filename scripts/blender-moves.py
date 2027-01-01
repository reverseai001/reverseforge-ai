"""Runs inside Blender (blender -b --factory-startup -P this -- JOB.json): opens each .glb with movements, changes them as asked, and writes it again.
Only the public scripting interface of Blender is used. JOB: [{"in":..,"out":..,"do":"nothing|shift|slow|bones","rate":pictures a second}]. The answers go beside the job as .out.json."""
import json,sys
import bpy
job=sys.argv[sys.argv.index("--")+1];said=[]
def curves(a):
    """The curves of an action: older Blenders keep them on it, newer ones in its layers."""
    if hasattr(a,"fcurves"):return list(a.fcurves)
    return [c for l in a.layers for s in l.strips for b in s.channelbags for c in b.fcurves]
for j in json.load(open(job)):
    r={"in":j["in"],"do":j["do"]};said.append(r)
    try:
        bpy.ops.wm.read_factory_settings(use_empty=True);bpy.context.scene.render.fps=j.get("rate") or 24;r["shifted"]=[];bpy.ops.import_scene.gltf(filepath=j["in"]);r["actions"]=[[a.name,len(curves(a)),[round(x,3) for x in a.frame_range]] for a in bpy.data.actions][:60];r["rate"]=bpy.context.scene.render.fps
        for a in bpy.data.actions:
            for c in curves(a):
                # Of a bone the places count from its rest, and a turned rest would turn the step to the side too. Only whole objects are moved.
                if j["do"]=="shift" and c.data_path=="location" and c.array_index==0:
                    r["shifted"].append(a.name)
                    for k in c.keyframe_points:k.co.y+=10;k.handle_left.y+=10;k.handle_right.y+=10
                # Every bone that the movement places goes a tenth further along an axis of its own. Which way that is in the file, its rest says; how far does not change.
                if j["do"]=="bones" and c.data_path.startswith("pose.bones") and c.data_path.endswith("location") and c.array_index==1:
                    r["shifted"].append(c.data_path)
                    for k in c.keyframe_points:k.co.y+=.1;k.handle_left.y+=.1;k.handle_right.y+=.1
                if j["do"]=="slow":
                    for k in reversed(c.keyframe_points):x=k.co.x*2;k.co.x=round(x) if abs(x-round(x))<1e-3 else x;k.handle_left.x*=2;k.handle_right.x*=2
                c.update()
        # A strip keeps the end that it was made with.
        for o in bpy.data.objects:
            if o.animation_data:
                for t in o.animation_data.nla_tracks:
                    for s in t.strips:s.action_frame_end=max(s.action_frame_end,s.action.frame_range[1]);s.frame_end=max(s.frame_end,s.action.frame_range[1])
        bpy.ops.export_scene.gltf(filepath=j["out"],export_format="GLB",export_yup=True,export_attributes=True);r["written"]=True
    except Exception as e:x=f"{type(e).__name__}: {e}";r["error"]=x if len(x)<400 else x[:100]+" ... "+x[-300:]
open(job+".out.json","w").write(json.dumps({"blender":bpy.app.version_string,"rows":said},indent=1))
