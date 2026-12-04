"""v5: the plain list of posts to write, before any pairing.

Lauren, 4 Dec 2026: generate a list of posts first, check it, write them,
and only then pick test pairs by reading the posts.

For each victim type: 8 posts, 2 in each zone (Danger Zone, Snare,
High consequence low predation, Mismatch). The man is one of her canon
players whose type allows that zone; the benign controls (Toby, Bailey)
only fill the two low-predation zones, and only when no canon man fits.
Victim types with no canon pairing yet use their most likely plausible
players. Her community equals his, except where his is one of the 'his'
scenes Lauren named (Red Pill, MAGA, ...): then she comes from the
communities listed for it.

  python -X utf8 tools/make_list.py --seed 21 --out plans/list_4Dec2026.csv
"""
import argparse
import random
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cast_scenario as cs  # noqa: E402

cs.CROSS_CULTURE_SHARE = 0.0


def quota(total, pop=None):
    pop = pop or POP_RACE
    raw = {k: v / sum(pop.values()) * total for k, v in pop.items()}
    q = {k: int(v) for k, v in raw.items()}
    for k in sorted(raw, key=lambda k: -(raw[k] - int(raw[k])))[: total - sum(q.values())]:
        q[k] += 1
    return q


def race_w(profile, race):
    return dict(cs._weights(profile["race_weights"])).get(race, 0.0)

ZONES = ["Danger Zone", "Snare", "High consequence, low predation", "Mismatch"]
# Her race: US population shares, 2020 Census (non-Hispanic White 57.8,
# Hispanic 18.7, non-Hispanic Black 12.1, non-Hispanic Asian 5.9,
# non-Hispanic multiracial 4.1), turned into whole posts by largest remainder.
POP_RACE = {"White": 57.8, "Hispanic/Latino": 18.7, "Black": 12.1, "Asian": 5.9,
            "Other/multiracial": 4.1}
# Share of women of each group whose partner is of another race or ethnicity:
# Pew Research Center, "Intermarriage in the U.S. 50 years after Loving v.
# Virginia" (2017), newlyweds 2015: white women 10%, Black women 12%, Asian
# women 36%, Hispanic women 28%. Multiracial women: no figure given; 50% is
# an assumption (a multiracial woman's partner is usually of a single race).
OUT_RATE = {"White": 0.10, "Black": 0.12, "Asian": 0.36, "Hispanic/Latino": 0.28,
            "Other/multiracial": 0.50}
# Who her partner is when he is of another group, by the same report's share
# of all intermarried newlywed couples: white woman with Hispanic man 20%,
# with Black man 7%, with Asian man 4%; Hispanic woman with white man 22%;
# Asian woman with white man 11%; Black woman with white man 3%.
OUT_PARTNER = {"White": {"Hispanic/Latino": 20, "Black": 7, "Asian": 4},
               "Hispanic/Latino": {"White": 22},
               "Asian": {"White": 11},
               "Black": {"White": 3},
               "Other/multiracial": {"White": 1}}
# Couples where both are US-born or both foreign-born: about 89% of
# newlyweds (NCFMR, Homogamy in U.S. Marriages, 2022).
SAME_NATIVITY = 0.89
# Her class: self-identified social class, Gallup 2024 ("Steady 54% of
# Americans identify as middle class"): upper 2, upper-middle 15, middle 39,
# working 31, lower 12.
POP_CLASS = {"Upper class": 2, "Upper-middle class": 15, "Middle class": 39,
             "Working class": 31, "Lower class": 12}
CLOSE = {0: 3.0, 1: 1.0, 2: 0.15}   # her class vs her community's centre, in steps

FAMILIES = ["Caregiver", "Peacemaker", "Dreamer", "Explorer", "Traditionalist",
            "Achiever", "Intellectual", "Leader", "Rebel"]


def class_fit(c, profile, cls_left):
    centre = (profile.get("class_center") or "").strip()
    if centre not in cs.CLASS_LADDER:
        return [(k, n) for k, n in cls_left.items() if n > 0]
    i = cs.CLASS_LADDER.index(centre)
    return [(k, n * CLOSE.get(abs(cs.CLASS_LADDER.index(k) - i), 0.0))
            for k, n in cls_left.items() if n > 0 and abs(cs.CLASS_LADDER.index(k) - i) <= 2]


CLS_LEFT = {}


