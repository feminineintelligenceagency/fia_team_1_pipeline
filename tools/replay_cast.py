"""Regenerate an existing scenario from its recorded cast, under a new prompt.

This exists to make prompt changes measurable. A normal pipeline run samples a
fresh cast, so a v3 output and a v4 output differ in the prompt AND in the
player type, the victim type, the demographics and the twelve vocabulary lines
that were drawn. Nothing can be concluded by comparing them.

A replay holds all of that fixed. The cast comes from tools/ledger.csv and the
vocabulary comes from the profile_<sid>_*.json this scenario was generated
from, so the model receives a byte-identical user message. The only thing that
changes is the system prompt.

Outputs go to outputs_v4/ and the ledger is NOT touched: these are second takes
on casts already recorded, not new combinations, and the originals in outputs/
still back the review document.

Usage:
  python -X utf8 tools/replay_cast.py --scenario S2-003
  python -X utf8 tools/replay_cast.py --all
  python -X utf8 tools/replay_cast.py --all --out outputs_v4
"""
import argparse
import csv
import glob
import json
import sys
from pathlib import Path

HERE = Path(__file__).parent
REPO = HERE.parent
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(HERE))

import team1_pipeline as P  # noqa: E402

LEDGER = HERE / "ledger.csv"

# Everything build_user_message() reads off the cast. All of it is in the
# ledger, which is why a replay needs no sampling.
CAST_FIELDS = (
    "setting", "register", "player", "victim", "relation",
    "age_band", "race_ethnicity", "religion", "social_class", "nativity",
    "sexual_orientation", "gender_identity", "relationship_structure",
    "n_cover", "n_faint", "n_clear", "player_vocab_source", "seed",
)


def ledger_rows():
    with open(LEDGER, encoding="utf-8-sig", newline="") as fh:
        return [r for r in csv.DictReader(fh)
                if (r.get("status") or "") == "generated"]


def cast_from(row):
    cast = {"scenario_id": row["scenario_id"]}
    for k in CAST_FIELDS:
        cast[k] = row.get(k, "")
    for k in ("n_cover", "n_faint", "n_clear"):
        cast[k] = int(cast[k]) if str(cast[k]).strip().isdigit() else 0
    return cast


def profile_for(sid):
    """The exact profile this scenario was generated from.

    Several profiles can exist for one id when a run was repeated; the newest
    is the one that produced the output currently on disk.
    """
    hits = sorted(glob.glob(str(REPO / "profiles" / f"profile_{sid}_*.json")))
    if not hits:
        sys.exit(f"no saved profile for {sid}; cannot replay it faithfully")
    return json.loads(Path(hits[-1]).read_text(encoding="utf-8")), Path(hits[-1]).name


def replay(sid, row, system_prompt, typologies, out_dir):
    cast = cast_from(row)
    profile, pname = profile_for(sid)
    poles = P.get_pathological_poles(cast["player"], typologies)
    user_msg = P.build_user_message(cast, json.dumps(profile, indent=2), poles)

    print(f"\n{'='*62}")
    print(f"{sid} | [{cast['setting']}] {cast['player']} -> {cast['victim']} "
          f"({cast['relation']}) | {cast['register']}")
    print(f"  profile {pname}  ({len(profile.get('manipulation_vocabulary', []))} "
          f"player / {len(profile.get('victim_voice', []))} victim lines)")

    result, raw = P.generate_scenario(system_prompt, user_msg)
    result, raw = P.regenerate_until_in_range(result, raw, system_prompt, user_msg)
    result = P.flatten_nested_scenario(result)
    result = P.normalize_result(result)

    issues = P.validate(result)
    form = P.check_repetition(result) + P.check_form(result)
    for i in issues + form:
        print(f"  -> {i}")

    for i, snip in enumerate(result.get("snippets", []), start=1):
        snip["snippet_id"] = f"{sid}-SN{i:04d}"

    text = P.scenario_text_of(result)
    final = {
        "scenario_id": sid,
        "player_type": cast["player"],
        "victim_type": cast["victim"],
        "setting": cast["setting"],
        "pairing": cast["relation"],
        "prompt_version": "v4",
        "replay_of": row.get("output_file", ""),
        "scenario": {
            "scenario_id": sid,
            "architecture_name": result.get("architecture_name", ""),
            "culture": result.get("culture", ""),
            "demographics": result.get("demographics", ""),
            "cultural_context": cast["register"],
            "geographic_setting": result.get("geographic_setting", ""),
            "core_behaviors": result.get("core_behaviors", []),
            "satellite_signals": result.get("satellite_signals", ""),
            "dismissible_red_flags": result.get("dismissible_red_flags", ""),
            "scenario_text": text,
        },
        "cast": {k: cast[k] for k in CAST_FIELDS},
        "snippets": result.get("snippets", []),
        "validation_warnings": issues,
        "repetition_warnings": form,
    }

    out_dir.mkdir(exist_ok=True)
    path = out_dir / f"{sid}_final.json"
    path.write_text(json.dumps(final, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"  words {P.word_count(text)} | snippets {len(final['snippets'])} "
          f"| -> {path.name}")
    return final


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenario", action="append", default=[],
                    help="scenario id; repeatable")
    ap.add_argument("--all", action="store_true", help="every generated cast in the ledger")
    ap.add_argument("--out", default="outputs_v4")
    a = ap.parse_args()

    rows = {r["scenario_id"]: r for r in ledger_rows()}
    if a.all:
        want = sorted(rows)
    elif a.scenario:
        want = a.scenario
    else:
        sys.exit("pass --scenario S2-003 (repeatable) or --all")

    missing = [s for s in want if s not in rows]
    if missing:
        sys.exit(f"not in the ledger as generated: {', '.join(missing)}")

    system_prompt = P.PROMPT_PATH.read_text(encoding="utf-8")
    typologies = P.read_csv(
        REPO / "Player Typologies and Dimensions-AI Agent May 2026 - Players.csv")
    out_dir = REPO / a.out

    print(f"replaying {len(want)} cast(s) under {P.PROMPT_PATH.name} -> {a.out}/")
    done = []
    for sid in want:
        try:
            done.append(replay(sid, rows[sid], system_prompt, typologies, out_dir))
        except Exception as e:
            print(f"  FAILED {sid}: {e}")

    print(f"\n{len(done)}/{len(want)} replayed into {a.out}/")


if __name__ == "__main__":
    main()
