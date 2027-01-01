"""Movements of Unity for a human figure. The figure and the clips are written here, field by field as Unity names them: bones, axes and limits are our own."""
import copy,math,random,types,unittest
from reverseforge import gltf,nifmove,unity_human as h,unity_move as u
from tests.test_unity_move import FIRST,clip,mark,moved

V=lambda a:dict(zip("xyz",a));Q=lambda a:dict(zip("xyzw",a));X=lambda t=(0.,0.,0.),q=(0.,0.,0.,1.),s=(1.,1.,1.):{"t":V(t),"q":Q(q),"s":V(s)}
def body():
    """[(bone, the one above, place in the space of the figure, where it points)]"""
    rows=[("Hips",None,(0,1.0,0)),("Spine","Hips",(0,1.1,.01)),("Chest","Spine",(0,1.25,.01)),("Neck","Chest",(0,1.5,0)),("Head","Neck",(0,1.6,.02)),("Jaw","Head",(0,1.62,.08))]
    for s,k in (("L",-1),("R",1)):
        rows+=[(s+"Shoulder","Chest",(k*.05,1.45,0)),(s+"UpArm",s+"Shoulder",(k*.18,1.45,0)),(s+"LoArm",s+"UpArm",(k*.45,1.45,-.01)),(s+"Hand",s+"LoArm",(k*.7,1.45,0)),(s+"UpLeg","Hips",(k*.1,.95,0)),(s+"LoLeg",s+"UpLeg",(k*.1,.5,.01)),(s+"Foot",s+"LoLeg",(k*.1,.08,-.02)),(s+"Toe",s+"Foot",(k*.1,.02,.1))]
        rows+=[(f"{s}Finger{f}{j}",s+"Hand" if not j else f"{s}Finger{f}{j-1}",(k*(.78+.03*j),1.45,.04-.02*f)) for f in range(5) for j in range(3)]
    return rows
def figure(share=.5,**more):
    """A rig above the hips turns and halves everything, and a part without a name of its own stands between an upper arm and its forearm."""
    rnd=random.Random(7);rows=body();at={b:p for b,_,p in rows};up={b:a for b,a,_ in rows};kids={};[kids.setdefault(a,b) for b,a,_ in rows]
    name=["figure","rig"];above=[-1,0];place=[(0.,0.,0.),(0.,0.,0.)];world=[(0.,0.,0.,1.),nifmove._about(0,-math.pi/2)];size=[1.,.5];ids={};node=[{"m_ParentId":-1,"m_AxesId":-1},{"m_ParentId":0,"m_AxesId":-1}];axes=[];X_=[X(),X(q=world[1],s=(.5,.5,.5))];path=["","rig"]
    def put(n,parent,p,w,a):
        q=nifmove._mul(h.inv(world[parent]),w);X_.append(X(h.by(h.turned(h.inv(world[parent]),h.sub(p,place[parent])),1/size[parent]),q));name.append(n);above.append(parent);place.append(p);world.append(w);size.append(size[parent]);path.append(path[parent]+"/"+n);node.append({"m_ParentId":parent,"m_AxesId":a});return len(name)-1
    for b,a,p in rows:
        w=h._one([rnd.gauss(0,1) for _ in range(4)]);parent=1 if a is None else ids[a]
        if b=="LLoArm":parent=put("helper",parent,at["LUpArm"],h._one([rnd.gauss(0,1) for _ in range(4)]),-1)
        ax=-1
        if b in h.MUSCLES:
            # The first axis goes along the bone, and the third is the one that it bends around.
            to=at.get(kids.get(b),h.add(p,(0,0,.1)));d=h.sub(to,p);d=h.by(d,1/math.hypot(*d));side=(0.,1.,0.) if abs(d[1])<.7 else (1.,0.,0.);z=h.cross(d,side);z=h.by(z,1/math.hypot(*z));full=h._frame(d,h.cross(z,d),z)
            post=nifmove._mul(h.inv(w),full);before=nifmove._mul(h.inv(world[parent]),nifmove._mul(full,h.around(0)));ax=len(axes);lim=[(rnd.uniform(-1.2,-.5),rnd.uniform(.5,1.2)) for _ in range(3)]
            axes.append({"m_PreQ":Q(nifmove._mul(before,h.swung(0,0,rnd.uniform(-.5,-.2)))),"m_PostQ":Q(post),"m_Sgn":V([rnd.choice((1.,-1.)) for _ in range(3)]),"m_Limit":{"m_Min":V([l for l,_ in lim]),"m_Max":V([t for _,t in lim])},"m_Length":.1,"m_Type":0})
        ids[b]=put("bone "+b,parent,p,w,ax)
    hand=lambda s:{"data":{"m_HandBoneIndex":[ids[f"{s}Finger{f}{j}"] for f in range(5) for j in range(3)]}};mid=[mark(x) for x in path];nodes=[{**n,"m_AxesId":-1} for n in node]
    t={"m_Name":"ours","m_Avatar":{"m_AvatarSkeleton":{"data":{"m_Node":nodes,"m_ID":mid,"m_AxesArray":[]}},"m_DefaultPose":{"data":{"m_X":copy.deepcopy(X_)}},"m_Human":{"data":{"m_RootX":X((.002,1.05,-.01),nifmove._about(0,.1)),"m_Skeleton":{"data":{"m_Node":node,"m_ID":mid,"m_AxesArray":axes}},"m_SkeletonPose":{"data":{"m_X":X_}},"m_LeftHand":hand("L"),"m_RightHand":hand("R"),
        "m_HumanBoneIndex":[ids.get(b,-1) for b in h.LIMBS],"m_HumanBoneMass":[1/25]*25,"m_Scale":1.05,"m_ArmTwist":share,"m_ForeArmTwist":share,"m_UpperLegTwist":share,"m_LegTwist":share}}},"m_TOS":[(a,b) for a,b in zip(mid,path)]};t.update(more);return t
