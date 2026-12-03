import pymupdf, pymupdf.layout, pymupdf4llm, json, contextlib, io, re
name, pno = "carcassonne.pdf", 4
with contextlib.redirect_stdout(io.StringIO()):
    pg=json.loads(pymupdf4llm.to_json(name, pages=[pno-1], use_ocr=False))["pages"][0]
R=lambda b: pymupdf.Rect(b["x0"],b["y0"],b["x1"],b["y1"])
txt=lambda b: re.sub(r"\s+"," "," ".join(s["text"] for l in b["textlines"] for s in l["spans"])).strip()
heads=[b for b in pg["boxes"] if b["boxclass"]=="section-header"]
def owner(r, level):
    # найближчий заголовок цього рівня НАД блоком, який перекривається з ним по горизонталі (для рівня 1 — будь-який)
    c=[h for h in heads if h["header_level"]==level and h["y0"]<=r.y0+2 and (level==1 or (min(r.x1,h["x1"])-max(r.x0,h["x0"]))>10)]
    return max(c,key=lambda h:h["y0"]) if c else None
chunks={}
for b in pg["boxes"]:
    if b["boxclass"] not in ("text","list-item","caption"): continue
    r=R(b); h1=owner(r,1); h2=owner(r,2)
    if h2 and h1 and h2["y0"]<h1["y0"]: h2=None     # крок з попереднього розділу не рахується
    path=" → ".join(txt(h) for h in (h1,h2) if h) or "(продовження з попередньої сторінки)"
    italic=all(s["flags"]&2 for l in b["textlines"] for s in l["spans"] if s["text"].strip())
    chunks.setdefault(path,[]).append(dict(r=r,t=txt(b),kind="приклад" if italic else "правило"))
d=pymupdf.open(name); p=d[pno-1]
cols=[(0.33,0.29,0.72),(0.06,0.43,0.34),(0.85,0.35,0.19),(0.6,0.2,0.45),(0.1,0.35,0.75),(0.45,0.5,0.1),(0.7,0.15,0.15)]
recs=[]
for i,(path,bl) in enumerate(chunks.items()):
    c=cols[i%len(cols)]
    for b in bl:
        p.draw_rect(b["r"],color=c,fill=c,fill_opacity=0.18,width=2.2)
    r0=bl[0]["r"]; lab=pymupdf.Rect(r0.x0,r0.y0-11,r0.x0+22,r0.y0)
    p.draw_rect(lab,color=c,fill=c); p.insert_text((r0.x0+3,r0.y0-2.5),f"#{i+1}",fontsize=8,color=(1,1,1),fontname="helv")
    words=sum(len(b["t"].split()) for b in bl)
    recs.append(dict(chunk=i+1,game="carcassonne",section_path=path,pages=[pno],
        blocks=[dict(type=b["kind"],page=pno,bbox=[round(v) for v in b["r"]],text=" ".join(b["t"].split()[:6])+" …") for b in bl],words=words))
p.get_pixmap(matrix=pymupdf.Matrix(1.6,1.6)).save("cc_chunks.png")
for r in recs: print(f"чанк {r['chunk']}: {r['section_path']} | блоків {len(r['blocks'])}, слів {r['words']}")
print(json.dumps(recs[2],ensure_ascii=False,indent=1))
