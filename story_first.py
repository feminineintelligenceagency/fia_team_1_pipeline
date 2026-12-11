"""Story first, snippets second (step 3 of the pipeline). 11 Dec 2026.

Lauren, 10 Dec: "create the story and then snipify it." The old step 3 made
one call that wrote the post and its 17 to 24 snippets together; to fill the
snippet table the model added facts that existed only to be tagged, so posts
read like lists.

Lauren, 11 Dec: the posts were unreadable, gave no sense of place, repeated
one story (cake), did not hold together ("what's up with the box?") and ended
on questions that did not follow. Most posts are very early and ambivalent;
the player shows only the first small sign of his type; the zone is not a
gate. What worked when we rewrote posts by hand was an order of building and a
check at the end, not more rules. So step 3a is now:

  3a  premise   one sentence per post, from tools/premises.csv (by PLAYER type,
                for Lauren to approve): a situation where his first small sign
                shows up by itself and she has a decision to make. Written by
                the model only if the type has none yet.
      outline   in a fixed order: setup (who she is, how they met, what matters),
                what he's been like, the thread (2 to 4 moments in one situation),
                what he asks for, her dilemma, her question
      post      written in her voice from the outline, with two hand-written
                example posts as models (examples/), not a list of rules
      editor    five questions a stranger's read must pass (people introduced
                before they matter, every detail used, one story, the question
                follows, enough context); a failure is revised with the
                editor's notes, at most twice
  3d  form      fix length, dashes, opening, question, player-type names (only if needed)
  3b  tag       tag the finished post without changing a word (full material).
                The zone rules are warnings kept with the post, not failures.
  3c  top up    only if fewer than 12 snippets: sharpen moments already in the
                story; never a new person, object, place or event
  3e  readers   three untrained and three expert readers, blind. Only "too
                obvious" sends a post back; the experts' zone is recorded.
                Back to the outline at most twice.

See docs/STORY_FIRST_INSTRUCTIONS.md for the reasons and the wording.
team1_pipeline.py calls make_post(); the pipeline module is passed in as P
so this file never imports it (it runs as __main__).
"""

import csv
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "tools"))
from ambiguity_test import reader_test, feedback as reader_feedback   # noqa: E402

EXAMPLES_DIR = HERE / "examples"
PREMISES_PATH = HERE / "tools" / "premises.csv"
VICTIM_REFERENCE_PATH = HERE / "3_FIA_Victim_Types_REFERENCE_27Nov2026.csv"

SNIPPETS_MIN = 12
SNIPPETS_AIM = 20        # asked for; the check allows up to SNIPPETS_MAX
SNIPPETS_MAX = 24
WORDS_MIN = 280          # hard limits; the prompts ask for 300 to 350
WORDS_MAX = 380
FORM_FIXES = 2           # calls to fix the form of one draft before it counts as failed
EDITOR_FIXES = 2         # revisions after an editor failure before a new outline
TAG_RETRIES = 2          # tagging retries on the same post
READER_REWRITES = 2      # Lauren's rule in the instructions: rewrite at most twice, then reject

PLAYER_NAMES = ["Morgan", "Marley", "Evan", "Devin", "Corey", "Noel", "Ainsley", "Sam", "Nico",
                "Alex", "Charlie", "Avery", "Blake", "Drew", "Parker", "Toby", "Bailey"]
LABELS = re.compile(r"\b(gaslight\w*|narcissis\w*|manipulat\w*|toxic|red flags?|love.?bomb\w*|abusive|"
                    r"codependen\w*|trauma.?bond\w*|DARVO|boundar(y|ies))\b", re.I)

TOP_UP_PROMPT = """Here is a forum post and the cast it was written from. Keep the same events, people,
order and voice. Sharpen moments that are already in the story with a few small signals: the
exact words he used, how she reacted, a small gesture, how she explained it to herself.
Never add a new person, object, place, event or storyline, and nothing that does not belong to
the story's one situation. Every addition must still read as ordinary or nice to an untrained
reader. Keep 300 to 380 words. Do not use any of the player-type first names. No em dashes or
semicolons. Keep the closing question.

Answer with JSON: {"post": "<the post>"}"""

