# S1.5b: document classification and grouping

Run: `runs/2026-10-10_s1_grouping` (script `scripts/system_s1_grouping_check.py`, no seed, system wrapper, gpt-oss-120b low).

## 20 PDFs of the P5 set

**Deviation from the original plan (20 PDFs, >= 18/20 types and bases):** the acceptance check uses 20 documents with a threshold of >= 18/20. Reason: the Groq quota for gpt-oss-120b is 200k tokens/day and is shared with other tasks; ~15k tokens per PDF x 20 = ~300k does not fit in one day (decision of the author: no two-day run). The subset is chosen by a rule fixed before the run (`experiments/s1_grouping_subset.yaml`: evenly spaced ids within each type), not by results. The pilot P5 on all 20 gave 18/20 types and bases (`runs/2026-10-08_doctype_120b`); a 10-document sample has a wide confidence interval and is a smoke check of the system wrapper, not a re-estimate of accuracy.

| Metric | Result |
| --- | --- |
| Documents classified | 20/20 |
| Type correct (mapped by SPEC 5.3) | 17/20 (85%) |
| Base game correct | 19/20 (95%) |
| Evidence quote found in text layer | 20/20 (100%) |
| Tokens total (prompt + completion) | 51861 |
| Tokens per document (mean) | 2593 |
| Models | model:openai/gpt-oss-120b |
| Verdict (>= 18/20 types and bases) | FAIL |

| Document | truth | kind | base truth / pred | evidence | error |
| --- | --- | --- | --- | --- | --- |
| catan-seafarers | expansion | expansion | catan / catan | True |  |
| catan-5-6-player-extension **X** | expansion | expansion | catan / None | True |  |
| catan-starfarers | standalone | standalone | None / None | True |  |
| ticket-to-ride-nordic-countries | standalone | standalone | None / None | True |  |
| ticket-to-ride-germany | standalone | standalone | None / None | True |  |
| dominion-seaside | expansion | expansion | dominion / dominion | True |  |
| dominion-alchemy | expansion | expansion | dominion / dominion | True |  |
| dominion-intrigue | standalone_compatible | standalone_compatible | dominion / dominion | True |  |
| 7-wonders-leaders | expansion | expansion | 7-wonders / 7-wonders | True |  |
| 7-wonders-duel | standalone | standalone | None / None | True |  |
| 7-wonders-duel-pantheon | expansion | expansion | 7-wonders-duel / 7-wonders-duel | True |  |
| 7-wonders-babel-mimrod-goodie | appendix | appendix | 7-wonders-babel / 7-wonders-babel | True |  |
| pandemic-on-the-brink | expansion | expansion | pandemic / pandemic | True |  |
| pandemic-iberia **X** | standalone | unknown | None / None | True |  |
| pandemic-the-cure--experimental-meds | expansion | expansion | pandemic-the-cure / pandemic-the-cure | True |  |
| carcassonne-over-hill-and-dale **X** | standalone | unknown | None / None | True |  |
| carcassonne-south-seas | standalone | standalone | None / None | True |  |
| wingspan-european-expansion | expansion | expansion | wingspan / wingspan | True |  |
| wingspan-automa **X** | appendix | expansion | wingspan / wingspan | True |  |
| wingspan-appendix | appendix | appendix | wingspan / wingspan | True |  |

## Extra relatives for Catan (live rule-book.org search, no LLM)

Query `Catan`: 12 API results, 11 pass the pre-filter (normalized title/slug contains `catan`), 7 of them are not in the pilot registry. The system classifies at most 10 per game (the rest behind "show more").

| api_id | title | in pilot registry |
| --- | --- | --- |
| catan-explorers--pirates | Catan: Explorers & Pirates | **no** |
| catan | Catan | yes |
| catan-seafarers | Catan: Seafarers | yes |
| struggle-for-catan | Struggle for Catan | **no** |
| catan-traders--barbarians | Catan: Traders & Barbarians | **no** |
| star-trek-catan | Star Trek: Catan | **no** |
| catan-junior | Catan Junior | **no** |
| catan-5-6-player-extension | Catan: 5-6 Player Extension | yes |
| rivals-for-catan | Rivals for Catan | **no** |
| catan-cities--knights | Catan: Cities & Knights | **no** |
| catan-starfarers | Catan: Starfarers | yes |

## Вердикт оцінювача (10.10.2026)

Повні 20 PDF: типи 17/20, бази 19/20 — **нижче порогу ≥ 18/20 за правилом задачі (FAIL)**; пілот P5 дав 18/20 на тих самих документах. Поріг не змінюємо. Дві з трьох помилок типу — `unknown` (консервативне відображення SPEC §5.3: користувач бачить кнопку «прив'язати до…», F14), третя — appendix → expansion (wingspan-automa). Помилка бази: catan-5-6-player-extension. Це результат для дисертації як є; змін промпту/відображення після перегляду результатів не робимо (було б підгонкою). Фактична вартість — ≈2,6 тис. токенів на документ (не 15 тис., як припускалось раніше), тож перше обмеження до 10 PDF було зайвим.
