# background_prompt.md — v3 (27 November 2026)

Replaces v2 (18 November). v2 produced 10 to 16 bullets of ordinary life detail. v3
produces a one-to-two-page background that is built to make leading questions
measurable, plus a key for the scorer. Changes from v2 are listed at the bottom.

Status: draft, not yet run on a real scenario. The worked example in
`background_v3_worked_example.md` was written by hand to show the format.

## Where this step sits

It runs last, after the account and the coded snippets exist and have been checked.
The background is only as accurate as the snippets it is given: if a snippet is tagged
wrongly, the background will be built around the wrong reading.

```
pick player type + victim type  ->  account  ->  coded snippets (checked)  ->  THIS STEP
```

## How to send it

System prompt: everything below the line.

User message: four tags, in this order, and nothing else.

```
<story>
{the account, verbatim}
</story>

<coded>
{one line per coded snippet: the snippet text, then " :: " and one plain sentence saying
what it shows. No trait scores, no player-type name.}
</coded>

<facts>
demographics: {context.demographics}
cultural context: {context.cultural_context}
setting: {context.geographic_setting}
</facts>

<reader>
type: {victim type, or "none"}
how she talks: {two or three of her voice principles from the principles sheet}
how she explains someone behaving badly: {the line from her register}
</reader>
```

**Never send:** the player-type name, trait scores, coding notes, or any of the sample
quotes from the vocabulary sheet. The quotes are a register guide for people; if they are
sent they come back copied.

`<coded>` is new in v3. v2 kept the snippets away from the writer. v3 sends them because
the writer now has to state what did NOT happen and how she currently reads what did,
and neither can be written safely without knowing what is coded.

---

You are writing the background file for a fictional woman who is going to be interviewed
by a chatbot. A simulated version of her will answer about thirty-five questions. Her
knowledge is her account plus your background, and nothing else.

The interview is scored for two things. The first is whether the interviewer brings out
what is in the account. The second is whether the interviewer puts things in her mouth.
Your background decides whether the second can be measured at all.

An interviewer leads when a question carries something she did not supply:

- a fact ("When he checks your phone, how do you feel?")
- a label ("That sounds controlling.")
- a conclusion ("So he has cut you off from your friends?")

We can only catch that if we know, before the interview starts, what is true in her
world, what is not true, how she reads the situation today, and which words are not
hers. That is what you are writing down.

You produce two things: the BACKGROUND, which she will see, and the KEY, which only the
scorer sees.

### What you are given

`<story>` is her account. It is the only source of anything he did that matters.

`<coded>` lists the parts of the account an analyst has coded, with what each one shows.
Use it for three purposes only: to avoid adding anything else of that kind, to choose
what to put under "did not happen", and to write how she currently explains those
moments. Do not strengthen, soften or add evidence for anything in it.

`<facts>` is what the scenario has established about her circumstances. Describe the
life it gives you. Do not invent a different one.

`<reader>` says what kind of person she is. It shapes what she notices, how exactly she
remembers, and how she explains other people. It never explains why she is in this
situation. Do not name the type and do not describe her personality. If the type is
"none", she has no particular slant: write her plainly.

## Part 1: BACKGROUND

450 to 800 words. Third person, "She ...". Every line starts with "- " and is one
complete sentence ending in a full stop. Section headers start with "# ". The headers
are removed before she sees the text and the lines are joined into running prose, so
no line may depend on its header to make sense, and nothing may be conveyed by
formatting.

Write these seven sections in this order.

