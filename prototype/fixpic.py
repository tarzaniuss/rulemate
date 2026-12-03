import pymupdf.layout, pymupdf4llm, pymupdf, json, contextlib, io
name="wingspan.pdf"; doc=pymupdf.open(name)
with contextlib.redirect_stdout(io.StringIO()):
    data=json.loads(pymupdf4llm.to_json(name, use_ocr=False))
T_on=T_off=0
for pg in data["pages"]:
    p=doc[pg["page_number"]-1]
    imgs=[pymupdf.Rect(i["bbox"]) for i in p.get_image_info() if pymupdf.Rect(i["bbox"]).get_area() < p.rect.get_area()*0.6]  # без фонових картинок на всю сторінку
    on=off=0; samples=[]
    for b in pg["boxes"]:
        if b["boxclass"]!="picture": continue
        for l in b["textlines"]:
            for s in l["spans"]:
                r=pymupdf.Rect(s["bbox"]); c=(r.tl+r.br)*0.5
                n=len(s["text"].split())
                if any(im.contains(c) for im in imgs): on+=n
                else:
                    off+=n
                    if len(samples)<2 and n>=5: samples.append(" ".join(s["text"].split()[:6]))
    if on+off: print(f"p{pg['page_number']:>2}: у 'малюнках' {on+off:3} слів → поверх картинки {on:3} (лишаємо малюнку), поза картинкою {off:3} (повертаємо в текст) {samples}")
    T_on+=on; T_off+=off
print(f"РАЗОМ: поверх картинок {T_on}, повернуто в текст {T_off}")
