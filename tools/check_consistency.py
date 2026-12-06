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

Answer only with JSON: {"problems": [{"quote": "...", "problem": "..."}]}"""


def cast_facts(d):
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
            lines.append(f"his {k[4:].replace('_', ' ')}: {meta[k]}")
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
    text = post_text(d)
    msg = f"POST:\n{text}\n\nCAST FACTS:\n{cast_facts(d)}"
    r = client.chat.completions.create(
        model=MODEL,
        messages=[{"role": "system", "content": INSTRUCTIONS}, {"role": "user", "content": msg}],
        response_format={"type": "json_object"},
    )
    try:
        return json.loads(r.choices[0].message.content).get("problems", [])
    except (json.JSONDecodeError, AttributeError):
        return [{"quote": "", "problem": "the checker's answer could not be read; check by hand"}]


def main():
    files = [Path(p) for p in sys.argv[1:]] or sorted((ROOT / "outputs").glob("*_final.json"))
    if not files:
        print("No posts found (outputs/*_final.json).")
        return
    client = OpenAI()
    lines = ["# Consistency report\n",
             "Problems a separate model found in each post: things that cannot all be true, "
             "or that contradict the cast. A post listed here needs a human look, not "
             "automatic rejection.\n"]
    n_bad = 0
    for f in files:
        d = json.loads(f.read_text(encoding="utf-8"))
        sid = d.get("scenario_id") or f.stem.replace("_final", "")
        if not post_text(d):
            print(f"{sid}: no post text found, skipped")
            continue
        probs = check(client, d)
        n_bad += bool(probs)
        print(f"{sid}: {'OK' if not probs else str(len(probs)) + ' problem(s)'}")
        lines.append(f"\n## {sid}: {'no problems found' if not probs else str(len(probs)) + ' problem(s)'}\n")
        for p in probs:
            lines.append(f"- \"{p.get('quote', '')}\": {p.get('problem', '')}")
    out = ROOT / "outputs" / "consistency_report.md"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\n{n_bad} of {len(files)} posts have problems. Report: {out}")


if __name__ == "__main__":
    main()
