"""One short real request through the router (gpt-oss-20b, 64 tokens). Run manually."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from ragrules.llm import Router  # noqa: E402

r = Router().complete("openai/gpt-oss-20b", [{"role": "user", "content": "Say hi in one word."}],
                      max_completion_tokens=64, operation="smoke", reasoning_effort="low")
print(r.model_dump())
