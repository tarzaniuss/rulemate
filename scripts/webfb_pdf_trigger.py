"""Rulebook trigger signal per question (no web, no answer LLM): best bge-reranker logit of the game's PDF excerpts
(BM25 top-25 -> reranker) for the English form of the question, plus the top-3 excerpts' pages. Output:
cache/webfb/pdf_trigger.json (git-ignored: contains rulebook text) and a score table printed to stdout.
Threshold -2.5 = the one of the forum/Tavily experiments (experiments/forum.yaml)."""
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src")); sys.path.insert(0, str(ROOT / "scripts"))
from run_webfb_exp import build_deps, load_questions, yaml, pdf_ref_for  # noqa: E402
from ragrules.webfb.pipeline import english_question  # noqa: E402

cfg = yaml.safe_load((ROOT / "experiments/web_fallback.yaml").read_text(encoding="utf-8"))
qs = load_questions(cfg, "all", None, None)
deps = build_deps({"generator": cfg["generator"], "rewrite_model": cfg["rewrite_model"], "max_completion": 1200}, "cuda", 0)
out = {}
for q in qs:
    q_en, _ = english_question(deps, q)
    ref, best = pdf_ref_for(deps, q, q_en, 3)
    out[q.id] = {"q_en": q_en, "best": best, "top": [{"doc": c["document_id"], "page": c["page"], "score": round(c["score"], 2),
                                                      "text": c["text"]} for c in ref]}
    print(q.id, None if best is None else round(best, 2), "TRIGGER" if best is None or best < -2.5 else "")
(ROOT / "cache/webfb/pdf_trigger.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
