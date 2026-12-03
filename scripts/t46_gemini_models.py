"""T4.6(a) step 1: list Gemini models available to the key (/v1beta/models), keep generateContent ones,
write reports/gemini_models.md. Direct HTTP GET (infrastructure probe, not an LLM call; no tokens spent).
Key only from .env via python-dotenv, never printed."""
from __future__ import annotations

import os
import sys
from pathlib import Path

import httpx
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")


def main() -> None:
    key = os.environ["GEMINI_API_KEY"]
    models, token = [], None
    while True:
        params = {"pageSize": 200}
        if token:
            params["pageToken"] = token
        r = httpx.get("https://generativelanguage.googleapis.com/v1beta/models", params=params,
                      headers={"x-goog-api-key": key}, timeout=30)
        r.raise_for_status()
        d = r.json()
        models += d.get("models", [])
        token = d.get("nextPageToken")
        if not token:
            break
    gen = [m for m in models if "generateContent" in m.get("supportedGenerationMethods", [])]
    gen.sort(key=lambda m: m["name"])
    lines = ["# Gemini: моделі, доступні ключу (T4.6, 2026-10-08)", "",
             f"Джерело: GET /v1beta/models (запит до API, токени не витрачались). Усього моделей: {len(models)}, "
             f"з generateContent: {len(gen)}. Ліміти RPM/TPM/RPD цей список НЕ містить (див. limits.md, розділ T4.6).", "",
             "| name | displayName | supportedMethods | inputTokenLimit | outputTokenLimit | thinking |",
             "|---|---|---|---|---|---|"]
    for m in gen:
        lines.append(f"| {m['name'].removeprefix('models/')} | {m.get('displayName','')} | "
                     f"{','.join(m.get('supportedGenerationMethods', []))} | {m.get('inputTokenLimit')} | "
                     f"{m.get('outputTokenLimit')} | {m.get('thinking')} |")
    other = [m for m in models if m not in gen]
    lines += ["", f"Без generateContent (не для чату): {len(other)} моделей, напр. "
              + ", ".join(m['name'].removeprefix('models/') for m in other[:12]) + "."]
    (ROOT / "reports/gemini_models.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    for m in gen:
        print(m["name"].removeprefix("models/"), m.get("inputTokenLimit"), m.get("outputTokenLimit"))


if __name__ == "__main__":
    sys.exit(main())
