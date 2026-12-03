import json,pymupdf,collections
from collections import Counter,defaultdict
from ragrules.parsing.base import read_blocks_jsonl
from ragrules.textnorm import words
reg={json.loads(l)['id']:json.loads(l) for l in open('data/registry.jsonl',encoding='utf8')}
V='runs/2026-10-08_parse_layout_residual/blocks/';L='runs/2026-10-07_parse_pymupdf_layout/blocks/'
tot=Counter();rows=[]
for doc,r in reg.items():
    try: vb=read_blocks_jsonl(V+doc+'.jsonl'); lb=read_blocks_jsonl(L+doc+'.jsonl')
    except Exception as e: continue
    pdf=pymupdf.open(r['local_path'])
    byv=defaultdict(list);byl=defaultdict(list)
    for b in vb: byv[b.page].append(b)
    for b in lb: byl[b.page].append(b)
    for p in byv:
        ref=Counter(words(pdf[p-1].get_text()))
        cv=Counter(w for b in byv[p] for w in words(b.text)); cl=Counter(w for b in byl[p] for w in words(b.text))
        added=cv-cl                      # words verify added
        needed=ref-cl                    # words layout lacked
        good=added&needed; extra=added-needed
        tot['added']+=sum(added.values());tot['good']+=sum(good.values());tot['extra(dup/invented)']+=sum(extra.values())
        tot['lay_inv']+=sum((cl-ref).values());tot['ver_inv']+=sum((cv-ref).values())
        if sum(extra.values())>=15: rows.append((doc,p,sum(extra.values()),sum(added.values())))
        # verify blocks removed vs layout?
        tot['removed']+=sum((cl-cv).values())
print(dict(tot)); print(sorted(rows,key=lambda x:-x[2])[:10])
