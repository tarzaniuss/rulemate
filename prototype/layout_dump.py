import pymupdf.layout, pymupdf4llm, json, sys
name, pno = sys.argv[1], int(sys.argv[2])
data = pymupdf4llm.to_json(name, pages=[pno], use_ocr=False)
data = json.loads(data) if isinstance(data,str) else data
pg = data["pages"][0]
for i,b in enumerate(pg["boxes"]):
    words=" ".join(s["text"] for l in b["textlines"] for s in l["spans"]).split()
    if b["boxclass"]=="picture" and not words: continue
    print(f"{i+1:>2} {b['boxclass']:<14} h{b['header_level']} y={b['y0']:6.1f} x={b['x0']:6.1f} | {' '.join(words[:7])}")
