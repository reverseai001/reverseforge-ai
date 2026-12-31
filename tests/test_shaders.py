"""The index of the shaders of Unreal Engine 5: stages, groups and which material uses what. Every file here is made by the test."""
import struct,unittest
from tests import test_packs as P
from reverseforge import shaders

A,B,C=(bytes([x])*20 for x in (1,2,3))
def group(i):return struct.pack("<QI",i,9<<24)
def library(maps,codes,groups,*,version=1,more=b""):
    """maps: [(hash, [shaders])], codes: [(stage, group)], groups: [(id, plain, packed)]"""
    order=[];uses=b""
    for _,own in maps:uses+=struct.pack("<II",len(order),len(own));order+=own
    packs=b""
    for i,(_,plain,packed) in enumerate(groups):
        own=[k for k,c in enumerate(codes) if c[1]==i];packs+=struct.pack("<4I",len(order),len(own),plain,packed);order+=own
    t=lambda n,b:struct.pack("<I",n)+b
    return struct.pack("<I",version)+t(len(maps),b"".join(h for h,_ in maps))+t(len(codes),b"".join(bytes([40+i])*20 for i in range(len(codes))))+t(len(groups),b"".join(g[0] for g in groups))+t(len(maps),uses)+t(len(codes),b"".join(struct.pack("<Q",s|g<<4|(i*64)<<34) for i,(s,g) in enumerate(codes)))+t(len(groups),packs)+t(len(order),struct.pack(f"<{len(order)}I",*order))+more
def header(packages,version=2):
    """packages: [(number, [hashes])]"""
    wide=24 if version==2 else 16;rows=b"";tail=b"";end=wide*len(packages)
    for i,(_,own) in enumerate(packages):
        here=i*wide+wide-8;rows+=(struct.pack("<II",1,1) if version==2 else b"")+bytes(8)+struct.pack("<II",len(own),end+len(tail)-here if own else 0);tail+=b"".join(own)
    return b"nCoI"+struct.pack("<IQI",version,77,len(packages))+b"".join(struct.pack("<Q",n) for n,_ in packages)+struct.pack("<I",len(rows+tail))+rows+tail+bytes(8)
LIB=library([(A,[0,1]),(B,[1,2,3])],[(0,0),(3,0),(3,1),(5,1)],[(group(7),900,300),(group(8),500,500)])
class ShaderTests(P.Base):
    def container(self,lib=LIB,head=None,version=2):
        """Numbers 1 and 2 are the materials, 3 the library, 4 to 6 have no name in the tree: a packed group, an open one and the header."""
        files=[("G/Content/M_Rock.uasset",b"r"),("G/Content/M_Ice.uasset",b"i"),("G/Content/ShaderArchive-G-SM6.ushaderbytecode",lib),("x",b"\x8c\x0apacked"),("y",b"DXBC open"),("z",header([(1,[A,B]),(2,[B])],version) if head is None else head)]
        def change(dirs,leaves):  # the two groups lose their names
            for d in dirs:
                if d[3]!=0xffffffff and leaves[d[3]][2]>2:d[3]=0xffffffff
        toc,cas=P.store(files,change=change);toc=bytearray(toc);toc[144+36:144+48]=group(7);toc[144+48:144+60]=group(8);toc[144+71]=6
        p=self.put(bytes(toc),"own.utoc")
        for i,c in enumerate(cas):self.put(c,"own.ucas" if not i else f"own_s{i}.ucas")
        return p
    def test_stages_groups_and_the_material(self):
        for version in (2,3):
            r=shaders.survey(self.container(version=version));l=r["libraries"][0]
            self.assertEqual((l["shader_maps"],l["shaders"],l["groups"],l["groups_open"],l["bytes"],l["packed"],l["used_by_packages_here"]),(2,4,2,1,1400,800,4));self.assertEqual(l["stages"],{"pixel":2,"vertex":1,"compute":1})
            self.assertEqual([(m["path"],m["shader_maps"]) for m in r["materials"]],[("G/Content/M_Rock.uasset",2),("G/Content/M_Ice.uasset",1)]);self.assertEqual(r["shader_maps_shared"],1)
            self.assertEqual(r["materials"][0]["libraries"]["ShaderArchive-G-SM6"],{"variants":4,"stages":{"pixel":2,"vertex":1,"compute":1},"in_groups":2});self.assertEqual(r["materials"][1]["libraries"]["ShaderArchive-G-SM6"]["variants"],3)
    def test_the_command(self):
        r=self.run_cli("pack-shaders",self.container(),"--find","ICE");self.assertEqual([m["path"] for m in r["materials"]],["G/Content/M_Ice.uasset"]);self.assertIn("not read",r["scope"])
    def test_a_header_of_another_form_costs_only_the_materials(self):
        for head in (b"nCoI"+bytes(60),header([(1,[A])],9),header([(1,[A])])[:-30],b"other"):
            r=shaders.survey(self.container(head=head));self.assertEqual((r["materials"],r["libraries"][0]["shaders"]),([],4))
    def test_what_is_not_read_is_named(self):
        for lib in (library([],[],[],version=2),LIB+b"code",LIB[:-4],b"",library([(A,[9])],[(0,0)],[(group(7),1,1)]),library([],[(12,0)],[(group(7),1,1)]),library([],[(0,3)],[])):
            r=shaders.survey(self.container(lib));self.assertEqual(r["libraries"],[]);self.assertEqual(len(r["not_read"]),1)
    def test_no_byte_of_the_index_can_break_it(self):
        good=header([(1,[A,B]),(2,[B])])
        for b,read in ((LIB,shaders.library),(good,shaders.header)):
            for i in range(len(b)):
                try:read(b[:i]+bytes([b[i]^255])+b[i+1:])
                except ValueError:pass
    def test_only_a_container(self):
        with self.assertRaisesRegex(ValueError,"utoc"):shaders.survey(self.put(P.rdar([("a.bin",[b"x"])]),"own.archive"))
if __name__=="__main__":unittest.main()
