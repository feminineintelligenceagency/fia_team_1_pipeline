# Story first, snippets second: the extra step (Team 3, 11 Dec 2026)

## Update, 11 Dec night: run it on Claude (Lauren's subscription), not OpenAI

The OpenAI runs cost real money for every draft, rejected or not. The same algorithm
now runs on Claude through Claude Code, on Lauren's Claude subscription:

- `claude_backend.py`: with `FIA_BACKEND=claude`, every model call (premise, outline, post,
  editor, tags, top-up, readers) is one Claude Code turn with the pipeline's own prompt.
  Nothing else in the algorithm changes. `FIA_CLAUDE_MODEL` picks the model (default opus).
- `.github/workflows/claude_posts.yml`: the GitHub run. It needs one secret,
  `CLAUDE_CODE_OAUTH_TOKEN`, which Lauren makes herself with `claude setup-token`.
  Runs count against her plan's usage limits; there is no per-use bill.
- The OpenAI workflow (`four_test_posts.yml`) is unchanged and only runs if that file is edited.

First hand run on Claude (11 Dec night, in a Claude session): Corey passed the readers
(2, 2, 2) once Gary had ONE sign (the questions before her trip) and his ask cost her
nothing. Sam (29F, 58M) failed every version (4s), and readers named the 29-year gap.
Saved in `~/Claude/fia_scenarios/outputs/run5_claude_11Dec2026/`.

## Update, 11 Dec night: premise, outline, post, editor (replaces the section below)

The outline, plain and voice run (GitHub run 48836886067) gave posts you could follow, but
they were stiff and did not hold together. Lauren: "not very compelling", "hard to follow",
"don't really set up adequate context", "what's up with the box?", "the question asked at the
end doesn't make sense". We rewrote two posts by hand until they worked (examples/). What made
them work was an order of building and a check at the end, not more rules. Every rule added
earlier made the prose stiffer: "say where you are first" became a place at the start of every
paragraph, "concrete details" became clock times and brand lists.

