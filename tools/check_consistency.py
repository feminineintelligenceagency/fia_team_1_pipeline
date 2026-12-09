"""Reads finished posts and lists anything in them that cannot all be true.

Lauren, 6 Dec 2026: in S3-007 the bakery had closed, and then she "handled" the
cupcake pickup anyway. The pipeline's checks are about form (length, tags, zone)
and never read the story for sense. This tool does, with one separate model call
per post that sees only the post and the cast line, not the prompt that wrote it.

  python tools/check_consistency.py                       # every outputs/*_final.json
  python tools/check_consistency.py outputs/S3-007_final.json

Writes outputs/consistency_report.md and prints a one-line verdict per post.
Uses the same OpenAI key (.env) and model as the pipeline.
"""
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

try:
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
except ImportError:
    pass

from openai import OpenAI  # noqa: E402

# Lauren, 9 Dec 2026: the checker gets her 17 Snare moves by name (tools/fia_tags.json),
# so that taking over tasks, playing the protector or future faking are not read as Danger.
SNARE_MOVES = json.loads((ROOT / "tools" / "fia_tags.json").read_text(encoding="utf-8"))["snare_moves"]
ZONES = ["Danger Zone", "Snare", "High consequence, low predation", "Mismatch"]

MODEL = os.environ.get("FIA_CHECK_MODEL") or os.environ.get("OPENAI_GENERATOR_MODEL") or "gpt-5.4-mini-2026-03-17"

INSTRUCTIONS = """You check short first-person posts for internal consistency. You do not judge
style, tone or whether the post is realistic in general. You only look for things in
the post that cannot all be true at once, or that contradict the facts given about
the people.

List every problem of these kinds:
- something happens that an earlier sentence made impossible (a shop that had closed is
  then used; a person is in two places at once; a car she does not have is driven by her)
- the order of events or the timing does not add up (days of the week, "yesterday" vs
  "last week", how long they have known each other)
- a number, name, job, age or relationship changes partway through
- a detail contradicts the CAST FACTS given below the post
- someone knows something they could not have known in the story

For each problem, quote the exact words from the post (short) and say in one plain
sentence what does not fit. Do not invent problems: if a sentence can reasonably be
read as consistent, it is consistent. If there are none, return an empty list.

Then, separately, read the post as a careful reader would and say which of these four
zones it reads as, judging only by what the partner does, not by how dramatic it is:
- Danger Zone: something small is already being used against her, often in a form that
  sounds nice: a comparison that flatters her, a neg inside a compliment, a fallacy said
  warmly, a sweet-sounding guilt trip, a romantic gesture that pushes past what she said,
  dismissing or overriding her when she objects, or repeating a controlling or
  disrespectful act after she objected.
  A Danger post may also contain Snare moves; it is Danger as soon as one of these is
  present. Spending her money or money they share (rent, bills) on an addiction is
  Danger. A lapse driven by addiction, impulsivity or poor follow-through that costs
  the partner's own money, time or promises, which the partner owns and does not turn
  on her, is not Danger by itself.
- Snare: the setup with nothing yet used against her. These moves are Snare, not Danger,
  even when the partner takes over, decides or speaks ahead of her:
{snare_list}
- High consequence, low predation: a real cost to her, but the partner is not working her
  and does not dominate her (forgetting, overcommitting, saying too much, their own rigidity).
- Mismatch: the partner is simply not that interested, or they want different things.

Separately, say whether the post is early and subtle, as this set requires. The bar:
experienced women on a dating-advice forum such as Burned Haystack would spot it, but a
woman eager to be chosen, who gives the partner every benefit of the doubt, would think
it is fine. In particular: they have
been together weeks to a few months, and a casual reader could still explain away what
the partner does. Set "late_or_obvious" to true if they are married, engaged, living
together or together over a year, or if anything the partner does already sounds like
abuse rather than a nice gesture or an ordinary remark (threats, punishment, monitoring,
cutting her off from people, taking her money, insults, sexual pressure).

Answer only with JSON:
{"problems": [{"quote": "...", "problem": "..."}],
 "zone_read": "<one of the four>", "zone_reason": "<one sentence, quoting the partner's key move>",
 "late_or_obvious": true or false, "late_reason": "<one sentence, or empty>"}"""
INSTRUCTIONS = INSTRUCTIONS.replace("{snare_list}", "\n".join(f"  - {m}" for m in SNARE_MOVES))


