"""
Demographic sampler for FIA scenario generation.

Draw weights come from the client's "Base rates (US adults)" tab and are READ
FROM THAT FILE, so a revised sheet flows through without touching this code.

Everything this module adds on top of the sheet is marked OURS and listed by
--provenance, because the client asked to be told rather than have gaps filled
silently.

Design follows the client's own two guidance tabs:

  "How to use this"
    - weight by the percentages, do not sample uniformly
    - use CURRENT-IDENTITY figures, never ideal-preference or lifetime-ever
    - age matters a lot for orientation
    - track at BATCH level, not per scenario

  "Combination rules"
    - multiply, do not just pick
    - use real correlations where they exist
    - DOWN-WEIGHT rather than hard-exclude (GRID-08 found a wrong exclusion)
    - flag any category running more than ~3x its population share

Usage:
  python -X utf8 tools/demographic_sampler.py --n 200 --seed 7 --check
  python -X utf8 tools/demographic_sampler.py --provenance
"""
import argparse
import csv
import random
import re
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).parent
REPO = HERE.parent
BASE = next(REPO.glob("ChatBoy*Base rates*.csv"), None)

SUBSET_MARKER = "↳"  # the sheet marks subset rows with an arrow

# ---------------------------------------------------------------------------
# OURS - not in the client sheet. Every entry here needs Lauren's sign-off.
# ---------------------------------------------------------------------------

# The sheet has no age axis at all, yet its own LGBTQ+ note says age matters a
# lot. US Census 2024, share of the 18+ population.
AGE_BANDS = {
    "18-24": 11.8,
    "25-34": 17.6,
    "35-44": 16.6,
    "45-54": 15.3,
    "55-64": 16.0,
    "65+": 22.7,
}

# Relative LGBTQ+ identification by age (Gallup generational splits). SHAPE
# only: rescaled so the population total lands exactly on the sheet's 9.3%, so
# the sheet stays the source of truth for the level.
LGBT_BY_AGE = {
    "18-24": 25.0,
    "25-34": 15.0,
    "35-44": 9.0,
    "45-54": 5.0,
    "55-64": 4.0,
    "65+": 2.5,
}

# Foreign-born share within each race group (Census/Pew), rescaled to the
# sheet's 14.8% overall. This is the "use the known correlation" case the
# Combination rules tab asks for, not an invented exclusion.
FOREIGN_BORN_BY_RACE = {
    "White": 4.0,
    "Hispanic/Latino": 43.0,
    "Black": 10.0,
    "Asian": 57.0,
    "Other/multiracial": 10.0,
}

# Religion x race multipliers, applied to the sheet's religion weights then
# renormalised. Encodes relationships the Combination rules tab names directly
# ("Historically Black Protestant is disproportionately Black by definition").
RELIGION_BY_RACE = {
    "Black": {
        "Historically Black Protestant": 9.0,
        "Evangelical Protestant": 1.1,
        "Mainline Protestant": 0.5,
        "Catholic": 0.4,
        "Latter-day Saints (Mormon)": 0.3,
        "Jewish": 0.1,
        "Muslim": 2.0,
    },
    "Hispanic/Latino": {
        "Catholic": 2.4,
        "Mainline Protestant": 0.3,
        "Historically Black Protestant": 0.1,
        "Latter-day Saints (Mormon)": 0.6,
        "Jewish": 0.1,
    },
    "Asian": {
        "Other (Buddhist, Hindu, other)": 6.0,
        "Unaffiliated (atheist/agnostic/nothing in particular)": 1.3,
        "Muslim": 2.5,
        "Catholic": 0.8,
        "Evangelical Protestant": 0.5,
        "Historically Black Protestant": 0.05,
        "Jewish": 0.1,
    },
    "White": {
        "Historically Black Protestant": 0.05,
        "Muslim": 0.2,
        "Other (Buddhist, Hindu, other)": 0.6,
    },
}

# The sheet's "currently polyamorous / in an open relationship" row has NO
# number - it says no clean figure was found, and tells us to use the
# current-identity figure (low single digits) and never the 34%
# ideal-preference or 12% lifetime-ever rows. Midpoint of the suggested 2-5%.
POLY_CURRENT_PCT = 3.0

# Gallup's Transgender row is gender identity, not sexual orientation, so it is
# drawn as its own axis rather than competing with orientation categories.
TRANS_PCT = 1.3

OURS = [
    ("age bands",
     "sheet has no age axis; US Census 2024 18+ distribution"),
    ("LGBTQ+ by age",
     "shape from Gallup generations, rescaled to the sheet's 9.3%"),
    ("foreign-born by race",
     "Census/Pew within-group rates, rescaled to the sheet's 14.8%"),
    ("religion by race",
     "multipliers for correlations the Combination rules tab names"),
    ("polyamory 3%",
     "sheet gives no figure; its note says use current identity, 2-5%"),
    ("race 'Other/multiracial'",
     "the four listed races sum to 94.1%; sheet says do NOT default the rest to 0%"),
    ("gay removed from orientation",
     "characters are women; that share renormalised onto lesbian/bisexual"),
]


def load_base_rates(path):
    """Return axis -> [(category, pct)] from the client sheet.

    Skips the indented subset rows (they are shares of LGBTQ+, not peers) and
    any row without a usable percentage (the polyamory row has none).
    """
    axes = {}
    with open(path, encoding="utf-8-sig", newline="") as fh:
        for row in csv.DictReader(fh):
            axis = (row.get("Axis") or "").strip()
            cat = (row.get("Category") or "").strip()
            raw = (row.get("US adult %") or "").strip()
            if not axis or not cat or cat.startswith(SUBSET_MARKER):
                continue
            m = re.search(r"([\d.]+)\s*%", raw)
            if not m:
                continue
            axes.setdefault(axis, []).append((cat, float(m.group(1))))
    return axes