def couples_for(c, player, fam, her_race, his_race):
    """(his register, her register, weight) for this couple: his community
    must hold men of his race, hers women of her race; she shares his
    community unless his is one of the 'his' scenes Lauren named."""
    out = []
    for reg, prof in c.culture_profiles.items():
        kind = (prof.get("register_of") or "both").strip()
        if kind == "hers" or race_w(prof, his_race) <= 0:
            continue
        w = cs.fit_weight(c.fit, player, reg, fam) * race_w(prof, his_race) / (1 + c.register_uses[reg])
        if kind == "his" and prof.get("her_cultures_if_his"):
            for her_reg, hw in cs._weights(prof["her_cultures_if_his"]):
                hp = c.culture_profiles.get(her_reg)
                cf = sum(x for _, x in class_fit(c, hp, CLS_LEFT)) if hp else 0
                if hp and race_w(hp, her_race) > 0 and cf > 0:
                    out.append((reg, her_reg, w * hw * race_w(hp, her_race) * cf / (1 + c.register_uses[her_reg])))
        elif race_w(prof, her_race) > 0:
            cf = sum(x for _, x in class_fit(c, prof, CLS_LEFT))
            if cf > 0:
                out.append((reg, reg, w * race_w(prof, her_race) * cf))
    return [o for o in out if o[2] > 0]


def place_couple(c, rng, player, fam, left):
    races = [r for r, k in left.items() if k > 0]
    for _ in range(50):
        her_race = cs.pick_weighted(rng, [(r, left[r]) for r in races])
        his_race = her_race
        if rng.random() < OUT_RATE[her_race]:
            his_race = cs.pick_weighted(rng, list(OUT_PARTNER[her_race].items()))
        opts = couples_for(c, player, fam, her_race, his_race)
        if opts:
            his_reg, her_reg, _w = cs.pick_weighted(rng, [((a, b, w), w) for a, b, w in opts])
            return his_reg, her_reg, her_race, his_race
    raise RuntimeError(f"no community fits {player} / {fam}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=21)
    ap.add_argument("--per-zone", type=int, default=2)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    c = cs.Caster(seed=args.seed, force_setting="romantic", family=",".join(FAMILIES),
                  canon_only=True, culture_first=True)
    rng = random.Random(args.seed)
    rows, n = [], 0
    left = quota(len(FAMILIES) * len(ZONES) * args.per_zone)
    CLS_LEFT.update(quota(len(FAMILIES) * len(ZONES) * args.per_zone, POP_CLASS))
    for fam in FAMILIES:
        cells = [x for x in c.grid if x["victim"] == fam]
        canon = [x for x in cells if x["relation"] == "canon"]
        benign = [x for x in cells if x["relation"] == "benign-control"]
        note = ""
        if not canon:
            canon = sorted((x for x in cells if x["relation"] == "plausible"),
                           key=lambda x: -float(x.get("sample_weight") or 0))[:4]
            note = "no canon pairing for this victim type yet; man from the plausible list"
        used = Counter()
        for zone in ZONES:
            for _ in range(args.per_zone):
                fits = [x for x in canon if zone in cs.allowed_zones(c.rules, x["player"])]
                if not fits:
                    fits = [x for x in benign if zone in cs.allowed_zones(c.rules, x["player"])]
                fits.sort(key=lambda x: (used[x["player"]], rng.random()))
                cell = fits[0]
                player = cell["player"]
                used[player] += 1
                his_reg, her_reg, her_race, his_race = place_couple(c, rng, player, fam, left)
                left[her_race] -= 1
                c.register_uses[his_reg] += 1
                if her_reg != his_reg:
                    c.register_uses[her_reg] += 1
                person = cs.person_for_culture(c.rng, c.culture_profiles[her_reg], c.sampler.person())
                person["race_ethnicity"] = her_race
                person["social_class"] = cs.pick_weighted(rng, class_fit(c, c.culture_profiles[her_reg], CLS_LEFT))
                CLS_LEFT[person["social_class"]] -= 1
                t = cs.fit_lookup(c.fit, player) or {}
                him = cs.him_for_culture(c.rng, c.culture_profiles[his_reg], person, t.get("his_tilt"))
                him["him_race_ethnicity"] = his_race
                same = rng.random() < SAME_NATIVITY
                other = "Foreign-born" if person["nativity"].startswith("US") else "US-born"
                him["him_nativity"] = person["nativity"] if same else other
                him["his_register"] = his_reg
                g = cs.culture_group(c.fit, his_reg)
                how = (t.get("how_it_shows", {}) or {}).get(g, "")
                n += 1
                row = {"scenario_id": f"S3-{n:03d}", "family": fam, "setting": "romantic",
                       "player": player, "victim": fam, "relation": cell["relation"],
                       "register": her_reg, "zone": zone, "presentation": "none",
                       "family_surface": c.surfaces.get(fam, ""), "how_it_shows": how,
                       "approved": "", "lauren_note": note}
                row.update(person)
                row.update(him)
                rows.append(row)
    cs.write_plan(rows, args.out)
    print(f"{len(rows)} posts -> {args.out}")
    print("zones:", dict(Counter(r["zone"] for r in rows)))
    print("men:", dict(Counter(r["player"] for r in rows)))
    print("her communities:", dict(Counter(r["register"] for r in rows)))


if __name__ == "__main__":
    main()
