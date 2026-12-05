"""Flatten a scenario JSON into a review-friendly CSV, one row per snippet.

Handles both shapes the pipeline writes:
  outputs/<sid>_final.json       accepted  -> metadata, then the snippet table
  outputs/rejected/<sid>_*.json  rejected  -> metadata, WHY IT WAS REJECTED,
                                              then the snippet table

Excel is the point here, not machine parsing: each file opens as a short
metadata block, a blank line, then the table. Lists are joined with '; ' so a
cell stays readable. Written utf-8-sig so Excel renders em dashes and accented
names correctly instead of mojibake.

The validator numbers snippets from zero (`for i, snip in enumerate(...)`), so
a failure reading 'snippet[6]' is the row with index 6, NOT the sixth row. The
index column carries that number, and the 'failed' column marks the rows a
failure names, so the two can be lined up without counting.

    python json_to_csv.py "outputs/S3-*.json"
    python json_to_csv.py "outputs/rejected/*.json" --out somewhere/
"""
import argparse
import csv
import glob
import json
import re
from pathlib import Path

SNIPPET_COLS = [
    "index", "failed", "snippet_id", "quote", "kind_of_signal", "unes_traits",
    "unmet_need", "possible_trauma", "red_flags", "abuse_moves",
    "power_imbalances", "cultural_source", "reasoning",
]


def flat(v):
    if isinstance(v, list):
        return "; ".join(str(x) for x in v)
    return "" if v is None else str(v)


def unpack(d):
    """Return (meta_pairs, failures, snippets) for either file shape."""
    failures = d.get("failures", []) or []

    if failures or "result" in d:                      # rejected
        r = d.get("result", {}) or {}
        cast = d.get("cast", {}) or {}
        text = r.get("scenario", "")
        src = r
        sid = cast.get("scenario_id") or r.get("scenario_id")
        player, victim = cast.get("player"), cast.get("victim")
        zone, register = cast.get("zone"), cast.get("register")
        pv, model = cast.get("prompt_version"), cast.get("model")
        warn = ""
        snips = r.get("snippets", []) or []
    else:                                              # accepted
        src = d.get("scenario", {}) or {}
        cast = d.get("cast", {}) or {}
        text = src.get("scenario_text", "")
        sid = d.get("scenario_id")
        player, victim = d.get("player_type"), d.get("victim_type")
        zone, register = d.get("zone"), cast.get("register")
        pv, model = d.get("prompt_version"), d.get("model")
        warn = flat(d.get("validation_warnings"))
        snips = d.get("snippets", []) or []

    meta = [
        ("scenario_id", sid),
        ("status", "REJECTED" if failures else "accepted"),
        ("player_type", player),
        ("victim_type", victim),
        ("zone", zone),
        ("setting", cast.get("setting")),
        ("register", register),
        ("power_gap", cast.get("power_gap")),
        ("prompt_version", pv),
        ("model", model),
        ("architecture_name", src.get("architecture_name")),
        ("culture", src.get("culture")),
        ("demographics", src.get("demographics")),
        ("geographic_setting", src.get("geographic_setting")),
        ("core_behaviors", src.get("core_behaviors")),
        ("satellite_signals", src.get("satellite_signals")),
        ("dismissible_red_flags", src.get("dismissible_red_flags")),
        ("word_count", len(re.findall(r"\b\w+\b", text))),
        ("snippet_count", len(snips)),
        ("validation_warnings", warn),
        ("scenario_text", text),
    ]
    return meta, failures, snips


def failed_rows(failures):
    """Which snippet indices a failure names: 'snippet[6]: ...' -> {6}."""
    return {int(m) for f in failures for m in re.findall(r"snippet\[(\d+)\]", str(f))}


def convert(path, out_dir):
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    meta, failures, snippets = unpack(d)
    flagged = failed_rows(failures)

    stem = Path(path).stem.replace("_final", "").replace("_rejected", "")
    suffix = "_rejected" if failures else ""
    out = Path(out_dir) / f"{stem}{suffix}.csv"
    out.parent.mkdir(parents=True, exist_ok=True)

    with open(out, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["field", "value"])
        for k, v in meta:
            w.writerow([k, flat(v)])

        if failures:
            w.writerow([])
            w.writerow(["WHY IT WAS REJECTED", f"{len(failures)} failure(s)"])
            for f in failures:
                w.writerow(["", str(f)])

        w.writerow([])
        w.writerow(SNIPPET_COLS)
        for i, s in enumerate(snippets):
            row = {c: flat(s.get(c, "")) for c in SNIPPET_COLS}
            row["index"] = i
            row["failed"] = "FAILED" if i in flagged else ""
            w.writerow([row[c] for c in SNIPPET_COLS])

    return out, len(snippets), len(failures), len(flagged)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+")
    ap.add_argument("--out", default=None, help="output dir (default: beside the source)")
    a = ap.parse_args()
    paths = sorted({p for f in a.files for p in glob.glob(f)})
    if not paths:
        raise SystemExit("no files matched")
    for p in paths:
        out, n, nf, flagged = convert(p, a.out or Path(p).parent)
        note = f"{nf} failure(s), {flagged} snippet row(s) flagged" if nf else "accepted"
        print(f"  {Path(p).name:<28} -> {out.name:<22} {n:>3} snippets | {note}")


if __name__ == "__main__":
    main()
