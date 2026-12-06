# FIA Scenario Generation Pipeline

Generates scenario JSON for the FIA project. The pipeline is **combination-driven**: nothing is seeded by a source story. Each run samples a cast — player type, victim type, setting, cultural register, and a demographically realistic person — writes a scenario from it, and records the combination in a ledger.

Three settings are supported: **romantic, workplace and friendship.**

Current construction prompt: **v5** (`FIA_Construction_Prompt_v5.md`, 4 Dec 2026). What changed from v4, and why, is in `CHANGES_v5.md`. Read that first.

---

## Requirements

- Python 3.10+
- A virtual environment in `.venv/`
- A `.env` file in the project root containing `OPENAI_API_KEY`

## Install

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt   # Windows
# source .venv/bin/activate && pip install -r requirements.txt   # macOS/Linux
```

## Configure

Copy `.env.example` to `.env` and add your key. `.env` is gitignored.

```env
OPENAI_API_KEY=sk-...
OPENAI_GENERATOR_MODEL=gpt-5.5
```

The model override is optional but recommended. Note that reasoning models (gpt-5.5 and later) **reject an explicit `temperature`** and spend completion budget on reasoning before emitting any text. Both are handled: `create_completion()` retries once without temperature and remembers the answer for the rest of the run, and `max_completion_tokens` is set to 16384 so the budget is not exhausted before the JSON arrives.

## The test set: three steps (4 Dec 2026)

![The four zones](docs/zones.png)

Across: how much it costs the woman writing the post. Up: how much predation there is. The picture is drawn from `tools/type_rules.json` by `tools/draw_zones.py`; rerun it if the zone table changes.

This is how the 72-post test set is made. Running the same commands gives the same list.

**1. Make the list** (no API key needed, costs nothing)

```bash
.venv/Scripts/python -X utf8 tools/make_list.py --seed 21 --out plans/list_4Dec2026.csv --md plans/list_4Dec2026.md
```

Eight posts per victim type, two in each zone (Danger Zone, Snare, High consequence low predation, Mismatch). Her race and class follow US population figures, the couple's race follows Pew's intermarriage rates by sex, and birthplace follows the NCFMR newlywed figures; the sources are in the comments at the top of `tools/make_list.py` and in the table at the top of the `.md` file. With `--seed 21` the output is identical to the committed `plans/list_4Dec2026.csv`; check with `git diff plans/` after running.

To make a **new** list under the same rules, change the seed and the file names, for example `--seed 22 --out plans/list_seed22.csv --md plans/list_seed22.md`. Every seed gives a different set of couples with the same zone balance and the same population targets. `--per-zone 3` gives 12 posts per victim type (108 in all) instead of 8.

**2. Review the list** (Lauren, and outside LLMs with the prompt in `plans/review_prompt.md`). `plans/list_4Dec2026.md` is the same list as plain sentences, with the questions for reviewers. Corrections go into the CSV: change a cell, or delete a row. To limit the run to rows that passed review, put `yes` in the `approved` column of those rows; if no row says `yes`, every row is used.

**Test run first.** Before the full list, run the six posts in `plans/test6_4Dec2026.csv` (one or more in each zone, including a stacked power gap, the lesbian couple and the trans woman) and send the six output files and anything in `outputs/rejected/` to Lauren:

```bash
.venv/Scripts/python team1_pipeline.py --casts plans/test6_4Dec2026.csv --dry-run
.venv/Scripts/python team1_pipeline.py --casts plans/test6_4Dec2026.csv
```

**Running the full list on several machines.** `plans/list_4Dec2026_part1.csv` to `part4.csv` split the 72 posts into four sets of 18, each with every zone and every victim type. Each person runs one part with their own key, then everyone sends their `outputs/` and `outputs/rejected/` files:

```bash
.venv/Scripts/python team1_pipeline.py --casts plans/list_4Dec2026_part1.csv
```

**Consistency check after writing.** The pipeline's checks are about form. To have a separate model read each finished post for things that cannot all be true (a shop that had closed is then used, a timeline that does not add up, a job or age that changes, details that contradict the cast), run:

```bash
.venv/Scripts/python tools/check_consistency.py
```

It reads every `outputs/*_final.json` and writes `outputs/consistency_report.md`. A post listed there needs a human look.

**3. Write the posts**

```bash
.venv/Scripts/python team1_pipeline.py --casts plans/list_4Dec2026.csv --dry-run   # check the prompts first
.venv/Scripts/python team1_pipeline.py --casts plans/list_4Dec2026.csv
```

The list (who she is, who he is, the zone) is fixed by step 1. The posts themselves come out different on every run, because the model writes them fresh; that is expected. Posts that fail the checks are regenerated up to twice and then saved to `outputs/rejected/`.

Test pairs (two posts that look alike on the surface but sit in different zones) are chosen after step 3, by reading the posts. They are not built into the list.

## Check before you spend tokens

```bash
.venv/Scripts/python preflight.py
```

Confirms the key works and that the model name actually exists on your account, using one minimal request. A wrong model name costs a few tokens here instead of a whole failed batch.

## Run

```bash
.venv/Scripts/python team1_pipeline.py --n 3 --seed 7 --family Caregiver
```

| Flag | Meaning |
|---|---|
| `--n` | How many scenarios to generate (default 6) |
| `--seed` | RNG seed, recorded in the ledger so any run is reproducible |
| `--family` | v5: one victim type; casts only her canon players and the non-predatory types (Toby, Bailey), all sharing one surface story |
| `--setting` | `romantic` (default), `workplace`, `friendship` or `any` |
| `--all-cells` | v5: allow "plausible" pairings again (default is canon pairs only) |
| `--no-culture-first` | v5: draw the person independently of the culture (old behaviour) |
| `--exclude-benign` | Never cast the non-predatory types (Toby, Bailey) |
| `--dry-run` | Cast and assemble prompts, make **no** API calls. Works with no dependencies installed. |

A scenario that fails the hard checks is regenerated up to twice with the failure list, then written to `outputs/rejected/` and never to `outputs/`.

Each scenario costs roughly 30,000 input tokens, plus up to 16,384 output tokens per attempt. The word-count loop can make up to three attempts, so budget for that.

---

## How a scenario is built

1. **Cast** (`tools/cast_scenario.py`) — picks a setting, then a player × victim cell from the casting grid, then a cultural register, then samples a person from US base rates. Coverage-driven: every axis carries a harmonic penalty for combinations already in the ledger, so the corpus spreads instead of clustering.
2. **Vocabulary** — draws 12 player lines and 6 victim lines for that exact cast, excluding anything used in the last 25 scenarios. This is the fix for the measured repetition problem (see below).
3. **Profile** (`build_linguistic_profile`) — assembles only those lines into `manipulation_vocabulary`, `victim_voice` and `community_vocabulary`, and saves it to `profiles/`.
4. **Poles** (`get_pathological_poles`) — the player type's trait extremes, emitted in the exact tag form the prompt requires (`Charm-high`, not `Charm: High`).
5. **Generate** — v4 system prompt plus the assembled user message, one `chat.completions` call with `response_format: json_schema`.
6. **Validate** — word count, controlled vocabularies, AI-tell/repetition scan, and the v4 form check.
7. **Ledger** — the cast is appended to `tools/ledger.csv` *after* success, so the ledger records what exists on disk rather than what was attempted.

---

## Input files

Read from the project root. **Client files are never edited** — anything we wrote lives in a separate file, keyed so the two can't be confused.

| File | Purpose |
|---|---|
| `1_FIA_Vocabulary_PLAYER_AND_VICTIM_27Nov2026.csv` | 2,035 player + 402 victim lines, with `tell_mechanism`, `signal_strength`, `phase`, `victim_cluster` |
| `2_FIA_Primary_Metaphors_LAKOFF_27Nov2026_v3.csv` | Canon metaphors per player and victim type |
| `3_FIA_Victim_Types_REFERENCE_27Nov2026.csv` | The 9 victim types: register, strengths, blind spots |
| `4_background_prompt_v3.md` | The background-file prompt |
| `snippets.csv` | Community phrases for 21 cultural registers |
| `FIA_Player_Typologies_and_Dimensions_19Nov2026.csv` | 0–10 trait scores, High Traits and Low Traits per player type (replaces the May 2026 file, kept as `archive_...`) |
| `FIA_17_Player_Types_Summary_4Nov2026.csv` | v5: Lauren's plain description and "how to tell them apart" per type |
| `5_FIA_Victim_Type_Principles_26Nov2026.csv` | v5: her voice principles, strengths and blind spots per victim type (mostly draft) |
| `ChatBoy — Demographic Sampling Frame … - Base rates (US adults).csv` | Draw weights for the demographic sampler |
| `FIA_Construction_Prompt_v5.md` | The system prompt (v4 kept for comparison) |
| `tools/type_rules.json` | v5: per player type, the six allowed traits and the trauma pattern |
| `tools/fia_tags.json` | v5: FIA's exact red flag, abuse move and power imbalance names |
| `tools/culture_profiles.csv` | v5: the modal person per culture (proposed values, for Lauren to check) |
| `tools/family_surfaces.json` | v5: one surface story per victim type |
| `tools/transposed_*.csv` | **Ours.** Workplace and friendship vocabulary, 408 player + 108 victim lines |

## Output

- `outputs/S2-XXX_final.json` — one file per scenario, static filename (reruns overwrite)
- `outputs_v4/S2-XXX_final.json` — v4 replays of the same casts, for prompt comparison
- `backgrounds/S2-XXX.md` — the background file given to the respondent
- `keys/S2-XXX.background_key.txt` — **the scorer key. Must never reach a respondent.**
- `tools/ledger.csv` — one row per scenario: the full cast, the seed, the vocabulary line IDs used, and the output filename
- `profiles/profile_*.json` — the linguistic profile sent to the generator, saved as an artifact

---

## Supporting tools

```bash
# casting and sampling
.venv/Scripts/python tools/build_casting_grid.py            # regenerate the 153-cell player x victim grid
.venv/Scripts/python tools/cast_scenario.py --coverage      # which pairs still have no scenario
.venv/Scripts/python tools/demographic_sampler.py --n 200 --check
.venv/Scripts/python tools/demographic_sampler.py --provenance

# background files
python -X utf8 tools/background.py --scenario S2-003
python -X utf8 tools/background.py --scenario S2-003 --build-only

# quality and comparison
python -X utf8 dedup_check.py --outputs-dir outputs         # n-gram repetition check
python -X utf8 tools/replay_cast.py --all                   # regenerate recorded casts under the current prompt
python -X utf8 tools/compare_prompts.py                     # v3 vs v4 on identical casts
python -X utf8 tools/compare_prompts.py --text S2-004       # both versions of one scenario, side by side
```

`--provenance` lists every number the sampler uses that is **not** from the client's base-rates sheet — these need sign-off rather than silent acceptance.

`--coverage` reports which player×victim pairs still have no scenario, and how the batch is distributed across settings, players, victims and registers.

`replay_cast.py` regenerates an existing scenario from its recorded cast *and its saved profile*, so the player type, victim type, demographics and all eighteen vocabulary lines stay fixed and the prompt is the only variable. It writes to `outputs_v4/` and does **not** touch the ledger.

---

## What changed, and why

### From story-driven to combination-driven

The pipeline used to be seeded by `source_stories.csv`: a story went to a classifier, which inferred demographics, setting and register, and a profile was built from that. That whole path is gone. There is no source story, so there is nothing to classify — demographics, setting and register are now **sampled**, and the classifier stage was deleted. The old inputs, outputs and prompts have been removed from the repository.

### The repetition problem, measured and fixed

`dedup_check.py` found **847 shared phrases across 162 scenarios**, with one closing line appearing in 22% of them. Two causes:

1. The v2 prompt supplied example closings, which were copied verbatim.
2. Every scenario for a given player type received *all* 96–180 of that type's vocabulary lines, in identical CSV order, so the model kept reaching for the same ones.

Both are fixed. v3 derived closings by procedure instead of example, and the caster now samples a small number of lines per scenario with a 25-scenario exclusion window. **Result: zero shared 8-word phrases across the batch**, in both the v3 and v4 corpora.

### Setting portability: why we transposed instead of filtering

The client vocabulary was written with romantic scenarios in mind. A keyword tagging pass claimed 94.5% of lines were setting-portable, but spot-checking showed that was false comfort: the "portable" set was full of romance ("I need a partner who is chill", "your photos"), because romance lives in the *situation*, not in any particular word.

What does travel is `tell_mechanism` — a manager can do target-search, a friend can do us-against-world. So we transposed by mechanism rather than filtering by keyword: **408 player lines and 108 victim lines**, covering all 17 player types and all 9 victim types in both workplace and friendship, each keeping the mechanism and signal strength of the line it came from. They live in `tools/transposed_*.csv`, every row marked `team1 transposition - not yet reviewed by Lauren`.

### Construction prompt v3 → v4

v4 is a client drop-in that addresses feedback that the scenarios read as "unrealistic, very random and very novel-like". The output contract is unchanged — same JSON field names, same flat structure, same UNES/unmet-need/trauma value lists — so no schema or validator change was needed.

What changed in the writing: the scenario is now a forum post that **ends with a question** (v3 explicitly forbade this); **three or four** of the player's moves instead of 6–10; **at most two direct quotes** and no staging; no figurative language; she speaks up and is not a pushover; her blind spot is shown rather than stated; vocabulary is read for understanding and not reused; and the player's trait tags must come from that type's pathological poles.

Measured on 7 pairs generated from **identical casts** (`tools/compare_prompts.py`):

| measure | target | v3 | v4 |
|---|---|---|---|
| direct quotes | max 2 | 5.3 | **1.6** |
| ends on a question | yes | 0/7 | **7/7** |
| staging verbs | 0 | 1.0 | **0.1** |
| figurative constructions | 0 | 0.4 | **0.0** |
| player's moves | 3–4 | 3.1 | 4.0 |
| words | 280–340 | 338 | 347 |
| in word range | | 5/7 | 2/7 |
| 8-word phrases shared | 0 | 0 | 0 |

v4 fixes the register problem and regresses on length — see Known issues.

### Pipeline changes made for v4

Six places where the assembled user message disagreed with the new prompt, all in `build_user_message`:

- Signal-strength counts no longer say "honour that balance"; v4 wants them treated as background.
- The non-predatory branch (formerly `benign-control`) is stated in the user message.
- `mechanism` → `tell_mechanism`, the name v4 and the vocabulary CSV both use.
- "what he says" → "how the player operates"; v4 allows a female player in any setting.
- Poles emit `Charm-high` rather than `Charm: High`, removing a translation step.
- `Goal Persistance` (the Players CSV spelling) is mapped to `Goal Persistence`, which is what both prompts' trait tables use.

Plus `check_form()`, which measures three v4 rules nothing measured before. Baseline on the v3 corpus: all eight scenarios exceeded the two-quote limit (one had eight), none ended on a question, and two broke the snippet ceiling unnoticed.

**Note on the prompt file:** `FIA_Construction_Prompt_v4.md` contains only the prompt body — the client's drop-in file has a "For the team" section after the closing `=====` marker which must **not** be sent to the model.

---

## Known issues

- **Word count overshoots.** v4 averages 347 words against a 280–340 target, and only 2 of 7 land in range. The retry loop fires nearly every time and sometimes makes it worse (one scenario went 343 → 343 → 372). v4's own notes warn that these rewrites are what stiffen the prose, so the fix belongs in the prompt's length instruction, not in more rewriting.
- **Snippet ceiling slips.** Several scenarios return 25–26 snippets against a 17–24 target. Warned, not enforced.
- **Backgrounds are romantic-only.** The "what has not happened" section is the measurement instrument for interviewer contamination, and its negatives are romantic-specific (phone-checking, turning up uninvited). Workplace and friendship need their own DID-NOT-HAPPEN lists before backgrounds can be built for those settings.
- **Backgrounds for non-predatory players are undefined.** Open question for Lauren: what should a background contain when nothing has been coded?
- **Two traits are unreachable.** `Openness` and `Perseverance` appear in the prompt's trait table but have no column in the Players CSV, so they can never be drawn as a pole. One for Lauren.
- **Snippet checking** is named as a precondition in the background spec and has not been done.

## Notes

- `dedup_check.py` prints an emoji; on Windows run it as `python -X utf8 dedup_check.py`.
- Superseded files — the old source-story inputs, the v2 and v3 construction prompts, and the 162-scenario corpus the repetition figures were measured on — are no longer in the repository. `outputs/` still holds the v3 scenarios that `outputs_v4/` is compared against.
- `keys/` holds scorer keys. If this repository is ever made public, that directory must be removed first.
