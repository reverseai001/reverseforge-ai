"""Runs inside Blender (blender -b --factory-startup -P this -- JOB.json): opens each .glb, says what Blender sees, changes it as asked, and writes it again.
Only the public scripting interface of Blender is used. JOB: [{"in":..,"out":..,"do":"nothing|move|more|paint","picture":..}]. The answers go beside the job as .out.json."""
import json,math,sys
import bpy
job=sys.argv[sys.argv.index("--")+1];said=[]
def shown(path):
    """A small picture of what is in the scene, by Cycles on the processor."""
    from mathutils import Vector
    at=[o.matrix_world@Vector(c) for o in bpy.context.scene.objects if o.type=="MESH" for c in o.bound_box]
    if not at:return
    lo=Vector(min(p[i] for p in at) for i in range(3));hi=Vector(max(p[i] for p in at) for i in range(3));mid=(lo+hi)/2;far=max((hi-lo).length,.001);s=bpy.context.scene;c=bpy.data.cameras.new("c");c.type="ORTHO";c.ortho_scale=far;c.clip_end=far*10;o=bpy.data.objects.new("c",c);d=Vector((1,-1.6,.7)).normalized();o.location=mid+d*far*2;o.rotation_euler=(-d).to_track_quat("-Z","Y").to_euler();s.collection.objects.link(o);s.camera=o
    l=bpy.data.lights.new("l","SUN");l.energy=3;q=bpy.data.objects.new("l",l);q.rotation_euler=(.7,.2,.5);s.collection.objects.link(q);w=bpy.data.worlds.new("w");w.use_nodes=True;w.node_tree.nodes["Background"].inputs[0].default_value=(.4,.4,.4,1);s.world=w
    s.render.engine="CYCLES";s.cycles.device="CPU";s.cycles.samples=16;s.cycles.seed=1;s.cycles.use_denoising=False;s.render.resolution_x=s.render.resolution_y=320;s.render.filepath=path;bpy.ops.render.render(write_still=True)
    for x in (o,q):bpy.data.objects.remove(x)
for j in json.load(open(job)):
    r={"in":j["in"],"do":j["do"]};said.append(r)
    try:
        bpy.ops.wm.read_factory_settings(use_empty=True);bpy.ops.import_scene.gltf(filepath=j["in"]);mesh=[o for o in bpy.context.scene.objects if o.type=="MESH"];r["meshes"]=[{"name":o.name,"vertices":len(o.data.vertices),"faces":len(o.data.polygons),"uv":len(o.data.uv_layers),"groups":len(o.vertex_groups),"attributes":sorted(a.name for a in o.data.attributes if a.name.startswith("_"))} for o in mesh];r["bones"]=sum(len(o.data.bones) for o in bpy.context.scene.objects if o.type=="ARMATURE");r["images"]=len(bpy.data.images)
        if j["do"]=="move":
            # The upper half of each mesh goes up by a tenth of its height, as a hand would drag it.
            for o in mesh:
                z=[v.co.z for v in o.data.vertices];lo,hi=min(z),max(z);n=0
                for v in o.data.vertices:
                    if v.co.z>(lo+hi)/2:v.co.z+=(hi-lo)/10 or 1;n+=1
                o.data.update();r.setdefault("moved",[]).append(n)
        if j["do"]=="paint":
            # Every fifth vertex (by the number that the .glb gave it) gives half of its weight to the first bone of the list.
            for o in mesh:
                own=o.data.attributes.get("_RF_VERTEX");first=o.vertex_groups.get(j["bone"]);n=0
                if own is None or first is None:continue
                for v in o.data.vertices:
                    if round(own.data[v.index].value)%5:continue
                    for g in [(x.group,x.weight) for x in v.groups]:o.vertex_groups[g[0]].add([v.index],g[1]/2,"REPLACE")
                    first.add([v.index],.5,"ADD");n+=1
                r.setdefault("painted",[]).append(n)
        if j["do"]=="more":
            for o in mesh:m=o.modifiers.new("s","SUBSURF");m.subdivision_type="SIMPLE";m.levels=m.render_levels=1
        if j.get("picture"):shown(j["picture"])
        if j.get("out"):
            o={"filepath":j["out"],"export_format":"GLB","export_apply":j["do"]=="more","export_yup":True};known=bpy.ops.export_scene.gltf.get_rna_type().properties.keys()
            for k,v in {"export_attributes":True,"export_normals":True,"export_texcoords":True}.items():
                if k in known:o[k]=v
            bpy.ops.export_scene.gltf(**o);r["written"]=True
    except Exception as e:r["error"]=f"{type(e).__name__}: {e}"[:400]
open(job+".out.json","w").write(json.dumps({"blender":bpy.app.version_string,"rows":said},indent=1))
