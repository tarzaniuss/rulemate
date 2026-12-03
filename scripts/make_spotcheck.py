"""Build the human spot-check sheet (H7): random items from finished gold sets (seed fixed)."""
import glob, io, json, random

random.seed(20261007)
out = ["# Вибіркова перевірка розмітки (H7, частина 1)", "",
       "Для кожного пункту постав ✅ (правильно) або ❌ і коротко напиши, що не так. ~15 хв.",
       "Пункти вибрано випадково (seed 20261007, `scripts/make_spotcheck.py`). Частина 2 (типи блоків і зв'язки) — пізніше.", ""]
pages = sorted(glob.glob("annotations/parsing/*_p*.json"))
for i, p in enumerate(random.sample(pages, 2), 1):
    d = json.load(io.open(p, encoding="utf-8"))
    name = p.split("\\")[-1].split("/")[-1][:-5]
    titles = [f"{b['text_preview']!r} (рівень {b['header_level']})" for b in d["blocks"] if b["region"] == "title"][:6]
    side = [b["text_preview"] for b in d["blocks"] if b["region"] in ("sidebar", "caption")][:4]
    out += [f"## {i}. Розмітка сторінки `{name}`", "",
            f"Відкрий картинку `annotations/parsing/png/{name}.png` (рамки з номерами блоків).",
            "Перевір: чи правильно знайдені заголовки та їхні рівні, чи врізки/підписи відокремлені від тексту.", "",
            "Заголовки: " + "; ".join(titles), "", "Врізки/підписи: " + "; ".join(map(repr, side)), "",
            "Оцінка: ☐ ✅ ☐ ❌  Коментар: ", ""]
n = 3
for f, label in (("bgg", "Питання гравця з BoardGameGeek"), ("agent", "Питання, складене агентом")):
    rows = [json.loads(l) for l in io.open(f"annotations/questions/{f}.jsonl", encoding="utf-8") if l.strip()]
    rows = [r for r in rows if r["language"] == "en"]
    pick = random.sample([r for r in rows if r["qtype"] != "unanswerable"], 1) + random.sample([r for r in rows if r["qtype"] in ("unanswerable", "cross_ref", "expansion")], 1)
    for r in pick:
        ev = "\n".join(f"> «{e['quote']}» — `{e['document_id']}`, с. {e['page']}" for e in r["evidence"]) or "> (доказів немає — питання без відповіді в правилах)"
        out += [f"## {n}. {label} `{r['id']}` ({r['qtype']})", "", f"**Питання:** {r['text']}", "",
                f"**Еталонна відповідь:** {r['reference_answer']}", "", "**Докази:**", ev, ""]
        if r.get("source_url"): out += [f"Джерело: {r['source_url']}", ""]
        out += ["Перевір: чи відповідь правильна за правилами і чи цитата її підтверджує; чи тип питання правильний.", "",
                "Оцінка: ☐ ✅ ☐ ❌  Коментар: ", ""]
        n += 1
io.open("annotations/human_spotcheck.md", "w", encoding="utf-8").write("\n".join(out))
print("items:", n - 1)
