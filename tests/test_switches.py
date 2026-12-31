"""Jumps through tables, read from the bytes. Each case is a few instructions made here."""
import struct
import time
import unittest
from reverseforge import quickmap
from tests import test_v713

def lea(at,to,reg=0x0d):return b"\x48\x8d"+bytes([reg])+struct.pack("<i",to-at-7)   # lea rcx,[rip+to]
LOAD=b"\x48\x63\x04\x81";ADD=b"\x48\x01\xc8";JUMP=b"\xff\xe0";RET=b"\x31\xc0\xc3"    # movsxd rax,[rcx+rax*4]; add rax,rcx; jmp rax; xor eax,eax + ret
@unittest.skipUnless(test_v713.capstone,test_v713.MISSING)
class Switches(unittest.TestCase):
    def go(self,code,tables,filled=None,size=None):
        raw=bytearray(0x400);raw[:len(code)]=code
        for at,b in tables.items():raw[at-0x1000:at-0x1000+len(b)]=b
        m=quickmap.Image(bytes(raw));m.parts=[(0x1000,0x400,0)];m.code=[(0x1000,0x1100)];m.done();m.filled=filled or {};return quickmap.switches(m,[0x1000],[size or len(code)],time.monotonic()+9)
    def table(self,*to,base=0x1200):return struct.pack(f"<{len(to)}i",*(t-base for t in to))
    def test_a_table_of_distances(self):
        code=lea(0x1000,0x1200)+LOAD+ADD+JUMP;a=0x1000+len(code);b=a+3;code+=RET+RET
        self.assertEqual(self.go(code,{0x1200:self.table(b,a,b)+b"text"}),[(a-2,[a,b])])                       # what follows leads nowhere
        self.assertEqual(self.go(code,{0x1200:self.table(b,a+1)}),[])                                          # inside of an instruction, so only one way is left
    def test_a_table_ends_where_the_next_used_place_begins(self):
        code=lea(0x1000,0x1200)+LOAD+ADD+JUMP;a=0x1000+len(code);code+=RET+RET+RET+lea(a+9,0x1208,0x15)+b"\xc3";self.assertEqual(self.go(code,{0x1200:self.table(a,a+3,a+6)}),[(a-2,[a,a+3])])
    def test_the_way_has_to_be_whole(self):
        start=lea(0x1000,0x1200);tail=RET+RET;t=lambda c:{0x1200:self.table(0x1000+len(c),0x1000+len(c)+3)}
        for name,c in (("the register was changed",start+lea(0x1007,0x1300)+LOAD+ADD+JUMP),("no table",b"\x90"*7+LOAD+ADD+JUMP),("another sum",start+LOAD+b"\x48\x01\xd0"+JUMP),("the jump goes elsewhere",start+LOAD+ADD+b"\xff\xe2"),("no sum",start+LOAD+JUMP)):
            with self.subTest(name):self.assertEqual(self.go(c+tail,t(c)),[])
    def test_a_register_set_far_away(self):
        call=b"\xe8\0\0\0\0";code=lea(0x1000,0x1200)+call+LOAD+ADD+JUMP;a=0x1000+len(code);self.assertEqual(self.go(code+RET+RET,{0x1200:self.table(a,a+3)}),[(a-2,[a,a+3])])
        code=lea(0x1000,0x1200)+lea(0x1007,0x1300)+call+LOAD+ADD+JUMP;a=0x1000+len(code);self.assertEqual(self.go(code+RET+RET,{0x1200:self.table(a,a+3)}),[])
    def test_a_table_of_addresses(self):
        code=lea(0x1000,0x1200)+b"\xff\x24\xc1";a=0x1000+len(code);self.assertEqual(self.go(code+RET+RET,{},{0x1200:a+3,0x1208:a}),[(a-3,[a,a+3])])   # jmp [rcx+rax*8], filled by the system
    def test_an_interpreter_that_keeps_the_address_on_the_stack(self):
        keep=b"\x48\x89\x5c\x24\x08\x48\x8b\x7c\x24\x08\x48\x8b\x04\xc7"+JUMP  # mov [rsp+8],rbx; mov rdi,[rsp+8]; mov rax,[rdi+rax*8]; jmp rax
        def go(before,places):
            code=before+keep;a=0x1000+len(code);full=code+RET*4;return a,self.go(full,{},{t+8*i:(a+x if x is not None else 0x1001000) for t,row in places.items() for i,x in enumerate(row)})
        one=lea(0x1000,0x1200,0x1d);a,r=go(one,{0x1200:(0,3,6,9)});self.assertEqual(r,[(a-2,[a,a+3,a+6,a+9])])
        two=lea(0x1000,0x1300)+lea(0x1007,0x1200,0x1d)
        self.assertEqual(go(two,{0x1200:(0,3,6,9),0x1300:(9,6,3,0)})[1],[])               # which of the two is not seen
        self.assertEqual(go(one,{0x1200:(0,3,None,None)})[1],[])                          # a table of something else
    def test_the_same_jump_very_often_is_told_once_in_full(self):
        many=[(i,list(range(1000,1200))) for i in range(5,25)];r=quickmap._bounded([*many,(90,[7,8])]);self.assertEqual([len(to) for _,to in r],[200]+[1]*19+[2]);self.assertEqual(r[1],(6,[1000]))
        few=[(i,[1,2,3]) for i in range(20)];self.assertEqual(quickmap._bounded(few),few)
    def test_distances_from_the_start_of_the_program(self):
        # lea rcx,[rip+base]; mov eax,[rcx+rax*4+0x1200]; add rax,rcx; jmp rax, as the compiler of Microsoft writes it
        def go(base,row,**more):
            code=lea(0x140001000,base)+b"\x8b\x84\x81"+struct.pack("<I",0x1200)+ADD+JUMP;a=0x1000+len(code);code+=RET*3;raw=bytearray(0x400);raw[:len(code)]=code;b=struct.pack(f"<{len(row)}I",*(a+x for x in row));raw[0x200:0x200+len(b)]=b
            m=quickmap.Image(bytes(raw));m.base=0x140000000;m.parts=[(0x140001000,0x400,0)];m.code=[(0x140001000,0x140001100)];m.done();return a+0x140000000,quickmap.switches(m,[0x140001000],[len(code)],time.monotonic()+9)
        a,r=go(0x140000000,(0,3,6));self.assertEqual(r,[(a-2,[a,a+3,a+6])]);self.assertEqual(go(0x140000100,(0,3,6))[1],[]);self.assertEqual(go(0x140000000,(0,1,3))[1],[])
    def test_tables_inside_the_code_are_told_with_their_size(self):
        # Ghidra read them as functions when nothing marked them: 11 wrong starts in Lua. The second table has one byte for each case, here 0 1 2 2 0.
        code=lea(0x140001000,0x140000000)+b"\x0f\xb6\x84\x01"+struct.pack("<I",0x120c)+b"\x8b\x84\x81"+struct.pack("<I",0x1200)+ADD+JUMP;a=0x1000+len(code);code+=RET*3
        raw=bytearray(b"\xcc"*0x400);raw[:len(code)]=code;raw[0x200:0x20c]=struct.pack("<3I",a,a+3,a+6);raw[0x20c:0x211]=bytes((0,1,2,2,0))
        m=quickmap.Image(bytes(raw));m.base=0x140000000;m.parts=[(0x140001000,0x400,0)];m.code=[(0x140001000,0x140001400)];m.done();self.assertEqual(len(quickmap.switches(m,[0x140001000],[len(code)],time.monotonic()+9)),1)
        self.assertEqual(sorted(m.tables),[(0x140001200,12,4),(0x14000120c,5,1)])
    def test_the_tables_of_a_32_bit_program_are_no_functions(self):
        raw=bytearray(0x400);raw[:7]=b"\xff\x24\x85"+struct.pack("<I",0x401040);raw[0x10:0x17]=b"\x0f\xb6\x80"+struct.pack("<I",0x401060);m=quickmap.Image(bytes(raw));m.parts=[(0x401000,0x400,0)];m.code=[(0x401000,0x401100)];m.done();m.filled={0x401040:0x401020,0x401044:0x401030}
        self.assertEqual(quickmap._cases(m),{0x401020,0x401030,0x401040,0x401060})
if __name__=="__main__":unittest.main()
