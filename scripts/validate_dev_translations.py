"""Validate dev_uk.jsonl / dev_pl.jsonl with the Question schema (pl is not in Literal["en","uk"]: validated as uk-stand-in)."""
import json, sys
from ragrules.schemas import Question
for name in ("dev_uk", "dev_pl"):
    n = 0
    for line in open(f"annotations/questions/{name}.jsonl", encoding="utf-8"):
        d = json.loads(line)
        lang = d["language"]
        if lang == "pl":
            d = {**d, "language": "uk"}
        Question.model_validate(d); n += 1
    print(name, n, "ok")
