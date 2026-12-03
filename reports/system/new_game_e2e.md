# Наскрізна перевірка додавання нової гри через пошук

Дата: 2026-10-10. Бекенд: http://localhost:8000 (не перезапускався, код не змінювався).
Скрипти (поза проєктом): scratchpad `new_game_e2e.py` (кроки 1-3), `new_game_part2.py` (кроки 4-5).

## Команди / кроки
1. `GET /api/catalog/search?q=scythe` -> 12 api_results (q=scythe дав результати, fallback не потрібен).
2. Обрано основний документ: `scythe` ("Scythe Rulebook"). `POST /api/games {"api_id":"scythe"}` -> HTTP 200, game_id=10, job_id=028a72e8d8aa433d9c3571d365fd77e7 (запуск один раз).
3. Опитування `GET /api/jobs/<job_id>` кожні 5 с: running -> done за 64 с (ingest 4/4, index 40%, step "ingest done", progress 100, error null).
4. `GET /api/games/10`: status=ready, ask_ready=true, slug=scythe.
5. `POST /api/games/10/ask` (document_ids = [scythe]), питання "What is the objective of the game?" -> HTTP 200, 3.6 с.

## Результати search (api_results, усі status=new)
scythe; my-little-scythe; scythe-the-wind-gambit; scythe-invaders-from-afar; mythic-battles-pantheon; mythic-mischief; similo-mythes-rgle; legacy-the-testament-of-duke-de-crecy; escape-the-curse-of-the-temple; the-lord-of-the-rings-the-card-game---cycle-08---ered-mithrin; escape-the-curse-of-the-temple---big-box; escape-the-dark-castle.

## Групи документів гри (game_id=10)
- base (1): Scythe Rulebook | kind=standalone | role=base | id=scythe | classified_by=model:openai/gpt-oss-120b
- expansion (2): Scythe: Invaders from Afar Rulebook | kind=expansion | id=scythe-invaders-from-afar | base=scythe
- expansion (2): Scythe: The Wind Gambit Rulebook | kind=expansion | id=scythe-the-wind-gambit | base=scythe
- appendix (0), compatible (0), unknown (0)
- Примітка: my-little-scythe (інша гра, "My Little Scythe") у групи гри Scythe не потрапила.

## Відповідь на ask
Модель/відповідь: "According to the Scythe base game, the objective is to make your faction the richest and most powerful in Eastern Europa by ending the game with the greatest fortune. The game ends immediately when a player places their sixth star on the Triumph Track." lang=en, refusal=false. Цитата з scythe p.1 verified=true.

## Час підготовки
64 с (від POST до done).

## Помилки
- Немає помилок бекенду. Два падіння були в моїх скриптах (кирилиця в print під cp1251 і невірний парсинг documents як dict), POST виконано один раз, дубль job не створено.

## Витрата токенів Groq (cache/usage_2026-10-10.json)
До: gpt-oss-120b 76 req / 168070 tok; gemini-3.1-flash-lite 6 / 21108; qwen-3.8-27b 90 / 330941; gemini-3.5-flash-lite 173 / 575536.
Після: gpt-oss-120b 80 / 176026 (+4 req, +7956); gemini-3.1-flash-lite без змін; qwen-3.8-27b без змін; gemini-3.5-flash-lite 186 / 621474 (+13 req, +45938).
Разом за сьогодні витрачено: +53894 токенів (gpt-oss-120b +7956, gemini-3.5-flash-lite +45938).