FIX_PROMPT = """Here is a first-person forum post and a list of rules it breaks. Change only what is
needed to fix those rules. Keep the same event, people, order, voice and every signal you can.
If it is too long, cut sentences; if too short, add a sentence inside a moment already in the
story. The post must be 300 to 360 words, start with "I (" and her age, end with one question
under 25 words, and use no em dashes and no semicolons.

Answer with JSON: {"post": "<the post>"}"""

TAG_BLOCK = """

============================================================
THE POST IS ALREADY WRITTEN
============================================================
Do not change a word of it. Put it, exactly as given, in "scenario", and fill every
other field from it. Snippets: tag only phrases that really are signals (a behavior,
her own reaction, a power or class marker, a cultural marker, loaded language). A plain
fact with no signal is not a snippet. Every quote must be copied exactly from the post.
Between {lo} and {aim} snippets, never more than {hi}; if the post has fewer real
signals than {lo}, tag only the real ones.

THE POST:
{post}"""

# ---------------------------------------------------------------------------
# 3a (Lauren, 11 Dec evening): premise, outline, post, editor.
# ---------------------------------------------------------------------------

PREMISE_PROMPT = """You choose the situation for one short first-person post on a relationship-advice
forum, written by a woman about a man she started dating recently.

Write ONE premise: one sentence describing an ordinary situation in the first weeks or months
of dating in which the earliest, smallest sign of HIS TYPE shows up by itself, with a kind
reading, and which ends with a decision she has to make soon. Not the full pattern: nothing a
friend would call abuse. Keep it general enough to fit any woman's life; the details come later.

Premises written for other types, to show the form (do not reuse them):
{examples}

Answer with JSON: {{"premise": "<one sentence>"}}"""

OUTLINE_PROMPT = """You plan one short first-person post for a relationship-advice forum, written by a woman
about a man she started dating recently. Write only the plan, not the post.

WHAT THE POST IS FOR
It shows the very first, small sign of one kind of person (HIS TYPE in the brief). It is early:
they are not engaged and do not live together, and nothing has gone badly wrong. A hopeful
woman would read him as sweet, normal or a little quirky; a woman who has seen this before would
notice something. Show only the earliest, smallest version of his type, with a kind reading.
Never the full pattern: no threats, insults, violence, sexual pressure, punishment, or anything
a friend would call abuse.

THE STORY GROWS FROM THE PREMISE
Everything comes out of the one situation in THE PREMISE, made concrete for this woman and this
man. No second storyline. His sign shows inside that situation, in two or three small moments.
It ends with a decision she has to make soon.

PLAN IT IN THIS ORDER
1. setup: who she is (her job, and only the facts about her life the story uses), how they met,
   and why the thing at stake matters to her.
2. what_hes_been_like: one or two warm sentences about him so far.
3. thread: 2 to 4 moments in the order they happened, all inside the premise's situation. His
   sign shows in ONE of them, once, lightly. The other moments show him at his best.
4. what_he_asks: what he says or asks for that creates her decision. It is small and sounds
   reasonable, even sweet; giving in would cost her little. Never ask her to give up a person,
   a tradition, her money or her plans.
5. her_dilemma: both sides, in her terms: what pulls her toward him, and what she noticed.
6. question: the decision itself, under 25 words, as she would ask it.

CHECK BEFORE YOU ANSWER
- Count his signs. If a hopeful reader could list more than one thing that is off about him,
  cut until there is one.
- Every person other than her and him is introduced (who they are to her) before they matter,
  and the story needs them. At most two such people.
- Every fact in setup is used again later. Cut any that is not.
- The question follows from the last thing that happened.
- No children, ex-husbands or relatives unless the story uses them. No food, meal, cake, party
  or birthday at the center unless the premise says so.

ALSO CHOOSE
- his first name: fits his age and background; never one of Morgan, Marley, Evan, Devin, Corey,
  Noel, Ainsley, Sam, Nico, Alex, Charlie, Avery, Blake, Drew, Parker, Toby, Bailey; not a name
  in ALREADY USED
- her job and his job: fit their class and region; not a job in ALREADY USED
- the town or city: in the region given
- how she would describe her own and his race or background in a forum post (for example
  "Mexican", "Latina", "Black", "white", "Korean American"), not a census label

Answer with JSON:
{"his_name": "", "her_age": 0, "his_age": 0, "her_race_as_she_says_it": "",
 "his_race_as_she_says_it": "", "her_job": "", "his_job": "", "town": "",
 "setup": ["..."], "what_hes_been_like": "", "thread": ["..."],
 "his_sign": "<his one small sign, in one sentence>",
 "kind_reading": "<why a hopeful reader sees it as fine>",
 "what_he_asks": "", "her_dilemma": "", "question": "",
 "other_people": [{"name": "", "who_to_her": "", "why_the_story_needs_them": ""}]}"""

