import pymupdf.layout, pymupdf4llm, pymupdf, json, collections, sys, contextlib, io
def norm(w): return "".join(c for c in w.lower() if c.isalnum())
for name in ["carcassonne.pdf","wingspan.pdf"]:
    doc = pymupdf.open(name)
    with contextlib.redirect_stdout(io.StringIO()):
        data = pymupdf4llm.to_json(name, use_ocr=False)
    data = json.loads(data) if isinstance(data,str) else data
    tot=collections.Counter(); print("=====",name)
    for pg in data["pages"]:
        pno=pg["page_number"]-1
        layer=collections.Counter(norm(w[4]) for w in doc[pno].get_text("words") if norm(w[4]))
        got=collections.Counter(); bycls=collections.Counter(); susp=[]
        for b in pg["boxes"]:
            ws=[norm(x) for l in b["textlines"] for s in l["spans"] for x in s["text"].split()]
            ws=[w for w in ws if w]
            got.update(ws); bycls[b["boxclass"]]+=len(ws)
            if b["boxclass"]=="picture" and len(ws)>=25: susp.append(len(ws))
        n=sum(layer.values()); 
        if n==0: continue
        missing=sum((layer-got).values()); extra=sum((got-layer).values())
        pic=bycls["picture"]
        tot.update({"words":n,"missing":missing,"extra":extra,"in_picture":pic})
        print(f"p{pno+1:>2}: слів={n:4} загублено={missing:3} зайвих={extra:3} у 'малюнках'={pic:3} підозрілих малюнків з текстом={susp}")
    print(f"РАЗОМ: слів={tot['words']}, загублено={tot['missing']} ({tot['missing']/tot['words']:.1%}), у 'малюнках'={tot['in_picture']} ({tot['in_picture']/tot['words']:.1%})")
