"""Story first, snippets second (step 3 of the pipeline). 11 Dec 2026.

Lauren, 10 Dec: "create the story and then snipify it." The old step 3 made
one call that wrote the post and its 17 to 24 snippets together; to fill the
snippet table the model added facts that existed only to be tagged, so posts
read like lists. This module splits that call:

  3a  write   the post only, as one event a stranger can follow
  3d  form    fix length, dashes, opening, question, player-type names (only if needed)
  3b  tag     tag the finished post without changing a word
  3c  top up  only if fewer than 12 snippets: a few signals inside moments
              already in the story, then tag again
  3e  readers three untrained and three expert readers, blind; if the post
              fails, back to 3a with the readers' reasons, at most twice

See docs/STORY_FIRST_INSTRUCTIONS.md for the reasons and the wording.
team1_pipeline.py calls make_post(); the pipeline module is passed in as P
so this file never imports it (it runs as __main__).
"""

import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "tools"))
from ambiguity_test import reader_test, feedback as reader_feedback   # noqa: E402

STORY_PROMPT_PATH = HERE / "FIA_Story_Prompt_v6.md"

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


def make_post(P, system_prompt, user_msg, story_msg, cast, log):
    """Steps 3a to 3e for one cast.

    Returns a dict:
      status       'ok' or 'rejected'
      result       the tagged result (same shape as the old one-call output)
      failures     why it was rejected (empty if ok)
      steps        post_draft, post_topped_up and reader_test, for the final JSON
      attempts     every draft with its reader results, for outputs/rejected/
    """
    note = ""
    attempts = []
    last = None
    for attempt in range(READER_REWRITES + 1):
        log("step 3a", "writing the story" + (f" (rewrite {attempt}/{READER_REWRITES})" if attempt else ""))
        draft = write_story(P, story_msg, note)
        post, issues = fix_form(P, draft, log)
        steps = {"post_draft": draft, "post_topped_up": ""}
        if issues:
            attempts.append({"post": post, "form_failures": issues})
            note = "The last version broke these rules: " + "; ".join(issues) + "."
            last = ("form", issues, {}, steps)
            continue

        log("step 3b", f"tagging the finished post ({word_count(post)} words)")
        result, issues = tag(P, system_prompt, user_msg, post, cast, log)
        n = len(result.get("snippets") or [])
        if n < SNIPPETS_MIN and not [i for i in issues if "snippets (must be" not in i]:
            log("step 3c", f"only {n} snippets; topping up inside moments already in the story")
            topped = _post(P.ask_json(TOP_UP_PROMPT, "THE CAST:\n" + story_msg + "\n\nTHE POST:\n" + post,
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
        steps["reader_test"] = rt
        attempts.append({"post": post, "reader_test": rt})
        log("step 3e", f"untrained average {rt['untrained_average']} (highest {rt['untrained_highest']}), "
                       f"experts {rt['expert_zones']}, want {rt['intended_zone']}: "
                       + ("PASS" if rt["passed"] else "FAIL " + ", ".join(rt["failed_because"])))
        if rt["passed"]:
            return {"status": "ok", "result": result, "failures": [], "steps": steps, "attempts": attempts}
        note = reader_feedback(rt)
        last = ("readers", ["reader test: " + ", ".join(rt["failed_because"])], result, steps)

    kind, failures, result, steps = last
    return {"status": "rejected", "result": result, "failures": failures, "steps": steps,
            "attempts": attempts, "failed_at": kind}
