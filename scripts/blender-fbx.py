"""Runs inside Blender (blender -b --factory-startup -P this -- JOB.json): opens an .fbx and writes where its objects stand, each against the one above it, at some moments of every animation.
Only the public scripting interface of Blender is used. JOB: {"in":.., "out":.., "clips":{name: [seconds]}}. With "skins":true also the weights of each mesh, by the names of the bones."""
import json,sys
import bpy
job=json.load(open(sys.argv[sys.argv.index("--")+1]));said={"blender":bpy.app.version_string,"clips":{},"actions":[]}
try:
    bpy.ops.wm.read_factory_settings(use_empty=True);bpy.ops.import_scene.fbx(filepath=job["in"]);scene=bpy.context.scene;said["rate"]=rate=scene.render.fps/scene.render.fps_base
    said["actions"]=[[a.name,len(a.fcurves),list(a.frame_range)] for a in bpy.data.actions][:60]
    if job.get("skins"):said["skins"]=[{"name":o.name,"data":o.data.name,"bones":[g.name for g in o.vertex_groups],"held":[[[g.group,round(g.weight,5)] for g in v.groups] for v in o.data.vertices]} for o in bpy.data.objects if o.type=="MESH" and o.vertex_groups]
    for name,times in job.get("clips",{}).items():
        mine={}
        for a in bpy.data.actions:
            x=a.name.split("|")
            if len(x)>1 and x[1]==name:mine[x[0]]=a
        for o in bpy.data.objects:
            if o.animation_data:o.animation_data.action=mine.get(o.name)
        rows={o:[] for o in mine if o in bpy.data.objects}
        for t in times:
            f=1+t*rate;scene.frame_set(int(f),subframe=f-int(f))
            for o in rows:at,turn,scale=bpy.data.objects[o].matrix_local.decompose();rows[o].append([[round(v,6) for v in at],[round(turn[i],6) for i in (1,2,3,0)],[round(v,6) for v in scale]])
        said["clips"][name]=rows
except Exception as e:said["error"]=f"{type(e).__name__}: {e}"[:400]
json.dump(said,open(job["out"],"w"))
