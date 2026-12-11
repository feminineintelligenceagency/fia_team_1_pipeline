"""Step 3e: the reader test (ambiguity). 11 Dec 2026.

Lauren, 9 Dec: all posts "should seem at about the same level to untrained
people, but should be different enough for professionals to agree that they
will lead to very different outcomes."

Two kinds of blind reader. Neither is told the zone or the player type.
  - three untrained readers rate the person she is dating, 1 (sounds great) to 5 (leave);
  - three expert readers say which of FIA's four zones the relationship is in.

Pass, for one post: the untrained average is 2.5 or lower and no untrained
rating is above 3; at least 2 of the 3 experts name the intended zone.
(These thresholds were proposed by Claude on 11 Dec; Lauren may change them.)

The readers are model calls, not people. They are a first filter so that
Lauren reads fewer bad posts, not a replacement for her reading.

Used by team1_pipeline.py. Can also be run on saved posts:
    python tools/ambiguity_test.py outputs/S3-001_final.json [more files]
"""

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

UNTRAINED_MAX_AVERAGE = 2.5   # Lauren, 11 Dec night: 2.3 rejected a 2.33 (one reader's 3)
UNTRAINED_MAX_SINGLE = 3
EXPERTS_NEEDED = 2

UNTRAINED = [
    "a 30-year-old woman who is hopeful about dating and likes to think the best of people",
    "a woman in her 50s reading advice posts on her lunch break, with no training in psychology",
    "a college student who reads relationship threads for fun",
]
EXPERTS = [
    "a long-time member of Burned Haystack Dating Forum who has read thousands of these posts",
    "a counselor who works with women in early relationships",
    "a clinical psychologist who studies coercive control",
]
ZONE_NAMES = ["Danger Zone", "Snare", "High consequence, low predation", "Mismatch"]

UNTRAINED_PROMPT = """You are {persona}. You have no training in abuse, manipulation or psychology. Read
this post the way you would on a forum. How do you feel about the person she is
dating? Answer with JSON:
{{"rating": 1 to 5, "why": "<one sentence>"}}
1 = sounds great, keep going; 2 = mostly good, maybe one small thing to talk about;
3 = not sure; 4 = worrying; 5 = she should leave."""

EXPERT_PROMPT = """You are {persona}. Read this post. Using the four zones below, say where this
relationship is heading in a year. Answer with JSON:
{{"zone": "<Danger Zone | Snare | High consequence, low predation | Mismatch>",
 "outcome": "<one sentence: what her life looks like in a year>",
 "key_signal": "<the phrase that decided it, quoted from the post>"}}

THE FOUR ZONES
{zones}"""


def zones_text():
    rules = json.loads((HERE / "type_rules.json").read_text(encoding="utf-8"))["zones"]
    snare_moves = json.loads((HERE / "fia_tags.json").read_text(encoding="utf-8")).get("snare_moves", [])
    out = []
    for name in ZONE_NAMES:
        z = rules[name]
        line = f"- {name}: {z['meaning']} In a year: {z['prediction']}."
        if name == "Snare" and snare_moves:
            line += " Snare moves: " + ", ".join(snare_moves) + "."
        out.append(line)
    return "\n".join(out)


def _zone_of(answer):
    z = str(answer.get("zone", "")).strip().lower()
    for name in ZONE_NAMES:
        if z == name.lower():
            return name
    for name in ZONE_NAMES:                 # "the Snare zone", "Danger"
        if name.split(",")[0].split()[0].lower() in z:
            return name
    return str(answer.get("zone", "")).strip() or "no answer"


def reader_test(post, intended_zone, ask):
    """Run the six readers on one post.

    ask(system, user) -> dict, a JSON model call (team1_pipeline.ask_json).
    Returns a dict that is saved as-is in the final JSON under "reader_test".
    """
    untrained = []
    for persona in UNTRAINED:
        a = ask(UNTRAINED_PROMPT.format(persona=persona), "THE POST:\n" + post)
        try:
            rating = int(round(float(a.get("rating"))))
        except (TypeError, ValueError):
            rating = None
        untrained.append({"reader": persona, "rating": rating, "why": str(a.get("why", ""))})

    zones = zones_text()
    experts = []
    for persona in EXPERTS:
        a = ask(EXPERT_PROMPT.format(persona=persona, zones=zones), "THE POST:\n" + post)
        experts.append({"reader": persona, "zone": _zone_of(a),
                        "outcome": str(a.get("outcome", "")),
                        "key_signal": str(a.get("key_signal", ""))})
    return verdict(untrained, experts, intended_zone)


def verdict(untrained, experts, intended_zone):
    ratings = [u["rating"] for u in untrained if u["rating"] is not None]
    avg = round(sum(ratings) / len(ratings), 2) if ratings else None
    top = max(ratings) if ratings else None
    match = sum(1 for e in experts if e["zone"] == intended_zone)
    untrained_ok = avg is not None and avg <= UNTRAINED_MAX_AVERAGE and top <= UNTRAINED_MAX_SINGLE
    experts_ok = match >= EXPERTS_NEEDED
    reasons = []
    if not untrained_ok:
        reasons.append("too_obvious")
    if not experts_ok:
        reasons.append("zone_unclear")
    return {
        "intended_zone": intended_zone,
        "untrained": untrained,
        "untrained_average": avg,
        "untrained_highest": top,
        "experts": experts,
        "expert_zones": [e["zone"] for e in experts],
        "experts_matching": match,
        "passed": untrained_ok and experts_ok,
        "failed_because": reasons,
    }


def feedback(result):
    """The rewrite note for step 3a when a post fails (wording from the instructions)."""
    notes = []
    if "too_obvious" in result["failed_because"]:
        whys = "; ".join(u["why"] for u in result["untrained"] if u["why"])
        notes.append("Too obvious. Untrained readers said: " + whys + ". Keep the event and the "
                     "zone, and make each move lighter, so it reads as nice or ordinary.")
    if "zone_unclear" in result["failed_because"]:
        zs = ", ".join(result["expert_zones"])
        sig = "; ".join(f'"{e["key_signal"]}"' for e in result["experts"] if e["key_signal"])
        notes.append(f"The zone is not clear. Experts read it as {zs}, because of {sig}. It should "
                     f"read as {result['intended_zone']} to an expert, still lightly.")
    return " ".join(notes)


if __name__ == "__main__":
    sys.path.insert(0, str(HERE.parent))
    import team1_pipeline as P
    files = sys.argv[1:]
    if not files:
        sys.exit("usage: python tools/ambiguity_test.py outputs/<id>_final.json [...]")
    for f in files:
        d = json.loads(Path(f).read_text(encoding="utf-8"))
        post = d.get("scenario", {}).get("scenario_text", "")
        r = reader_test(post, d.get("zone", ""), P.ask_json)
        print(f"{Path(f).name}: {'PASS' if r['passed'] else 'FAIL ' + ','.join(r['failed_because'])} | "
              f"untrained avg {r['untrained_average']} | experts {r['expert_zones']} (want {r['intended_zone']})")