POST_PROMPT = """You write a post for a relationship-advice forum from a plan, as the woman in it. Read
the example posts first and write like them: the same shape, and the plain, natural voice of a
real person typing to strangers.

THE SHAPE
- First sentence: "I (<her age>F, <her race as she says it>) have been seeing <his name>
  (<his age>M, <his race as she says it>) for <how long>."
- Then the setup: her job and his, how they met, what matters to her. Then what he has been like.
- Then what happened, in order, the way she would tell a friend. Then what he asked for. Then
  her two sides. Then her question, as the last sentence.

HOW IT SOUNDS
- Her voice: the words she reaches for and the way she explains him (in THE BRIEF), lightly.
- His voice: when he speaks, he sounds like his lines in THE BRIEF, in his own words for this
  moment. At most two direct quotes, both his.
- Natural and a little untidy, the way people write online. Contractions are fine. Times of
  day, not clock times. Name a place or a brand only where it matters, at most two in the post.
- She says what happened and how she felt. She never explains what his behavior means, never
  names a pattern, and never sums up his sign at the end. Her doubt is a feeling ("I can't stop
  thinking about it"), not an analysis of him, and she does not keep pointing at how short a
  time it has been.
- Use only what is in the plan: no new person, object, place or event.
- 300 to 350 words. No em dashes, no semicolons. American English. Never words like red flag,
  toxic, gaslighting, manipulative, narcissist, love bombing or boundaries.

EXAMPLE POSTS (models of shape and voice; do not reuse their names, places, jobs or events):
{examples}

Answer with JSON: {{"post": "<the post>"}}"""

EDITOR_PROMPT = """You are the editor of a relationship-advice forum. You read a post once, as a stranger
would, and decide whether it makes sense. Be strict: fail anything a careful reader would
stumble on, and say exactly where.

Answer five questions about THE POST:
1. introduced: Is every person introduced (who they are to her) before they matter to the story?
2. details_used: Does every detail either set up the situation or come back later? A detail that
   does neither (a relative, an object, a place, a plan that goes nowhere) is a failure. Never
   count these as loose details: the opening line with both ages and how she describes their
   race or background, her job and his job, and how they met. Every post on this forum must
   have them.
3. one_story: Is it one story, every part growing from the same situation, not separate threads
   stuck together?
4. question_follows: Does the closing question follow from the last thing that happened, and is
   it a decision she actually faces?
5. context: Before the events, does the reader know who she is, who he is, how they met, and
   where and when things happen?

For each, ok is true or false; if false, problem names the exact sentence or detail and what is
wrong. Then fix says, in one or two sentences, the smallest change that would make all five true.

Answer with JSON:
{"introduced": {"ok": true, "problem": ""}, "details_used": {"ok": true, "problem": ""},
 "one_story": {"ok": true, "problem": ""}, "question_follows": {"ok": true, "problem": ""},
 "context": {"ok": true, "problem": ""}, "fix": ""}"""

EDITOR_QUESTIONS = ("introduced", "details_used", "one_story", "question_follows", "context")