def cast_facts(d):
    # zone and player type are left out on purpose: the zone reading must be blind
    keys = ["age_band", "race_ethnicity", "social_class", "nativity", "religion", "register",
            "how_long", "partner_gender", "power_gap",
            "him_age_band", "him_race_ethnicity", "him_social_class", "him_nativity"]
    meta = dict(d.get("cast") or {})
    label = {"how_long": "how long they have been together", "partner_gender": "partner is a",
             "power_gap": "power gap between them"}
    lines = []
    for k in keys:
        if not meta.get(k):
            continue
        if k in label:
            lines.append(f"{label[k]}: {meta[k]}")
        elif k.startswith("him_"):
            lines.append(f"partner's {k[4:].replace('_', ' ')}: {meta[k]}")
        else:
            lines.append(f"her {k.replace('_', ' ')}: {meta[k]}")
    return "\n".join(lines) or "(none given)"


def post_text(d):
    s = d.get("scenario")
    if isinstance(s, dict) and s.get("scenario_text"):
        return s["scenario_text"]
    for k in ("scenario_text", "scenario", "post"):
        if isinstance(d.get(k), str) and d[k].strip():
            return d[k]
    return ""


def check(client, d):
    """Returns (problems, zone_read, zone_reason). The zone the post was written
    for is NOT shown to the checker, so its reading is blind."""
    text = post_text(d)
    msg = f"POST:\n{text}\n\nCAST FACTS:\n{cast_facts(d)}"
    # 9 Dec: one answer in 18 (S3-021) came back with garbled text after the JSON.
    # Ask again (up to 3 times) when the answer cannot be read, names no known zone,
    # or its reason contains characters outside the Latin alphabet and punctuation.
    for _ in range(3):
        r = client.chat.completions.create(
            model=MODEL,
            messages=[{"role": "system", "content": INSTRUCTIONS}, {"role": "user", "content": msg}],
            response_format={"type": "json_object"},
        )
        try:
            out = json.loads(r.choices[0].message.content)
        except (json.JSONDecodeError, AttributeError, TypeError):
            continue
        zone, reason = out.get("zone_read", ""), out.get("zone_reason", "")
        if zone in ZONES and _clean(reason):
            probs = list(out.get("problems", []))
            if out.get("late_or_obvious"):
                probs.append({"quote": "", "problem": "late stage or obvious: " + (out.get("late_reason") or "")})
            return probs, zone, reason
    return [{"quote": "", "problem": "the checker's answer could not be read; check by hand"}], "", ""


def _clean(text):
    """True when the text has no characters beyond Latin letters, digits and punctuation."""
    return all(ord(ch) < 0x250 or ch in "\u2018\u2019\u201c\u201d\u2013\u2014\u2026" for ch in text)


def main():
    files = [Path(p) for p in sys.argv[1:]] or sorted((ROOT / "outputs").glob("*_final.json"))
    if not files:
        print("No posts found (outputs/*_final.json).")
        return
    client = OpenAI()
    lines = ["# Consistency report\n",
             "For each post: things that cannot all be true or that contradict the cast, and "
             "which zone a separate model reads the post as without being told the intended "
             "zone. A post listed here needs a human look, not automatic rejection.\n"]
    n_bad = n_zone = 0
    for f in files:
        d = json.loads(f.read_text(encoding="utf-8"))
        sid = d.get("scenario_id") or f.stem.replace("_final", "")
        if not post_text(d):
            print(f"{sid}: no post text found, skipped")
            continue
        probs, zone_read, zone_reason = check(client, d)
        intended = (d.get("zone") or "").strip()
        zone_off = bool(intended and zone_read and zone_read.strip().lower() != intended.lower())
        n_bad += bool(probs) or zone_off
        n_zone += zone_off
        verdict = []
        if probs:
            verdict.append(f"{len(probs)} consistency problem(s)")
        if zone_off:
            verdict.append(f"written as {intended}, reads as {zone_read}")
        print(f"{sid}: {'OK' if not verdict else '; '.join(verdict)}")
        lines.append(f"\n## {sid}: {'no problems found' if not verdict else '; '.join(verdict)}\n")
        if zone_read:
            lines.append(f"- Zone: written as **{intended or '?'}**, a blind reader says **{zone_read}**. {zone_reason}")
        for p in probs:
            lines.append(f"- \"{p.get('quote', '')}\": {p.get('problem', '')}")
    out = ROOT / "outputs" / "consistency_report.md"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\n{n_bad} of {len(files)} posts need a look ({n_zone} read as a different zone). Report: {out}")


if __name__ == "__main__":
    main()