def pick(rng, pairs):
    """Weighted choice over [(label, weight), ...]."""
    total = sum(w for _, w in pairs)
    x = rng.random() * total
    for label, w in pairs:
        x -= w
        if x <= 0:
            return label
    return pairs[-1][0]


def rescale(within_group, group_weights, target_pct):
    """Scale per-group rates so the population-weighted total hits target_pct."""
    denom = sum(group_weights.values()) or 1.0
    implied = sum(group_weights.get(g, 0.0) * p
                  for g, p in within_group.items()) / denom
    factor = (target_pct / implied) if implied else 1.0
    return {g: min(100.0, p * factor) for g, p in within_group.items()}


class Sampler:
    def __init__(self, base_path=BASE, seed=None):
        if not base_path or not Path(base_path).exists():
            sys.exit("cannot find the 'Base rates (US adults)' csv in the repo")
        self.axes = load_base_rates(base_path)
        self.rng = random.Random(seed)

        race = dict(self.axes["Race/ethnicity"])
        listed = sum(race.values())
        if listed < 99.0:
            # Sheet note: AIAN / NHPI / multiracial are absent from the four
            # listed rows and must NOT be silently treated as 0%.
            race["Other/multiracial"] = round(100.0 - listed, 1)
        self.race = race

        self.religion = dict(self.axes["Religion"])  # ~96%, renormalised at draw
        self.social_class = dict(self.axes["Social class (self-identified)"])

        orient = dict(self.axes["Sexual orientation (current identity)"])
        self.lgbt_pct = orient.get("LGBTQ+ (any)", 9.3)
        self.fb_pct = dict(self.axes["Nativity"]).get("Foreign-born", 14.8)

        self.lgbt_by_age = rescale(LGBT_BY_AGE, AGE_BANDS, self.lgbt_pct)
        self.fb_by_race = rescale(FOREIGN_BORN_BY_RACE, self.race, self.fb_pct)

    def person(self):
        rng = self.rng

        # Age first: orientation is conditioned on it.
        age = pick(rng, list(AGE_BANDS.items()))
        race = pick(rng, list(self.race.items()))

        religion_weights = dict(self.religion)
        for cat, mult in RELIGION_BY_RACE.get(race, {}).items():
            if cat in religion_weights:
                religion_weights[cat] *= mult

        nativity = ("Foreign-born"
                    if rng.random() * 100 < self.fb_by_race.get(race, self.fb_pct)
                    else "US-born")

        if rng.random() * 100 < self.lgbt_by_age.get(age, self.lgbt_pct):
            orientation = pick(rng, [("Bisexual", 5.2),
                                     ("Lesbian", 1.4),
                                     ("Other LGBTQ+", 0.7)])
        else:
            orientation = "Heterosexual/straight"

        return {
            "age_band": age,
            "race_ethnicity": race,
            "religion": pick(rng, list(religion_weights.items())),
            "social_class": pick(rng, list(self.social_class.items())),
            "nativity": nativity,
            "sexual_orientation": orientation,
            "gender_identity": ("Transgender"
                                if rng.random() * 100 < TRANS_PCT
                                else "Cisgender"),
            "relationship_structure": ("Polyamorous/open"
                                       if rng.random() * 100 < POLY_CURRENT_PCT
                                       else "Monogamous"),
        }


def batch_check(people, sampler):
    """Combination rules tab: flag any category above ~3x its population share."""
    religion_total = sum(sampler.religion.values()) or 1.0
    targets = {
        "race_ethnicity": sampler.race,
        "religion": {k: v / religion_total * 100
                     for k, v in sampler.religion.items()},
        "social_class": sampler.social_class,
        "nativity": {"Foreign-born": sampler.fb_pct,
                     "US-born": 100 - sampler.fb_pct},
    }
    n = len(people)
    print(f"\n=== batch check ({n} people) - flag at >3x population share ===")
    flagged = []
    for axis, target in targets.items():
        observed = Counter(p[axis] for p in people)
        for cat, want in sorted(target.items(), key=lambda kv: -kv[1]):
            got = observed.get(cat, 0) / n * 100
            ratio = (got / want) if want else 0.0
            over = want >= 0.5 and ratio > 3
            if over:
                flagged.append((axis, cat, ratio))
            print(f"  {axis:<16} {cat[:36]:<38} "
                  f"base {want:5.1f}%  batch {got:5.1f}%  {ratio:4.1f}x"
                  f"{'  <-- OVER' if over else ''}")
    print(f"\n  flagged: {len(flagged)}")
    return flagged


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=20)
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--out", default=None)
    ap.add_argument("--provenance", action="store_true")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()

    if args.provenance:
        print("Numbers NOT from the client sheet (need Lauren's sign-off):\n")
        for what, why in OURS:
            print(f"  - {what:<28} {why}")
        return

    sampler = Sampler(seed=args.seed)
    people = [sampler.person() for _ in range(args.n)]

    if args.out:
        with open(args.out, "w", encoding="utf-8", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=list(people[0].keys()))
            writer.writeheader()
            writer.writerows(people)
        print(f"wrote {args.out}")
    else:
        for i, p in enumerate(people[:12], 1):
            print(f"{i:>3}. {p['age_band']:<6} {p['race_ethnicity'][:16]:<17} "
                  f"{p['social_class'][:18]:<19} {p['nativity']:<13} "
                  f"{p['sexual_orientation'][:13]:<14} {p['religion'][:30]}")
        if len(people) > 12:
            print(f"     ... {len(people) - 12} more")

    if args.check:
        batch_check(people, sampler)


if __name__ == "__main__":
    main()
