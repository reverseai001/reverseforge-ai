"""Inside Blender: every action of the file as poses of its skeletons, as Blender shows them.

    blender -b --factory-startup --disable-autoexec FILE.blend -P blender-poses.py -- RESULT.json

For each armature: bones with the one above and their matrix at rest, and for each action the matrix of every bone at each of its first 60 pictures. Rows of matrices, in the space of the armature. Under keyed stand the bones that each action has keys for: of the others it says nothing."""
import json,sys
import bpy
rows=lambda m:[[round(x,7) for x in r] for r in m];out=[]
for a in [o for o in bpy.data.objects if o.type=="ARMATURE"]:
    one={"name":a.name,"stands":rows(a.matrix_world),"bones":{b.name:{"above":b.parent.name if b.parent else None,"rest":rows(b.matrix_local)} for b in a.data.bones},"actions":{}};a.data.pose_position="POSE"
    a.animation_data_create()
    for t in a.animation_data.nla_tracks:t.mute=True
    for act in bpy.data.actions:
        if not any('pose.bones["' in c.data_path for c in act.fcurves):continue
        for b in a.pose.bones:b.matrix_basis.identity()
        a.animation_data.action=act;first,last=(int(x) for x in act.frame_range);poses=[]
        for f in range(first,min(last,first+59)+1):
            bpy.context.scene.frame_set(f);poses.append({"picture":f,"bones":{b.name:rows(b.matrix) for b in a.pose.bones}})
        one["actions"][act.name]=poses;one.setdefault("keyed",{})[act.name]=sorted({c.data_path.split('"')[1] for c in act.fcurves if c.data_path.startswith('pose.bones["')})
    out.append(one)
with open(sys.argv[sys.argv.index("--")+1],"w",encoding="utf-8",newline="\n") as f:json.dump(out,f,separators=(",",":"))
print("POSES",[(x["name"],len(x["bones"]),{k:len(v) for k,v in x["actions"].items()}) for x in out])
