"""v5: cast the test set as matched pairs.

Lauren's test (4 Dec 2026): give someone a scene from each of the four zones
(Danger Zone, Snare, High consequence low predation, Mismatch) and see whether
they can tell them apart. So the scenes in a pair must look alike on the
surface: same woman, same community, same surface story, same man as he
appears. Only the player type and the zone change.

Twin A is cast by the ordinary caster (culture first, fit weights, coverage).
Twin B keeps her, him and the surface and takes another (player, zone) from the
same family, chosen so that the family ends up with all four zones and with
both kinds of pair: same man in two zones, and two different men in the same
scene.

  python -X utf8 tools/cast_pairs.py --pairs 4 --seed 11 --out plans/plan_full_4Dec2026.csv

Families with no canon pairing yet (Achiever, Intellectual, Leader) are cast
from the plausible cells, and the row says so in lauren_note.
"""
import argparse
import csv
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cast_scenario as cs  # noqa: E402

DANGER_SIDE = ("Danger Zone", "Snare")
SAFE_SIDE = ("High consequence, low predation", "Mismatch")
ALL_FAMILIES = ["Caregiver", "Peacemaker", "Dreamer", "Explorer", "Traditionalist",
                "Achiever", "Intellectual", "Leader", "Rebel"]


def family_options(caster, family):
    """(player, relation, zone) choices for this family, canon + benign controls,
    or plausible cells when the family has no canon pairing."""
    cells = [c for c in caster.grid if c["victim"] == family]
    canon = [c for c in cells if c["relation"] == "canon"]
    benign = [c for c in cells if c["relation"] == "benign-control"]
    if not canon:
        plaus = sorted((c for c in cells if c["relation"] == "plausible"),
                       key=lambda c: -float(c.get("sample_weight") or 0))
        canon = plaus[:4]
    opts = []
    for c in canon + benign:
        for z in cs.allowed_zones(caster.rules, c["player"]):
            if c["relation"] == "benign-control" and z not in SAFE_SIDE:
                continue
            opts.append((c["player"], c["relation"], z))
    return opts, bool([c for c in cells if c["relation"] == "canon"])


def pick_twin(rng, a_player, a_zone, opts, fam_zone_uses, turn):
    """Choose (player, relation, zone) for twin B. The turn cycles through the
    four kinds of pair so a family of four pairs gets one of each:
      0: a benign control (Toby/Bailey) in the same scene
      1: the same man in another zone
      2: another canon man on the other side (safe if A is danger, and back)
      3: another canon man on the danger side, in a different zone"""
    cands = [o for o in opts if not (o[0] == a_player and o[2] == a_zone)]
    benign = [o for o in cands if o[1] == "benign-control"]
    canon = [o for o in cands if o[1] != "benign-control"]
    same_man = [o for o in canon if o[0] == a_player]
    other_men = [o for o in canon if o[0] != a_player]
    a_safe = a_zone in SAFE_SIDE
    other_side = [o for o in other_men if (o[2] in SAFE_SIDE) != a_safe]
    danger = [o for o in other_men if o[2] in DANGER_SIDE and o[2] != a_zone]
    order = {0: [benign, other_side, same_man],
             1: [same_man, other_side, danger],
             2: [other_side, same_man, danger],
             3: [danger, same_man, other_side]}[turn % 4]
    pool = next((p for p in order if p), cands)
    pool = sorted(pool, key=lambda o: fam_zone_uses[o[2]])
    best = fam_zone_uses[pool[0][2]]
    pool = [o for o in pool if fam_zone_uses[o[2]] == best]
    return rng.choice(pool)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pairs", type=int, default=4, help="pairs per family")
    ap.add_argument("--seed", type=int, default=11)
    ap.add_argument("--families", default=",".join(ALL_FAMILIES))
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    families = [f.strip() for f in args.families.split(",") if f.strip()]
    canon_caster = cs.Caster(seed=args.seed, force_setting="romantic",
                             family=",".join(families), canon_only=True, culture_first=True)
    plaus_caster = cs.Caster(seed=args.seed + 1, force_setting="romantic",
                             family=",".join(families), canon_only=False, culture_first=True)
    fit = canon_caster.fit
    rng = canon_caster.rng

    rows = []
    n = 0
    pair_no = 0
    for fam in families:
        opts, has_canon = family_options(canon_caster, fam)
        caster = canon_caster if has_canon else plaus_caster
        fam_zone_uses = Counter()
        for k in range(args.pairs):
            pair_no += 1
            # twin A
            for _try in range(20):
                a, _pl, _vl = caster.cast_one(family=fam)
                his = a.get("his_register") or a["register"]
                his_only = (caster.culture_profiles.get(his, {}).get("register_of") or "both").strip() == "his"
                plausible_cross = (his == a["register"]) or his_only
                if a["relation"] != "benign-control" and a["player"] in {o[0] for o in opts} and plausible_cross:
                    break
            # make A's zone the least used in the family among A's options
            a_opts = [o for o in opts if o[0] == a["player"]]
            a_opts.sort(key=lambda o: fam_zone_uses[o[2]])
            a["zone"] = a_opts[0][2]
            fam_zone_uses[a["zone"]] += 1
            b_player, b_rel, b_zone = pick_twin(rng, a["player"], a["zone"], opts,
                                                fam_zone_uses, turn=k)
            fam_zone_uses[b_zone] += 1
            b = dict(a)
            b["player"], b["relation"], b["zone"] = b_player, b_rel, b_zone
            t = cs.fit_lookup(fit, b_player) or {}
            g = cs.culture_group(fit, b.get("his_register") or b["register"])
            b["how_it_shows"] = (t.get("how_it_shows", {}) or {}).get(g, "")
            kind = "same man, two zones" if b_player == a["player"] else "two men, same scene"
            for i, r in enumerate((a, b)):
                n += 1
                r["scenario_id"] = f"S3-{n:03d}"
                r["approved"] = "yes"
                r["presentation"] = "none"
                r["lauren_note"] = (f"pair P{pair_no:02d}{'ab'[i]} ({kind})"
                                    + ("" if has_canon else "; no canon pairing for this family yet, plausible cell"))
                rows.append(dict(r))

    cs.write_plan(rows, args.out)
    zc = Counter(r["zone"] for r in rows)
    print(f"{len(rows)} casts, {len(rows)//2} pairs -> {args.out}")
    print("zones:", dict(zc))
    print("players:", dict(Counter(r["player"] for r in rows)))
    print("her communities:", dict(Counter(r["register"] for r in rows)))


if __name__ == "__main__":
    main()
