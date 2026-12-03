# S1.5b grouping check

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
