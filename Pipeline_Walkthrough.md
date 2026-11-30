# Team 1 Scenario Generation Pipeline: Architecture

End-to-end walkthrough of the Team 1 pipeline. It explains how the pipeline samples a cast, assembles a linguistic profile, generates a scenario, and records what it produced so coverage can be measured across a batch.

**The pipeline is combination-driven.** It is not seeded by source stories. An earlier version was — that flow (`source_stories.csv` → classifier → profile → generator) has been removed from the repository and is described nowhere below except to say it is gone.

---

## 1. Core data inputs

| File | Role |
|---|---|
| `1_FIA_Vocabulary_PLAYER_AND_VICTIM_27Nov2026.csv` | 2,437 rows: 2,035 player + 402 victim. Carries `tell_mechanism`, `his_language`, `her_language`, `what_expert_notices`, `signal_strength`, `phase`, `victim_cluster`, `canon_metaphor`, `review_status`. |
| `2_FIA_Primary_Metaphors_LAKOFF_27Nov2026_v3.csv` | Canon metaphors. Use `Proposed Name (Lakoff form)` where `Lakoff Verdict` is not "conceptual metaphor". |
| `3_FIA_Victim_Types_REFERENCE_27Nov2026.csv` | The 9 victim types with register, strengths and blind spots. |
| `snippets.csv` | Community phrases tagged by `culture` — the 21 cultural registers. |
| `Player Typologies and Dimensions …Players.csv` | 0–10 trait scores per player type. |
| `ChatBoy — Demographic Sampling Frame … Base rates (US adults).csv` | Population draw weights. Read at runtime, so a revised sheet flows through without code changes. |
| `tools/transposed_vocabulary*.csv` | **Ours.** 408 workplace/friendship player lines. |
| `tools/transposed_victim_vocabulary.csv` | **Ours.** 108 workplace/friendship victim lines. |

Rows with `canon_metaphor = "NO FIT"` (77) or `review_status` starting `CHECK` (54) are filtered out at load, per the client's letter.

---

## 2. Why the vocabulary is split

The client's vocabulary is **romance-authored throughout**. The romance sits in the situation rather than in keywords — *"your photos"*, *"my person"*, *"stay in with me"* — so it cannot be filtered lexically. A keyword pass classified 94.5% of lines as portable and was wrong about most of them.

What *is* portable is the `tell_mechanism`: `target-search`, `hooked-compliment`, `us-against-world`, `wounded-backstory`. A boss does target-search. A friend does us-against-world. So the workplace and friendship vocabulary is **transposed from the mechanism**, preserving `signal_strength`, rather than salvaged from the romantic lines.

Routing is absolute: romantic scenarios draw from the client's file, workplace and friendship from ours. The ledger records which in `player_vocab_source`.

---

## 3. System architecture

```mermaid
flowchart TD
    A1["Vocabulary CSV (player + victim)"] --> T
    A2["Player Typologies CSV"] --> B
    A3["snippets.csv (21 registers)"] --> B
    A4["Demographic base rates"] --> S
    A5["tools/transposed_*.csv"] --> T

    subgraph "Casting layer (tools/)"
    G["build_casting_grid.py<br/>153 player x victim cells"]
    S["demographic_sampler.py<br/>age-first, conditioned draws"]
    T["cast_scenario.py<br/>coverage-driven selection"]
    G --> T
    S --> T
    L[("ledger.csv")] --> T
    end

    subgraph "Generation"
    B("team1_pipeline.py")
    D["OpenAI chat.completions<br/>json_schema structured output"]
    T -->|"cast + chosen lines"| B
    B -->|"system prompt + profile"| D
    D -->|"scenario + snippets"| B
    end

    B -->|"writes"| E("outputs/S2-XXX_final.json")
    B -->|"appends"| L

    subgraph "Downstream"
    E --> F["Team 3: Scoring"]
    E --> H["Team 2: Notion databases"]
    E --> I["dedup_check.py: repetition QA"]
    end
```

The casting layer is deliberately separate from generation. It makes every selection decision inspectable and reproducible before a single token is spent, and `--dry-run` exercises the whole of it with no API calls and no dependencies installed.

---

## 4. Execution flow

### Step 0: Cast (`tools/cast_scenario.py`)

Selection order matters — **setting first**, because it constrains which players can be cast at all.

1. **Setting** — romantic / workplace / friendship, balanced across the batch.
2. **Cell** — a player×victim pair from the casting grid, weighted `canon` 1.0, `plausible` 0.15, `benign-control` 0.25, then down-weighted by how often that cell, that player and that victim have already been used. Players without transposed vocabulary for the chosen setting score 0 and cannot be cast there.
3. **Register** — one of the 21, drawn evenly with a coverage penalty.
4. **Person** — see Step 0b.
5. **Lines** — 12 player lines at the target signal mix (7 cover / 4 faint leak / 1 clear leak) and 6 victim lines balanced across strengths and blind spots, excluding anything used in the last 25 scenarios.

Benign-control scenarios draw **victim strengths only**. Her blind-spot lines presuppose a manipulator, and there isn't one.

### Step 0b: The person (`tools/demographic_sampler.py`)

Draw weights come from the client's base-rates sheet at runtime. Age is drawn **first** because orientation conditions on it.

Known problems in the sheet are each handled explicitly rather than papered over:

