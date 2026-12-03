import pymupdf.layout, pymupdf4llm, json, contextlib, io, re
END=re.compile(r'[.!?:)»"”]\s*$')
def boxes(name):
    with contextlib.redirect_stdout(io.StringIO()):
        data=json.loads(pymupdf4llm.to_json(name, use_ocr=False))
    out=[]
    for pg in data["pages"]:
        for b in pg["boxes"]:
            if b["boxclass"] not in ("text","list-item"): continue
            t=" ".join(s["text"] for l in b["textlines"] for s in l["spans"]).strip()
            t=re.sub(r"\s+"," ",t)
            if t: out.append(dict(p=pg["page_number"],x=b["x0"],y=b["y0"],t=t,cls=b["boxclass"]))
    return out
for name in ["carcassonne.pdf","wingspan.pdf"]:
    bs=boxes(name); cont=[]
    for a,b in zip(bs,bs[1:]):
        if not END.search(a["t"]) and (b["t"][0].islower() or b["t"][0] in ",;"):
            kind="інша сторінка" if a["p"]!=b["p"] else ("інша колонка" if abs(a["x"]-b["x"])>100 else "та сама колонка (обтікання)")
            cont.append((kind,a,b))
    print(f"===== {name}: текстових блоків {len(bs)}, обірваних і продовжених далі: {len(cont)}")
    for kind,a,b in cont:
        print(f"  [{kind}] стор.{a['p']}: «…{' '.join(a['t'].split()[-5:])}» → стор.{b['p']}: «{' '.join(b['t'].split()[:5])}…»")
