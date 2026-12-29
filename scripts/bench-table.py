#!/usr/bin/env python3
"""Every build of the benchmark, before and now, as Markdown tables for docs/BENCHMARK.md. It only reads benchmarks/results; nothing is measured here.

Usage: bench-table.py"""
import json
from pathlib import Path

R=Path(__file__).resolve().parents[1]/"benchmarks/results"
load=lambda n:json.loads((R/n).read_text(encoding="utf-8"))["results"]
OLD={**load("5.1.0.json"),**load("unseen-5.1.0.json")};NOW=load("engine-cycle-2.json");FIRST=load("pseudo-first-sight.json")
ORDER=["cjson","lua","tinyxml2","zlib","lz4","pugixml"];BUILDS=["O0","O2","O2-bare","O2-stripped","O3-stripped","windows-O2-stripped","arm64-O2-stripped"]
KEYS=sorted(NOW,key=lambda k:(ORDER.index(k.split()[0]),BUILDS.index(k.split()[1])))
def name(k):p,b=k.split();return f"**{p} {b}**" if p in ("lz4","pugixml") else f"{p} {b}"
def at(d,*path):
    for x in path:d=d.get(x) if isinstance(d,dict) else None
    return d
number=lambda x,digits=1:"–" if x is None else f"{x:.{digits}f}".replace(".",",")
share=lambda x:"–" if x is None else number(100*x)
pair=lambda a,b:f"{a} → {b}"
def false(d,what):return None if at(d,"find",what,"found") is None else d["find"][what]["found"]-d["find"][what]["hit"]
def table(head,rows):print("| "+" | ".join(head)+" |");print("|"+" --- |"*len(head));[print("| "+" | ".join(map(str,r))+" |") for r in rows];print()

def main():
    print("### Funções e chamadas\n")
    table(("Compilação","Funções achadas, %","Funções a mais","Chamadas achadas, %","Chamadas a mais"),[(name(k),pair(share(at(OLD,k,"find","functions","recall")),share(at(NOW,k,"find","functions","recall"))),pair(*("–" if x is None else x for x in (false(OLD.get(k),"functions"),false(NOW[k],"functions")))),pair(share(at(OLD,k,"find","calls","recall")),share(at(NOW,k,"find","calls","recall"))),pair(*("–" if x is None else x for x in (false(OLD.get(k),"calls"),false(NOW[k],"calls"))))) for k in KEYS])
    print("### Pseudo-C\n");rows=[]
    for k in KEYS:
        n=NOW[k]["swap"];f=at(FIRST,k,"swap");ran=n["reached_by_cases"]
        same=lambda s:f"{s['same_behavior']} de {s['reached_by_cases']}";quiet=lambda s:s["without_doubts"]-s["without_doubts_same"]
        rows.append((name(k),n["functions"],f"{n['compiled_as_exported']} → {f['compiled'] if f else '–'} → {n['compiled']}",pair(same(f) if f else "–",same(n)) if ran else "não roda aqui",pair(f"{f['without_doubts']} ({quiet(f)})" if f else "–",f"{n['without_doubts']} ({quiet(n)})") if ran else "–"))
    table(("Compilação","Funções","Compilam: Ghidra → primeira medida → agora","Mesma saída: primeira medida → agora","Sem ressalva (silenciosas): primeira medida → agora"),rows)
    print("### Custo e perguntas\n")
    table(("Compilação","Segundos","MiB","Funções necessárias no pacote, %","Pacote, kB"),[(name(k),pair(number(at(OLD,k,"cost","seconds")),number(at(NOW,k,"cost","seconds"))),pair(at(OLD,k,"cost","peak_mib") or "–",at(NOW,k,"cost","peak_mib")),*((pair(share(at(OLD,k,"query","recall")),share(NOW[k]["query"]["recall"])),pair(number((at(OLD,k,"query","mean_bytes") or 0)/1000) if at(OLD,k,"query") else "–",number(NOW[k]["query"]["mean_bytes"]/1000))) if at(NOW,k,"query","recall") is not None else ("sem perguntas","–"))) for k in KEYS])

if __name__=="__main__":main()
