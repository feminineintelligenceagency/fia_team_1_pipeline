"""Build the background_prompt_v3 input for a scenario, and optionally run it.

The background is a measurement instrument, not background colour: it fixes
what is true in her world, what is not, how she currently reads it, and which
words are not hers, so that an interviewer putting things in her mouth becomes
measurable. See 4_background_prompt_v3.md.

This script assembles the four tags the prompt requires:

    <story>   the account, verbatim
    <coded>   "snippet text :: one plain sentence saying what it shows"
    <facts>   demographics / cultural context / setting
    <reader>  victim type, voice principles, how she explains bad behaviour

Two rules from the spec are enforced here by construction rather than by
instruction, because getting them wrong silently corrupts the scoring:

  * The player-type name, trait scores and coding notes are NEVER sent. The
    prompt is explicit that vocabulary quotes "come back copied" if supplied.
  * The output is split: BACKGROUND goes to backgrounds/, KEY goes to keys/.
    The key must never reach the respondent.

Usage:
  python -X utf8 tools/background.py --scenario S2-003
  python -X utf8 tools/background.py --scenario S2-003 --build-only
"""
import argparse
import csv
import json
import os
import re
import sys
from pathlib import Path

try:
    from dotenv import load_dotenv
except ImportError:
    def load_dotenv(*_a, **_k):
        return False
try:
    from openai import OpenAI
except ImportError:
    OpenAI = None

csv.field_size_limit(10_000_000)

HERE = Path(__file__).parent
REPO = HERE.parent
OUTPUTS = REPO / "outputs"
LEDGER = HERE / "ledger.csv"
VICTIM_REF = REPO / "3_FIA_Victim_Types_REFERENCE_27Nov2026.csv"
BG_PROMPT = REPO / "4_background_prompt_v3.md"
BG_DIR = REPO / "backgrounds"
KEY_DIR = REPO / "keys"

load_dotenv(REPO / ".env")
MODEL = os.environ.get("OPENAI_GENERATOR_MODEL") or "gpt-5.4-mini-2026-03-17"

# The worked example codes 4 moments for a ~170 word account. Our accounts run
# ~330 words with ~24 snippets, most of which are register or context detail.
# <coded> is for what an analyst actually coded, not for everything tagged.
MAX_CODED = 7


def client():
    if OpenAI is None:
        sys.exit("openai not installed - pip install -r requirements.txt")
    key = os.environ.get("OPENAI_API_KEY")
    if not key:
        sys.exit("no OPENAI_API_KEY")
    return OpenAI(api_key=key)