NUMBERS=(*range(7,42),*range(42,137))
def movement(numbers=NUMBERS,seed=3,still=()):
    """Every number goes evenly from one value to another in a second; still: these wait, and jump in the middle."""
    rnd=random.Random(seed);curves=[]
    for a in numbers:
        v,w=(rnd.uniform(-.6,.6) for _ in range(2))
        if a in range(7,10):v,w=((.1,.2),(1.0,1.1),(0.,.4))[a-7]
        if a in range(10,14):v,w=((0.,.1),(.1,.3),(0.,0.),(.9,.9))[a-10]
        if a in range(14,42):v,w=((a-14)%7==6,)*2 if (a-14)%7>2 else (v,w)
        v,w=float(v),float(w);curves.append([(FIRST,(0.,0.,0.,v)),(.5,(0.,0.,0.,w))] if a in still else [(FIRST,(0.,0.,0.,v)),(0.,(0.,0.,w-v,v)),(1.,(0.,0.,0.,w))])
    return clip(curves,[],[],[("",a,95,8) for a in numbers])
def made(numbers=NUMBERS,share=.5,still=()):c=h.Human(u.Clip(movement(numbers,still=still)),h.Figure(figure(share)));g,d=u.glb(c,"walk",c.parts);return c,g,d
turn=lambda a,axis=2:lambda t,v:nifmove._mul(v,nifmove._about(axis,a))
class Human(unittest.TestCase):
    def test_a_turning_and_its_three_angles(self):
        rnd=random.Random(1)
        for _ in range(200):
            a=(rnd.uniform(-3,3),rnd.uniform(-1.5,1.5),rnd.uniform(-1.5,1.5))
            for x,y in zip(a,h.angles(h.swung(*a))):self.assertAlmostEqual(x,y,9)
    def test_rest_is_where_the_figure_says(self):
        f=h.Figure(figure());P,W,c,q=f.stand(f.turn);self.assertLess(math.dist(c,(.002,1.05,-.01)),1e-9);self.assertEqual(len(f.bones),51)
        for b,_,p in body():self.assertLess(math.dist(P[f.where[b]],p),1e-9,b)
        for s in (.5,.3,1.0):self.assertEqual(h.Figure(figure(s)).share["LUpArm"],s)
    def test_muscles_come_back_from_the_turnings(self):
        rnd=random.Random(5)
        for share in (.5,.3,1.0):
            f=h.Figure(figure(share))
            for _ in range(20):
                mus={m:rnd.uniform(-.8,.8) for b in f.bones for m in h.MUSCLES[b] if m is not None};out=f.told(f.pose(mus),{m:0.0 for m in mus},f.bones)
                for m in mus:self.assertAlmostEqual(out[m],mus[m],6,(share,m))
    def test_the_root_comes_back_from_the_hips(self):
        f=h.Figure(figure());rnd=random.Random(2)
        for _ in range(20):
            loc=f.pose({m:rnd.uniform(-.8,.8) for m in range(95)});r=(.1,.9,rnd.random(),*h._one([rnd.gauss(0,1) for _ in range(4)]));P,W,*_=f.stand(loc,r);self.assertLess(math.dist(f.root(loc,*f.above(*f.below(P[f.hips],W[f.hips]))),r),1e-9)
    def test_what_an_editor_sees(self):
        c,g,d=made();self.assertEqual((d["form"],d["figure"],d["muscles"],d["seconds"],d["objects"]),("human (muscles)","ours",95,1.0,52));self.assertNotIn("also_changes",d);m=gltf.motions(g)["walk"];self.assertEqual((m["bone Hips"]["parent"],m["bone LLoArm"]["parent"]),("rig","helper"));self.assertEqual(set(m["bone Hips"]["lines"]),{"at","turn"});self.assertEqual(set(m["bone Spine"]["lines"]),{"turn"})
        # At half time every number is half way, and the picture there is the pose of those numbers.
        loc,hips,_=c._pose({a:c.value(j,.5) for a,j in c.human.items()});self.assertLess(nifmove._angle(nifmove.value(m["bone LLoArm"]["lines"]["turn"],.5,True),u.mirror("turn",loc[c.figure.where["LLoArm"]])),.01);self.assertLess(math.dist(nifmove.value(m["bone Hips"]["lines"]["at"],.5,False),u.mirror("at",hips[0])),1e-5)
    def test_untouched_it_stays(self):
        for still in ((),(7,42,80)):
            c,g,_=made(still=still);self.assertEqual(u.back(c,c.parts,moved(g,{})),(False,{"state":"the same","objects":52}));self.assertEqual(c.tree,movement(still=still))
    def test_only_what_follows_from_the_change_is_written(self):
        c,g,_=made();yes,said=u.back(c,c.parts,moved(g,{("bone Jaw","turn"):turn(0)}));self.assertFalse(yes)
        was=u.Clip(movement());f=c.figure;yes,said=u.back(c,c.parts,moved(g,{("bone Hips","at"):lambda t,v:(v[0],v[1],v[2]+.5)}));self.assertEqual((yes,said["muscles"],said["changed_lists"]),(True,0,1))
        z=h.Human(u.Clip(c.tree),f);away={a for a,j in z.human.items() if any(abs(z.value(j,t)-was.value(j,t))>1e-5 for t in (0,.3,.7,1))};self.assertLessEqual(away,{7,8,9})  # all aims are told from the body, and go along
        for t in (0.,.33,1.0):
            a,b=(nifmove.value(x.line(next(m for m in x.moves if m[1]=="at")),t,False) for x in (h.Human(was,f),z));self.assertLess(math.dist((a[0],a[1],a[2]+.5),b),2e-3)
    def test_a_bone_of_the_back_turns_all_above_it_and_the_hips_stay(self):
        c,g,_=made();f=c.figure;old=h.Human(u.Clip(movement()),f);f_=f.axes["Spine"][1];about=lambda t,v:u.mirror("turn",nifmove._mul(u.mirror("turn",v),nifmove._mul(nifmove._mul(f_,h.swung(0,.2,.1)),h.inv(f_))))
        yes,said=u.back(c,c.parts,moved(g,{("bone Spine","turn"):about}));self.assertTrue(yes);self.assertNotIn("no_muscle_does_this",said);z=h.Human(u.Clip(c.tree),f);lines={m[:2]:z.line(m) for m in z.moves}
        for m in old.moves:
            for t,v in old.line(m)[1]:
                w=nifmove.value(lines[m[:2]],t,m[1]=="turn");v=about(t,v) if z.bone.get(m[0])=="Spine" else v
                self.assertLess(nifmove._angle(v,w) if m[1]=="turn" else 100*math.dist(v,w),.3,z.bone.get(m[0],"Hips"))
        # The aim of a hand stays as far from the hand, seen from the hand, as it was.
        def aim(x,t,b,g):n=x._numbers(t,False);P,W,r,d=f.stand(x._pose(n)[0],[n[a] for a in h.ROOT]);i=f.where[b];p=h.add(r,h.by(h.turned(h._one([n[a] for a in range(10,14)]),[n[a] for a in range(g,g+3)]),f.scale));return h.turned(h.inv(W[i]),h.sub(p,P[i]))
        for b,k in h.GOALS:self.assertLess(math.dist(aim(old,.4,b,k),aim(z,.4,b,k)),2e-3,b)
    def test_what_no_muscle_does_is_said(self):
        c,g,_=made();f=c.figure;post=f.axes["LLoArm"][1];side=lambda t,v:u.mirror("turn",nifmove._mul(u.mirror("turn",v),nifmove._mul(nifmove._mul(post,h.swung(0,.9,0)),h.inv(post))));arm=lambda x:{b:x._pose(x._numbers(.5,False))[0][f.where[b]] for b in f.bones}
        yes,said=u.back(c,c.parts,moved(g,{("bone LLoArm","turn"):side,("bone LShoulder","turn"):lambda t,v:u.mirror("turn",nifmove._mul(u.mirror("turn",v),nifmove._mul(nifmove._mul(f.axes["LShoulder"][1],h.around(.4)),h.inv(f.axes["LShoulder"][1]))))}))
        self.assertTrue(yes);self.assertAlmostEqual(said["no_muscle_does_this"]["LShoulder"],math.degrees(.4),0);a,b=arm(h.Human(u.Clip(movement()),f)),arm(h.Human(u.Clip(c.tree),f));self.assertEqual({k for k in a if nifmove._angle(a[k],b[k])>.1}-{"LShoulder","LUpArm","LLoArm","LHand"},set())
    def test_a_clip_of_some_muscles(self):
        arm=(*range(42+37,42+46),);c,g,d=made(arm);self.assertEqual((c.rooted,d["objects"],d["muscles"]),(False,4,9));self.assertFalse(u.back(c,c.parts,g)[0]);post=c.figure.axes["LUpArm"][1]
        yes,said=u.back(c,c.parts,moved(g,{("bone LHand","turn"):turn(.2)}));self.assertTrue(yes);self.assertEqual({a for a,j in c.human.items() if u.Clip(movement(arm)).curves[j]!=c.curves[j]}-{42+43,42+44,42+45},set())
    def test_a_jump_stays_a_jump(self):
        c,g,_=made(still=(42,));z=42
        post=c.figure.axes["Head"][1];u.back(c,c.parts,moved(g,{("bone Spine","turn"):turn(.1)}));x=u.Clip(c.tree);j=x.human[z];self.assertGreater(abs(x.value(j,.5)-x.value(j,.498)),.05);self.assertLess(abs(x.value(j,.45)-x.value(j,.498)),.05)
    def test_the_start_of_the_body_goes_along(self):
        t=movement();v=u.Clip(t);n=[v.value(i,0.) for i in range(7)];t["m_MuscleClip"]["m_StartX"]=X(n[:3],n[3:]);t["m_MuscleClip"]["m_StopX"]=X((9.,9.,9.));c=h.Human(u.Clip(t),h.Figure(figure()));g,_=u.glb(c,"walk",c.parts)
        u.back(c,c.parts,moved(g,{("bone Hips","at"):lambda t,v:(v[0],v[1],v[2]+.5)}));z=u.Clip(c.tree);self.assertAlmostEqual(c.muscle["m_StartX"]["t"]["y"],z.value(1,0.),4);self.assertNotAlmostEqual(z.value(1,0.),n[1],2);self.assertEqual(c.muscle["m_StopX"]["t"]["x"],9.)  # it was told from elsewhere, and stays
    def test_which_figure(self):
        file,other=object(),object();o=lambda i,kind,tree,where=file:types.SimpleNamespace(path_id=i,assets_file=where,type=types.SimpleNamespace(name=kind),read_typetree=lambda:tree);ref=lambda i:{"m_FileID":0,"m_PathID":i};me=o(1,"AnimationClip",{})
        no=figure();no["m_Avatar"]["m_Human"]["data"]["m_HumanBoneIndex"]=[-1]*25
        pack=types.SimpleNamespace(objects=dict(enumerate([me,o(2,"Avatar",figure(m_Name="far"),other),o(3,"Avatar",no),o(4,"Avatar",figure(m_Name="here")),o(5,"Avatar",figure(m_Name="plays it")),o(6,"AnimatorController",{"m_AnimationClips":[ref(1)]}),o(7,"Animator",{"m_Controller":ref(6),"m_Avatar":ref(5)})])))
        self.assertEqual([f.name for f in h.figures(pack,me)],["plays it","here","far"]);c=u.Clip(movement());self.assertEqual(h.of(pack,me,c).figure.name,"plays it");pack.objects={};self.assertIs(h.of(pack,me,c),c)
        with self.assertRaisesRegex(ValueError,"only muscles of a human figure.*holds no human figure"):u.glb(c,"x",{})
    def test_damaged_figures(self):
        for change in (lambda a:a["m_Avatar"].pop("m_Human"),lambda a:a["m_Avatar"]["m_Human"]["data"]["m_HumanBoneIndex"].__setitem__(3,999),lambda a:a["m_Avatar"]["m_Human"]["data"].update(m_Scale=0),lambda a:a["m_Avatar"]["m_Human"]["data"]["m_Skeleton"]["data"]["m_Node"][4].update(m_ParentId=50),lambda a:a["m_Avatar"]["m_Human"]["data"]["m_HumanBoneIndex"].__setitem__(1,-1)):
            t=figure();change(t)
            with self.assertRaisesRegex(ValueError,"damaged|not a human"):h.Figure(t)
if __name__=="__main__":unittest.main()
