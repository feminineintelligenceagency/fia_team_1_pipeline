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
ZONES = ["Danger Zone", "Snare", "High consequence, low predation", "Mismatch"]
FAMILIES = ["Caregiver", "Peacemaker", "Dreamer", "Explorer", "Traditionalist",
            "Achiever", "Intellectual", "Leader", "Rebel"]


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
                his_reg = c.pick_register(player, fam)
                her_reg = c.pick_her_register(his_reg, fam)
                c.register_uses[his_reg] += 1
                if her_reg != his_reg:
                    c.register_uses[her_reg] += 1
                person = c.sampler.person()
                if her_reg in c.culture_profiles:
                    person = cs.person_for_culture(c.rng, c.culture_profiles[her_reg], person)
                him, how = {}, ""
                if his_reg in c.culture_profiles:
                    t = cs.fit_lookup(c.fit, player) or {}
                    him = cs.him_for_culture(c.rng, c.culture_profiles[his_reg], person, t.get("his_tilt"))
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
