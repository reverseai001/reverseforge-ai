"""`python -m unittest tests.NAME` gets a home folder of its own too, as with scripts/run-tests.py: tests must not teach the memory of this computer anything."""
import atexit
import os
import shutil
import tempfile

if "REVERSEFORGE_HOME" not in os.environ:
    os.environ["REVERSEFORGE_HOME"]=tempfile.mkdtemp(prefix="rf-home-");atexit.register(shutil.rmtree,os.environ["REVERSEFORGE_HOME"],True)
