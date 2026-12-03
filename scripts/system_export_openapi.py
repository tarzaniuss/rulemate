"""Export the OpenAPI schema without a running server: app/web/src/api/openapi.json."""
import json
import os
from pathlib import Path

os.environ.setdefault("RULESAPP_LLM", "fake")
from rulesapp.main import create_app  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "app" / "web" / "src" / "api" / "openapi.json"
OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text(json.dumps(create_app().openapi(), ensure_ascii=False, indent=2), encoding="utf-8")
print(OUT)
