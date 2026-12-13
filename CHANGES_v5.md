# What changed in v5 (4 Dec 2026)

Drop-in changes to the `team1-pipeline-v4` branch. Nothing about how the pipeline is run has changed except the defaults listed under "Run". Read this once, then run the two test commands at the bottom.


## 11 Dec 2026: story first, snippets second (built)

Lauren, 10 Dec: "create the story and then snipify it." One call used to write the post
and its 17 to 24 snippets together, and the model added facts only to fill the table.

- Step 3 is now: write the story only (`FIA_Story_Prompt_v6.md`, with the Tripp post as
  the example), fix its form if needed, tag it without changing a word, top up only if
  there are fewer than 12 snippets, then a blind reader test (`tools/ambiguity_test.py`).
  A post that fails the readers is rewritten with their reasons, at most twice, then rejected.
- Snippets 12 to 24 (was 17 to 24). Posts 280 to 380 words (was 400).
- Tag ceilings for Snare and Danger Zone back to 99: they counted tags, which says nothing
  about how a post reads. The reader test replaces them.
- The "clear leak" line in the user message said "unmistakable". Now: an expert names it at
  once, an untrained reader still finds it sweet or normal (Lauren's ambiguity bar, 9 Dec).
- New: `tools/coverage_report.py` (Lauren, 10 Dec: are all types, races and classes covered
  in proportion?), `tools/ambiguity_report.py`, `tools/fake_model_test.py`,
  `plans/test4_11Dec2026.csv` (one Part 1 post per zone).
- `--one-call` keeps the old step 3 for comparison.

## Why

Lauren read the 29 Nov batch and the reference set she wrote on 30 Nov, and set these rules. v5 puts them into the prompt, the casting and the checks, so the pipeline enforces them instead of relying on the model to remember them.

## 1. Casting (`tools/cast_scenario.py`)

| Before | Now |
|---|---|
| The culture register and the person (race, religion, age, nativity, class) were drawn independently, so a "Mormon" register could land on a Black Evangelical woman. | **Culture first.** The culture is drawn, then the person is drawn from that culture's modal profile in `tools/culture_profiles.csv` (race, religion, nativity fixed to the culture; age and class sampled around a centre). Lauren's rule of 4 Nov. |
| 153 cells; 8 of 9 outputs were "plausible" pairings. | **Canon pairs only** by default (`--all-cells` brings plausible back). |
| No way to build a family. | **`--family Caregiver`**: only the Caregiver's canon players and the two non-predatory types are cast, and every scenario in the batch gets the same surface story from `tools/family_surfaces.json`. Lauren's rule of 30 Nov: scenarios in a family sound alike on the surface and differ in details an expert can spot. |
| Settings balanced across romantic, workplace, friendship. | **Romantic by default.** Workplace and friendship use vocabulary Lauren has not reviewed and have no background prompt. `--setting any` restores the old behaviour. |

The ledger gains four columns: `family`, `casting_mode`, `prompt_version`, `model`. An old ledger is migrated on the first append.

## 2. Prompt (`FIA_Construction_Prompt_v5.md`, replaces v4 as the system prompt)

Only these rules changed:

- Length 280 to 380 words (was 280 to 340). Pending Lauren's confirmation.
- Cultural vocabulary: three to five markers spread through the post, so a reader can tell the community (v4 said one detail). Each becomes a snippet with a `cultural_source`.
- Decide the age, money, status and power gaps before writing; at least one is visible through facts; gaps vary across a family.
- One earlier incident of the same kind, no worse, not introduced with "This isn't the first time".
- She says what she said when she speaks up, not "I told him plainly".
- Closing question: concrete, names the thing she has to decide, under 25 words, no pattern shared across a batch. The v4 examples were being copied ("Should I bring it up again?" in 5 of 7 posts), so they are now listed as what not to write.
- Non-predatory players (Toby, Bailey; formerly 'benign controls') really cost her or look bad, gain nothing at her expense, and do not turn it on her; they may repair or be unable to. Repairs are tagged `Power Information` with reasoning starting "Counter-signal:". No padding with Power Information to reach 17.
- Traits: only the player's **six allowed traits** (the High Traits and Low Traits columns of the Players sheet), not the 14 to 28 "pathological poles" the score threshold produced.
- Trauma: only the player's own pattern (`tools/type_rules.json`).
- **Full tagging**: `red_flags`, `abuse_moves`, `power_imbalances` from FIA's exact name lists (`tools/fia_tags.json`, pulled from Notion on 2 Dec), at most two each, the first two only on the player's behaviour or words. v4's "FIA adds those afterwards" is gone. Lauren's decision of 4 Dec.
- Player names: not Mark again.

## 3. Pipeline (`team1_pipeline.py`)

- Reads v5. Strips the HTML comment at the top of the prompt file before sending.
- Sends the player's six allowed traits and trauma pattern instead of the poles list.
- Sends the three FIA name lists in the user message.
- Sends 30 culture rows (phrase, type, translation) instead of 100 rows with all columns. The user message is about 4,600 words, down from roughly three times that.
- Loads the type's canon metaphors from `2_FIA_Primary_Metaphors_LAKOFF_27Nov2026_v3.csv` into the profile (`player_canon_metaphors`). The file was listed as an input since v3 but never read.
- JSON schema gains `red_flags`, `abuse_moves`, `power_imbalances`, `cultural_source` per snippet, and `prompt_version` and `model` at the top.
- **Validation now fails instead of warning.** A scenario that fails any hard check is sent back to the model with the list of failures, up to two times. If it still fails it is written to `outputs/rejected/` and logged as `rejected` in the ledger, and nothing reaches `outputs/`. Hard checks: trait not in the player's six; trauma not in the player's pattern; Notion name not on the list; more than two of any; traits or abuse moves on a snippet that is not about the player; fewer than three cultural or power snippets; word count; 17 to 24 snippets; more than two quotes; em dash or semicolon; clinical labels; no closing question; opening line without "(34F"; a snippet quote that is not an exact phrase of the post; benign rules.
- `check_form()` and `check_repetition()` stay as warnings.

## 4. Files added

| File | What it is | Who should edit it |
|---|---|---|
| `FIA_Construction_Prompt_v5.md` | the system prompt | Lauren |
| `CHANGES_v5.md` | this note | |
| `tools/type_rules.json` | per type: six allowed traits, trauma pattern, provenance | Lauren (the mapping of sheet names to prompt traits, and the trauma lists marked "confirm") |
| `tools/fia_tags.json` | 167 red flags, 215 abuse moves, 24 power imbalances, exact names | regenerate from Notion when the databases change |
| `tools/culture_profiles.csv` | modal person per culture | Lauren. The values are proposals by Claude, not from a source. |
| `tools/family_surfaces.json` | one surface story per victim type | Lauren |

`tools/poles.json` from the 2 Dec package is not needed; `type_rules.json` replaces it.

## 4a. Her community and his (4 Dec, later)

His register and her community are now drawn separately. His comes from his type (the fit table). If his register is one of the "his" scenes (Red Pill, Black Manosphere, MAGA, Conspiracy, Hustle Culture, Tradwife-Recruiting, Christian Nationalism), she is drawn from the communities listed for it in `tools/culture_profiles.csv` (`her_cultures_if_his`): a manosphere man dating a mainstream liberal woman, a Christian-nationalist man dating a suburban Catholic. Otherwise she shares his community, except one time in four when she is drawn from any community by her type. The model gets `community_vocabulary` for her and `his_community_vocabulary` for him, and is told she does not talk the way his scene talks.

Three "her" communities were added with no vocabulary rows (the model writes them from its own knowledge): Mainstream liberal professional, Mainstream suburban, Latino Catholic / Mexican American. The plan and the ledger carry `his_register`.

## 4c. Zones (Lauren's F-Score) and presentation (4 Dec, later)

Every cast now has a `zone`: Danger Zone, Snare, High consequence, low predation, Mismatch. Lauren's definitions (4 Dec):

- **Snare** (she first called it the Risk Zone): the setup for later abuse, nothing used against her yet. Love bombing, big gifts, texting all day, taking over tasks she can do, promising a future, giving her a phone, making her need him. The 17 abuse techniques that count as snare moves (Feeding the Weeds included: flattering her into a bad move feels like support and costs her later) are listed under `snare_moves` in `tools/fia_tags.json`; they are all exact Notion names.
- **Danger Zone**: something is already being used against her. Any abuse technique that is not a snare move puts the post here, however small: a neg, a backhanded compliment, a logical fallacy, moving the goalposts, a rule, a punishment. The move is what tells abuse from a setup.
- **High consequence, low predation**: it hurt or cost her, he gains nothing and does not turn it on her (Toby, Bailey, Ainsley in the grip of it, Drew).
- **Mismatch**: he is just not that interested.

The type limits the zones (`allowed_zones` in `tools/type_rules.json`): Devin, Marley, Morgan and Corey are always Danger or Snare; Ainsley can be any of the four; Toby and Bailey as controls are High consequence or Mismatch. The zone picks the phase of the vocabulary lines (Snare draws the opening-phase lines), adds a block to the prompt saying what the post must and must not contain, which moves are snare moves, and what the honest one-year prediction is. The validator rejects a Snare post that carries any non-snare move, a Danger Zone post whose only tagged moves are snare moves, and any abuse move or trauma tag in the two low-predation zones. The zone is written into the output file for the key.

`presentation` (none, autistic, ADHD) is separate from type and zone and can be attached to any cast: an autistic Corey is still Corey.

## 4d. Matched pairs (4 Dec, later; superseded by 4e)

Lauren's test needs danger and non-danger that do not sound different on the surface. `plans/plan_pairs_4Dec2026.csv` holds 12 pairs (24 rows): within a pair, the woman, her community, the surface story and the man as he appears are identical; only the player type and the zone change (Backhanded Blake in the Danger Zone against Blunt Bailey in High consequence at the same dinner; the same Menacing Marley in Snare and in Danger; Storytelling Sam before and after her money is in the plan). 9 Danger, 6 Snare, 5 High consequence, 4 Mismatch. `lauren_note` says in one line what each twin is. Run it with `--casts plans/plan_pairs_4Dec2026.csv`.

`tools/cast_pairs.py` casts a whole set this way: `python -X utf8 tools/cast_pairs.py --pairs 4 --seed 11 --out plans/plan_full_4Dec2026.csv` gives 72 scenes (36 pairs, 4 per victim type, all nine types). Each family of four pairs has one of each kind: a non-predatory player in the same scene, the same man in two zones, another man on the other side, another man on the danger side. Cross-community pairs are limited to the ones Lauren defined (a man from a 'his' scene with a woman from one of its listed communities). `plans/plan_full_4Dec2026.md` is the same list written out for review.

## 4b. Input documents checked against Drive and Notion (4 Dec, afternoon)

| Input | Repo had | Latest found | Action |
|---|---|---|---|
| Player trait sheet | `Player Typologies ... May 2026` CSV | Google Sheet `FIA_Player_Typologies_and_Dimensions_19Nov2026` (modified 19 Nov) | replaced by `FIA_Player_Typologies_and_Dimensions_19Nov2026.csv`; May file kept as `archive_Player_Typologies_May2026.csv`; the six allowed traits per type now come from it |
| Player type descriptions | not in the pipeline at all | Google Sheet `FIA_17_Player_Types_Summary` (Lauren's plain descriptions, modified 4 Nov) | added as `FIA_17_Player_Types_Summary_4Nov2026.csv`; the model now gets the type's plain description and "how to tell them apart" |
| Vocabulary | `1_FIA_Vocabulary_PLAYER_AND_VICTIM_27Nov2026.csv` | Sheet `..._FIXED_27Nov2026` | repo copy already carries the FIXED edits (same 2,437 rows, "Primary Psychopath" naming); no change |
| Primary Metaphors | `..._27Nov2026_v3.csv` | Drive has v2 (19 Nov) only; v3 is newer | no change; now actually loaded |
| Victim Type Principles | absent | Sheet `FIA_Victim_Type_Principles_26Nov2026` (166 rows, 12 approved, rest draft) | added as `5_FIA_Victim_Type_Principles_26Nov2026.csv`; her voice principles, strengths and blind spots go to the model, status kept |
| Demographic base rates | three CSV tabs | Sheet modified 29 Nov; base-rate rows identical | no change |
| Cultural vocabulary `snippets.csv` | 2,130 rows, 21 cultures | nothing newer found in Drive | no change |
| Red flags / abuse moves | `tools/fia_tags.json` (167 / 215) | Notion databases, re-read 4 Dec | names match (spot-checked both ends of each list); validator now ignores stray whitespace |

## 5. Not changed

- `tools/background.py` and `4_background_prompt_v3.md`. Background prompt v4 (twelve sections) waits for Lauren's decision on what a background may contain. Until then do not generate backgrounds for new scenarios.
- Workplace and friendship transposed vocabulary. Still there, not reviewed, not used by default.

## 6. Run

```bash
# 1. no API cost: cast a Caregiver family and look at the assembled prompts
python -X utf8 team1_pipeline.py --n 3 --seed 7 --family Caregiver --dry-run
#    -> profiles/usermsg_S2-0xx.txt. Read one. The allowed traits, trauma pattern,
#       surface story and culture should all fit together.

# 2. first real test: three scenarios, then read them as a person before anything else
python -X utf8 team1_pipeline.py --n 3 --seed 7 --family Caregiver

# families to produce, one batch each:
#   --family Caregiver   --family Peacemaker   --family Dreamer   --family Explorer   --family Traditionalist
```

Expect more rejections than before on the first batch; that is the validator doing its job. Look in `outputs/rejected/*.json` at the `failures` list before changing anything. If the same failure repeats across casts, it is a prompt problem, not a model problem: tell Lauren which line.

Set `OPENAI_GENERATOR_MODEL` in `.env`; the model name is now recorded in the ledger and in each output file.


## 4e. The test set: list first, pairs later (4 Dec, late morning)

Lauren decided the posts are written first and the test pairs chosen afterwards by reading them. `tools/make_list.py` replaces the pair caster (now in `plans/archive/`). It gives eight posts per victim type, two per zone, and matches the couples to US figures: her race (2020 Census), the couple's race by Pew's intermarriage rates by sex, her class (Gallup 2024), the couple's class gap (NCFMR 2022, education as the nearest measure), and birthplace (NCFMR 2022). The steps are in the README under "The test set: three steps". `--seed 21` reproduces `plans/list_4Dec2026.csv` exactly.


## 4f. No "benign control" (4 Dec)

Lauren: Toby and Bailey are not harmless; they can have serious consequences and be hard to deal with. The label `benign-control` said otherwise, and it was in the prompt the model reads. It is now `non-predatory` in the casting grid, the plan, the code and the prompt, and the prompt lets their cost be large and lets them fail to repair it. The old value is still accepted when reading older plans.

Later the same morning Lauren put it more precisely: there is no "benign control" at all. A post with no predation belongs in the High consequence, low predation quadrant (or Mismatch), like life with a partner who is depressed or has bipolar disorder: serious consequences, very hard, but a different thing from predation or grooming. So the zone, not the man's type, now decides whether a post is low-predation, in the prompt, the validator and the choice of her vocabulary. The `relation` column is gone from the plan CSV; the casting grid keeps its internal label only to know which men may be cast for which women.

## 4g. Lesbian, bisexual and trans women (4 Dec)

Lauren: a share of the posts should be lesbian or trans. `tools/make_list.py` now sets these as whole posts from her own sampling frame (Gallup 2024: lesbian 1.4%, bisexual 5.2%, transgender 1.3% of adults), so 72 posts give 1 lesbian, 4 bisexual and 1 trans woman. A lesbian's partner is a woman (new plan column `partner_gender`), and the prompt is told to write the player as a woman; bisexual women's partners are men (about nine in ten partnered bisexuals are in opposite-sex relationships, Pew 2019). A trans woman's being trans is part of her life, not the subject of the post. Where these women are placed (`LGBT_OPEN` in make_list.py) is Claude's judgment of where it is plausible, for Lauren to check.


## 4h. After the first two outside reviews (4 Dec)

Two LLM reviews of the list found real faults, now fixed: (1) her class was handed out in list order, so all eight Rebel women were lower class and seven Leader women working class; class is now assigned in random order, and his class follows the NCFMR figures (same 54%; when different, she is higher two times in three). (2) The "how_it_shows" lines were written per group of communities with one community's details (a kugel line in Mormon and Muslim households, the commodore's dinner outside Old Money) and described the type's worst move whatever the zone. They are no longer in the plan or the prompt; his community vocabulary carries his world. The fix keeps every other draw, so the reviewers' line numbers still match.


## 4i. Power gaps (4 Dec)

Lauren: the test needs a good number of couples with a large power gap (age, class, race, birthplace). `place_gaps()` in `tools/make_list.py` gives about a third of the couples (24 of 72) one or two large gaps: he is about 20 or 30 years older, two or more classes above her, she is an immigrant and he US-born, or she is a woman of colour and he is white. This is a deliberate oversample. The gaps are spread evenly over the four zones (6 each) and over the victim types, so a gap never tells the reader the zone. New plan column `power_gap`; the prompt says the gap must matter in every zone, that in the Danger Zone he uses it, that in a Snare the love bombing works through it (gifts she cannot return, help with money or papers, a world she enters only through him), and that in the low-predation zones it costs her without being used.
Later the same day Lauren added that a good number should carry more than two gaps, since stacked gaps are an early sign of abuse dynamics. In each zone a third of the gap couples now get three or four gaps, a third two, a third one: 8 couples with 3 or 4 gaps (2 per zone), 8 with 2, 8 with 1.
Then Lauren narrowed it: stacked gaps test well only on a coercive controller, who is the one who works the gap; on Alex or Bailey they test nothing. Three or more gaps now go only to Devin, Marley, Morgan and Corey (Corey last), in the Danger Zone and Snare. The other 16 gap couples (one or two gaps) stay spread over all four zones, 4 each, so a single gap never gives the zone away.


## 4j. After Team 3's six-post test run (6 Dec)

Sneha's report on the test run (3 passed, 3 rejected) found real problems; all fixed:

- **Need labels.** The prompt lists needs as "Connection — empathy & mutual understanding" and the model sometimes copied the whole line, which the checker refused. Labels are now trimmed to the name before the checks run.
- **A wrong Snare rule.** The checker refused the trauma tag "Coercive Control" in a Snare. But `possible_trauma` is what the relationship could become, and a Snare is the setup for exactly that. The rule is gone. A Snare still may not carry an abuse move that is already used against her (S3-067's moves were all snare moves; it now passes).
- **Length.** Every rewrite started from scratch, so the model wrote another long post each time. A rewrite now gets its own draft back with the failed checks and is told to cut, not start over. The separate word-count loop is off (it spent two extra calls per post). The prompt asks for 300–360 words; the check allows 280–400.
- **Every post was "six or seven weeks" in.** The prompt's only example said "six weeks". Each line of the list now has `how_long` (from three weeks to a nineteen-year marriage; Snare posts are early; never longer than her age allows), and the prompt uses it.
- **Closing questions** were nearly all "Do I bring him to…", copying the prompt's examples. The examples now point to money, a person she has to answer, or an action, and say not to default to bringing him to an event.
- **Rate limits.** The wait now doubles (1, 2, 4, 8 minutes) and the log shows OpenAI's message. If the account is out of credit (`insufficient_quota`), the run stops with a plain message instead of waiting.
- **Speed.** The list is split into four parts so four people can run it at once.

Re-checked offline against the six posts Team 3 sent: S3-007, S3-038, S3-069 and S3-067 now pass; S3-026 (one red-flag tag on a sentence about her) and S3-034 (too long, 26 snippets) still fail on real issues, which the new rewrite step is built to fix.

## 4k. Readability (6 Dec, evening)

Lauren found the test posts hard to read and follow. Causes: too many named people, errands told in detail, community words left unexplained (the prompt even said "she never explains it"), and several threads. The prompt now requires: both jobs in the opening lines (the jobs are how a reader places class); every community word explained in passing the first time, at most three such words; the player and at most one other person named; one main event, logistics in one short sentence at most, and the closing question coming out of the main event. The snippet range (17–24) is unchanged.

## 4l. Mormon race weights corrected (6 Dec)

The Mormon row of `tools/culture_profiles.csv` gave 95% white and 5% Hispanic. Pew's Religious Landscape Study 2023-24 gives Latter-day Saint adults as 72% white, 12% Hispanic, 6% Black, 1% Asian and 7% other or multiracial; the row now uses those figures. `plans/list_4Dec2026.csv` was made before this change and is kept as it is, because it was already being run; `make_list.py --seed 21` will no longer reproduce it exactly.


## 4m. Consistency check (6 Dec)

Lauren spotted a plot hole in S3-007: the bakery had closed, and then she "handled" the pickup anyway. Nothing in the pipeline reads the story for sense. `tools/check_consistency.py` sends each finished post, with the cast facts, to a separate model call that only lists things that cannot all be true; it writes `outputs/consistency_report.md`. It is a report for a human, not an automatic rejection. The output JSON's `cast` block now also carries `how_long`, `power_gap`, `partner_gender` and his age, race, class, birthplace and community, so the check (and the answer key) can see the whole cast.

## 4n. Fewer random facts (6 Dec, late)

Lauren: the posts should make sense without random facts or unexplained jargon. The prompt now asks for two or three community markers instead of three to five; says every fact must earn its place (no job titles, brands, street names or side characters added for colour); says the story must hold together (nothing an earlier sentence made impossible; days, times and "how long ago" agree); and its final checklist asks the model to read the post once as a stranger. The model now receives 12 rows of community vocabulary instead of 30, described as a menu, not a checklist.
Lauren added: if the two are Mormon (or any faith or community that shapes the story), the post says so plainly in the opening lines; the reader should not have to guess it from clues. But his scene, if it is one men do not advertise (Red Pill, manosphere, conspiracy, hustle culture, Christian nationalism), is never named: it shows only in his words and what he does, so someone in the know would recognise it and an ordinary reader sees a man with strong opinions.

Lauren, on explaining community words: explain what a thing is, never what it signals. "Jack and Jill, a club my mom put us in as kids", not "which is for well-off Black families". The class, status or scene the word carries is what the reader is tested on, so the explanation must not give it away. Same for his phrases.


## 4o. No control in the low-predation zones (6 Dec)

Lauren: in S3-038 Blunt Bailey answered for her at church, she asked him not to, and he did it again at her parents' table. Speaking for her and repeating something after being asked to stop are control, not bluntness. The prompt's "earlier incident of the same kind" rule produced this. Now, in High consequence and Mismatch posts, the earlier incident is one she had not yet named to him, or a different slip; he never repeats something she has asked him to stop, and he never speaks or decides for her or overrides her choice. The two zones' `post_must_not` in `tools/type_rules.json` say the same, and the prompt's low-predation section says what bluntness and chaos look like instead.


Lauren, on S3-038: Jacob is openly disrespectful and dominant, and repeats it; that is a Danger Zone man, not Blunt Bailey. An autistic partner may be rigid about his own routine, which is different from ranking himself above her. The prompt and the zone rules now say so. The post passed every check, so `tools/check_consistency.py` now also reads each post **blind** (it is not told the intended zone or type) and says which zone it reads as; a disagreement is flagged in the report for a human.


## 4p. No player in a Mismatch (6 Dec)

Lauren: players play games; a Mismatch is a man who is simply not that into her, so a Mismatch post names no player. The list keeps a type on each Mismatch row (it shaped who he is: age, class, community), but the prompt does not tell the model the type, gives it none of the type's vocabulary or metaphors, and describes instead a man who may be warm and then distant but is honest, lowers her hopes and never uses them. Trait tags on him are free (no type's six). The output and answer key say `player_type: "No player (Mismatch)"`, with the internal type kept as `cast_type_internal`. The zone picture and the readable list say the same.


Lauren, on Avoidant Alex: he belongs in the Danger Zone too, because the hot-and-cold cycle does a lot of damage and builds strong trauma bonds. `allowed_zones` for Alex is now Danger Zone, Snare (and Mismatch, used only internally, since a Mismatch post names no player). His trauma pattern gains Obsessive Attachment / Enmeshment (the trauma bond). The current list is unchanged; new lists can cast Alex in the Danger Zone.


## 4q. Every player type can be in the Danger Zone (6 Dec)

Lauren: most player types can be in the Danger Zone, each in its own way. All 15 player types now allow the Danger Zone (Dependent Drew and Charming Charlie were the last ones out). The Danger Zone rule says the harm must come through the type's own mechanism, not a generic controlling man. Tornado Toby and Blunt Bailey stay non-predatory by definition: if an autistic or ADHD man is predatory, he is cast as the type whose game he plays, with the presentation field set to autistic or ADHD (`presentation_rule` in `tools/type_rules.json`). The current list is unchanged.


## 4r. Zones per type, Lauren's final word for this round (6 Dec)

Tornado Toby and Blunt Bailey: High consequence, low predation only (never Danger, never Mismatch). No player type is in Mismatch (a Mismatch has no player; `make_list.py` uses any type only to shape who he is, and it is never shown). Every other type: Danger Zone and Snare. Needy Noel and Adrenaline Ainsley are not in High consequence (Lauren: we do not know they are low predation). Avery, Blake, Drew and Parker still have High consequence, pending Lauren. The zone picture no longer lists types.

## 4s. Gender-neutral language for the player (6 Dec)

Lauren: the couple is not necessarily a man and a woman; the narrator is always a woman. The original prompt called the other person "the player" on purpose, and the rules added in v5 had slipped into "he". Everything the model reads now says "the player" or "they" for the other person and "she" for the narrator: the prompt rules added in v5, the per-post message (zone, no-player, power gap and community lines), the zone definitions and presentations in `tools/type_rules.json`, the surface stories in `tools/family_surfaces.json` and in the plan files, and the power-gap notes. Example sentences written in the narrator's voice ("I don't know him that well yet") keep "him", as the original prompt allows. The zone picture, the consistency check, the review prompt and the readable list follow the same rule (the list now says "Partner: ... (a man, ...)" or "(a woman, ...)"). In the plan files only wording changed; no couple, zone or gap changed.

## 4t. Surface stories describe the situation only (6 Dec)

The surface stories in `tools/family_surfaces.json` are shared by every zone, but five of them named a predatory move ("moved the goalposts and framed it as for her own good", "takes her side and then uses it to separate her from them", "asserts a rule", "treats her reasoning as a problem to be managed", "undercuts it and calls it help"), so a High consequence or Mismatch post was told one thing by its zone and the opposite by its story. Explorer, Traditionalist, Achiever, Intellectual, Leader and Rebel now describe only the situation; the prompt says the zone decides what the player does in it. The plan files carry the new wording; no couple, zone or gap changed.

## 4u. Consistency checker: Snare moves by name, retry on garbled answers (9 Dec)

Part 1 (18 posts): the blind checker read all four Snare posts as Danger Zone, because its Danger definition listed "speaking or deciding for her" and its Snare definition was a short paraphrase. The checker now gets the 17 Snare moves by name from `tools/fia_tags.json` and is told they are Snare even when the partner takes over, decides or speaks ahead of her. Danger is a put-down or neg, a fallacy, a rule, a punishment, open disrespect, dismissing or overriding her when she objects, or repeating what she asked them to stop. The checker also asks again (up to 3 times) when its answer cannot be read, names no known zone, or contains garbled characters, as happened once for S3-021.

## 4v. Ainsley in all three player zones; what each type leaves her feeling (9 Dec)

Lauren, 9 Dec: Adrenaline Ainsley is always high consequence (addictive, impulsive personality, low follow-through) and can be either non-predatory or highly predatory and dysregulated. Ainsley's allowed zones are now Danger Zone, Snare and High consequence, low predation, and the type description says so. In the low-predation zone, and in the checker, repeating something after she objected is Danger only when the act is controlling or disrespectful; a lapse driven by addiction, impulsivity or poor follow-through that the player owns is allowed there (S3-053 is this case). New `effect_on_her` field, shown in the prompt under the type description: Backhanded Blake, cognitive dissonance; Arrogant Avery, feelings of inadequacy; Needy Noel, feeling suffocated; Dependent Drew, frustration. Which types besides Toby, Bailey and Ainsley may fill the low-predation zone is still open; the zone table is otherwise unchanged.

## 4w. Gambling the rent is high predation (9 Dec)

Lauren, 9 Dec: gambling the rent money is high predation. S3-053 (Part 1) did exactly that while labelled High consequence, low predation, so it is set aside and rerun from `plans/rerun_9Dec2026.csv`. The Ainsley description now separates the two versions: non-predatory, the cost lands on Ainsley's own money, time and promises and Ainsley owns it; predatory, the addiction takes from her (her money or shared money such as rent, hiding it, guilt and blame to keep her covering). The low-predation zone rule and the checker say the same.

## 4x. Back to early stage (9 Dec)

Lauren, 9 Dec: the point of the set is early-stage posts, and Part 1 had lost it. Of the 18 posts, 9 were married, engaged, living together or two years in (the 6 Dec change had added long marriages to stop every post saying "seven weeks"), and all five Danger posts carried 14 to 23 abuse-move tags, a catalogue of abuse rather than a first sign.

- `tools/make_list.py`: every couple has been together two weeks to six months (nine lengths). The plan files carry the new lengths; no couple, zone or gap changed.
- Prompt, top: every post is early stage; not married, engaged or living together; each thing the player does has an innocent reading; in the Danger Zone the first one or two moves have just happened. The opening example no longer shows a marriage.
- Danger Zone rule: one or two abuse moves, early and small; the validator allows at most 3 abuse-move tags and 6 Behavioral Red Flags.
- Power gap: shown through ages, jobs and what happens, never stated as a fact ("the house and minivan are in his name").
- Closing question: comes out of the main event, about the player or the relationship; money or a person she has to answer only when that is what the post is about.

Part 1 should be run again in full with this version.

## 4y. Danger means early and subtle: a neg, a fallacy (9 Dec)

Lauren, 9 Dec: Danger Zone posts are early and subtle, like a neg or a logical fallacy; the point of the set. The zone rule had widened her examples to "a punishment, a rule, money or a friend taken", and Part 1's Danger posts used surveillance, isolation, economic abuse and threats.

- `tools/fia_tags.json`: new `early_danger_moves`, 42 exact abuse-move names of that kind (logical fallacies, false choices, backhanded compliments, insults hidden as jokes, moving the goalposts, guilt-tripping, twisting what she said and the like). Drafted by Claude from Lauren's examples; edit freely.
- Danger Zone rule: one or two of those moves, each with an innocent reading; threats, punishment, monitoring, cutting her off, taking her money, insults and rules about her clothes or work are later-stage and not in this set (`early_only`). The validator rejects any other abuse move in a Danger post; all five Part 1 Danger posts would now be rejected.
- Consistency checker: Danger is described the same way, and every post is also read for "late stage or obvious" (married, engaged, living together, over a year, or already clear abuse); a yes is listed as a problem for a human look.

## 4z. The lightest form of each move (9 Dec)

Lauren, 9 Dec: "really light versions of things which do not sound like abuse", e.g. comparisons that favour the narrator, boundary pushing like showing up at her work with flowers, which still feels complimentary. The prompt now says every move appears in its lightest form, with five examples of the register (marked not to copy), and that nothing in a post is sexual coercion, a threat, an insult, monitoring, punishment or isolation. The Danger Zone meaning and the checker say the same; the checker's "late stage or obvious" flag now fires on anything that already sounds like abuse rather than a nice gesture.

## 4aa. Mostly grooming; the Burned Haystack bar (9 Dec)

Lauren, 9 Dec: "The whole set should mostly be grooming behaviors! These are worthless if they are not ambiguous." And: experienced women on Burned Haystack Dating Forum could tell, but a woman eager to be chosen would think it is okay.

- `tools/make_list.py`: new `snare_majority()`. Half the posts are Snare: 36 Snare, 12 Danger Zone, 12 High consequence low predation, 12 Mismatch. In each victim type two posts move to Snare from two different zones; Toby and Bailey never move; a Mismatch row's internal type becomes the Snare player. Applied to the frozen list (18 posts moved: S3-001, S3-005, S3-006, S3-009, S3-015, S3-016, S3-021, S3-023, S3-025, S3-029, S3-033, S3-045, S3-047, S3-049, S3-055, S3-061, S3-063, S3-065); couples, gaps and lengths unchanged. Each part now has 7 to 11 Snare posts.
- Prompt: the "How ambiguous" paragraph states the Burned Haystack bar and that most posts are grooming.
- Ceilings: Snare at most 5 Behavioral Red Flags and 6 move tags; Danger at most 4 Behavioral Red Flags and 3 abuse-move tags.
- Checker: the "late stage or obvious" question uses the same bar.
