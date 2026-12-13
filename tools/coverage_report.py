"""Coverage: what has been generated, next to what the list was built to have. 11 Dec 2026.

Lauren, 10 Dec: how can she check, across hundreds of posts, that every
player type and victim type is covered and that race and class match the
population?

    python tools/coverage_report.py                       # against plans/list_4Dec2026.csv
    python tools/coverage_report.py --plan plans/other.csv

Reads tools/ledger.csv (rows with status 'generated') and writes
outputs/coverage_report.md: for each of player type, victim type, zone, her
race, his race, her class, her sexual orientation and gender identity, the
generated count next to the count in the plan list and, for race and class,
the US share the list was built from (the sources are in
plans/list_4Dec2026.md: 2020 Census, Gallup 2024).
"""

import argparse
import csv
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# From the target table in plans/list_4Dec2026.md
US_SHARE = {
    "race_ethnicity": {"White": 57.8, "Hispanic/Latino": 18.7, "Black": 12.1, "Asian": 5.9,
                       "Other/multiracial": 4.1},
    "social_class": {"Upper class": 2, "Upper-middle class": 15, "Middle class": 39,
                     "Working class": 31, "Lower class": 12},
}
AXES = [("player", "Player type"), ("victim", "Victim type"), ("zone", "Zone"),
        ("race_ethnicity", "Her race"), ("him_race_ethnicity", "His race"),
        ("social_class", "Her class"), ("sexual_orientation", "Her orientation"),
        ("gender_identity", "Her gender identity")]


def read(path):
    with open(path, encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def norm(v):
    return (v or "").strip() or "(blank)"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", default=str(ROOT / "plans" / "list_4Dec2026.csv"))
    ap.add_argument("--ledger", default=str(ROOT / "tools" / "ledger.csv"))
    a = ap.parse_args()

    done = [r for r in read(a.ledger) if r.get("status") == "generated"]
    plan = read(a.plan)
    lines = [f"# Coverage: {len(done)} posts generated, {len(plan)} in the plan list", "",
             "Counts come from `tools/ledger.csv` (status 'generated') and the plan list. "
             "Older ledger rows (before 6 Dec) have no zone or partner columns and show as (blank).", ""]
    for key, label in AXES:
        g = Counter(norm(r.get(key)) for r in done)
        p = Counter(norm(r.get(key)) for r in plan)
        share = US_SHARE.get(key, {})
        names = sorted(set(g) | set(p) | set(share), key=lambda k: (-p.get(k, 0), k))
        lines += [f"## {label}", ""]
        head = "| | Generated | Share generated | In plan list |" + (" US share |" if share else "")
        lines += [head, "|---|---|---|---|" + ("---|" if share else "")]
        missing = []
        for k in names:
            gs = f"{100 * g[k] / len(done):.0f}%" if done else "-"
            row = f"| {k} | {g[k]} | {gs} | {p[k]} |" + (f" {share[k]}% |" if share else "")
            if share and k not in share:
                row = f"| {k} | {g[k]} | {gs} | {p[k]} | - |"
            lines.append(row)
            if p[k] and not g[k]:
                missing.append(k)
        if missing:
            lines += ["", "In the plan but not generated yet: " + ", ".join(missing) + "."]
        lines.append("")
    out = ROOT / "outputs" / "coverage_report.md"
    out.parent.mkdir(exist_ok=True)
    out.write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))
    print(f"\nwritten to {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