REVISE_PROMPT = """Here is a forum post and an editor's notes on where it does not make sense. Change only
what the notes require. Keep the voice, the opening sentence, the people, the events and their
order, and his small sign. You may cut a detail that goes nowhere, introduce a person earlier,
add a sentence of context, or make the closing question follow from what happened. Do not add a
new person, object or event. Keep it 300 to 350 words, ending with her question. No em dashes or
semicolons, at most two direct quotes.

Answer with JSON: {"post": "<the post>"}"""

# One light line per zone: direction only (Lauren, 11 Dec: the zone is not that important).
ZONE_HINT = {
    "Snare": "warm and generous: attention, speed, doing things for her or planning for her. "
             "Nothing is used against her.",
    "Danger Zone": "a first small move that already costs her a little, said kindly or as a joke.",
    "High consequence, low predation": "no bad intent: a real difference between them that will "
                                       "cost her if it goes on.",
    "Mismatch": "no bad intent: they want different things, and neither is wrong.",
}

# Jobs, names, towns and premises already used in this run, so posts in one batch differ.
USED = {"jobs": [], "names": [], "towns": [], "premises": []}

_VICTIM_REF = None


def victim_reference(victim):
    """Her type's register, a few 'words she reaches for' and how she explains him."""
    global _VICTIM_REF
    if _VICTIM_REF is None:
        _VICTIM_REF = {}
        try:
            with open(VICTIM_REFERENCE_PATH, encoding="utf-8-sig", newline="") as fh:
                for r in csv.DictReader(fh):
                    _VICTIM_REF.setdefault((r.get("victim_type") or "").strip(), []).append(r)
        except OSError:
            pass
    rows = _VICTIM_REF.get((victim or "").strip(), [])
    pick = lambda kind, n: [(r.get("text") or "").strip() for r in rows
                            if (r.get("kind") or "").strip() == kind and (r.get("text") or "").strip()][:n]
    return {"register": " ".join(pick("register", 1)),
            "words": pick("words she reaches for", 3),
            "explains": pick("how she explains someone behaving badly", 2)}


def _line_text(r):
    return (r.get("his_language") or r.get("her_language") or r.get("victim_statement")
            or r.get("text") or "").strip()


def his_lines(player_lines, n=7):
    """His lightest lines first (cover, then faint leak): early stage only."""
    rows = list(player_lines or [])
    order = {"cover": 0, "faint leak": 1}
    rows.sort(key=lambda r: order.get((r.get("signal_strength") or "").strip(), 2))
    early = [r for r in rows if (r.get("signal_strength") or "").strip() in order] or rows
    return [t for t in (_line_text(r) for r in early) if t][:n]


def her_lines(victim_lines, n=4):
    return [t for t in (_line_text(r) for r in (victim_lines or [])) if t][:n]


