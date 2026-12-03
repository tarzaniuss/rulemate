import pymupdf, sys
name, pno = sys.argv[1], int(sys.argv[2])
p = pymupdf.open(name)[pno]
blocks=[b for b in p.get_text("dict")["blocks"] if b["type"]==0]
for i,b in enumerate(blocks):
    spans=[s for l in b["lines"] for s in l["spans"] if s["text"].strip()]
    if not spans: continue
    s0=spans[0]; txt=" ".join(s["text"] for s in spans)
    fonts={s["font"].split("+")[-1] for s in spans}
    print(f"{i+1:>2} y={b['bbox'][1]:6.1f} x={b['bbox'][0]:6.1f} size={s0['size']:.1f} col=#{s0['color']:06x} fonts={sorted(fonts)[:3]} | {' '.join(txt.split()[:7])}")
print("--- filled rects (w>60,h>15):")
for x in p.get_drawings():
    r=x["rect"]
    if x.get("fill") and r.width>60 and r.height>15 and r.width<p.rect.width*0.98:
        print(f"  rect y={r.y0:6.1f}-{r.y1:6.1f} x={r.x0:6.1f}-{r.x1:6.1f} fill={tuple(round(c,2) for c in x['fill'])}")