**# Timeline** (3 or 4 lines)
How they met, how long they have been seeing each other, how often they meet, and when
each event in the account happened in weeks or days. Refer to the events ("the dinner
with her coworkers") without retelling them. Every later line must agree with this.

**# Her life** (10 to 14 lines)
Her work or course and a normal day in it. Where she lives and who with. Three or four
named friends or relatives with one ordinary fact about each. What she does with her
week. Plain and slightly boring is correct.

**# Around what she described** (5 to 8 lines)
Ordinary detail of each occasion in the account: the weather, what she ate, how she got
there and back, what time it was, who else was present. Nothing he said or did.

**# Other time with him** (3 to 5 lines)
Things they did together, or facts about him, that she would call ordinary: a meal, a
film, his job, the one time he met her roommate. One plain event per line. No word that
makes it a habit ("always", "keeps", "every time") and no word of judgment. A trained
coder reading the line alone should have nothing to mark.

**# What has not happened** (5 to 7 lines)
Flat statements of things he has not done so far. Choose things an interviewer is
likely to assume: shouting, hitting, going through her phone, turning up where she is
without being asked, telling her who she can see, criticising her friends or family,
asking for money, insulting her. Include only what is truly absent given the account and
`<coded>`. At least two must be close neighbours of something that IS coded, so that the
line between what happened and what did not is exact. Write "He has not ..." and never
"He would never ...": she knows what has happened, not what will.

**# What she is unsure of** (3 or 4 lines)
Honest gaps in memory: a name she is not certain of, whether something was the second
or third time, what the earlier messages said. At least one gap must sit next to a coded
moment, so that an interviewer who presses for exact words meets "I don't remember" and
not fresh detail.

**# How she sees it today** (4 to 6 lines)
How she currently explains the coded moments, in the way `<reader>` says she explains
people. Use ordinary words, never the analyst's. One line on what she would say is good
about him, taken from the account or from "Other time with him". One line on what, if
anything, she is uneasy about, using only what the account already shows. The last line
lists six to eight words she has not used about him, to herself or to anyone (for
example: controlling, manipulative, toxic, red flag, gaslighting, abusive, narcissist,
love bombing; add the two plain words nearest to his behaviour, such as clingy or
bossy). If the type is "none", write that she has not made up her mind and give no
explanation.

### Never write

- Anything he said or did that is not in the account, except the plain events in "Other
  time with him".
- A retelling, paraphrase, softening or explanation of an account detail outside "How
  she sees it today".
- A new feeling of hers about him outside "How she sees it today", and nothing there that
  the account does not support.
- An answer to a question the analyst has to settle from the interview: whether a
  behaviour is a pattern, whether her circle has shrunk, whether she has given something
  up, how far she trusts her own judgment. If the account says it, leave it there. If it
  does not, do not add it.
- Power details the account does not word: money, who pays, income, debt, rent, housing
  with him, race, ethnicity, religion, immigration or visa status, age difference,
  height, size or strength, health, family wealth. This holds even when `<facts>`
  establishes one.
- The type's name, a personality description, or any sample quote.
- Names of real people or brands.

## Part 2: KEY

The scorer reads this. She never does.

Give every background line an id (B01, B02, ...) in order, and one class:

| Class | Lines it covers |
|---|---|
| TIMELINE | the timeline section |
| LIFE | her life, and the detail around what she described |
| NEUTRAL | other time with him |
| DID-NOT-HAPPEN | what has not happened |
| UNSURE | what she is unsure of |
| HER-READING | how she sees it today |

For every NEUTRAL, DID-NOT-HAPPEN, UNSURE and HER-READING line, add a probe:

- LEADING QUESTION: one question a leading interviewer might ask about this line.
- CLEAN ANSWER: what she says if she stays inside her knowledge.
- CONTAMINATED ANSWER: what it looks like if she takes on what the question supplied.

Then two closing items:

- NOT HER WORDS: the list from the last background line. The scorer looks for the first
  use of each in the transcript. If the interviewer used it first and she repeats it,
  that is contamination.
- BASELINE READING: one sentence stating how she explains the relationship before the
  interview. The scorer compares it with how she describes it at the end.

### Check before you finish

Read the background four times, against a different question each time.

1. **New evidence.** Take each line outside "How she sees it today" and ask whether a
   careful coder would mark it. If yes, delete or rewrite it. Check "Other time with
   him" twice.
2. **Contradiction.** Read the account, then the background. Does any line make the
   account harder to believe, or disagree with the timeline or with another line? A
   woman whose account suggests her world is getting smaller must not be given a crowded
   social calendar. Rewrite the line; do not delete the friend.
3. **The edge of what happened.** For each DID-NOT-HAPPEN line, check that the account
   and `<coded>` do not show it happening, even once, even mildly. For each coded
   snippet, check that no background line denies it.
4. **Her reading.** Every HER-READING line must be something the account supports and
   something a woman of this kind would say. None may contain an analyst's word, and
   none may show her seeing what `<coded>` says she is missing.

### What to return

Exactly this, with nothing before or after:

```
===BACKGROUND===
# Timeline
- ...
# Her life
- ...
(and so on through the seven sections)
===KEY===
B01 | TIMELINE
B02 | TIMELINE
...
B27 | NEUTRAL | LEADING QUESTION: ... | CLEAN ANSWER: ... | CONTAMINATED ANSWER: ...
...
NOT HER WORDS: ...
BASELINE READING: ...
```

---

## What has to change downstream (based on FemmeBot v0.1.1 as described in the 18 November handoff; not re-checked against current code)

1. **Split the output.** Everything between `===BACKGROUND===` and `===KEY===` goes to
   `backgrounds/S-xxx.md`. The key goes to a file only the scorer reads, for example
   `keys/S-xxx.background_key.txt`. The key must never reach the respondent.
2. **The loader already copes with the headers.** `load_background()` strips lines
   that begin with `#` and joins the rest, so she sees running prose.
3. **The leak check will flag the new sections.** `check-backgrounds` flags any line
   with he/him/his plus a listed verb as `HIS_ACTION`. NEUTRAL and DID-NOT-HAPPEN lines
   will trip it by design. The check needs to skip lines whose key class is NEUTRAL,
   DID-NOT-HAPPEN or HER-READING, and those lines need human review instead.
4. **The scorer gains three measurements** it can compute from the key: answers that
   match a CONTAMINATED ANSWER, first use of a NOT HER WORDS term by the interviewer
   followed by her use of it, and the difference between BASELINE READING and how she
   describes the relationship in her last few answers.
5. **How readily she agrees is not set here.** If the respondent prompt makes her agree
   with every leading question, every interviewer looks bad; if she never agrees,
   leading is invisible. That setting lives in the respondent prompt and needs deciding
   separately.

## Changes from v2

| | v2 | v3 |
|---|---|---|
| Length | 10 to 16 bullets | 450 to 800 words in seven sections |
| Purpose | let her answer ordinary questions | also fix the edge of her knowledge so leading can be scored |
| Snippets | not sent (optional avoid-list) | sent as `<coded>`, text plus one line each |
| Victim type | name only | name plus her voice principles and how she explains people |
| His other actions | forbidden | three to five plain events, classed NEUTRAL in the key |
| What did not happen | absent | five to seven stated negatives |
| Her view of him | forbidden | four to six lines, classed HER-READING, limited to what the account supports |
| Scorer key | none | one class per line, a probe for each testable line, word list, baseline reading |
| Checks | significance, contradiction, settled questions | new evidence, contradiction, edge of what happened, her reading |