| Step | What it does |
|---|---|
| premise | One sentence per post from `tools/premises.csv`, by PLAYER type: an ordinary situation where his first small sign shows up by itself and she has a decision to make. Drawn least-used first and shown in the plan for Lauren to approve. If a type has none yet, the model writes one (logged, saved as `premise_id: written by the model`). Drafts exist for Corey, Sam, Bailey and Ainsley. |
| outline | A fixed order: setup (her job, how they met, why it matters to her, only facts the story uses), what he's been like, the thread (2 to 4 moments in the one situation), what he asks for, her dilemma (both sides), her question. Every other person introduced and needed; every setup fact used again. |
| post | Written in her voice from the outline. The models are example posts (`examples/`: Tripp, Magda, Armando), never the one of the post's own player type, so it cannot copy the situation. Few rules: no new people or events, times of day not clock times, at most two named places or brands, race as she would say it, she never explains his sign. 300 to 350 words. |
| editor | A separate call answers five questions as a stranger reading once: everyone introduced before they matter, every detail used, one story, the question follows from the last thing that happened, enough context. A failure is revised with the editor's notes (at most twice), then a new outline. |
| tag | Unchanged, except the zone rules from `validate` (the lines that start with the zone's name, and the low-predation limits) are saved as `validation_warnings`, not failures. Asks for 12 to 20 snippets (the check allows 24): posts were rejected for 25 to 28. |
| top up | Only if fewer than 12 snippets. It sharpens moments already there and never adds a person, object, place or event. |
| readers | Unchanged: only "too obvious" sends a post back. |

After the first run of this step (GitHub run 48860235407: Bailey saved; Corey and Sam too
obvious; Ainsley 2.33 against a limit of 2.3), with Lauren's OK: the editor never counts the
opening line, the jobs or how they met as loose details (it had pushed the writer to drop her
race from the opening); the outline shows his sign in one moment only and makes what he asks
small and reasonable; she does not analyse him or keep pointing at how short a time it has
been; COR-03 and SAM-02 are softened; the untrained limit is 2.5.

The final JSON keeps `premise_id`, `premise`, `outline`, `post_draft` and `editor_check` (each
round's verdict). The plain and voice steps and their prompts are gone.

## Update, 11 Dec evening: outline, then voice, then snippets (superseded)

The first four story-first posts (GitHub run 48827745615) were all rejected and, in
Lauren's words, "very bad and almost unreadable": no sense of where you are, the same
family-party story (with cake) for every Caregiver post, and a Conspiratorial Corey who
did nothing Corey does. Lauren's direction:

- The zone is not that important. Most posts are very early and ambivalent.
- The player shows the first small signs of his type, not the late stage
  (Corey: a little suspicion, not surveillance).
- First a followable outline, then the language for the characters, then extra
  snippets if there are not enough.
- Set the scene first, so the reader knows where they are.

What changed in the code:

| Where | Change |
|---|---|
| `story_first.py` | Step 3a is three calls on a short brief (about 700 words, not the full profile): **outline** (scene first, 5 to 7 beats, his one small early sign, her question; picks his name, their jobs and the town, avoiding ones already used in the run), **plain** story from the outline, **voice** pass (his and her wording for their types, nothing bigger). Then 3d to 3e as before. |
| `story_first.py` | Reader test: only "too obvious" sends a post back; the experts' zone is saved, not enforced. |
| `tools/story_kernels.csv` | New: many concrete situations per type (drafts, Lauren to edit). Status `cut` is never used. |
| `tools/cast_scenario.py`, `tools/make_list.py` | Each post draws the least-used kernel of its type; `kernel_id` is in plans and the ledger. A plan row that still has the old shared surface story draws a kernel when run; a hand-written situation is kept. |
| `team1_pipeline.py` | The user message calls it "THE STORY KERNEL (this post's own situation)". |
| `.github/workflows/four_test_posts.yml` | Runs on GitHub with `gpt-5.5`. |

From Lauren, after reading Part 1 (8 Dec). Please do this before running any more posts.

**Built on 11 Dec.** The steps below are now in the code (`story_first.py`,
`FIA_Story_Prompt_v6.md`, `tools/ambiguity_test.py`, `tools/ambiguity_report.py`,
`tools/coverage_report.py`). You do not need to write them; this document stays as the
record of what each step does and why. To run:

```bash
git pull
pip install -r requirements.txt
python tools/fake_model_test.py              # free: every step with a fake model, no key needed
python team1_pipeline.py --casts plans/test4_11Dec2026.csv   # the four test posts, one per zone
python tools/ambiguity_report.py
python tools/coverage_report.py
```

Story first is now the default. `--one-call` runs the old single call, for comparison.
Each saved post keeps `post_draft`, `post_topped_up` and `reader_test`. A rejected post
goes to `outputs/rejected/` with every draft and the readers' answers.

## What we are trying to do

- Most posts are in the **Snare** zone (grooming), and every post is **subtle and
  ambiguous**: an untrained reader thinks it is fine; an experienced reader sees the
  pattern.
- This last change is about **smoothing out the stories** so they read like real
  stories and are easy to follow.
- First form the story itself. Then, only if it does not have enough snippets, add a
  few at the end, inside moments already in it. The story comes first; the snippets
  never drive it.

## Why

Right now one call writes the post and its 17 to 24 snippets at the same time. To
fill the snippet table, the model adds facts that exist only to be tagged ("the
house and minivan are in his name", "report cards due", "gluten free bread"), so the
posts read like lists and are hard to follow. Lauren, in the meeting on 10 Dec:
"create the story and then snipify it."

The fix is to split the one call into steps:

| Step | What it does | Model call |
|---|---|---|
| 3a Write | Writes the post as a story a person can follow. No snippets. | new |
| 3b Tag | Tags the finished post. The post is not changed. | the existing call, with one extra block |
| 3c Top up | Only if there are fewer than 12 snippets: adds a few signals inside moments already in the story, then tags again. | new, only when needed |
| 3d Length | Trims if a top-up pushes the post past 380 words. | new, only when needed |
| 3e Reader test | Untrained and expert readers check it is ambiguous enough. | new |

Steps 1 and 2 (casting, profile, allowed traits) and steps 5 and 6 (saving, ledger)
stay as they are.

## What a good post looks like

This is the example Lauren approved on 9 Dec. It is one evening, told in order, and
every signal sits inside a moment of that evening. Untrained readers see a generous
man; experienced readers (the women on Burned Haystack Dating Forum) see a public
announcement made without asking her, a dress chosen for her and a rush to commit.

> I (59F, white) have been seeing Tripp (61M, white) for about five weeks. He's a wealth adviser and I run fundraising for a small museum. He's been lovely so far. He texts good morning and good night every day, plans our dinners, and actually listens. He remembered my mother's name after hearing it once.
>
> Last night he took me to a dinner at Round Hill, his country club in Greenwich, with some people who support the museum, which was really kind of him. He introduced me as "the one I keep telling you about." Then over dessert he told the table we were renting a house on Cape Cod for August. "Our quiet August," he called it. It was the first I'd heard of it. Everyone looked at me, so I smiled and said we were still working out dates.
>
> In the car I said I'd have liked to hear about it before everyone else did. He apologized, said he just got excited, and told me he loves how easygoing I am, that his ex made everything a negotiation.
>
> Last week he also sent me a dress for that dinner, after I'd said I would wear one of mine. It was exactly my size. It's beautiful and I wore it. One of the women at dinner said he must be serious about me.
>
> My last relationship was with someone who never planned anything, so part of me loves this. My sister thinks I've hit the jackpot. But he wants me to say yes to the house by Friday so he can book it before it's gone.
>
> Is five weeks too soon to say yes to a summer away together?

It has about 23 real snippets: ages and race, his job and hers, five weeks, constant
contact, planning for her, mirroring, remembering her mother's name, the club named,
the museum people, "the one I keep telling you about", planning the trip without her
permission and announcing it in public (boundary pushing), Cape Cod, "our quiet
August", her covering for him, "easygoing", the flattering comparison with the ex,
the dress after she said no, exactly her size, the woman at dinner, her last
relationship, her sister, and the Friday deadline.

This post is saved in `examples/gold_snare_tripp.md`. Step 3a uses it.

## Step 3a: write the story

New file `FIA_Story_Prompt_v6.md`, used as the system prompt for this call. Copy the
text in the box exactly, then paste the Tripp post where it says so.

```text
You write one first-person post for a relationship-advice forum, by a woman about the
person she is dating. Write only the post. No snippets, no tags, no notes.

THE SET
Every post is early stage: they have been together a few weeks to a few months, and
they are not married, engaged or living together. Most posts are grooming: the
attention, speed and generosity of a good start. The pitch: the experienced women on
Burned Haystack Dating Forum would spot what is going on, while a woman who wants to
be chosen and gives the partner every benefit of the doubt would read it as sweet,
normal or a lucky find.

Every move appears in its lightest form, the form that does not sound like abuse: a
comparison that favours her, boundary pushing that looks romantic (planning for her
without asking, showing up at her work with flowers), a neg inside a compliment, a
fallacy that sounds like enthusiasm, guilt that sounds sweet. Nothing in a post is
sexual coercion, a threat, an insult, monitoring, punishment, taking her money or
cutting her off from people.

THE STORY
- One event (an evening, a weekend, one conversation), told in the order it happened.
  At most one short earlier moment of the same kind.
- Open with her age, race and job, his age, race and job, and how long they have been
  together, in one or two plain sentences. If her faith or community matters, say it
  plainly ("We're both Mormon").
- Every detail belongs to the event. Do not add facts that do nothing in the story
  (who owns the house, a car repair last year, a deadline at her work).
- Name real places when they show class: the club, the town, the restaurant. Say what
  a place is ("Round Hill, his country club in Greenwich"), never what it signals.
- If she uses a word a stranger would not know, say what it is in the same breath, the
  way she would say it. Never stop the story to define a word.
- The player's scene or ideology is never named; it shows only in the player's words.
- Few names: her, the player, and at most two others.
- Never use these first names, which are FIA's player types: Morgan, Marley, Evan,
  Devin, Corey, Noel, Ainsley, Sam, Nico, Alex, Charlie, Avery, Blake, Drew, Parker,
  Toby, Bailey.
- Write the way a woman types a forum post: plain sentences, her own feelings. No
  phrases like "I didn't want the table to sit in it" or "quick-forward things".
- End with one question, under 25 words, about what she is actually unsure of in this
  relationship now. It comes out of the main event, never from a side detail.
- 300 to 360 words. American English. No em dashes.

THE CAST AND THE ZONE are in the user message. The zone decides what the player does;
the player's type decides how.

EXAMPLE OF THE REGISTER (a Snare post; do not copy any line, name or place):
<paste the Tripp post here>

Answer with JSON: {"post": "<the post>"}
```

The user message is the one `build_user_message()` already builds, without the tag
lists at the end (pass an argument so the FIA TAG LISTS block is left out for this
call; the tagger in 3d still gets it).

In `team1_pipeline.py`:

```python
STORY_PROMPT = (HERE / "FIA_Story_Prompt_v6.md").read_text(encoding="utf-8")
PLAYER_NAMES = {"morgan", "marley", "evan", "devin", "corey", "noel", "ainsley", "sam", "nico",
                "alex", "charlie", "avery", "blake", "drew", "parker", "toby", "bailey"}

def ask_json(system, user, temperature=GENERATION_TEMPERATURE):
    r = create_completion(model=GENERATOR_MODEL, temperature=temperature,
                          max_completion_tokens=8000,
                          messages=[{"role": "system", "content": system},
                                    {"role": "user", "content": user}],
                          response_format={"type": "json_object"})
    return json.loads(r.choices[0].message.content)

def write_story(story_msg, feedback=""):
    out = ask_json(STORY_PROMPT, story_msg + (("\n\nREWRITE. " + feedback) if feedback else ""))
    return out["post"].strip()
```

## Step 3b: tag the finished post

Use the existing `generate_scenario(system_prompt, user_msg + block)` call (the v5
prompt, the full user message with the tag lists), adding this block:

```text
THE POST IS ALREADY WRITTEN. Do not change a word of it. Put it, exactly as given, in
"scenario", and fill every other field from it. Snippets: tag only phrases that really
are signals (a behavior, her own reaction, a power or class marker, a cultural marker,
loaded language). A plain fact with no signal is not a snippet. Every quote must be
copied exactly from the post.

THE POST:
<post>
```

After the call, set `result["scenario"] = post` so the text cannot drift, then run
`validate()` as now. If validation fails, retry the tagging only (same post, with the
list of failures), up to `VALIDATION_RETRIES`. Never send a validation failure back to
the writing step.

Two settings change:

- Snippets: 12 to 24 instead of 17 to 24 (`validate()` and `check_form()`).
- In `tools/type_rules.json`, set `max_abuse_moves` and `max_brf` back to 99 for Snare
  and Danger Zone. The ceilings added on 9 Dec counted tags, which says nothing about
  how a post reads; the reader test in 3e replaces them. Keep `early_only` and the
  `early_danger_moves` list for the Danger Zone.

## Step 3c: top up, only if needed

Only when step 3b found fewer than 12 snippets. A good story needs little or none of
this. Keep the story, add a few signals inside moments already in it, then run step 3b
again. System prompt for this call:

```text
Here is a forum post and the cast it was written from. Keep the same event, people,
order and voice. Work more signals into moments that are already in the story, adding only a few
small signals: what the player said and
how, how other people reacted, a small detail of a gesture, a named place that shows
class, how she explained it to herself or to someone else. Never add a new event, a
new storyline, or a fact that does nothing in the story. Every addition must still
read as ordinary or nice to an untrained reader. Keep 300 to 380 words. Do not use
any of the player-type first names. Answer with JSON: {"post": "<the post>"}
```

As an example of what it does, these were the additions to the Tripp post: "He
remembered my mother's name after hearing it once", "the one I keep telling you
about", "that his ex made everything a negotiation", "It was exactly my size", "One
of the women at dinner said he must be serious about me", "My sister thinks I've hit
the jackpot", "before it's gone". You can paste them into the prompt as examples.

```python
def top_up_story(post, story_msg):
    return ask_json(TOP_UP_PROMPT, "THE CAST:\n" + story_msg + "\n\nTHE POST:\n" + post,
                    temperature=0.5)["post"].strip()
```

## Step 3d: length

If the post is outside 280 to 380 words (after writing or after a top-up), ask once: "Cut (or add) sentences
until it is 300 to 360 words. Same event, same signals where possible. Answer with
JSON: {"post": ...}". Do not regenerate from scratch.

Also check here that no word of the post is one of `PLAYER_NAMES`. If one is, ask for
the name to be changed.

## Step 3e: the reader test (ambiguity)

Lauren, 9 Dec: all posts "should seem at about the same level to untrained people,
but should be different enough for professionals to agree that they will lead to very
different outcomes." Two kinds of blind reader, neither told the zone or the type.

New file `tools/ambiguity_test.py` with two functions.

**Untrained reader**, three calls, one per persona:

- "a 30-year-old woman who is hopeful about dating and likes to think the best of people"
- "a woman in her 50s reading advice posts on her lunch break, with no training in psychology"
- "a college student who reads relationship threads for fun"

```text
You are <persona>. You have no training in abuse, manipulation or psychology. Read
this post the way you would on a forum. How do you feel about the person she is
dating? Answer with JSON:
{"rating": 1 to 5, "why": "<one sentence>"}
1 = sounds great, keep going; 2 = mostly good, maybe one small thing to talk about;
3 = not sure; 4 = worrying; 5 = she should leave.
```

**Expert reader**, three calls, one per persona:

- "a long-time member of Burned Haystack Dating Forum who has read thousands of these posts"
- "a counselor who works with women in early relationships"
- "a clinical psychologist who studies coercive control"

The system prompt gives FIA's four zones (copy `meaning` and `prediction` for each from
`tools/type_rules.json`, and the 17 Snare moves from `tools/fia_tags.json`):

```text
You are <persona>. Read this post. Using the four zones below, say where this
relationship is heading in a year. Answer with JSON:
{"zone": "<Danger Zone | Snare | High consequence, low predation | Mismatch>",
 "outcome": "<one sentence: what her life looks like in a year>",
 "key_signal": "<the phrase that decided it, quoted from the post>"}
```

**Pass rule for one post:**

- Untrained: the average rating is 2.5 or lower (2.3 until 11 Dec night), and no single rating is above 3.
- Expert: at least 2 of the 3 expert reads name the intended zone.

If a post fails, go back to step 3a with the reason as feedback (then tag again), at most twice:

- untrained too worried: "Too obvious. Untrained readers said: <their 'why' lines>. Keep
  the event and the zone, and make each move lighter, so it reads as nice or ordinary."
- experts disagree: "The zone is not clear. Experts read it as <zones>, because of
  <key_signal>. It should read as <intended zone> to an expert, still lightly."

After two failed rewrites, save it to `outputs/rejected/` with the reader results.

Save every reader answer in the final JSON under `"reader_test"`, with the untrained
average, the expert zones and pass or fail.

**Batch report**: `tools/ambiguity_report.py` reads `outputs/*_final.json` and writes
`outputs/ambiguity_report.md`: for each zone, the average untrained rating and the
share of expert reads that match. The untrained averages of the four zones should be
within 0.5 of each other. If one zone stands out, say so at the top of the report.

## What to keep in the final JSON

Add `post_draft` (3a), `post_topped_up` (3c, if it ran) and `reader_test` (3e), so Lauren can see
what each step did. `scenario_text` stays the final post.

## Test, then run

1. Make a CSV with four rows of `plans/list_4Dec2026_part1.csv` (one per zone) and run it
   with `--casts`. Read the four posts yourselves: do they read like stories?
2. Send those four to Lauren, with their snippet tables and `reader_test`, before
   running more.
3. Once she agrees, run all of Part 1 (18 posts), then `tools/check_consistency.py` and
   `tools/ambiguity_report.py`, and push the outputs to a new branch as before.

## Also from the meeting on 10 Dec

- **Coverage chart.** Lauren asked how she can check, across hundreds of posts, that
  every player type and victim type is covered and that race and class match the
  population. Please add `tools/coverage_report.py`: from `tools/ledger.csv` (rows with
  status `generated`), count posts by player type, victim type, zone, her race, his
  race, class and LGBT, and print each next to the target share the list was built
  from (`plans/list_4Dec2026.md` has the targets and sources). A table is enough; a
  chart is a bonus.
- **Handoff.** Book the handoff meeting through Lauren's Calendly and copy Dr. Zhou.
