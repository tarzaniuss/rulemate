import pymupdf, sys, collections
for name in ["wingspan.pdf","carcassonne.pdf"]:
    d = pymupdf.open(name)
    print("=====", name, "pages:", d.page_count, "size:", [round(x) for x in d[0].rect[2:]])
    fonts = collections.Counter()
    for p in d:
        for f in p.get_fonts(): fonts[f[3]] += 1
    print("fonts:", fonts.most_common(25))
    for i, p in enumerate(d):
        blocks = p.get_text("dict")["blocks"]
        tb = [b for b in blocks if b["type"]==0]; ib=[b for b in blocks if b["type"]==1]
        imgs = p.get_images(full=True)
        dr = p.get_drawings()
        filled = [x for x in dr if x.get("fill") and x["rect"].width>60 and x["rect"].height>30]
        words = len(p.get_text("words"))
        print(f"p{i+1}: words={words} textblocks={len(tb)} images={len(imgs)} drawings={len(dr)} big_filled_rects={len(filled)}")
