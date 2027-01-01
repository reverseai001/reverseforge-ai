"""Several programs on one computer study packages at the same time and keep what they learned in one memory."""
import subprocess,sys,unittest
from pathlib import Path
from reverseforge import studies
from tests.test_creation import FILES,bsa
from tests.test_repack import Base

WORK="""import sys
from reverseforge import studies
for n in range(12):
    for p in sys.argv[1:]:studies.study(p,fresh=True)
"""
class Together(Base):
    def test_programs_at_the_same_time_do_not_shut_each_other_out(self):
        """Found with three jobs on public games: a study that had nothing new to keep began as a reader, and failed at once when another one wrote."""
        all=[str(self.put(bsa([*FILES,(f"own\\\\n{i}.txt",b"%d"%i*40)],105),f"{i}.bsa")) for i in range(4)];root=Path(__file__).resolve().parents[1]
        jobs=[subprocess.Popen([sys.executable,"-c",WORK,*all],cwd=root,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,text=True) for _ in range(4)]
        for p in jobs:said=p.communicate(timeout=100)[1];self.assertEqual((p.returncode,said[-300:]),(0,""))
        for p in all:self.assertTrue(studies.study(p)["from_memory"]["whole"])
if __name__=="__main__":unittest.main()