- the indented `↳` orientation rows are **subsets** of the 9.3% LGBTQ+ figure, not peers, so they are excluded from the main draw
- Transgender is gender identity, not orientation, so it is drawn as its own axis
- the four listed races sum to 94.1%; the remainder becomes an explicit `Other/multiracial` category rather than being renormalised away
- the polyamory row carries **no figure**; the current-identity rate (3%) is used, never the 34% ideal-preference or 12% lifetime numbers
- religion is renormalised from the ~96% its rounded figures sum to

Correlations the client's "Combination rules" tab names are encoded: foreign-born by race, religion by race, LGBTQ+ by age. Everything the sampler adds beyond the sheet is listed by `--provenance`.

### Step 1: Linguistic profile (`build_linguistic_profile`)

Receives the **exact rows the caster chose**, rather than re-querying the CSV. This is the repetition fix: the previous version handed every scenario for a given player type all 96–180 of its lines in identical CSV order.

The profile contains `manipulation_vocabulary` (with `signal_strength` and `phase` carried through), `victim_voice`, `primary_metaphors`, and up to 100 `community_vocabulary` snippets for the target register. Saved to `profiles/profile_{scenario_id}_{player}_{timestamp}.json`.

### Step 2: Pathological poles

Trait scores from the typologies matrix. ≥7 becomes `-high`, ≤3 becomes `-low`, so the generator sees the *direction* of the pathology rather than a raw number. The tag form is emitted directly (`Charm-high`, not `Charm: High`) because the construction prompt requires every trait tagged on the player to be one of these poles, in exactly that spelling.

### Step 3: Generation

The system prompt (`FIA_Construction_Prompt_v4.md`) plus the assembled user message go to OpenAI `chat.completions` with `response_format: json_schema`, temperature 0.7, `max_completion_tokens` 16384. Reasoning models spend completion budget before emitting any text, and they reject an explicit temperature — `create_completion()` retries without it once and remembers for the rest of the run. `GENERATOR_SCHEMA` requires metadata, analysis fields, the scenario text and the snippets array in one call, so no backfill pass is needed.

### Step 4: Validation

1. **Type normalization** — forces `kind_of_signal` into arrays, joins `satellite_signals` into strings.
2. **Word count** — 280–340 enforced, with up to 2 automatic rewrites.
3. **Controlled vocabulary** — every tag checked against the legal sets; UNES traits must carry `-high` or `-low`.
4. **AI-tell and repetition scan** — em dashes, "it's not just X, it's Y", over-used praise words.
5. **Form check** (`check_form`) — at most two direct quotes, ends on a first-person question under 20 words, 17–24 snippets. These are v4 rules that nothing measured before.

### Step 5: Output

Written to `outputs/{scenario_id}_final.json`. Each snippet gets a stable `snippet_id` of the form `{scenario_id}-SN0001`.

### Step 6: Ledger

The cast is appended to `tools/ledger.csv` **after** generation succeeds, with the output filename attached, so the ledger records what exists on disk rather than what was attempted. Failures are recorded as `status: failed`.

---

## 5. The ledger

One row per scenario, holding the setting, register, player, victim, pairing type, all eight demographic fields, the signal mix, the RNG seed, the specific vocabulary line IDs used, and the output filename.

It does three things a static matrix cannot:

- **Coverage.** `cast_scenario.py --coverage` reports which of the 20 canonical pairs have no scenario yet, and how the batch is distributed.
- **Base-rate QA.** The client's Combination rules tab requires flagging any category running more than ~3× its population share. The ledger is what makes that computable. Note that casting needs the same check: `Caregiver` has six canonical predators and `Rebel` has one, so canon-only sampling would over-represent Caregiver the same way the review pack over-represented immigrant characters.
- **Reproducibility.** The seed is recorded, so any single scenario can be regenerated exactly.

---

## 6. Post-processing: cross-scenario deduplication

`dedup_check.py` tokenizes every file in `outputs/`, extracts all 8-word n-grams, and flags any shared across scenarios.

Run against the old source-story corpus (since removed from the repository) it found **847 shared phrases across 162 scenarios**, the worst appearing in 35 files (22%). That phrase was traced to a verbatim example ending in the v2 construction prompt. v3 replaced those examples with a derivation procedure, and the player vocabulary is now sampled rather than dumped whole — the two changes that address the measured causes. The current corpus has zero shared phrases.

```bash
python -X utf8 dedup_check.py --outputs-dir outputs
```

Use it as the before/after measure on each batch.

---

## 7. Open items with the client

- **GRID-01** — the 21 cultural overlays have not been mapped onto the demographic base rates. Until they are, registers are drawn evenly, which still gives Old-Money WASP ~4.8% against a real 2% share.
- **Three victim types have no canonical predator** — Achiever, Intellectual and Leader have full victim vocabulary but no player targets them in the data. They are currently reachable only through `plausible` pairings.
- **Race categories** — AIAN, NHPI and multiracial are absent from the base-rates sheet, which says explicitly not to default them to 0%.
- **Age** — the sheet has no age axis; ours is US Census 2024 and needs sign-off. The sheet also notes that matching FIA's actual (younger) user base instead of the general population is a deliberate choice for Lauren, not one to make silently.
- **`signal_strength`** — the client's letter says to ignore it. We use it, because it is the only field encoding the "reads as ordinary, only an expert sees it" gradient the brief requires.
