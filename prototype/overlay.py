import pymupdf, sys
PURPLE=(0.33,0.29,0.72); TEAL=(0.06,0.43,0.34); CORAL=(0.85,0.35,0.19)
def overlay(name, pno, out, zoom=1.6):
    d = pymupdf.open(name); p = d[pno]
    shape = p.new_shape()
    for x in p.get_drawings():
        r = x["rect"]
        if x.get("fill") and r.width>60 and r.height>30 and r.width < p.rect.width*0.98:
            shape.draw_rect(r); shape.finish(color=TEAL, width=2.2, dashes="[4 3] 0")
    for img in p.get_image_info():
        r = pymupdf.Rect(img["bbox"])
        if r.width>8 and r.height>8:
            shape.draw_rect(r); shape.finish(color=CORAL, width=1.4)
    blocks=[b for b in p.get_text("dict")["blocks"] if b["type"]==0]
    for i,b in enumerate(blocks):
        r = pymupdf.Rect(b["bbox"]); shape.draw_rect(r); shape.finish(color=PURPLE, width=1.6)
    shape.commit()
    for i,b in enumerate(blocks):
        r = pymupdf.Rect(b["bbox"])
        lab = pymupdf.Rect(r.x0, r.y0-1, r.x0+16, r.y0+10)
        p.draw_rect(lab, color=PURPLE, fill=PURPLE)
        p.insert_text((r.x0+1.5, r.y0+8), str(i+1), fontsize=8, color=(1,1,1))
    p.get_pixmap(matrix=pymupdf.Matrix(zoom,zoom)).save(out)
    print(out, "blocks:", len(blocks))
overlay("wingspan.pdf", int(sys.argv[1]) if len(sys.argv)>1 else 4, "ws_overlay.png")
overlay("carcassonne.pdf", int(sys.argv[2]) if len(sys.argv)>2 else 3, "cc_overlay.png")