def brief(P, cast, premise, player_lines=None, victim_lines=None):
    """The short brief for 3a: what a writer needs to plan one story that holds together."""
    c = lambda k: (cast.get(k) or "").strip()
    out = ["THE PREMISE (the one situation this post grows from):\n" + premise] if premise else []
    born = lambda x: "born outside the US" if x.lower().startswith("foreign") else ("born in the US" if x else "")
    rel = c("religion")
    her = ", ".join(filter(None, [c("age_band"), c("race_ethnicity"),
                                  rel if rel and rel.lower() not in ("none", "unaffiliated", "no religion") else "",
                                  c("social_class").lower(), born(c("nativity")),
                                  c("sexual_orientation") if "straight" not in c("sexual_orientation").lower() else "",
                                  "trans woman" if c("gender_identity").lower() == "transgender" else ""]))
    out.append(f"HER: {her}. Her community: {c('register')}.")
    him = ", ".join(filter(None, [c("him_age_band"), c("him_race_ethnicity"), c("him_social_class").lower(),
                                  born(c("him_nativity"))]))
    his_reg = c("his_register") or c("register")
    who = "SHE IS DATING A WOMAN (use she/her for the person she is dating). THE PERSON SHE IS DATING" \
        if c("partner_gender").lower() == "woman" else "HIM"
    out.append(f"{who}: {him}. His community: {his_reg}"
               + (" (never named in the post; it can show in how he talks)." if his_reg != c("register") else "."))
    if c("power_gap"):
        out.append("POWER GAP: " + c("power_gap") + ". It shows through who they are and what happens; "
                   "she never states it as a fact.")
    if c("how_long"):
        out.append("TOGETHER FOR: " + c("how_long") + ".")
    if c("region_hint"):
        out.append("REGION (pick one town): " + c("region_hint") + ".")
    rule = (P.type_rule(c("player")) if c("player") and hasattr(P, "type_rule") else None) or {}
    desc = (rule.get("plain_description") or "").strip()
    if c("player") and c("player").lower() != "none":
        out.append(f"HIS TYPE: {c('player')}. {desc} In this post he shows only the earliest, smallest "
                   "sign of this, the kind that appears in the first weeks and has a kind reading. "
                   "Not the full pattern.")
    lines = his_lines(player_lines)
    if lines:
        out.append("HIS LINES: what a man like him says early on (his voice and concerns; do not quote "
                   "word for word):\n" + "\n".join("- " + l for l in lines))
    ref = victim_reference(c("victim"))
    if c("victim"):
        out.append(f"HER TYPE: {c('victim')}. {ref['register']}"
                   + ("\nWords she reaches for: " + " ".join(ref["words"]) if ref["words"] else "")
                   + ("\nHow she explains him: " + " ".join(ref["explains"]) if ref["explains"] else ""))
    hl = her_lines(victim_lines)
    if hl:
        out.append("HER LINES: things a woman like her says (her voice; do not quote word for word):\n"
                   + "\n".join("- " + l for l in hl))
    if ZONE_HINT.get(c("zone")):
        out.append("THE TONE OF HIS EARLY SIGN: " + ZONE_HINT[c("zone")])
    used = [f"{k}: {', '.join(v)}" for k, v in USED.items() if v and k != "premises"]
    if used:
        out.append("ALREADY USED IN THIS BATCH (choose something else): " + "; ".join(used) + ".")
    return "\n\n".join(out)


def load_examples():
    """[(player_type, post)] from examples/*.md: the approved Tripp post first, then the
    hand-written ones. A file names its type on a line 'Player type: <type>.'"""
    out = []
    for path in sorted(EXAMPLES_DIR.glob("*.md"), key=lambda p: (not p.name.startswith("gold_"), p.name)):
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            continue
        m = re.search(r"^Player type:\s*([^.\n]+)", text, re.M)
        paras = [p.strip() for p in text.split("\n\n") if p.strip()]
        start = next((i for i, p in enumerate(paras) if p.startswith("I (")), None)
        if start is not None:
            out.append(((m.group(1).strip() if m else ""), "\n\n".join(paras[start:])))
    return out


def examples_for(player, n=2):
    """Up to n example posts, never one written for this post's own player type (so the
    model cannot copy its situation)."""
    keep = [post for ptype, post in load_examples() if ptype.lower() != (player or "").strip().lower()]
    return "\n\n---\n\n".join(keep[:n])


def make_premise(P, cast):
    """Only when tools/premises.csv has nothing for this player type yet."""
    rows = []
    try:
        with open(PREMISES_PATH, encoding="utf-8-sig", newline="") as fh:
            rows = [r for r in csv.DictReader(fh) if (r.get("premise") or "").strip()]
    except OSError:
        pass
    shown = "\n".join(f"- {r['player_type']}: {r['premise']}" for r in rows[::4][:4])
    rule = (P.type_rule(cast.get("player", "")) if hasattr(P, "type_rule") else None) or {}
    user = (f"HIS TYPE: {cast.get('player', '')}. {(rule.get('plain_description') or '').strip()}\n"
            f"TOGETHER FOR: {cast.get('how_long', '')}."
            + ("\nALREADY USED (choose a different situation): " + " | ".join(USED["premises"])
               if USED["premises"] else ""))
    out = P.ask_json(PREMISE_PROMPT.format(examples=shown or "(none yet)"), user)
    p = out.get("premise", "") if isinstance(out, dict) else ""
    return p.strip() if isinstance(p, str) else ""


def make_outline(P, story_brief, note=""):
    out = P.ask_json(OUTLINE_PROMPT, story_brief + (("\n\nREWRITE NOTE: " + note) if note else ""))
    return out if isinstance(out, dict) else {}


