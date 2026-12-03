import pymupdf
PURPLE=(0.33,0.29,0.72); TEAL=(0.06,0.43,0.34); CORAL=(0.85,0.35,0.19); GRAY=(0.5,0.5,0.5); BLUE=(0.1,0.35,0.75)
d = pymupdf.open("carcassonne.pdf"); p = d[3]
frames=[]
for x in p.get_drawings():
    r=x["rect"]; f=x.get("fill")
    if f and r.width>100 and r.height>60 and r.width<p.rect.width*0.98 and r.x0>0:
        if not (all(c>0.95 for c in f) or all(c<0.05 for c in f)):   # кольорові рамки, не біле/чорне
            frames.append(pymupdf.Rect(r.x0, r.y0-22, r.x1, r.y1))       # + плашка заголовка над рамкою
def kind(b):
    sp=[s for l in b["lines"] for s in l["spans"] if s["text"].strip()]
    txt=" ".join(s["text"] for s in sp).strip()
    s0=sp[0]
    if b["bbox"][1]>p.rect.height-40: return "page_no", txt
    if s0["size"]>=12 and "Heavy" in s0["font"] and s0["color"]==0x003c7c: return "section", txt
    if "Heavy" in s0["font"] and s0["color"]==0xffffff: return "step", txt
    if all("Italic" in s["font"] for s in sp): return "example", txt
    if len(txt)<6 and txt.replace(" ","").isdigit(): return "picture_label", txt
    return "rule", txt
blocks=[]
for b in p.get_text("dict")["blocks"]:
    if b["type"]!=0: continue
    k,t=kind(b); r=pymupdf.Rect(b["bbox"])
    fr=[f for f in frames if f.contains(r.tl+(r.br-r.tl)*0.5)]
    fr=min(fr,key=lambda f:f.get_area()) if fr else r
    blocks.append(dict(k=k,t=t,r=r,f=fr))
sections=sorted([b for b in blocks if b["k"]=="section"],key=lambda b:b["r"].y0)
def sec_idx(b):
    return sum(1 for s in sections if s["r"].y0<=b["r"].y0+1)
kept=[b for b in blocks if b["k"] not in("page_no","picture_label")]
kept.sort(key=lambda b:(sec_idx(b), b["k"]!="section", round(b["f"].y0/10), b["f"].x0, b["r"].y0))
cur_sec="(продовження з попередньої сторінки)"; cur_step=None
for i,b in enumerate(kept):
    w=" ".join(b["t"].split()[:6])
    if b["k"]=="section": cur_sec=b["t"]; cur_step=None; print(f"\n# {b['t']}"); continue
    if b["k"]=="step": cur_step=b["t"]; print(f"  ## {b['t']}"); continue
    print(f"     [{b['k']:7}] стор.4 → «{cur_sec}{' / '+cur_step if cur_step else ''}» : {w}…")
dropped=[b["t"] for b in blocks if b["k"] in("page_no","picture_label")]
print("\nвідкинуто як шум (номер сторінки, цифри на малюнку):", dropped)
# малюнок "після": номери = новий порядок, колір = тип
shape=p.new_shape()
col={"section":BLUE,"step":BLUE,"rule":PURPLE,"example":TEAL}
for b in kept:
    shape.draw_rect(b["r"]); shape.finish(color=col[b["k"]], width=2)
for b in blocks:
    if b["k"] in("page_no","picture_label"):
        shape.draw_rect(b["r"]); shape.finish(color=GRAY, width=1.2, dashes="[2 2] 0")
shape.commit()
for i,b in enumerate(kept):
    r=b["r"]; lab=pymupdf.Rect(r.x0, r.y0-1, r.x0+16, r.y0+10)
    p.draw_rect(lab, color=col[b["k"]], fill=col[b["k"]]); p.insert_text((r.x0+1.5,r.y0+8),str(i+1),fontsize=8,color=(1,1,1))
p.get_pixmap(matrix=pymupdf.Matrix(1.6,1.6)).save("cc_after.png")
