import json,pymupdf
from collections import Counter
from ragrules.parsing.hybrid import LayoutTextResidualParser
from ragrules.textnorm import words
reg={json.loads(l)['id']:json.loads(l) for l in open('data/registry.jsonl',encoding='utf8')}
doc="pandemic-on-the-brink"; path=reg[doc]['local_path']
page=pymupdf.open(path)[0]
bl=LayoutTextResidualParser().parse(path,doc,pages=[1])
got=Counter(w for b in bl if b.region!="picture" for w in words(b.text))
pic=Counter(w for b in bl if b.region=="picture" for w in words(b.text))
print("page",page.rect, "blocks",len(bl), Counter(b.region for b in bl))
imgs=[i["bbox"] for i in page.get_image_info()]
print("images",len(imgs), "drawings",len(page.get_drawings()))
avail=Counter(got)+pic; lostspans=[]
for blk in page.get_text("dict")["blocks"]:
    if blk.get("type")!=0: continue
    for ln in blk["lines"]:
        for sp in ln["spans"]:
            ws=words(sp["text"])
            if not ws: continue
            miss=[]
            for w in ws:
                if avail[w]>0: avail[w]-=1
                else: miss.append(w)
            if miss: lostspans.append((sp["bbox"],sp["size"],sp["font"],sp["text"],len(miss),abs(ln["dir"][1])>0.3))
print("spans with lost words",len(lostspans),"words",sum(s[4] for s in lostspans))
print("rotated (non-horizontal) spans lost words:",sum(s[4] for s in lostspans if s[5]))
def onimg(b): 
    cx,cy=(b[0]+b[2])/2,(b[1]+b[3])/2
    return any(i[0]<=cx<=i[2] and i[1]<=cy<=i[3] for i in imgs)
print("lost words on raster image:",sum(s[4] for s in lostspans if onimg(s[0])))
print("sizes:",Counter(round(s[1]) for s in lostspans for _ in range(s[4])).most_common(6))
print("fonts:",Counter(s[2] for s in lostspans for _ in range(s[4])).most_common(4))
for s in sorted(lostspans,key=lambda s:-s[4])[:12]: print(tuple(round(v) for v in s[0]),round(s[1]),repr(s[3][:60]),s[4],s[5])
res=[b for b in bl if b.parser and b.id and False]
print("tiny(<=3pt) share of truly lost:",sum(s[4] for s in lostspans if s[1]<=3.5),"of",sum(s[4] for s in lostspans))
