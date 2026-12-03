# Terms-overview context (no LLM)

Question: `поясни мені ігрові терміни`. Script `scripts/system_terms_overview_context.py`, code of `qa.service.select_context` (retrieval only, no model call). Budget = tokens left for fragments in the answer request (`generation.context_budget`, mode `terms`); the context is further capped by 9000 tokens and 60% of the document. Labels: glossary / setup / turn / definitions / appendix.

## wingspan

Base document `wingspan` (Wingspan, language en), 25 structural chunks.

### cap 6000: is_terms=True, route=terms, budget 2430, 10 chunks, 2372 tokens used

| chunk id | pages | label | section | tok | start of text |
|---|---|---|---|---|---|
| structural:0 | 1 | definitions | W I N G S P A N | 179 | W I N G S P A N a competitive bird-collection, engine-building game fo |
| structural:2 | 2 | setup | W I N G S P A N > Setup | 252 | Setup Global Components 1 . Bird cards. Shuffle the bird cards into a  |
| structural:3 | 2,3 | setup | W I N G S P A N > Setup > Player Setup | 307 | Player Setup A. Each player receives: • 1 player mat • 8 action cubes  |
| structural:4 | 4 | definitions | W I N G S P A N > OVERVIEW | 344 | OVERVIEW Wingspan is played over 4 rounds. During each round, players  |
| structural:5 | 5 | turn | W I N G S P A N > OVERVIEW > Round Structure | 208 | Round Structure When all players have placed all of their action cubes |
| structural:7 | 6 | turn | W I N G S P A N > THE FOUR ACTIONS | 136 | THE FOUR ACTIONS Each turn, you will take 1 action. This section descr |
| structural:10 | 7 | definitions | W I N G S P A N > THE FOUR ACTIONS > OPTION 2. Gai | 341 | OPTION 2. Gain Food and Activate Forest Bird Powers Food is primarily  |
| structural:15 | 9 | definitions | W I N G S P A N > THE FOUR ACTIONS > OPTION 4. Dra | 264 | OPTION 4. Draw Bird Cards and Activate Wetland Bird Powers The cards a |
| structural:19 | 11 | turn | W I N G S P A N > END OF THE ROUND | 91 | END OF THE ROUND When players have placed all their available action c |
| structural:20 | 11 | turn | W I N G S P A N > END OF THE ROUND > Scoring End-o | 80 | Scoring End-of-Round Goals The end-of-round goals are based on how man |

Labels: definitions 4, setup 2, turn 4

### cap 16000: is_terms=True, route=terms, budget 10030, 24 chunks, 6387 tokens used

