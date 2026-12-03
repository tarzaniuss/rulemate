"""Diagnostic for term_def = 0: glossary-like headings, 'Term: def' lines, bold-led paragraphs (no LLM)."""
import json, re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from ragrules.chunking import chunk_document
from ragrules.chunking.structural import block_section_paths, sort_blocks
from ragrules.enrich import edges as E, typing_context as tc
from ragrules.schemas import Block
BD = ROOT / "runs/2026-10-07_parse_pymupdf_layout/blocks"
reg = {json.loads(l)["id"]: json.loads(l) for l in (ROOT/"data/registry.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()}
GL = re.compile(r"glossar|terms|definition|terminolog|key ?words?|almanac|index|lexicon|vocabular", re.I)
for d in sys.argv[1:]:
    blocks = sort_blocks([Block(**json.loads(l)) for l in (BD/f"{d}.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()])
    paths = block_section_paths(blocks, clean=True)
    heads = sorted({p[-1] for p in paths.values() if p})
    hit = [h for h in heads if GL.search(h)]
    chunks = chunk_document(blocks, "structural")
    print(f"== {d}: blocks={len(blocks)} headings={len(heads)} glossary-like={hit[:8]}")
    print("   glossary_terms(current rule):", len(E.glossary_terms(chunks)))
    feats = tc.doc_style_features(ROOT/reg[d]["local_path"], blocks)
    n = lead = 0
    ex = []
    for b in blocks:
        if b.region != "text": continue
        n += 1
        f = feats.get(b.id)
        t = " ".join(b.text.split())
        m = re.match(r"^([A-Z][A-Za-z'’\- ]{2,30}?)\s*(?::|[–—-]|\.)\s+\S", t)
        if m and f and f["bold_share"] > 0:
            lead += 1
            if len(ex) < 5: ex.append((m.group(1), round(f["bold_share"], 2)))
    print(f"   text blocks={n}; blocks starting 'Term<sep> ...' with some bold={lead}; examples={ex}")
