"""Story first, snippets second (step 3 of the pipeline). 11 Dec 2026.

Lauren, 10 Dec: "create the story and then snipify it." The old step 3 made
one call that wrote the post and its 17 to 24 snippets together; to fill the
snippet table the model added facts that existed only to be tagged, so posts
read like lists.

Lauren, 11 Dec, after the first four story-first posts ("very bad and almost
unreadable", no sense of where you are, cakes everywhere): first a followable
outline, then the language for the characters, then snippets if there are too
few. The zone is not a gate; most posts are very early and ambivalent, and the
player shows only the first small signs of his type. So step 3a is now three
calls on a short brief (not the full profile):

  3a  outline  a plan a stranger can follow: the scene first (where, when,
               who, why), then 5 to 7 beats, his one small early sign, her question
      plain    the post written plainly from the outline
      voice    his and her wording changed to sound like their types; nothing bigger
  3d  form    fix length, dashes, opening, question, player-type names (only if needed)
  3b  tag     tag the finished post without changing a word (full material)
  3c  top up  only if fewer than 12 snippets: a few signals inside moments
              already in the story, then tag again
  3e  readers three untrained and three expert readers, blind. Only the
              untrained test can send a post back (too obvious); the experts'
              zone is recorded, not enforced. Back to 3a at most twice.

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

STORY_PROMPT_PATH = HERE / "FIA_Story_Prompt_v6.md"
GOLD_EXAMPLE_PATH = HERE / "examples" / "gold_snare_tripp.md"
VICTIM_REFERENCE_PATH = HERE / "3_FIA_Victim_Types_REFERENCE_27Nov2026.csv"

SNIPPETS_MIN = 12
SNIPPETS_MAX = 24
WORDS_MIN = 280          # hard limits; the prompts ask for 300 to 360
WORDS_MAX = 380
FORM_FIXES = 2           # calls to fix the form of one draft before it counts as failed
TAG_RETRIES = 2          # tagging retries on the same post
READER_REWRITES = 2      # Lauren's rule in the instructions: rewrite at most twice, then reject

PLAYER_NAMES = ["Morgan", "Marley", "Evan", "Devin", "Corey", "Noel", "Ainsley", "Sam", "Nico",
                "Alex", "Charlie", "Avery", "Blake", "Drew", "Parker", "Toby", "Bailey"]
LABELS = re.compile(r"\b(gaslight\w*|narcissis\w*|manipulat\w*|toxic|red flags?|love.?bomb\w*|abusive|"
                    r"codependen\w*|trauma.?bond\w*|DARVO|boundar(y|ies))\b", re.I)

TOP_UP_PROMPT = """Here is a forum post and the cast it was written from. Keep the same event, people,
order and voice. Work more signals into moments that are already in the story, adding only a few
small signals: what the player said and how, how other people reacted, a small detail of a
gesture, a named place that shows class, how she explained it to herself or to someone else.
Never add a new event, a new storyline, or a fact that does nothing in the story. Every addition
must still read as ordinary or nice to an untrained reader. Keep 300 to 380 words. Do not use
any of the player-type first names. No em dashes or semicolons. Keep the closing question.

As an example of the size of the additions, these were added to an approved post: "He remembered
my mother's name after hearing it once", "the one I keep telling you about", "that his ex made
everything a negotiation", "It was exactly my size", "One of the women at dinner said he must be
serious about me", "My sister thinks I've hit the jackpot", "before it's gone". Do not copy them.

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
Between {lo} and {hi} snippets; if the post has fewer real signals than {lo}, tag only
the real ones.

THE POST:
{post}"""

# ---------------------------------------------------------------------------
# 3a in three calls (Lauren, 11 Dec): outline, plain story, voice.
# ---------------------------------------------------------------------------

OUTLINE_PROMPT = """You plan one short first-person post for a relationship-advice forum, written by a woman
about someone she started dating recently. Write only the plan, not the post.