def write_post(P, outline, cast, story_brief):
    plan = dict(outline)
    plan["how_long"] = cast.get("how_long", "")
    system = POST_PROMPT.format(examples=examples_for(cast.get("player")))
    return _post(P.ask_json(system, "THE BRIEF:\n" + story_brief + "\n\nTHE PLAN:\n"
                            + json.dumps(plan, indent=1, ensure_ascii=False)))


def _yes(v):
    return v is True or (isinstance(v, str) and v.strip().lower() in ("true", "yes"))


def editor_problems(verdict):
    """The editor's failed questions as 'question: problem' lines (empty if all five pass).
    An answer that is not a dict counts as passed and is logged by the caller."""
    if not isinstance(verdict, dict):
        return []
    probs = []
    for q in EDITOR_QUESTIONS:
        a = verdict.get(q)
        if isinstance(a, dict) and not _yes(a.get("ok")):
            probs.append(f"{q}: {(a.get('problem') or 'not ok').strip()}")
    return probs


def edit(P, post, log):
    """The editor's five questions, then at most EDITOR_FIXES revisions with its notes.
    Returns (post, remaining problems, history)."""
    history, problems = [], []
    for i in range(EDITOR_FIXES + 1):
        verdict = P.ask_json(EDITOR_PROMPT, "THE POST:\n" + post, temperature=0.2)
        problems = editor_problems(verdict)
        history.append({"post": post, "verdict": verdict, "passed": not problems})
        log("step 3a", "editor: " + ("PASS" if not problems else "FAIL " + "; ".join(problems)[:300])
            + ("" if isinstance(verdict, dict) else " (no usable answer, counted as a pass)"))
        if not problems or i == EDITOR_FIXES:
            break
        fix = (verdict.get("fix") or "").strip() if isinstance(verdict, dict) else ""
        revised = _post(P.ask_json(REVISE_PROMPT, "THE EDITOR'S NOTES:\n- " + "\n- ".join(problems)
                                   + (f"\nSmallest fix: {fix}" if fix else "") + "\n\nTHE POST:\n" + post,
                                   temperature=0.4))
        if not revised:
            break
        revised, f_issues = fix_form(P, revised, log)
        if f_issues:
            break
        log("step 3a", f"revised with the editor's notes ({i + 1}/{EDITOR_FIXES})")
        post = revised
    return post, problems, history


def remember(outline, premise=""):
    for key, fields in (("jobs", ("her_job", "his_job")), ("names", ("his_name",)), ("towns", ("town",))):
        for f in fields:
            v = str(outline.get(f) or "").strip()
            if v and v not in USED[key]:
                USED[key].append(v)
    if premise and premise not in USED["premises"]:
        USED["premises"].append(premise)


def word_count(text):
    """Same count as team1_pipeline.word_count, so the two never disagree."""
    return len(re.findall(r"\b\w+\b", text))


def form_issues(post):
    """Rules about the text itself. Fixed on the text, never by the tagger."""
    issues = []
    n = word_count(post)
    if n < WORDS_MIN or n > WORDS_MAX:
        issues.append(f"it is {n} words; it must be 300 to 360")
    if "—" in post or ";" in post:
        issues.append("it has an em dash or a semicolon")
    quotes = post.count("“") + post.count('"') // 2
    if quotes > 2:
        issues.append(f"it has {quotes} direct quotes; at most 2")
    if not re.match(r"^\s*(I|My)\b.{0,60}\(\d{2}F", post):
        issues.append("the first line must give her age and sex, e.g. 'I (34F, Black)'")
    tail = [s for s in re.split(r"(?<=[.!?])\s+", post.strip()) if s.strip()]
    last = tail[-1] if tail else ""
    if not last.endswith("?"):
        issues.append("it does not end with her question")
    elif word_count(last) >= 25:
        issues.append(f"the closing question is {word_count(last)} words; under 25")
    m = LABELS.search(post)
    if m:
        issues.append(f"it uses the label '{m.group(0)}'; she would not use clinical or internet-advice words")
    names = sorted({w for w in re.findall(r"\b[A-Z][a-z]+\b", post) if w in PLAYER_NAMES})
    if names:
        issues.append(f"it uses {', '.join(names)}, which are FIA player-type names; change the name")
    return issues


