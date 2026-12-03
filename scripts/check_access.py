"""T0.4: check which API keys are present (never their values) and that external services respond.

Writes reports/access.md and reports/models_available.json (Groq/Gemini model lists).
Run: python scripts/check_access.py
"""
from __future__ import annotations

import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

import requests
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
KEYS = ["GROQ_API_KEY", "GEMINI_API_KEY", "HF_TOKEN", "CEREBRAS_API_KEY"]


def key(name: str) -> str | None:
    v = (os.getenv(name) or "").strip()
    return v if v and v != "..." else None


def probe(name, method, url, **kw):
    t = time.time()
    try:
        r = requests.request(method, url, timeout=30, **kw)
        return {"service": name, "status": r.status_code, "ok": r.ok, "latency_s": round(time.time() - t, 2)}, r
    except requests.RequestException as e:
        return {"service": name, "status": None, "ok": False, "error": type(e).__name__,
                "latency_s": round(time.time() - t, 2)}, None


def main():
    rows, models = [], {}
    keys = {k: bool(key(k)) for k in KEYS}

    row, r = probe("rule-book.org API", "GET", "https://api.rule-book.org/games", params={"search": "catan"})
    pdf_url = None
    if r is not None and r.ok:
        data = r.json()
        items = data if isinstance(data, list) else data.get("results") or data.get("games") or data.get("data") or []
        row["note"] = f"{len(items)} results for 'catan'"
        pdf_url = next((i.get("link") for i in items if isinstance(i, dict) and i.get("link")), None)
    rows.append(row)

    if pdf_url:
        row, r = probe("cdn.1j1ju.com (PDF)", "GET", pdf_url, headers={"Range": "bytes=0-1023"})
        if r is not None:
            row["note"] = "PDF header ok" if r.content[:5] == b"%PDF-" else f"content-type {r.headers.get('content-type')}"
        rows.append(row)
    else:
        rows.append({"service": "cdn.1j1ju.com (PDF)", "ok": False, "note": "no PDF link from API"})

    hdr = {"Authorization": f"Bearer {key('HF_TOKEN')}"} if key("HF_TOKEN") else {}
    row, r = probe("HuggingFace (bge-m3)", "GET", "https://huggingface.co/api/models/BAAI/bge-m3", headers=hdr)
    rows.append(row)
    if key("HF_TOKEN"):
        row, r = probe("HuggingFace token / Gemma licence", "GET",
                       "https://huggingface.co/google/embeddinggemma-300m/resolve/main/config.json", headers=hdr)
        row["note"] = "licence accepted" if row["ok"] else "token invalid or Gemma licence not accepted"
        rows.append(row)

    if key("GROQ_API_KEY"):
        row, r = probe("Groq /models", "GET", "https://api.groq.com/openai/v1/models",
                       headers={"Authorization": f"Bearer {key('GROQ_API_KEY')}"})
        if r is not None and r.ok:
            models["groq"] = sorted(m["id"] for m in r.json().get("data", []))
            row["note"] = f"{len(models['groq'])} models"
        rows.append(row)
    if key("GEMINI_API_KEY"):
        row, r = probe("Gemini /models", "GET", "https://generativelanguage.googleapis.com/v1beta/models",
                       headers={"x-goog-api-key": key("GEMINI_API_KEY")}, params={"pageSize": 1000})
        if r is not None and r.ok:
            models["gemini"] = sorted(m["name"].removeprefix("models/") for m in r.json().get("models", [])
                                      if "generateContent" in m.get("supportedGenerationMethods", []))
            row["note"] = f"{len(models['gemini'])} generateContent models"
        rows.append(row)

    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    out = [f"# Доступи (перевірено {now}, `scripts/check_access.py`)", "", "## Ключі в .env (лише наявність)", ""]
    out += [f"- {k}: {'є' if v else 'немає'}" for k, v in keys.items()]
    out += ["", "## Сервіси", "", "| Сервіс | HTTP | OK | Затримка, с | Нотатка |", "|---|---|---|---|---|"]
    for x in rows:
        out.append(f"| {x['service']} | {x.get('status')} | {'так' if x['ok'] else 'НІ'} | {x.get('latency_s', '')} | "
                   f"{x.get('note', x.get('error', ''))} |")
    for prov, ms in models.items():
        out += ["", f"## Моделі {prov} ({len(ms)})", "", ", ".join(f"`{m}`" for m in ms)]
    (ROOT / "reports" / "access.md").write_text("\n".join(out) + "\n", encoding="utf-8")
    (ROOT / "reports" / "models_available.json").write_text(json.dumps(models, indent=1), encoding="utf-8")
    print("\n".join(out[:20]))


if __name__ == "__main__":
    main()
