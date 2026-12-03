# How-to-play smoke (real Gemini via router, one request per call, <= 6k tokens)

Before = old backend on :8000 (code before change); After = new code on :8001.

## Ark Nova / «як грати?» / Before
- refusal=False mode=None model=gemini-3.5-flash-lite citations=3

Надані правила описують лише окремі механіки та етапи гри, а не весь ігровий процес повністю. Правила пояснюють базову підготовку (setup) та кілька дій, зокрема розіграш карт тварин (Animals) з руки чи дисплея за допомогою карти дії, виконання умову та сплату вартості, а також проходження перерв (breaks) і сольну гру.

## Ark Nova / «як грати?» / After
- refusal=False mode=general model=gemini-3.5-flash-lite citations=3

Мета гри полягає в тому, щоб успішно розвивати свій зоопарк, змагаючись за досягнення у збереженні природи та привабливості. Під час підготовки розмістіть ігрове поле в центрі, викладіть жетони перерви (Break token) та перемішайте карти зоопарку (Zoo cards), сформувавши колоду й відкривши дисплей, а кожен гравець отримує мапу зоопарку (zoo map), набір карт дій (Action cards) та гроші. Гра складається з черги ходів, під час яких гравці виконують дії за допомогою карт дій. Гра закінчується після певних умов, наприклад, після 6 раундів у соло-режимі, після чого проводиться підсумковий підрахунок балів.

## Catan / «як грати?» / Before
- refusal=False mode=None model=gemini-3.5-flash-lite citations=2

Щоб почати гру, кожен гравець отримує по два селища (settlements) і дороги (roads) на ігровому полі та набирає початкові ресурси з сусідніх гексів. У свій хід гравець спочатку кидає кубики для виробництва ресурсів (resource production), потім може торгувати та будувати чи купувати карти розвитку (development cards). Мета гри — першим набрати десять переможних очок (victory points).

## Catan / «як грати?» / After
- refusal=False mode=general model=gemini-3.5-flash-lite citations=3

Мета гри — оселитися на острові Катан та розширити свою територію, щоб здобути перемоги. На початку гравці збирають рамку та викладають гекси місцевості, жетони з номерами, а також розміщують на дошці по два селища (settlements) та дві дороги (roads) й отримують стартові ресурси. У свій хід гравець спочатку кидає кубики для виробництва ресурсів (resource production), потім може торгувати картами ресурсів (resource cards) з іншими гравцями або за допомогою морської торгівлі, а також будувати дороги, селища чи міста (cities) і купувати чи розігрувати карти розвитку (development cards). Гра закінчується, коли гравець у свій хід набирає 10 переможних очок (victory points).

## Catan / «how to play?» / Before
- refusal=False mode=None model=gemini-3.5-flash-lite citations=2

Щоб почати гру, викладіть ігрове поле відповідно до обраної схеми розстановки, сортуйте карти ресурсів (resource cards) на стопки та перемішайте карти розвитку (development cards) . Кожен гравець отримує картку вартості будівництва (Building Costs) та свій колір поселень, міст і доріг (roads) . У свій хід гравець послідовно виконує три фази: спершу кидає кубики для виробництва ресурсів (Resource Production) , потім може здійснювати торгівлю (Trade) , і насамперед будувати (Build) або розігрувати карти розвитку.

## Catan / «how to play?» / After
- refusal=False mode=general model=gemini-3.5-flash-lite citations=2

The goal of the game is to settle the island of Catan. To set up, players assemble the frame, place terrain hexes and number tokens, and take their color's settlements, cities, and доріг (roads), placing their initial settlements and roads on the board. On your turn, you complete three phases in order: rolling for виробництво ресурсів (resource production), trading, and building or buying карти розвитку (development cards). The game continues until a player achieves victory.
