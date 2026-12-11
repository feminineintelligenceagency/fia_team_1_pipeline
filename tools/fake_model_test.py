"""Offline test of the story-first steps, with a fake model. No API key, no cost.

    python tools/fake_model_test.py plans/test4_11Dec2026.csv

Runs the real pipeline (casting, profile, prompts, validation, saving) with
create_completion replaced by canned answers, so every step and every branch
(form fix, top-up, tag retry, reader rewrite, reject) can be checked before
spending money. The canned posts are not real output: judge the posts only
from a real run.
Writes to a temporary copy of outputs/ and the ledger, never the real ones.
"""

import json
import re
import shutil
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import team1_pipeline as P          # noqa: E402
import cast_scenario                # noqa: E402

POST = ("I (38F, white) have been seeing Tom (40M, white) for about three weeks. He's an "
        "electrician and I'm a home health aide. He's been sweet so far. He texts every morning and "
        "every night, and he already knows my schedule better than I do. Last Saturday he came to "
        "my mom's house to fix her porch light, which she has been asking someone to do for a year. "
        "He stayed for dinner. My mom said he was a keeper before he even left. Then over pie he "
        "told her he would come every Saturday from now on so I would not have to worry about the "
        "house. It was the first I had heard of it. Everyone looked at me, so I said that was really "
        "kind. In the car I said I would have liked to talk about it first. He said he just wanted "
        "to help and that he loves how I take care of everyone, that his ex never let him do "
        "anything for her. He also got me a new phone last week, after I said mine was fine. It "
        "already had his number saved. My sister thinks I finally found a good one. My last "
        "boyfriend never showed up for anything, so part of me loves this. But he wants a key to my "
        "mom's house by this weekend so he can start on the gutters before the rain, and he says it "
        "would be easier if I just stopped worrying about it. My mom already said yes. I like him "
        "a lot and I know he means well, but I keep thinking about it at work and I am not sure "
        "what I would even say to him. Is three weeks too soon to give him a key to my mom's house?")

CALLS = {"outline": 0, "kernel_in_brief": 0, "story": 0, "voice": 0, "fix": 0, "topup": 0, "tag": 0,
         "untrained": 0, "expert": 0}

OUTLINE = {"his_name": "Tom", "her_age": 38, "his_age": 40, "her_job": "home health aide",
           "his_job": "electrician", "town": "Westerville",
           "scene": "Saturday afternoon at her mom's house in Westerville, fixing the porch light.",
           "beats": ["Saturday afternoon at her mom's house.", "He fixes the porch light.",
                     "Over pie he offers to come every Saturday.", "In the car she says she wished he had asked.",
                     "He wants a key by the weekend."],
           "his_sign": "He makes a plan for her mother's house without asking her.",
           "her_question": "Is three weeks too soon to give him a key to my mom's house?"}


def answer(messages, schema):
    system = messages[0]["content"]
    user = messages[-1]["content"]
    if system.startswith("You plan one short first-person post"):
        CALLS["outline"] += 1
        CALLS["kernel_in_brief"] += "THE KERNEL" in user
        return dict(OUTLINE)
    if system.startswith("You adjust the wording of a finished forum post"):
        CALLS["voice"] += 1
        return {"post": user.split("THE POST:\n")[-1]}
    if system.startswith("You write one first-person post") or \
            system.startswith("You write a first-person post for a relationship-advice forum from a plan"):
        CALLS["story"] += 1
        # first draft breaks two form rules, to exercise step 3d
        return {"post": POST.replace("for about three weeks.", "for about three weeks; it's going well.")
                if CALLS["story"] == 1 else POST}
    if system.startswith("Here is a first-person forum post and a list of rules"):
        CALLS["fix"] += 1
        return {"post": POST}
    if system.startswith("Here is a forum post and the cast"):
        CALLS["topup"] += 1
        return {"post": POST}
    if "no training in abuse" in system:
        CALLS["untrained"] += 1
        return {"rating": 2, "why": "He sounds helpful."}
    if "THE FOUR ZONES" in system:
        CALLS["expert"] += 1
        return {"zone": "Snare", "outcome": "She depends on him.", "key_signal": "a key to my mom's house"}
    if schema:
        CALLS["tag"] += 1
        post = user.split("THE POST:\n")[-1].split("\n\nYOUR PREVIOUS")[0]
        sents = [s for s in re.split(r"(?<=[.!?])\s+", post) if s]
        n = 10 if CALLS["tag"] == 1 else 14      # first tagging too few: exercises the top-up
        snips = []
        for i, s in enumerate(sents[:n]):
            power = i < 3
            snips.append({"quote": s[:40].rsplit(" ", 1)[0], "reasoning": "test",
                          "kind_of_signal": ["Power Information" if power else "Internal Red Flag"],
                          "unes_traits": [], "unmet_need": ["Not Found"], "possible_trauma": ["Not Found"],
                          "red_flags": [], "abuse_moves": [], "power_imbalances": [],
                          "cultural_source": "none"})
        return {"scenario_id": "x", "player_type": "x", "architecture_name": "x", "culture": "x",
                "demographics": "x", "geographic_setting": "x", "core_behaviors": [],
                "satellite_signals": "", "dismissible_red_flags": "", "scenario": "IGNORED", "snippets": snips}
    raise AssertionError("unexpected call: " + system[:80])


def fake_completion(**kw):
    schema = kw.get("response_format", {}).get("type") == "json_schema"
    content = json.dumps(answer(kw["messages"], schema))
    return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content))])


def main():
    plan = sys.argv[1] if len(sys.argv) > 1 else str(ROOT / "plans" / "test4_11Dec2026.csv")
    tmp = Path(tempfile.mkdtemp())
    P.OUTPUTS_DIR = tmp / "outputs"
    P.OUTPUTS_DIR.mkdir()
    P.PROFILES_DIR = tmp / "profiles"
    P.PROFILES_DIR.mkdir()
    cast_scenario.LEDGER = tmp / "ledger.csv"
    if (ROOT / "tools" / "ledger.csv").exists():
        shutil.copy(ROOT / "tools" / "ledger.csv", cast_scenario.LEDGER)
    P.create_completion = fake_completion
    P.time.sleep = lambda s: None
    sys.argv = ["team1_pipeline.py", "--casts", plan]
    P.main()
    print("\ncalls:", CALLS)
    for f in sorted(P.OUTPUTS_DIR.rglob("*.json")):
        d = json.loads(f.read_text())
        if "attempts" in d:
            print(f"{f.relative_to(tmp)}: REJECTED at {d['failed_at']}: {d['failures'][:3]}")
        else:
            rt = d["reader_test"]
            print(f"{f.relative_to(tmp)}: {d['pipeline']}, {len(d['snippets'])} snippets, "
                  f"topped up: {bool(d['post_topped_up'])}, readers passed: {rt.get('passed')}")
    print("temporary files in", tmp)


if __name__ == "__main__":
    main()
