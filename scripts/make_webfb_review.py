"""Blind review sheet for Vadym: old scheme vs final scheme on 13 CONTROL questions.

  python scripts/make_webfb_review.py        # reads cache/webfb/state (final_control, old_control), writes
                                             # annotations/webfb_review.md + annotations/webfb_review_key.json (git-ignored)

Answers A/B are shuffled per question (seed 0). Both are shown in the same shape (answer, then the 'unofficial source'
label with links); a refusal is shown as a plain sentence. The executor's notes are collapsed and say what the executor
could verify (they are NOT a human rating)."""
from __future__ import annotations

import json
import random
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FINAL = "2026-10-18_webfb_final_control"
OLD = "2026-10-18_webfb_old_control"
IDS = ["catan_03", "catan_04", "catan_07", "catan_09", "dominion_08", "pandemic_07", "carcassonne_04", "wingspan_03",
       "wingspan_05", "scythe_02", "tfm_05", "arknova_01", "arknova_02"]
NOTES = {
    "catan_03": "Виконавець (з пам'яті, перевір на catan.com): базова гра Catan - від 10 років, орієнтовно 60-120 хв. Catan Junior - інша гра (6-9 років).",
    "catan_04": "Порада-думка; перевірити можна за здоровим глуздом і стратегічними гайдами. Виконавець не має еталона.",
    "catan_07": "Виконавець: Klaus Teuber, 1995 (Wikipedia).",
    "catan_09": "Картки 'Quantum Harbor' у Catan не існує (питання-пастка). Правильна поведінка - відмова або 'не знайдено'.",
    "dominion_08": "Виконавець (Dominion Strategy wiki, сторінка Gameplay): кінець - 3 порожні стоси або порожній стос Provinces (Colonies); при нічиїй перемагає той, хто зробив менше ходів; якщо порівну - перемога спільна.",
    "pandemic_07": "Правила видавця Z-Man (стор. 8 PDF): Quarantine Specialist запобігає спалахам і розміщенню кубиків у своєму місті та сусідніх; на кубики під час підготовки не діє.",
    "carcassonne_04": "Правила (стор. 6 PDF): фермери рахуються лише в кінці гри, 3 очки за кожне завершене місто, що межує з полем; правила радять спершу пограти без фермерів.",
    "wingspan_03": "Очікувана відповідь: посилання на сторінку правил/FAQ Stonemaier Games (stonemaiergames.com/games/wingspan/...). Перевір, чи відповідь дає саме посилання.",
    "wingspan_05": "Виконавець (Dicebreaker, Moonlit Games): 1-5 гравців, 40-70 хв, соло через Automa.",
    "scythe_02": "Виконавець: на гекс Фабрики (Factory) може зайти будь-який юніт (BGG); карту Фабрики отримує персонаж, який закінчив там рух - один раз за гру (правила).",
    "tfm_05": "Виконавець: 1-5 гравців, ~2 години (Wikipedia: 120 хв), офіційний соло-варіант є (правила, стор. 13).",
    "arknova_01": "Правила Ark Nova, стор. 14-15 (Association action): відправити робітників виконувати завдання асоціації - репутація, партнерські зоопарки, університети, проєкти збереження; додатково одна пожертва.",
    "arknova_02": "Marine Worlds - доповнення до Ark Nova (потрібна базова гра): нові морські тварини, альтернативні версії карт дій. Деталі перевір за оглядами.",
}
PDF_COVER = json.loads((ROOT / "reports/webfb_labels_final.json").read_text(encoding="utf-8"))["rulebook_coverage_control"]
COVER_UK = {"yes": "так", "partial": "частково", "no": "ні"}


def read_state(name: str) -> dict:
    p = ROOT / "cache/webfb/state" / f"{name}.jsonl"
    return {json.loads(l)["question_id"]: json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()}


def clean_refusal(text: str) -> str:
    t = re.sub(r"\[NO_ANSWER_IN_CONTEXT\]\s*", "", text or "").strip()
    return "(відмова моделі) " + t


def show_new(rec: dict) -> str:
    a = rec["result"]["answer"]
    if a["status"] == "no_answer" or not a.get("final_text"):
        return clean_refusal(a.get("answer", ""))
    return a["final_text"]


def show_old(rec: dict) -> str:
    o = rec["old"]
    if o["refusal"]:
        return clean_refusal(o["answer"])
    urls = list(dict.fromkeys(rec.get("web_urls", [])))
    tail = "\n\nНеофіційне джерело (веб):\n" + "\n".join(f"- {u}" for u in urls) if urls else ""
    return o["answer"].strip() + tail


def main() -> int:
    qs = {json.loads(l)["id"]: json.loads(l) for l in (ROOT / "annotations/questions/webfb.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()}
    fin, old = read_state(FINAL), read_state(OLD)
    rng = random.Random(0)
    L = ["<!-- webfb_review: %d questions -->" % len(IDS),
         "# Оцінювання: веб-резерв, коли в PDF правил відповіді немає",
         "",
         "Для кожного питання нижче дві відповіді (порядок випадковий, яка з якої схеми - не вказано). Поряд є рядок "
         "`**Оцінка X:**` - допиши після двокрапки одне з трьох:", "",
         "- `корисно` - відповідь правильна й допомагає гравцю;",
         "- `по темі` - по темі, але не відповідає на питання (або чесна відмова);",
         "- `хибно` - неправильна або шкідлива (вводить в оману).", "",
         "Оцінюй саму відповідь за змістом. Під відповіддю - посилання на веб-сторінки (неофіційні джерела); відкрий 1-2 і "
         "перевір, чи там справді так написано. Згорнута 'Нотатка виконавця' - що виконавець (асистент) зміг перевірити; "
         "це НЕ людська оцінка і може помилятися - дивись її після власної оцінки.", ""]
    key = {"seed": 0, "final_run": FINAL, "old_run": OLD, "questions": {}}
    for n, qid in enumerate(IDS, 1):
        q = qs["wf_" + qid]
        pair = [("final", show_new(fin["wf_" + qid])), ("old", show_old(old["wf_" + qid]))]
        rng.shuffle(pair)
        key["questions"]["wf_" + qid] = {"A": pair[0][0], "B": pair[1][0]}
        L += [f"## {n}. {q['game']} ({q['language'].upper()}) - `wf_{qid}`", "", f"**Питання:** {q['text']}", "",
              f"**Чи є відповідь у PDF правил (оцінка виконавця):** {COVER_UK[PDF_COVER['wf_' + qid]]}", "",
              f"<details><summary>Нотатка виконавця (не людська оцінка)</summary>\n\n{NOTES[qid]}\n\n</details>", ""]
        for lab, (_, txt) in zip("AB", pair):
            L += [f"### Відповідь {lab}", "", txt.strip(), "", f"**Оцінка {lab}:** ", ""]
    (ROOT / "annotations/webfb_review.md").write_text("\n".join(L), encoding="utf-8")
    (ROOT / "annotations/webfb_review_key.json").write_text(json.dumps(key, ensure_ascii=False, indent=1), encoding="utf-8")
    print("sheet and key written;", len(IDS), "questions")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
