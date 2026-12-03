import json,pymupdf
from collections import Counter,defaultdict
from ragrules.parsing.base import read_blocks_jsonl
from ragrules.textnorm import words
reg={json.loads(l)['id']:json.loads(l) for l in open('data/registry.jsonl',encoding='utf8')}
V='runs/2026-10-08_parse_layout_residual/blocks/';L='runs/2026-10-07_parse_pymupdf_layout/blocks/'
t=Counter();pages=Counter()
for doc,r in reg.items():
    try: vb=read_blocks_jsonl(V+doc+'.jsonl'); lb=read_blocks_jsonl(L+doc+'.jsonl')
    except Exception: continue
    pdf=pymupdf.open(r['local_path'])
    lt=defaultdict(set)
    for b in lb: lt[b.page].add(b.text)
    bypg=defaultdict(list)
    for b in vb: bypg[b.page].append(b)
    for p,bs in bypg.items():
        res=[b for b in bs if b.text not in lt[p]]
        lay=[b for b in bs if b.text in lt[p]]
        for kind in ('picture','text','header_footer'):
            n=sum(len(words(b.text)) for b in res if b.region==kind); t['res_'+kind]+=n
            t['nblk_'+kind]+=sum(1 for b in res if b.region==kind)
        ref=Counter(words(pdf[p-1].get_text()))
        cl=Counter(w for b in lay for w in words(b.text)); cr=Counter(w for b in res if b.region!='picture' for w in words(b.text))
        dup=sum(((cl+cr)-ref).values())-sum((cl-ref).values())   # excess due to residual (non-picture)
        t['text_res_excess']+=dup
        # residual text words that duplicate a layout word where layout already covers ref count
        t['text_res_dup_of_layout']+=sum((cr & (cl & ref)).values()) if False else sum(min(cr[w],max(0,cl[w]+cr[w]-ref[w])) for w in cr)
print(dict(t))
