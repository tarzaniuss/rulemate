import re, sys
sys.argv=["x"]; exec(open("continuity.py").read().split("for name in")[0])
for name in ["carcassonne.pdf","wingspan.pdf"]:
    bs=boxes(name)
    for i,b in enumerate(bs): b["i"]=i
    open_ends=[b for b in bs if not END.search(b["t"]) and len(b["t"].split())>=6]
    starts=[b for b in bs if b["t"][0].islower() or b["t"][0] in ",;"]
    print(f"===== {name}: блоків={len(bs)} | обірваних посеред речення (≥6 слів)={len(open_ends)} | що починаються з малої={len(starts)}")
    for b in starts:
        cand=[a for a in open_ends if a["i"]<b["i"] and a["p"] in (b["p"],b["p"]-1)]
        prev=cand[-1] if cand else None
        gap=(b["i"]-prev["i"]) if prev else None
        print(f"  стор.{b['p']} блок#{b['i']} починається: «{' '.join(b['t'].split()[:5])}…»  ← найближчий обірваний: " + (f"блок#{prev['i']} (на {gap} блоків раніше): «…{' '.join(prev['t'].split()[-5:])}»" if prev else "немає"))
    rest=[a for a in open_ends if not any(s["i"]>a["i"] for s in starts if s["p"] in (a["p"],a["p"]+1))]
    print(f"  обірваних без кандидата на продовження: {len(rest)}")
    for a in rest[:8]: print(f"     стор.{a['p']} #{a['i']}: «…{' '.join(a['t'].split()[-6:])}»")