WHAT THE POST IS FOR
It shows the very first, small signs of one kind of person (HIS TYPE in the brief). It is early:
a few weeks to a few months; they are not engaged and do not live together. Nothing has gone
badly wrong. A hopeful woman who wants to be chosen would read it as sweet, normal or a little
quirky; a woman who has seen this before would notice something. His sign is the earliest,
smallest version of his type, the kind that shows in the first weeks and has a kind reading.
Never the full pattern: no threats, insults, violence, sexual pressure, punishment, or anything
a friend would call abuse.

THE PLAN MUST BE A STORY A STRANGER CAN FOLLOW ON ONE READ
- Scene first. Before anything happens, the reader knows where she is (a named, real place:
  the town and the specific spot), when (day and time of day), who is there, and why they are
  there. That is the first beat.
- One situation, THE KERNEL, told in the order it happened, in one afternoon, evening or
  weekend. At most one short earlier moment, and say when it was.
- 5 to 7 beats. Each beat is one plain sentence: who does what, where. If the place changes,
  the beat says where they are now.
- One clear moment where he shows his small early sign. It sits inside the situation and has a
  kind reading.
- She notices it, explains it to herself kindly, and is still a little unsure.
- It ends on one question she is actually unsure about, under 25 words, coming out of that moment.
- Only the people the story needs: her, him, at most two others. Do not give her children, an
  ex-husband or relatives unless the kernel or the brief mentions them.
- Concrete details: real place names, a specific object, the time. Nothing generic.
- Do not build the story around food, a meal, a cake, a party or a birthday unless the kernel
  says so.

ALSO CHOOSE
- his first name: fits his age and background; never one of Morgan, Marley, Evan, Devin, Corey,
  Noel, Ainsley, Sam, Nico, Alex, Charlie, Avery, Blake, Drew, Parker, Toby, Bailey; not a name
  in ALREADY USED
- her job and his job: fit their class and region; not a job in ALREADY USED
- the town: in the region given

Answer with JSON:
{"his_name": "", "her_age": 0, "his_age": 0, "her_job": "", "his_job": "", "town": "",
 "scene": "<where, when, who, why, in one sentence>",
 "beats": ["<beat 1: the scene>", "..."],
 "his_sign": "<his one small early sign, in one sentence>",
 "her_question": "<her closing question>"}"""

PLAIN_PROMPT = """You write a first-person post for a relationship-advice forum from a plan. Follow the
plan's beats in their order. Write the way a woman types a forum post: plain sentences, her own
feelings, one thing per sentence. The reader must always know where they are.

- First sentence: "I (<her age>F, <her race>) have been seeing <his name> (<his age>M, <his race>)
  for <how long>." Second sentence: their two jobs, plainly.
- Then the scene, before anything happens: where she is, when, who is there and why.
- When the place or time changes, say so first ("In the car on the way back, ...").
- Report most of what people said in her words. At most two direct quotes.
- End with her question from the plan, as the last sentence.
- 300 to 340 words. No em dashes, no semicolons. American English.
- Never use words like red flag, toxic, gaslighting, manipulative, narcissist, love bombing or
  boundaries. She would not.

EXAMPLE OF THE REGISTER (do not copy any line, name, place or event):
{example}

Answer with JSON: {{"post": "<the post>"}}"""

VOICE_PROMPT = """You adjust the wording of a finished forum post so that each person sounds like who
they are. Keep every event, the order, the places, the people, the opening sentence, the closing
question and the length (within 20 words). Change wording only.

HIM: what he says, and how she reports it, should sound like HIS TYPE at the very start: the
earliest, lightest form, the version that shows in the first weeks. Use the example lines for his
voice and his concerns, but put them in his own words for this moment. At most one of his lines
may stay close to an example.
HER: her sentences should sound like HER TYPE: the words she reaches for, what she notices, how
she explains him kindly.

Do not make anything bigger or darker, and add no new event. A hopeful reader should still find
him sweet, normal or a little quirky. At most two direct quotes. No em dashes, no semicolons. No
words like red flag, toxic, gaslighting, manipulative, narcissist, love bombing or boundaries.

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