def _post(out):
    p = out.get("post", "") if isinstance(out, dict) else ""
    return p.strip() if isinstance(p, str) else ""


def fix_form(P, post, log):
    """Step 3d: up to FORM_FIXES calls. Returns (post, remaining issues)."""
    issues = form_issues(post)
    for i in range(FORM_FIXES):
        if not issues:
            break
        log("step 3d", f"form: {'; '.join(issues)} (fix {i + 1}/{FORM_FIXES})")
        fixed = _post(P.ask_json(FIX_PROMPT, "RULES IT BREAKS:\n- " + "\n- ".join(issues) + "\n\nTHE POST:\n" + post,
                                 temperature=0.4))
        if fixed:
            post = fixed
        issues = form_issues(post)
    return post, issues


def is_zone_warning(issue, cast):
    """Lauren, 11 Dec: the zone is not that important. The tag checks that come from
    the zone rules (P.validate) are kept with the post as warnings, never failures."""
    zone = (cast.get("zone") or "").strip()
    return bool(zone and issue.startswith(zone + ":")) or "low-predation post" in issue


def tag(P, system_prompt, user_msg, post, cast, log):
    """Step 3b: tag the finished post. The text can never drift: it is put back after the call.

    Returns (result, issues, zone_warnings). Snippet-count failures are left for the
    caller (too few means top up, not retag); everything else but the zone warnings
    is retried here.
    """
    block = TAG_BLOCK.format(lo=SNIPPETS_MIN, aim=SNIPPETS_AIM, hi=SNIPPETS_MAX, post=post)
    correction = ""
    result, issues, warnings = {}, ["not tagged"], []
    for attempt in range(TAG_RETRIES + 1):
        result, _ = P.generate_scenario(system_prompt, user_msg + block + correction)
        result = P.flatten_nested_scenario(result)
        result["scenario"] = post
        result = P.normalize_result(result)
        found = P.validate(result, cast)
        warnings = [i for i in found if is_zone_warning(i, cast)]
        issues = [i for i in found if not is_zone_warning(i, cast)]
        n = len(result.get("snippets") or [])
        retry = [i for i in issues if not (n < SNIPPETS_MIN and "snippets (must be" in i)]
        if not retry:
            break
        if attempt < TAG_RETRIES:
            log("step 3b", f"tagging failed {len(retry)} checks, retagging ({attempt + 1}/{TAG_RETRIES}): "
                           + "; ".join(retry[:6]))
            correction = ("\n\nYOUR PREVIOUS TAGGING FAILED THESE CHECKS:\n- " + "\n- ".join(retry)
                          + "\n\nThe post stays exactly as it is. Fix the tags only"
                          + (f" (if there are more than {SNIPPETS_MAX} snippets, keep the {SNIPPETS_AIM} strongest)"
                             if n > SNIPPETS_MAX else "") + ", and return the whole JSON again.")
    if warnings:
        log("step 3b", f"zone rules (kept as warnings, not failures): {'; '.join(warnings)[:300]}")
    return result, issues, warnings


