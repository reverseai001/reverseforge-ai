"""Compile only the repository's original fixture and symbolically emulate its pure function."""
from pathlib import Path
import subprocess
import tempfile
import os
import angr
import claripy
from reverseforge.binary_evidence import angr_cfg,dwarf_layout

with tempfile.TemporaryDirectory() as d:
    target=Path(d)/"fixture"
    subprocess.run(["cc","-g","-O0","-fno-pie","-no-pie","-o",str(target),"examples/layout.c"],check=True,timeout=30)
    layout=dwarf_layout(target,"ForgeStats",authorized=True)
    assert layout["status"]=="found",layout
    fields=layout["matches"][0]["fields"]
    assert layout["matches"][0]["size_bytes"]==12
    assert [(f["name"],f["offset_bytes"],f["size_bytes"]) for f in fields]==[("rank",0,1),("score",4,4),("flags",8,2)],fields
    stripped=Path(d)/"stripped"
    subprocess.run(["objcopy","--strip-debug",str(target),str(stripped)],check=True,timeout=30)
    assert dwarf_layout(stripped,"ForgeStats",authorized=True)["status"]=="no_debug_info"
    cfg=angr_cfg(target,"cap_score",authorized=True)
    assert cfg["status"]=="observed" and len(cfg["blocks"])>=3 and len(cfg["edges"])>=2,cfg
    print(f"DWARF_LAYOUT_OK: size=12 fields=3 offsets=0,4,8; stripped debug correctly absent",flush=True)
    print(f"ANGR_CFG_OK: blocks={len(cfg['blocks'])} edges={len(cfg['edges'])}",flush=True)
    # No user-provided input and no native execution: bounded VEX/Claripy emulation
    # of the original, pure function built above. Never follow calls outside it.
    p=angr.Project(str(target),auto_load_libs=False)
    sym=p.loader.main_object.get_symbol("cap_score")
    addr=sym.rebased_addr; stop=0x70000000
    x=claripy.BVS("x",32)
    state=p.factory.call_state(addr,x,prototype="unsigned int cap_score(unsigned int)",ret_addr=stop,
        add_options={angr.options.ZERO_FILL_UNCONSTRAINED_REGISTERS,angr.options.ZERO_FILL_UNCONSTRAINED_MEMORY})
    state.solver._solver.timeout=3000
    sim=p.factory.simgr(state)
    done=[]
    for _ in range(32):
        pending=[]
        for s in sim.active:
            if s.addr==stop:
                done.append(s)
            elif addr<=s.addr<addr+sym.size:
                pending.append(s)
            else:
                raise AssertionError("Fixture escaped its declared function")
        sim.stashes["active"]=pending
        if not pending:
            break
        if len(pending)+len(done)>8:
            raise AssertionError("Path cap exceeded")
        sim.step()
        assert not sim.errored and not sim.unconstrained and not sim.deadended
    assert not sim.active and len(done)>=2
    expected=claripy.If(claripy.UGT(x,claripy.BVV(100,32)),claripy.BVV(100,32),x)
    for s in done:
        assert not s.solver.satisfiable(extra_constraints=[s.regs.eax!=expected])
    # Check combined path constraints cover every 32-bit x.
    coverage=claripy.Or(*(claripy.And(*s.solver.constraints) for s in done))
    solver=claripy.Solver(timeout=3000)
    assert not solver.satisfiable(extra_constraints=[claripy.Not(coverage)])
    print(f"ANGR_SYMBOLIC_OK: paths={len(done)}; cap_score model equivalent over unsigned 32-bit inputs; coverage checked",flush=True)