# Jobs, names and towns already used in this run, so posts in one batch differ.
USED = {"jobs": [], "names": [], "towns": []}

_VICTIM_REF = None


def victim_reference(victim):
    """Her type's register and a few of its 'words she reaches for' lines."""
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


def brief(P, cast, player_lines=None, victim_lines=None):
    """The short brief for 3a: what a writer needs to plan one followable story."""
    c = lambda k: (cast.get(k) or "").strip()
    out = []
    kernel = c("family_surface")
    if kernel:
        out.append("THE KERNEL (the situation this post is about):\n" + kernel)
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
        out.append("WHAT A MAN LIKE HIM SAYS EARLY ON (his voice and concerns; do not quote word for word):\n"
                   + "\n".join("- " + l for l in lines))
    ref = victim_reference(c("victim"))
    if c("victim"):
        out.append(f"HER TYPE: {c('victim')}. {ref['register']}"
                   + ("\nWords she reaches for: " + " ".join(ref["words"]) if ref["words"] else ""))
    hl = her_lines(victim_lines)
    if hl:
        out.append("THINGS A WOMAN LIKE HER SAYS (her voice; do not quote word for word):\n"
                   + "\n".join("- " + l for l in hl))
    if ZONE_HINT.get(c("zone")):
        out.append("THE TONE OF HIS EARLY SIGN: " + ZONE_HINT[c("zone")])
    used = [f"{k}: {', '.join(v)}" for k, v in USED.items() if v]
    if used:
        out.append("ALREADY USED IN THIS BATCH (choose something else): " + "; ".join(used) + ".")
    return "\n\n".join(out)


def _gold_example():
    try:
        text = GOLD_EXAMPLE_PATH.read_text(encoding="utf-8")
    except OSError:
        return ""
    paras = [p.strip() for p in text.split("\n\n") if p.strip()]
    return "\n\n".join(p for p in paras if p.startswith("I (") or not (p.startswith("#") or p.startswith("Used by")))


def make_outline(P, story_brief, note=""):
    out = P.ask_json(OUTLINE_PROMPT, story_brief + (("\n\nREWRITE NOTE: " + note) if note else ""))
    return out if isinstance(out, dict) else {}


def write_plain(P, outline, cast):
    plan = dict(outline)
    plan["her_race"] = cast.get("race_ethnicity", "")
    plan["his_race"] = cast.get("him_race_ethnicity", "")
    plan["how_long"] = cast.get("how_long", "")
    system = PLAIN_PROMPT.format(example=_gold_example())
    return _post(P.ask_json(system, "THE PLAN:\n" + json.dumps(plan, indent=1, ensure_ascii=False)))


def voice(P, post, story_brief):
    voiced = _post(P.ask_json(VOICE_PROMPT, "THE BRIEF:\n" + story_brief + "\n\nTHE POST:\n" + post,
                              temperature=0.5))
    return voiced or post


def remember(outline):
    for key, fields in (("jobs", ("her_job", "his_job")), ("names", ("his_name",)), ("towns", ("town",))):
        for f in fields:
            v = str(outline.get(f) or "").strip()
            if v and v not in USED[key]:
                USED[key].append(v)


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


def write_story(P, story_msg, note=""):
    system = re.sub(r"^\s*<!--.*?-->\s*", "", STORY_PROMPT_PATH.read_text(encoding="utf-8"), count=1, flags=re.S)
    user = story_msg + (("\n\nREWRITE. " + note) if note else "")
    return _post(P.ask_json(system, user))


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