def make_post(P, system_prompt, user_msg, story_msg, cast, log, player_lines=None, victim_lines=None):
    """Steps 3a to 3e for one cast.

    Returns a dict:
      status         'ok' or 'rejected'
      result         the tagged result (same shape as the old one-call output)
      failures       why it was rejected (empty if ok)
      zone_warnings  the zone rules the tags break (kept, not enforced)
      steps          premise, outline, post_draft, editor_check, post_topped_up, reader_test
      attempts       every draft with its checks, for outputs/rejected/
    """
    premise_id = (cast.get("premise_id") or "").strip()
    premise = (cast.get("premise") or "").strip()
    if not premise:
        premise = make_premise(P, cast)
        premise_id = "written by the model"
        log("step 3a", f"premise (none approved for {cast.get('player')} yet): {premise}")
    else:
        log("step 3a", f"premise {premise_id or '(from the plan)'}: {premise}")
    note = ""
    attempts = []
    last = None
    story_brief = brief(P, cast, premise, player_lines, victim_lines)
    for attempt in range(READER_REWRITES + 1):
        again = f" (rewrite {attempt}/{READER_REWRITES})" if attempt else ""
        log("step 3a", "outline: setup, what he's been like, the thread, what he asks, her dilemma" + again)
        outline = make_outline(P, story_brief, note)
        remember(outline, premise)
        log("step 3a", f"post from the outline ({len(outline.get('thread') or [])} moments, "
                       f"{outline.get('his_name', '?')}, {outline.get('town', '?')})")
        draft = write_post(P, outline, cast, story_brief)
        post, issues = fix_form(P, draft, log)
        steps = {"premise_id": premise_id, "premise": premise, "outline": outline, "post_draft": draft,
                 "editor_check": [], "post_topped_up": ""}
        if issues:
            attempts.append({"post": post, "outline": outline, "form_failures": issues})
            note = "The last version broke these rules: " + "; ".join(issues) + ". Plan a simpler thread."
            last = ("form", issues, {}, steps, [])
            continue

        post, problems, history = edit(P, post, log)
        steps["editor_check"] = history
        if problems:
            attempts.append({"post": post, "outline": outline, "editor_check": history})
            note = ("An editor reading the last version found: " + "; ".join(problems)
                    + ". Plan it so this cannot happen.")
            last = ("editor", ["editor: " + p for p in problems], {}, steps, [])
            continue

        log("step 3b", f"tagging the finished post ({word_count(post)} words)")
        result, issues, zone_warnings = tag(P, system_prompt, user_msg, post, cast, log)
        n = len(result.get("snippets") or [])
        if n < SNIPPETS_MIN and not [i for i in issues if "snippets (must be" not in i]:
            log("step 3c", f"only {n} snippets; sharpening moments already in the story")
            topped = _post(P.ask_json(TOP_UP_PROMPT, "THE CAST:\n" + story_brief + "\n\nTHE POST:\n" + post,
                                      temperature=0.5))
            topped, f_issues = fix_form(P, topped or post, log)
            if not f_issues:
                post = topped
                steps["post_topped_up"] = topped
                result, issues, zone_warnings = tag(P, system_prompt, user_msg, post, cast, log)
        if issues:
            attempts.append({"post": post, "outline": outline, "tag_failures": issues})
            last = ("tag", issues, result, steps, zone_warnings)
            break      # a tagging failure is not the story's fault: do not rewrite it

        log("step 3e", "reader test: three untrained, three expert readers")
        rt = reader_test(post, (cast.get("zone") or "").strip(), P.ask_json)
        # Lauren, 11 Dec: the zone is not that important. Only "too obvious" sends a post back;
        # the experts' zone is kept in the JSON for reading, not enforced.
        blocking = [r for r in rt["failed_because"] if r != "zone_unclear"]
        rt["zone_enforced"] = False
        rt["passed"] = not blocking
        steps["reader_test"] = rt
        attempts.append({"post": post, "outline": outline, "reader_test": rt})
        log("step 3e", f"untrained average {rt['untrained_average']} (highest {rt['untrained_highest']}), "
                       f"experts {rt['expert_zones']}, cast as {rt['intended_zone']} (not enforced): "
                       + ("PASS" if rt["passed"] else "FAIL " + ", ".join(blocking)))
        if rt["passed"]:
            return {"status": "ok", "result": result, "failures": [], "zone_warnings": zone_warnings,
                    "steps": steps, "attempts": attempts}
        note = reader_feedback({**rt, "failed_because": blocking}) + " Plan a lighter version of his sign."
        last = ("readers", ["reader test: " + ", ".join(blocking)], result, steps, zone_warnings)

    kind, failures, result, steps, zone_warnings = last
    return {"status": "rejected", "result": result, "failures": failures, "zone_warnings": zone_warnings,
            "steps": steps, "attempts": attempts, "failed_at": kind}
