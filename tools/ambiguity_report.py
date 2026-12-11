"""Batch report of the reader test (step 3e). 11 Dec 2026.

    python tools/ambiguity_report.py            # reads outputs/*_final.json

Writes outputs/ambiguity_report.md: for each zone, the average untrained
rating and the share of expert reads that name the intended zone. Lauren's
test: the untrained averages of the zones should be about the same (within
0.5 of each other), while experts tell the zones apart.
"""

import json
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "outputs"
SPREAD = 0.5


def main():
    by_zone = defaultdict(lambda: {"posts": 0, "ratings": [], "match": 0, "reads": 0})
    rows = []
    for f in sorted(OUT.glob("*_final.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        rt = d.get("reader_test") or {}
        if not rt:
            continue
        z = by_zone[d.get("zone", "")]
        z["posts"] += 1
        z["ratings"] += [u["rating"] for u in rt["untrained"] if u.get("rating") is not None]
        z["match"] += rt["experts_matching"]
        z["reads"] += len(rt["experts"])
        rows.append((d["scenario_id"], d.get("zone", ""), d.get("player_type", ""),
                     rt["untrained_average"], ", ".join(rt["expert_zones"])))

    lines = ["# Reader test across the batch", ""]
    avgs = {k: sum(v["ratings"]) / len(v["ratings"]) for k, v in by_zone.items() if v["ratings"]}
    if len(avgs) > 1 and max(avgs.values()) - min(avgs.values()) > SPREAD:
        hi = max(avgs, key=avgs.get)
        lo = min(avgs, key=avgs.get)
        lines += [f"**The zones do not look alike to untrained readers:** {hi} averages "
                  f"{avgs[hi]:.2f} and {lo} {avgs[lo]:.2f} (more than {SPREAD} apart).", ""]
    elif avgs:
        lines += [f"The untrained averages of the zones are within {SPREAD} of each other.", ""]
    lines += ["| Zone | Posts | Untrained average (1 sounds great, 5 leave) | Expert reads naming the zone |",
              "|---|---|---|---|"]
    for k, v in sorted(by_zone.items()):
        a = f"{avgs[k]:.2f}" if k in avgs else "-"
        share = f"{v['match']} of {v['reads']}" if v["reads"] else "-"
        lines.append(f"| {k} | {v['posts']} | {a} | {share} |")
    lines += ["", "## Each post", "", "| Post | Zone | Player | Untrained average | Expert zones |", "|---|---|---|---|---|"]
    lines += [f"| {r[0]} | {r[1]} | {r[2]} | {r[3]} | {r[4]} |" for r in rows]
    lines += ["", "The readers are model calls, not people: a first filter before Lauren reads the posts."]
    (OUT / "ambiguity_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