def tag(P, system_prompt, user_msg, post, cast, log):
    """Step 3b: tag the finished post. The text can never drift: it is put back after the call.

    Returns (result, issues). Snippet-count failures are left for the caller
    (too few means top up, not retag); everything else is retried here.
    """
    block = TAG_BLOCK.format(lo=SNIPPETS_MIN, hi=SNIPPETS_MAX, post=post)
    correction = ""
    result, issues = {}, ["not tagged"]
    for attempt in range(TAG_RETRIES + 1):
        result, _ = P.generate_scenario(system_prompt, user_msg + block + correction)
        result = P.flatten_nested_scenario(result)
        result["scenario"] = post
        result = P.normalize_result(result)
        issues = P.validate(result, cast)
        n = len(result.get("snippets") or [])
        retry = [i for i in issues if not (n < SNIPPETS_MIN and "snippets (must be" in i)]
        if not retry:
            break
        if attempt < TAG_RETRIES:
            log("step 3b", f"tagging failed {len(retry)} checks, retagging ({attempt + 1}/{TAG_RETRIES}): "
                           + "; ".join(retry[:6]))
            correction = ("\n\nYOUR PREVIOUS TAGGING FAILED THESE CHECKS:\n- " + "\n- ".join(retry)
                          + "\n\nThe post stays exactly as it is. Fix the tags only"
                          + (f" (if there are more than {SNIPPETS_MAX} snippets, keep the {SNIPPETS_MAX} strongest)"
                             if n > SNIPPETS_MAX else "") + ", and return the whole JSON again.")
    return result, issues


def make_post(P, system_prompt, user_msg, story_msg, cast, log, player_lines=None, victim_lines=None):
    """Steps 3a to 3e for one cast.

    Returns a dict:
      status       'ok' or 'rejected'
      result       the tagged result (same shape as the old one-call output)
      failures     why it was rejected (empty if ok)
      steps        outline, post_plain, post_draft (voiced), post_topped_up and reader_test
      attempts     every draft with its reader results, for outputs/rejected/
    """
    note = ""
    attempts = []
    last = None
    story_brief = brief(P, cast, player_lines, victim_lines)
    for attempt in range(READER_REWRITES + 1):
        again = f" (rewrite {attempt}/{READER_REWRITES})" if attempt else ""
        log("step 3a", "outline: the scene, the beats, his small early sign" + again)
        outline = make_outline(P, story_brief, note)
        remember(outline)
        log("step 3a", f"plain story from the outline ({len(outline.get('beats') or [])} beats, "
                       f"{outline.get('his_name', '?')}, {outline.get('town', '?')})")
        plain = write_plain(P, outline, cast)
        log("step 3a", f"voice: his and her wording for their types ({word_count(plain)} words before)")
        draft = voice(P, plain, story_brief)
        post, issues = fix_form(P, draft, log)
        steps = {"outline": outline, "post_plain": plain, "post_draft": draft, "post_topped_up": ""}
        if issues:
            attempts.append({"post": post, "outline": outline, "form_failures": issues})
            note = "The last version broke these rules: " + "; ".join(issues) + ". Plan fewer, simpler beats."
            last = ("form", issues, {}, steps)
            continue

        log("step 3b", f"tagging the finished post ({word_count(post)} words)")
        result, issues = tag(P, system_prompt, user_msg, post, cast, log)
        n = len(result.get("snippets") or [])
        if n < SNIPPETS_MIN and not [i for i in issues if "snippets (must be" not in i]:
            log("step 3c", f"only {n} snippets; topping up inside moments already in the story")
            topped = _post(P.ask_json(TOP_UP_PROMPT, "THE CAST:\n" + story_brief + "\n\nTHE POST:\n" + post,
                                      temperature=0.5))
            topped, f_issues = fix_form(P, topped or post, log)
            if not f_issues:
                post = topped
                steps["post_topped_up"] = topped
                result, issues = tag(P, system_prompt, user_msg, post, cast, log)
        if issues:
            attempts.append({"post": post, "tag_failures": issues})
            last = ("tag", issues, result, steps)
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
            return {"status": "ok", "result": result, "failures": [], "steps": steps, "attempts": attempts}
        note = reader_feedback({**rt, "failed_because": blocking}) + " Plan a lighter version of his sign."
        last = ("readers", ["reader test: " + ", ".join(blocking)], result, steps)

    kind, failures, result, steps = last
    return {"status": "rejected", "result": result, "failures": failures, "steps": steps,
            "attempts": attempts, "failed_at": kind}