| chunk id | pages | label | section | tok | start of text |
|---|---|---|---|---|---|
| structural:0 | 1,2 | setup | W I N G S P A N | 249 | W I N G S P A N appendix Table of contents /Quick Reference<br>2/ /--- |
| structural:2 | 1,2 | setup | W I N G S P A N AUTOMA > Components | 232 | Components • 11 Automa cards (including 1 expert level card, Automubon |
| structural:0 | 1 | definitions | W I N G S P A N | 179 | W I N G S P A N a competitive bird-collection, engine-building game fo |
| structural:1 | 2 | appendix | W I N G S P A N > appendix > Round Overview | 277 | Round Overview Starting with the first player and proceeding clockwise |
| structural:2 | 2 | appendix | W I N G S P A N > appendix > QUICK REFERENCE > 4.  | 173 | 4. DRAW CARDS A. Draw a number of bird cards equal to the number of sh |
| structural:3 | 2 | appendix | W I N G S P A N > appendix > QUICK REFERENCE > Man | 136 | Managing the Birdfeeder B. If the leftmost exposed forest slot shows , |
| structural:4 | 2 | appendix | W I N G S P A N > appendix > QUICK REFERENCE > End | 239 | End Game Scoring End of the Round 1. Remove all action cubes from your |
| structural:2 | 2 | setup | W I N G S P A N > Setup | 252 | Setup Global Components 1 . Bird cards. Shuffle the bird cards into a  |
| structural:3 | 2,3 | setup | W I N G S P A N > Setup > Player Setup | 307 | Player Setup A. Each player receives: • 1 player mat • 8 action cubes  |
| structural:5 | 3 | appendix | W I N G S P A N > APPENDIX | 195 | APPENDIX End-of-Round Goals in Count the total number of birds you cur |
| structural:6 | 3,4 | appendix | W I N G S P A N > appendix > QUICK REFERENCE > End | 236 | sets of in One set of eggs consists of 1 egg in the wetland row, 1 egg |
| structural:4 | 3 | turn | W I N G S P A N AUTOMA > The Automa’s Turn | 285 | The Automa’s Turn On the Automa´s turn, draw a single card from the Au |
| structural:5 | 3 | turn | W I N G S P A N AUTOMA > The Automa’s Turn | 339 | Of these cards, the Automa will keep 1 card with the highest point val |
| structural:7 | 4 | turn | W I N G S P A N AUTOMA > Your turn | 140 | Your turn Brown Powers The Automa does not participate in any brown po |
| structural:8 | 4 | definitions | W I N G S P A N AUTOMA > The Automa’s Turn > Adjus | 107 | Adjust the Automa Deck Flip the Current Round Tracker card so the next |
| structural:4 | 4 | definitions | W I N G S P A N > OVERVIEW | 344 | OVERVIEW Wingspan is played over 4 rounds. During each round, players  |
| structural:7 | 5 | appendix | W I N G S P A N > APPENDIX > bonus cards > Nest/Eg | 257 | Nest/Egg-Related Bonuses /**Wildlife Gardener**<br>**Platform Builder* |
| structural:8 | 5 | appendix | W I N G S P A N > APPENDIX > bonus cards > Habitat | 175 | Habitat-Related Bonuses Other Bonuses /**Bird Counter**<br>**Falconer* |
| structural:5 | 5 | turn | W I N G S P A N > OVERVIEW > Round Structure | 208 | Round Structure When all players have placed all of their action cubes |
| structural:7 | 6 | turn | W I N G S P A N > THE FOUR ACTIONS | 136 | THE FOUR ACTIONS Each turn, you will take 1 action. This section descr |
| structural:10 | 7 | definitions | W I N G S P A N > THE FOUR ACTIONS > OPTION 2. Gai | 341 | OPTION 2. Gain Food and Activate Forest Bird Powers Food is primarily  |
| structural:15 | 9 | definitions | W I N G S P A N > THE FOUR ACTIONS > OPTION 4. Dra | 264 | OPTION 4. Draw Bird Cards and Activate Wetland Bird Powers The cards a |
| structural:19 | 11 | turn | W I N G S P A N > END OF THE ROUND | 91 | END OF THE ROUND When players have placed all their available action c |
| structural:20 | 11 | turn | W I N G S P A N > END OF THE ROUND > Scoring End-o | 80 | Scoring End-of-Round Goals The end-of-round goals are based on how man |

Labels: appendix 8, definitions 5, setup 4, turn 7

## catan

Base document `catan` (Catan Rulebook, language en), 59 structural chunks.

### cap 6000: is_terms=True, route=terms, budget 2414, 12 chunks, 2378 tokens used

| chunk id | pages | label | section | tok | start of text |
|---|---|---|---|---|---|
| structural:3 | 2 | setup | Game Rules > ConsTruCTinG The island > Starting Se | 80 | First, assemble the frame as shown. Second, create Catan by placing th |
| structural:5 | 3 | definitions | Game Rules > Resource Production | 175 | Resource Production Hills Forest Produce Brick Produces Lumber Fields  |
| structural:6 | 3,4 | setup | Game Rules > seTTinG up The Game | 256 | seTTinG up The Game You receive resources Y for each terrain hex aroun |
| structural:7 | 4 | turn | Game Rules > Turn overview | 184 | Turn overview Unless you’re using the Starting Set-Up for Experienced  |
| structural:8 | 4 | turn | Game Rules > Turn overview > The Turn in Detail | 169 | The Turn in Detail 1. Resource Production You begin your turn by rolli |
| structural:20 | 6 | glossary | almanac > B | 255 | B build (buildinG) You may build on your turn after you have rolled fo |
| structural:21 | 6 | glossary | almanac > CoasT | 112 | CoasT When a terrain hex borders on the sea (i.e., a frame piece), it  |
| structural:22 | 6 | glossary | almanac > buildinG CosTs Cards | 261 | buildinG CosTs Cards The building costs cards show what can be built a |
| structural:23 | 7 | glossary | almanac > D | 341 | D Illustration F deserT The desert is the only terrain hex that does n |
| structural:24 | 7 | glossary | almanac > C > domesTiC Trade | 172 | Example: It is Pete’s turn. He needs one brick to build a road. He has |
| structural:25 | 7 | glossary | almanac > E | 96 | E You only reveal victory point cards when the game is over—once you o |
| structural:29 | 8 | glossary | almanac > E > harbors | 80 | harbors knight card and moves the robber from the fields hex to the hi |

Labels: definitions 1, glossary 7, setup 2, turn 2

### cap 16000: is_terms=True, route=terms, budget 10014, 32 chunks, 6600 tokens used

| chunk id | pages | label | section | tok | start of text |
|---|---|---|---|---|---|
| structural:0 | 1,2 | definitions |  | 152 | Game Rules & almanac Dear Settlers, To make it as easy as possible for |
| structural:2 | 2 | definitions | Game Rules > Game ComponenTs | 307 | Game ComponenTs You can then construct the island of Catan using the 1 |
| structural:3 | 2 | setup | Game Rules > ConsTruCTinG The island > Starting Se | 80 | First, assemble the frame as shown. Second, create Catan by placing th |
| structural:5 | 3 | definitions | Game Rules > Resource Production | 175 | Resource Production Hills Forest Produce Brick Produces Lumber Fields  |
| structural:6 | 3,4 | setup | Game Rules > seTTinG up The Game | 256 | seTTinG up The Game You receive resources Y for each terrain hex aroun |
| structural:11 | 4 | definitions | Game Rules > seTTinG up The Game > 3. Build Y | 125 | 3. Build Y Now you can build. Through building, you can increase your  |
| structural:12 | 4 | definitions | Game Rules > seTTinG up The Game > 3. Build Y > a) | 137 | a) Road Y Requires: Brick & Lumber A new road must always connect to 1 |
| structural:7 | 4 | turn | Game Rules > Turn overview | 184 | Turn overview Unless you’re using the Starting Set-Up for Experienced  |
| structural:8 | 4 | turn | Game Rules > Turn overview > The Turn in Detail | 169 | The Turn in Detail 1. Resource Production You begin your turn by rolli |
| structural:15 | 5 | definitions | Game Rules > Turn overview > 3. Build Y > d) Buyin | 119 | d) Buying a Development Card Y Requires: Ore, Wool, & Grain When you b |
| structural:17 | 5 | definitions | Game Rules > Turn overview > 3. Build Y > b) Playi | 252 | b) Playing Development Cards Y At any time during your turn, you may p |
| structural:19 | 5,6 | definitions | Game Rules > endinG The Game | 233 | endinG The Game If you have 10 or more victory points during your turn |
| structural:20 | 6 | glossary | almanac > B | 255 | B build (buildinG) You may build on your turn after you have rolled fo |
| structural:21 | 6 | glossary | almanac > CoasT | 112 | CoasT When a terrain hex borders on the sea (i.e., a frame piece), it  |
| structural:22 | 6 | glossary | almanac > buildinG CosTs Cards | 261 | buildinG CosTs Cards The building costs cards show what can be built a |
| structural:23 | 7 | glossary | almanac > D | 341 | D Illustration F deserT The desert is the only terrain hex that does n |
| structural:24 | 7 | glossary | almanac > C > domesTiC Trade | 172 | Example: It is Pete’s turn. He needs one brick to build a road. He has |
| structural:25 | 7 | glossary | almanac > E | 96 | E You only reveal victory point cards when the game is over—once you o |
| structural:26 | 7 | glossary | almanac > C > disTanCe rule | 147 | disTanCe rule You may only build a settlement on an unoccupied interse |
| structural:27 | 8 | glossary | almanac > G | 327 | G K Game play KniGhT Cards Here is a summary of the the game sequence, |
| structural:28 | 8 | glossary | almanac > E > KniGhT Cards | 129 | If you are the first player to have 3 knight cards face up in front of |
| structural:29 | 8 | glossary | almanac > E > harbors | 80 | harbors knight card and moves the robber from the fields hex to the hi |
| structural:30 | 8 | glossary | almanac > I | 169 | I inTerseCTions Intersections are the points where 3 hexes meet. See I |
| structural:31 | 9 | glossary | almanac > I > lonGesT road | 261 | lonGesT road If you are the first player to build a continuous road of |
| structural:32 | 9 | glossary | almanac > I > lonGesT road | 108 | Special Case: If your longest road is broken and you are tied for long |
| structural:33 | 9 | glossary | almanac > M | 335 | M mariTime Trade On your turn, you can trade resources using maritime  |
| structural:34 | 9,10 | glossary | almanac > M > mariTime Trade | 244 | Example: Ron built a settlement at the ore special harbor. He may exch |
| structural:35 | 10 | glossary | almanac > P | 297 | P paThs Paths are defined as the edges where 2 hexes and/or hexes and  |
| structural:36 | 10 | glossary | almanac > R | 124 | R resourCe Cards (resourCes) There are 5 different types of resources  |
| structural:42 | 12 | glossary | almanac > S > seT-up phase | 131 | seT-up phase Begin the “set-up phase” after you build the game map Var |
| structural:43 | 12 | glossary | almanac > S > seTTlemenTs > Round One | 92 | Round One Each player rolls both dice. The player who rolls highest is |
| structural:52 | 15 | glossary | almanac > CrediTs | 57 | You have purchased a product of the highest quality. However, should y |

Labels: definitions 8, glossary 20, setup 2, turn 2

## game-of-thrones-hbo

Base document `game-of-thrones-hbo` (Game of Thrones HBO Rulebook, language en), 51 structural chunks.

### cap 6000: is_terms=True, route=terms, budget 2549, 13 chunks, 2490 tokens used

| chunk id | pages | label | section | tok | start of text |
|---|---|---|---|---|---|
| structural:10 | 6 | definitions | Game Setup > 2. Determine Houses | 81 | 2. Determine Houses Determine which player controls House Lannister an |
| structural:13 | 6 | setup | Game Setup > 6. Place Setup Cards | 161 | 6. Place Setup Cards Each player now has a chance to secretly place se |
| structural:14 | 6 | definitions | Game Setup > 7. Draw Starting Hand | 189 | 7. Draw Starting Hand Each player draws cards from his draw deck until |
| structural:9 | 6 | setup | Game Setup | 99 | Game Setup Before each game begins, sort all of the cards into three f |
| structural:16 | 8 | turn | Game Setup > Round Sequence | 104 | Round Sequence Game of Thrones takes place over multiple rounds , with |
| structural:17 | 8 | turn | Game Setup > Round Sequence > Phase 1: Plot | 316 | Phase 1: Plot At the beginning of the plot phase, each player de- cide |
| structural:19 | 8 | turn | Game Setup > Example Play Area > Phase 2: Draw | 104 | Phase 2: Draw Each player draws two cards from his draw deck and adds  |
| structural:23 | 9 | turn | Game Setup > Round Sequence > Income Bonuses > Pha | 349 | Phase 4: Challenges The challenges phase is the center of conflict in  |
| structural:29 | 11 | turn | Game Setup > Round Sequence > Example of a Challen | 160 | Phase 5: Dominance At the beginning of the dominance phase, each playe |
| structural:30 | 11 | turn | Other Game Concepts > Phase 6: Standing | 124 | Phase 6: Standing All players simultaneously stand their kneeling char |
| structural:37 | 12 | glossary | Other Game Concepts > Keywords | 113 | Keywords Keywords are special abilities that can appear on a variety o |
| structural:38 | 12 | glossary | Other Game Concepts > Keywords > Stealth | 283 | Stealth When a player declares attackers in a challenge (but before de |
| structural:50 | 16 | glossary | Quick Reference > Keywords | 127 | Keywords Limited Each player can play only one card with the Limited k |

Labels: definitions 2, glossary 3, setup 2, turn 6

### cap 16000: is_terms=True, route=terms, budget 10149, 26 chunks, 5721 tokens used

| chunk id | pages | label | section | tok | start of text |
|---|---|---|---|---|---|
| structural:1 | 2 | definitions | Introduction > The Golden Rule | 187 | The Golden Rule If the text on any card conflicts with the text in thi |
| structural:4 | 3 | definitions | Component Overview > House Stark’s Draw Deck | 132 | House Stark’s Draw Deck The House Stark player uses a set of 50 cards  |
| structural:5 | 4,5 | definitions | Component Overview > Stark & Lannister Card Anatom | 332 | Stark & Lannister Card Anatomy lannister characters lannister location |
| structural:7 | 5 | definitions | Component Overview > Card Types | 312 | Card Types There are five card types in the game. The pur- pose of eac |
| structural:8 | 5 | definitions | Component Overview > House Symbols | 104 | House Symbols Some game effects interact with cards that have a specif |
| structural:10 | 6 | definitions | Game Setup > 2. Determine Houses | 81 | 2. Determine Houses Determine which player controls House Lannister an |
| structural:11 | 6 | definitions | Game Setup > 3. Create Plot Decks | 141 | 3. Create Plot Decks Look through all of the plots and create two plot |
| structural:13 | 6 | setup | Game Setup > 6. Place Setup Cards | 161 | 6. Place Setup Cards Each player now has a chance to secretly place se |
| structural:14 | 6 | definitions | Game Setup > 7. Draw Starting Hand | 189 | 7. Draw Starting Hand Each player draws cards from his draw deck until |
| structural:9 | 6 | setup | Game Setup | 99 | Game Setup Before each game begins, sort all of the cards into three f |
| structural:16 | 8 | turn | Game Setup > Round Sequence | 104 | Round Sequence Game of Thrones takes place over multiple rounds , with |
| structural:17 | 8 | turn | Game Setup > Round Sequence > Phase 1: Plot | 316 | Phase 1: Plot At the beginning of the plot phase, each player de- cide |
| structural:19 | 8 | turn | Game Setup > Example Play Area > Phase 2: Draw | 104 | Phase 2: Draw Each player draws two cards from his draw deck and adds  |
| structural:21 | 8 | definitions | Game Setup > Example Play Area | 228 | When the active player begins his turn in the mar- shalling phase, he  |
| structural:22 | 8,9 | definitions | Game Setup > Income Bonuses | 241 | Income Bonuses Some cards have a large gold coin im- printed with a nu |
| structural:23 | 9 | turn | Game Setup > Round Sequence > Income Bonuses > Pha | 349 | Phase 4: Challenges The challenges phase is the center of conflict in  |
| structural:25 | 9 | definitions | Game Setup > Round Sequence > Income Bonuses > Ste | 267 | Step 2: Declare Defenders Standing and Kneeling When a player plays a  |
| structural:28 | 10 | definitions | Game Setup > Round Sequence > Example of a Challen | 316 | Example of a Challenge 5. The Lannister players wins the challenge as  |
| structural:29 | 11 | turn | Game Setup > Round Sequence > Example of a Challen | 160 | Phase 5: Dominance At the beginning of the dominance phase, each playe |
| structural:30 | 11 | turn | Other Game Concepts > Phase 6: Standing | 124 | Phase 6: Standing All players simultaneously stand their kneeling char |
| structural:32 | 11 | definitions | Other Game Concepts | 81 | Example: The character “ Eddard Stark” reads “ Response: After you pla |
| structural:35 | 12 | definitions | Other Game Concepts > Unique Cards | 259 | Unique Cards Some cards have a banner icon (*) next to their title. Th |
| structural:37 | 12 | glossary | Other Game Concepts > Keywords | 113 | Keywords Keywords are special abilities that can appear on a variety o |
| structural:38 | 12 | glossary | Other Game Concepts > Keywords > Stealth | 283 | Stealth When a player declares attackers in a challenge (but before de |
| structural:40 | 12,13 | definitions | Other Game Concepts > Passive Abilities | 233 | Passive Abilities A passive ability is a card effect that takes place  |
| structural:50 | 16 | glossary | Quick Reference > Keywords | 127 | Keywords Limited Each player can play only one card with the Limited k |

Labels: definitions 15, glossary 3, setup 2, turn 6

## ark-nova

Base document `ark-nova` (Ark Nova Rulebook, language en), 74 structural chunks.

### cap 6000: is_terms=True, route=terms, budget 2383, 10 chunks, 2378 tokens used

| chunk id | pages | label | section | tok | start of text |
|---|---|---|---|---|---|
| structural:6 | 3 | setup | INTRODUCTION & GOAL OF THE GAME | 251 | 1 Place the game board in the center of the table. Take the Break toke |
| structural:11 | 5 | turn | GAMEPLAY | 208 | GAMEPLAY Ark Nova does not play in formal rounds; instead, players sim |
| structural:17 | 7 | turn | GAMEPLAY > The Break Track > Example: Perform an a | 339 | Example: Perform an action Your Action cards are located below your zo |
| structural:19 | 7 | turn | GAMEPLAY > The Break Track > CARDS Action (page 9) | 177 | CARDS Action (page 9) The Cards action allows you to gain new Zoo card |
| structural:20 | 7 | turn | GAMEPLAY > The Break Track > Example: Perform an a | 127 | ANIMALS Action (page 11-13) With the Animals action you can add animal |
| structural:21 | 7 | turn | GAMEPLAY > The Break Track > Example: Perform an a | 80 | SPONSORS Action (page 17) The Sponsors action gains you the support of |
| structural:22 | 7 | turn | GAMEPLAY > The Break Track > Example: Perform an a | 97 | X-TOKEN Action (page 18) If you find yourself in a situation in which  |
| structural:30 | 9 | definitions | GAMEPLAY > The Reputation Track and the Display >  | 339 | The size of a building is measured by the number of spaces it covers o |
| structural:36 | 10 | definitions | GAMEPLAY > The Reputation Track and the Display >  | 273 | 3. Fill empty enclosure : To play an Animal card and accommodate the a |
| structural:38 | 10 | definitions | GAMEPLAY > The Reputation Track and the Display >  | 349 | Animal Card Layout Animal cards represent the different animals you ca |

Labels: definitions 3, setup 1, turn 6

### cap 16000: is_terms=True, route=terms, budget 9983, 36 chunks, 8909 tokens used

| chunk id | pages | label | section | tok | start of text |
|---|---|---|---|---|---|
| structural:5 | 2,3 | definitions | INTRODUCTION & GOAL OF THE GAME | 312 | . . . . . . . . . . . . . . . . **20**/ INTRODUCTION & GOAL OF THE GAM |
| structural:6 | 3 | setup | INTRODUCTION & GOAL OF THE GAME | 251 | 1 Place the game board in the center of the table. Take the Break toke |
| structural:8 | 3,4 | definitions | INTRODUCTION & GOAL OF THE GAME | 280 | B Take one set of Action cards each, consisting of the card types Buil |
| structural:11 | 5 | turn | GAMEPLAY | 208 | GAMEPLAY Ark Nova does not play in formal rounds; instead, players sim |
| structural:12 | 5 | definitions | GAMEPLAY > Your Zoo Map | 319 | Your Zoo Map The left edge of your zoo map has bonus spaces that can b |
| structural:13 | 5,6 | definitions | GAMEPLAY > Your Zoo Map | 239 | On the more advanced zoo maps you will find a special ability that dis |
| structural:14 | 6 | definitions | GAMEPLAY > The Break Track | 183 | The Break Track The game board has a Break track to count down the tim |
| structural:17 | 7 | turn | GAMEPLAY > The Break Track > Example: Perform an a | 339 | Example: Perform an action Your Action cards are located below your zo |
| structural:19 | 7 | turn | GAMEPLAY > The Break Track > CARDS Action (page 9) | 177 | CARDS Action (page 9) The Cards action allows you to gain new Zoo card |
| structural:20 | 7 | turn | GAMEPLAY > The Break Track > Example: Perform an a | 127 | ANIMALS Action (page 11-13) With the Animals action you can add animal |
| structural:21 | 7 | turn | GAMEPLAY > The Break Track > Example: Perform an a | 80 | SPONSORS Action (page 17) The Sponsors action gains you the support of |
| structural:22 | 7 | turn | GAMEPLAY > The Break Track > Example: Perform an a | 97 | X-TOKEN Action (page 18) If you find yourself in a situation in which  |
| structural:24 | 8 | definitions | GAMEPLAY > The Break Track > Example: Perform an a | 193 | SNAPPING If you execute the action with a strength of at least 5 , the |
| structural:27 | 8 | definitions | GAMEPLAY > The Reputation Track and the Display | 301 | The Reputation Track and the Display The game board has a display of 6 |
| structural:29 | 8,9 | definitions | GAMEPLAY > The Reputation Track and the Display >  | 281 | Example: Taking cards using side II You are blue, and you are performi |
| structural:30 | 9 | definitions | GAMEPLAY > The Reputation Track and the Display >  | 339 | The size of a building is measured by the number of spaces it covers o |
| structural:36 | 10 | definitions | GAMEPLAY > The Reputation Track and the Display >  | 273 | 3. Fill empty enclosure : To play an Animal card and accommodate the a |
| structural:37 | 10 | definitions | GAMEPLAY > The Reputation Track and the Display >  | 319 | 5. Execute effects : Whenever you play an animal, the appeal of your z |
| structural:38 | 10 | definitions | GAMEPLAY > The Reputation Track and the Display >  | 349 | Animal Card Layout Animal cards represent the different animals you ca |
| structural:40 | 11 | definitions | GAMEPLAY > The Reputation Track and the Display >  | 323 | Special Enclosures (Petting Zoo, Reptile House, Large Bird Aviary) If  |
| structural:41 | 11 | definitions | GAMEPLAY > The Reputation Track and the Display >  | 99 | All reptiles and some birds can be accommodated either in a standard o |
| structural:42 | 11 | definitions | GAMEPLAY > The Reputation Track and the Display >  | 143 | Example: Playing animals (enclosures) You play the Broad-snouted Caima |
| structural:43 | 11 | definitions | GAMEPLAY > The Reputation Track and the Display >  | 111 | Example: Playing animals (immediate effect) You perform the Animals ac |
| structural:45 | 12 | definitions | GAMEPLAY > The Reputation Track and the Display >  | 148 | Animal categories There are 7 animal categories in Ark Nova: 2 of thes |
| structural:46 | 12,13 | definitions | GAMEPLAY > The Reputation Track and the Display >  | 345 | Example: Playing animals using side II You play the European badger fr |
| structural:47 | 13 | definitions | GAMEPLAY > The Reputation Track and the Display >  | 329 | Each task requires a different action strength . You can only perform  |
| structural:49 | 13,14 | definitions | GAMEPLAY > Th e Association Board | 336 | Th e Association Board The Association board is divided into 2 areas.  |
| structural:51 | 14 | definitions | GAMEPLAY > Th e Association Board > Conservation P | 155 | Conservation Projects Layouts These cards represent the different cons |
| structural:53 | 14 | definitions | GAMEPLAY > Th e Association Board > Example: Playi | 179 | Example: Playing a Conservation Project card You play a new Conservati |
| structural:54 | 15 | definitions | GAMEPLAY > Th e Association Board > Conservation P | 187 | Example: Releasing an animal You decide to release your African Spurre |
| structural:55 | 15 | definitions | GAMEPLAY > Th e Association Board > Conservation P | 316 | ASSOCIATION Perform one or more different association tasks. You may m |
| structural:61 | 16 | definitions | GAMEPLAY > Th e Association Board > Conservation P | 121 | Example: Playing a Sponsor card Use the Sponsors action to play the Me |
| structural:63 | 17 | definitions | GAMEPLAY > Th e Association Board > Appeal and Con | 324 | Appeal and Conservation Points During the game you increase the appeal |
| structural:66 | 18 | definitions | GAMEPLAY > Th e Association Board > Appeal and Con | 244 | Example: Income for kiosks You take 4 money for your kiosks, 2 money f |
| structural:67 | 18 | definitions | END OF GAME & FINAL SCORING | 233 | At the end of the game, you still get points from your Final Scoring c |
| structural:68 | 18 | definitions | END OF GAME & FINAL SCORING > Final Scoring Card L | 152 | Example: Final scoring (1) Blue has 22 conservation points; the lowest |

Labels: definitions 29, setup 1, turn 6