def load_scenario(sid):
    path = OUTPUTS / f"{sid}_final.json"
    if not path.exists():
        sys.exit(f"no such scenario: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def load_ledger_row(sid):
    if not LEDGER.exists():
        return {}
    with open(LEDGER, encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh):
            if r.get("scenario_id") == sid:
                return r
    return {}


def load_reader(victim_type):
    """Voice principles and the 'explains someone behaving badly' line."""
    principles, explains, register = [], "", ""
    with open(VICTIM_REF, encoding="utf-8-sig", newline="") as fh:
        for r in csv.DictReader(fh):
            if (r.get("victim_type") or "").strip() != victim_type:
                continue
            kind = (r.get("kind") or "").strip()
            text = (r.get("text") or "").strip()
            if kind == "voice principle":
                principles.append(text)
            elif kind == "how she explains someone behaving badly":
                explains = text
            elif kind == "register":
                register = text
    return principles, explains, register


def rank(snip):
    """Most diagnostically loaded first."""
    kinds = snip.get("kind_of_signal", []) or []
    trauma = [t for t in (snip.get("possible_trauma", []) or []) if t != "Not Found"]
    traits = [t for t in (snip.get("unes_traits", []) or []) if t != "Not Found"]
    score = 0
    if trauma:
        score += 4
    if "Behavioral Red Flag" in kinds:
        score += 3
    if "Internal Red Flag" in kinds:
        score += 2
    score += min(len(traits), 3)
    return -score


def select_coded(snippets):
    loaded = []
    for s in snippets:
        kinds = s.get("kind_of_signal", []) or []
        trauma = [t for t in (s.get("possible_trauma", []) or []) if t != "Not Found"]
        if trauma or "Behavioral Red Flag" in kinds or "Internal Red Flag" in kinds:
            loaded.append(s)
    loaded.sort(key=rank)
    chosen = loaded[:MAX_CODED]
    # keep document order in the output
    order = {id(s): i for i, s in enumerate(snippets)}
    chosen.sort(key=lambda s: order.get(id(s), 0))
    return chosen


PLAIN_SYS = """You turn analyst notes into plain observations.

For each numbered item you receive a quoted phrase from a woman's account and an
analyst's note about it. Return one plain sentence per item saying what the
phrase shows about what the other person did, or about what she did.

Rules:
- One sentence. Lower case start is fine. End with a full stop.
- Plain English a non-specialist would use. No clinical or analytic vocabulary:
  no "role-casting", "architecture", "load-bearing", "structural", "dynamic",
  "manipulation", "coercive", "boundary", "asymmetry", "red flag".
- Describe behaviour, not character. Never diagnose and never name a type.
- Do not say whether it is good or bad. Just what happened or what it shows.
- Do not add anything the quote and note do not already contain.

Return JSON: {"lines": ["...", "..."]} with exactly one entry per item, in order."""


def to_plain(items):
    """[(quote, reasoning)] -> [plain sentence]"""
    numbered = "\n\n".join(
        f'{i}. QUOTE: "{q}"\n   NOTE: {r}' for i, (q, r) in enumerate(items, 1))
    schema = {"type": "object",
              "properties": {"lines": {"type": "array", "items": {"type": "string"}}},
              "required": ["lines"]}
    kwargs = dict(
        model=MODEL,
        max_completion_tokens=4096,
        messages=[{"role": "system", "content": PLAIN_SYS},
                  {"role": "user", "content": numbered}],
        response_format={"type": "json_schema",
                         "json_schema": {"name": "plain", "schema": schema,
                                         "strict": False}},
    )
    try:
        r = client().chat.completions.create(temperature=0.3, **kwargs)
    except Exception as e:
        if "temperature" not in str(e):
            raise
        r = client().chat.completions.create(**kwargs)
    lines = json.loads(r.choices[0].message.content).get("lines", [])
    if len(lines) != len(items):
        print(f"  warning: asked for {len(items)} plain lines, got {len(lines)}")
    return lines


def build(sid):
    d = load_scenario(sid)
    led = load_ledger_row(sid)
    cast = d.get("cast", {})
    victim = d.get("victim_type", "")

    story = d["scenario"]["scenario_text"].strip()
    chosen = select_coded(d.get("snippets", []))
    print(f"  coding {len(chosen)} of {len(d.get('snippets', []))} snippets")
    plain = to_plain([(s.get("quote", ""), s.get("reasoning", "")) for s in chosen])

    coded = "\n".join(
        f"{s.get('quote','').strip()} :: {p.strip()}"
        for s, p in zip(chosen, plain))

    # <facts>: the spec wants circumstances, not the cast sheet. Note that the
    # background is forbidden from USING most of these even though it is told
    # them - that is deliberate, and it is the prompt's job to hold the line.
    demographics = ", ".join(filter(None, [
        "woman", cast.get("age_band", ""), cast.get("race_ethnicity", ""),
        cast.get("social_class", ""),
    ]))
    # Scenarios generated before geographic_setting was added to the schema
    # carry the register in that field. Saying "setting: Mormon" would invite
    # the writer to invent a place; "not specified" lets it use the account.
    geo = (d["scenario"].get("geographic_setting") or "").strip()
    if not geo or geo == (cast.get("register") or "").strip():
        geo = "not specified; use only what the account implies"

    facts = (f"demographics: {demographics}\n"
             f"cultural context: {cast.get('register','')}\n"
             f"setting: {geo}")

    principles, explains, _reg = load_reader(victim)
    reader = (f"type: {victim or 'none'}\n"
              f"how she talks: {' '.join(principles[:3])}\n"
              f"how she explains someone behaving badly: {explains}")

    msg = (f"<story>\n{story}\n</story>\n\n"
           f"<coded>\n{coded}\n</coded>\n\n"
           f"<facts>\n{facts}\n</facts>\n\n"
           f"<reader>\n{reader}\n</reader>\n")

    # Enforce the ban rather than trusting it.
    player = d.get("player_type", "")
    if player and player.lower() in msg.lower():
        sys.exit(f"REFUSING TO SEND: player type '{player}' leaked into the input")
    for banned in ("signal_strength", "cover", "faint leak", "clear leak",
                   "tell_mechanism", "canon_metaphor"):
        if banned in msg:
            sys.exit(f"REFUSING TO SEND: '{banned}' leaked into the input")

    BG_DIR.mkdir(exist_ok=True)
    out = BG_DIR / f"input_{sid}.txt"
    out.write_text(msg, encoding="utf-8")
    print(f"  wrote {out}")
    return msg


def run(sid, msg):
    system = BG_PROMPT.read_text(encoding="utf-8")
    kwargs = dict(
        model=MODEL,
        max_completion_tokens=16384,
        messages=[{"role": "system", "content": system},
                  {"role": "user", "content": msg}],
    )
    try:
        r = client().chat.completions.create(temperature=0.7, **kwargs)
    except Exception as e:
        if "temperature" not in str(e):
            raise
        print("  model does not accept an explicit temperature; using its default")
        r = client().chat.completions.create(**kwargs)
    text = r.choices[0].message.content or ""

    m = re.search(r"===BACKGROUND===(.*?)===KEY===(.*)", text, re.S)
    if not m:
        BG_DIR.mkdir(exist_ok=True)
        (BG_DIR / f"RAW_{sid}.txt").write_text(text, encoding="utf-8")
        sys.exit("output did not contain ===BACKGROUND=== / ===KEY===; raw saved")

    background, key = m.group(1).strip(), m.group(2).strip()
    BG_DIR.mkdir(exist_ok=True)
    KEY_DIR.mkdir(exist_ok=True)
    bp = BG_DIR / f"{sid}.md"
    kp = KEY_DIR / f"{sid}.background_key.txt"
    bp.write_text(background + "\n", encoding="utf-8")
    kp.write_text(key + "\n", encoding="utf-8")

    words = len(re.findall(r"\b\w+\b", re.sub(r"^#.*$", "", background, flags=re.M)))
    lines = [l for l in background.splitlines() if l.strip().startswith("- ")]
    print(f"  background: {bp}  ({len(lines)} lines, {words} words)")
    print(f"  key       : {kp}")
    if not 450 <= words <= 800:
        print(f"  WARNING: {words} words is outside the 450-800 range")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenario", required=True)
    ap.add_argument("--build-only", action="store_true")
    a = ap.parse_args()
    msg = build(a.scenario)
    if not a.build_only:
        run(a.scenario, msg)


if __name__ == "__main__":
    main()
