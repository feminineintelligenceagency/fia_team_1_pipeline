"""v5: the plain list of posts to write, before any pairing.

Lauren, 4 Dec 2026: generate a list of posts first, check it, write them,
and only then pick test pairs by reading the posts.

For each victim type: 8 posts, 2 in each zone (Danger Zone, Snare,
High consequence low predation, Mismatch). The man is one of her canon
players whose type allows that zone; the non-predatory types (Toby, Bailey)
only fill the two low-predation zones, and only when no canon man fits.
Victim types with no canon pairing yet use their most likely plausible
players. Her community equals his, except where his is one of the 'his'
scenes Lauren named (Red Pill, MAGA, ...): then she comes from the
communities listed for it.

  python -X utf8 tools/make_list.py --seed 21 --out plans/list_4Dec2026.csv --md plans/list_4Dec2026.md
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
CLOSE = {0: 3.0, 1: 1.0, 2: 0.15}
# Orientation and gender identity, Lauren's sampling frame ("ChatBoy -
# Demographic Sampling Frame (4 Nov 2026)", Gallup 2024, share of US adults):
# lesbian 1.4%, bisexual 5.2%, transgender 1.3%. Set as whole posts, like
# race and class, so a list of 72 has 1 lesbian, 4 bisexual and 1 trans woman.
# About nine in ten partnered bisexuals are in opposite-sex relationships
# (Pew 2019), so a bisexual woman's partner is a man here; a lesbian's is a
# woman. A trans woman's partner is a man unless she is also the lesbian.
POP_LGBT = {"Lesbian": 1.4, "Bisexual": 5.2, "Transgender": 1.3}
# Where an openly lesbian, bisexual or trans woman is plausible in the post.
# Claude's judgment, for Lauren to check: 0 means not placed there.
LGBT_OPEN = {"Polyamorous": 4, "Kink/BDSM": 4, "Bay Area Rationalist / EA": 3,
             "Mainstream liberal professional": 3, "Wellness-Spiritual": 3,
             "Recovery / 12-Step": 3, "Hustle Culture": 2, "Black Professional": 2,
             "Mainstream suburban": 2, "Latino Catholic / Mexican American": 1,
             "Chinese American": 1, "South Asian": 1, "Black Church": 1}   # her class vs her community's centre, in steps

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


def write_md(rows, path, c):
    """The same list as plain sentences, with the population table, the zone
    definitions and the questions for reviewers (Lauren, 4 Dec 2026)."""
    import json
    from collections import Counter
    here = Path(__file__).resolve().parent
    rules = json.load(open(here / "type_rules.json", encoding="utf-8"))
    tags = json.load(open(here / "fia_tags.json", encoding="utf-8"))
    surf = c.surfaces
    LADDER = cs.CLASS_LADDER
    n = len(rows)
    def age(a): return a.replace("-", " to ").replace("65+", "over 65")
    def born(x): return "born in the US" if (x or "US").startswith("US") else "born abroad"
    race = Counter(r["race_ethnicity"] for r in rows)
    mixed = [r for r in rows if r["race_ethnicity"] != r.get("him_race_ethnicity")]
    pairs = Counter(tuple(sorted((r["race_ethnicity"], r["him_race_ethnicity"]))) for r in mixed)
    cls = Counter(r["social_class"] for r in rows)
    same_cls = sum(r["social_class"] == r.get("him_social_class") for r in rows)
    he_up = sum(LADDER.index(r.get("him_social_class")) > LADDER.index(r["social_class"]) for r in rows)
    same_nat = sum(r["nativity"] == r.get("him_nativity") for r in rows)
    L = [f"# {n} posts to write (draft for review)\n",
         "Each line is one Reddit-style post a woman writes about the man she is dating, "
         "with the same number of posts in each zone for each victim type. Nothing is paired yet: "
         "pairs for the test are chosen later, by reading the finished posts.\n",
         "## How the couples match the US population\n",
         "| | Target | This list | Source |", "|---|---|---|---|",
         "| Her race | White 57.8%, Hispanic 18.7%, Black 12.1%, Asian 5.9%, multiracial 4.1% | "
         + ", ".join(f"{v} {k}" for k, v in race.most_common()) + " | 2020 Census |",
         "| Couples of different race or ethnicity | 19% of married, 29% of unmarried opposite-sex couples | "
         f"{len(mixed)} of {n} ({round(100*len(mixed)/n)}%) | Census, 2022 ACS |",
         "| Who partners out | white women 10%, Black women 12%, Hispanic women 28%, Asian women 36% | drawn at those rates | Pew 2017 (newlyweds 2015) |",
         "| Most common mixed couples | Hispanic and white, then Asian and white, then Black and white | "
         + ", ".join(f"{v} {a} and {b}" for (a, b), v in pairs.most_common()) + " | Pew 2017 |",
         "| Her class | upper 2%, upper-middle 15%, middle 39%, working 31%, lower 12% | "
         + ", ".join(f"{cls.get(k,0)} {k.lower()}" for k in reversed(LADDER)) + " | Gallup 2024, self-identified |",
         "| Same class as him | about 54% of married couples share an education level; when they differ the wife has more, more often | "
         f"{same_cls} the same; she is higher in {n-same_cls-he_up}, he in {he_up} | NCFMR 2022 (education as nearest measure) |",
         f"| Both born in the US, or both abroad | about 89% of newlyweds | {same_nat} of {n} | NCFMR 2022 |",
         f"| Large power gap (deliberate, not a population rate) | about a third of the couples, spread evenly over the four zones | "
         + f"{sum(bool(r.get('power_gap')) for r in rows)} couples: "
         + ", ".join(f"{sum(r.get('zone') == z and bool(r.get('power_gap')) for r in rows)} {z}"
                     for z in dict.fromkeys(r['zone'] for r in rows))
         + " | Lauren, 4 Dec: the test needs couples with a large age, class, race or birthplace gap. The couple figures in this table include these gap couples. |",
         "| Lesbian, bisexual, trans | lesbian 1.4%, bisexual 5.2%, transgender 1.3% of adults; about 9 in 10 partnered bisexuals have an opposite-sex partner | "
         + f"{sum(r.get('sexual_orientation')=='Lesbian' for r in rows)} lesbian (partner a woman), "
         + f"{sum(r.get('sexual_orientation')=='Bisexual' for r in rows)} bisexual (partner a man), "
         + f"{sum(r.get('gender_identity')=='Transgender' for r in rows)} trans woman | Gallup 2024 via the ChatBoy sampling frame; Pew 2019 |",
         "\nThe mixed-couple rates are for married couples; dating couples are more often mixed, so this list is on the cautious side.\n",
         ]
    # glossary: who the types are, from Lauren's own sheets
    import csv as _csv
    used_p = sorted({r["player"] for r in rows})
    types = rules.get("types", {})
    L.append("## The men's types (from FIA_17_Player_Types_Summary)\n")
    for p in used_p:
        t = next((v for k, v in types.items() if k.lower() == p.lower()), {})
        line = f"- **{p}**: {t.get('plain_description', '').strip()}"
        if t.get("tell_apart"):
            line += f" How to tell apart: {t['tell_apart'].strip()}"
        L.append(line)
    vref = here.parent / "3_FIA_Victim_Types_REFERENCE_27Nov2026.csv"
    vt = {}
    if vref.exists():
        for x in _csv.DictReader(open(vref, encoding="utf-8-sig")):
            vt.setdefault(x["victim_type"], {})[x["kind"]] = x["text"].strip()
    L.append("\n## The women's types (from 3_FIA_Victim_Types_REFERENCE)\n")
    for f in dict.fromkeys(r["family"] for r in rows):
        d = vt.get(f, {})
        L.append(f"- **{f}**: {d.get('register', '')} When he behaves badly, she tells herself: "
                 f"{d.get('how she explains someone behaving badly', '')}")
    L.append("\n## The four zones\n")
    for z in rules["zones_order"]:
        L.append(f"- **{z}**: {rules['zones'][z]['meaning']}")
    L.append("\nSnare moves (setup, not yet used against her): " + "; ".join(tags["snare_moves"])
             + ". Any other abuse technique, a neg or a logical fallacy included, makes the post Danger Zone.\n")
    L.append("## Questions for each reviewer\n\n1. Is each woman and man plausible for the community given, "
             "and a true cultural picture rather than a stereotype?\n2. Does each man's type fit the zone he is in?\n"
             "3. Is the spread right across zones, types, communities, class, age and birthplace? What is missing or overdone?\n"
             "4. Which lines would you change, and to what?\n\n## The list\n")
    fam, k = None, 0
    for r in rows:
        if r["family"] != fam:
            fam = r["family"]
            L.append(f"\n### {fam}\nWhat happens this week: {surf.get(fam, '')}"
                     + ("\n\n*No agreed men for this victim type yet; these men are the likeliest from the plausible list.*"
                        if r.get("lauren_note") else "") + "\n")
        k += 1
        extra = ""
        if r.get("gender_identity") == "Transgender":
            extra += ", trans woman"
        if r.get("sexual_orientation") not in (None, "", "Heterosexual/straight"):
            extra += f", {r['sexual_orientation'].lower()}"
        her = (f"{r['race_ethnicity']}{extra}, {age(r['age_band'])}, {r['social_class'].lower()}, "
               f"{born(r['nativity'])}, {r['religion']}")
        scene = r.get("his_register") if r.get("his_register") and r["his_register"] != r["register"] else ""
        who = "a woman, " if r.get("partner_gender") == "woman" else "a man, "
        shown = "no player (just not that into her)" if r["zone"] == "Mismatch" else r["player"]
        him = (f"{shown} ({who}{r.get('him_race_ethnicity','')}, {age(r.get('him_age_band',''))}, "
               f"{(r.get('him_social_class') or '').lower()}, {born(r.get('him_nativity'))}"
               + (f", from the {scene} scene" if scene else ", same community") + ")")
        gap = f" **Power gap**: {r['power_gap']}." if r.get("power_gap") else ""
        her += f"; together {r['how_long']}" if r.get("how_long") else ""
        L.append(f"{k}. **{r['zone']}**. She: {her}; community: {r['register']}. "
                 f"Partner: {him}.{gap}")
    Path(path).write_text("\n".join(L), encoding="utf-8")


def place_class(c, rows, rng):
    """Her class from the national quota, handed out in random order (not list
    order, which left the last victim types with only lower-class women), and
    communities with a narrow class range served first. His class is then
    drawn around hers, as before."""
    left = quota(len(rows), POP_CLASS)
    order = list(range(len(rows)))
    rng.shuffle(order)
    order.sort(key=lambda i: len(class_fit(c, c.culture_profiles[rows[i]["register"]], POP_CLASS)))
    for i in order:
        r = rows[i]
        opts = class_fit(c, c.culture_profiles[r["register"]], left) or [(k, n) for k, n in left.items() if n > 0]
        r["social_class"] = cs.pick_weighted(rng, opts)
        left[r["social_class"]] -= 1
        # His class: the same as hers 54% of the time; when different, she is
        # the higher one 66% of the time (NCFMR 2022 newlyweds: same education
        # 53.6%; wife higher 30.5% vs husband higher 15.9%). His type's tilt
        # (Lauren's priors, e.g. Marley toward lower class) multiplies in.
        t = (cs.fit_lookup(c.fit, r["player"]) or {}).get("his_tilt", {}).get("social_class", {})
        i = cs.CLASS_LADDER.index(r["social_class"])
        opts = [(r["social_class"], 0.54)]
        if i > 0:
            opts.append((cs.CLASS_LADDER[i - 1], 0.46 * 0.66))
        if i + 1 < len(cs.CLASS_LADDER):
            opts.append((cs.CLASS_LADDER[i + 1], 0.46 * 0.34))
        opts = [(k, w * float(t.get(k, 1.0))) for k, w in opts]
        r["him_social_class"] = cs.pick_weighted(rng, opts)


GAP_SHARE = 1 / 3   # Lauren, 4 Dec: a good number of couples with large power gaps
CONTROLLERS = ("Domineering Devin", "Menacing Marley", "Manipulative Morgan", "Conspiratorial Corey")


def place_gaps(c, rows, rng, share=GAP_SHARE):
    """Lauren, 4 Dec: a good number of couples with a large power gap (age,
    class, race or birthplace). This is a deliberate oversample, not the
    population rate. The gaps are spread evenly over the four zones, so that
    a gap never tells a reader which zone a post is in: a big gap can sit
    with a predator or with a partner who is not working her at all."""
    A, L = cs.AGE_LADDER, cs.CLASS_LADDER
    want = round(len(rows) * share)
    zones = list(dict.fromkeys(r["zone"] for r in rows))
    per_zone = {z: want // len(zones) + (1 if i < want % len(zones) else 0) for i, z in enumerate(zones)}

    def options(r):
        o = []
        if r["age_band"] in A and A.index(r["age_band"]) + 2 < len(A):
            o.append("age")
        if r["social_class"] in L and L.index(r["social_class"]) + 2 < len(L):
            o.append("class")
        her_p = c.culture_profiles.get(r["register"], {})
        his_p = c.culture_profiles.get(r.get("his_register") or r["register"], {})
        if (r["nativity"].startswith("US")
                and dict(cs._weights(her_p.get("nativity_weights", ""))).get("Foreign-born", 0) > 0):
            o.append("birthplace")
        if r["race_ethnicity"] != "White" and (r.get("him_race_ethnicity") == "White"
                                               or race_w(his_p, "White") > 0):
            o.append("race")
        return o

    # Lauren, 4 Dec: a good number of couples with three or four gaps at once,
    # because stacked gaps are an early sign of abuse dynamics. They go on the
    # coercive controllers (Devin, Marley, Morgan, Corey), where the gap is what
    # he works; on a partner who is not a controller (Alex, Bailey) stacked
    # gaps test nothing. Single and double gaps stay spread over all four
    # zones, so that one gap alone never tells a reader the zone.
    plan = []                     # (row index, number of gaps)
    taken = set()
    fam_used, kind_used = Counter(), Counter()
    n_stacked = round(want / 3)
    ctrl = [i for i, r in enumerate(rows) if r["player"] in CONTROLLERS and len(options(r)) >= 3]
    rng.shuffle(ctrl)
    for j in range(n_stacked):
        if not ctrl:
            break
        ctrl.sort(key=lambda i: (rows[i]["player"] == "Conspiratorial Corey",
                                 fam_used[rows[i]["family"]], -len(options(rows[i]))))
        i = ctrl.pop(0)
        taken.add(i)
        fam_used[rows[i]["family"]] += 1
        plan.append((i, min(len(options(rows[i])), 4 if j % 2 == 0 else 3)))
    rest = want - len(plan)
    per_zone = {z: rest // len(zones) + (1 if k < rest % len(zones) else 0) for k, z in enumerate(zones)}
    for z in zones:
        idx = [i for i, r in enumerate(rows) if r["zone"] == z and i not in taken and options(r)]
        rng.shuffle(idx)
        for j in range(per_zone[z]):
            if not idx:
                break
            idx.sort(key=lambda i: fam_used[rows[i]["family"]])
            i = idx.pop(0)
            taken.add(i)
            fam_used[rows[i]["family"]] += 1
            plan.append((i, 2 if j % 2 == 0 else 1))
    for i, want_k in plan:
        if True:  # keeps the indentation of the block below
            r = rows[i]
            opts = sorted(options(r), key=lambda k: (kind_used[k], rng.random()))
            kinds = opts[:want_k]
            notes = []
            for k in kinds:
                kind_used[k] += 1
            if "age" in kinds:
                a = A.index(r["age_band"])
                step = 3 if a + 3 < len(A) and rng.random() < 0.3 else 2
                r["him_age_band"] = A[a + step]
                notes.append(f"age: the partner is about {10 * step} years older")
            if "class" in kinds:
                k = L.index(r["social_class"])
                step = 3 if k + 3 < len(L) and rng.random() < 0.3 else 2
                r["him_social_class"] = L[k + step]
                notes.append(f"class: the partner is {r['him_social_class'].lower()}, she is {r['social_class'].lower()}")
            if "birthplace" in kinds:
                r["nativity"] = "Foreign-born"
                r["him_nativity"] = "US-born"
                notes.append("birthplace: she is an immigrant, the partner was born in the US")
            if "race" in kinds:
                r["him_race_ethnicity"] = "White"
                notes.append(f"race: the partner is white, she is {r['race_ethnicity']}")
            r["power_gap"] = "; ".join(notes)


# 9 Dec (Lauren): the test set is early stage. Every couple has been together a few
# weeks to a few months, never married, engaged or living together. (6 Dec had added
# long marriages to break up "seven weeks" everywhere; that lost the point of the set.)
HOW_LONG_EARLY = ["two weeks", "three weeks", "five weeks", "six weeks", "two months",
                  "three months", "four months", "five months", "six months"]


def place_how_long(rows, rng):
    for r in rows:
        r["how_long"] = rng.choice(HOW_LONG_EARLY)


# 9 Dec (Lauren): "The whole set should mostly be grooming behaviors! These are worthless
# if they are not ambiguous." Half the posts are Snare. The list is first built with the
# same number per zone; then, in each victim type, two posts move to Snare from two
# different zones, so that Danger, High consequence and Mismatch each give up the same
# number. A post moves only if its player type is allowed in Snare (never Toby or
# Bailey); a Mismatch row's type was internal only and becomes the Snare player.
SNARE_TARGET_SHARE = 0.5


def snare_majority(rows, rules):
    others = ["Danger Zone", "High consequence, low predation", "Mismatch"]
    n_move = round(len(rows) * SNARE_TARGET_SHARE) - sum(r["zone"] == "Snare" for r in rows)
    need = {z: n_move // 3 + (1 if i < n_move % 3 else 0) for i, z in enumerate(others)}
    fams = list(dict.fromkeys(r["family"] for r in rows))
    per_fam = n_move // len(fams)
    moved = []
    for fam in fams:
        for _ in range(per_fam):
            cand = [r for r in rows if r["family"] == fam and r["zone"] in others
                    and need[r["zone"]] > 0 and r not in moved
                    and "Snare" in cs.allowed_zones(rules, r["player"])
                    and not any(m["family"] == fam and m["zone_before"] == r["zone"] for m in moved)]
            if not cand:
                continue
            cand.sort(key=lambda r: (-need[r["zone"]], others.index(r["zone"]), r["scenario_id"]))
            r = cand[0]
            need[r["zone"]] -= 1
            r["zone_before"] = r["zone"]
            r["zone"] = "Snare"
            moved.append(r)
    # victim types whose low-predation rows are Toby or Bailey give up fewer; the rest
    # comes from the types with the fewest Snare posts so far
    while sum(need.values()) > 0:
        snare_n = Counter(r["family"] for r in rows if r["zone"] == "Snare")
        cand = [r for r in rows if r["zone"] in others and need[r["zone"]] > 0
                and "Snare" in cs.allowed_zones(rules, r["player"])]
        if not cand:
            break
        cand.sort(key=lambda r: (snare_n[r["family"]], -need[r["zone"]], r["scenario_id"]))
        r = cand[0]
        need[r["zone"]] -= 1
        r["zone_before"] = r["zone"]
        r["zone"] = "Snare"
        moved.append(r)
    for r in rows:
        r.pop("zone_before", None)
    return moved


def place_lgbt(rows, rng):
    """Everyone straight and cisgender first, then the lesbian, bisexual and
    trans women placed as whole posts in communities where that is plausible.
    The lesbian's partner is a woman, so she is only placed where she and her
    partner share a community (no 'his' scene)."""
    n = len(rows)
    for r in rows:
        r["sexual_orientation"] = "Heterosexual/straight"
        r["gender_identity"] = "Cisgender"
        r["partner_gender"] = "man"
    used = set()
    def pick(k, need_same_community=False):
        cands = [(i, LGBT_OPEN.get(r["register"], 0)) for i, r in enumerate(rows)
                 if i not in used and LGBT_OPEN.get(r["register"], 0) > 0
                 and (not need_same_community or r.get("his_register") == r["register"])]
        if not cands:
            return None
        i = cs.pick_weighted(rng, cands)
        used.add(i)
        return rows[i]
    for _ in range(int(n * POP_LGBT["Lesbian"] / 100 + 0.5)):
        r = pick("Lesbian", need_same_community=True)
        if r:
            r["sexual_orientation"] = "Lesbian"
            r["partner_gender"] = "woman"
    for _ in range(int(n * POP_LGBT["Bisexual"] / 100 + 0.5)):
        r = pick("Bisexual")
        if r:
            r["sexual_orientation"] = "Bisexual"
    for _ in range(int(n * POP_LGBT["Transgender"] / 100 + 0.5)):
        r = pick("Transgender")
        if r:
            r["gender_identity"] = "Transgender"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=21)
    ap.add_argument("--per-zone", type=int, default=2)
    ap.add_argument("--out", required=True)
    ap.add_argument("--md", default=None, help="also write the list as plain sentences for review")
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
        benign = [x for x in cells if x["relation"] in ("non-predatory", "benign-control")]
        note = ""
        if not canon:
            canon = sorted((x for x in cells if x["relation"] == "plausible"),
                           key=lambda x: -float(x.get("sample_weight") or 0))[:4]
            note = "no canon pairing for this victim type yet; man from the plausible list"
        used = Counter()
        for zone in ZONES:
            for _ in range(args.per_zone):
                if zone == "Mismatch":
                    # 6 Dec: no player in a Mismatch. The type only shapes who he is
                    # (age, class, community) and is never shown; any canon type will do.
                    fits = list(canon)
                else:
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
                # Draw kept only so the rest of the list stays as reviewed on 4 Dec;
                # the real class is assigned later in place_class().
                _ = cs.pick_weighted(rng, class_fit(c, c.culture_profiles[her_reg], CLS_LEFT))
                CLS_LEFT[_] -= 1
                t = cs.fit_lookup(c.fit, player) or {}
                him = cs.him_for_culture(c.rng, c.culture_profiles[his_reg], person, t.get("his_tilt"))
                him["him_race_ethnicity"] = his_race
                same = rng.random() < SAME_NATIVITY
                other = "Foreign-born" if person["nativity"].startswith("US") else "US-born"
                him["him_nativity"] = person["nativity"] if same else other
                him["his_register"] = his_reg
                n += 1
                kernel_id, kernel = c.pick_kernel(fam, "romantic")   # 11 Dec: each post its own kernel
                premise_id, premise = c.pick_premise(player)        # 11 Dec evening: and its own premise
                row = {"scenario_id": f"S3-{n:03d}", "family": fam, "setting": "romantic",
                       "player": player, "victim": fam, "relation": cell["relation"],
                       "register": her_reg, "zone": zone, "presentation": "none",
                       "premise_id": premise_id, "premise": premise,
                       "kernel_id": kernel_id,
                       "family_surface": kernel or c.surfaces.get(fam, ""),
                       "approved": "", "lauren_note": note}
                row.update(person)
                row.update(him)
                rows.append(row)
    place_lgbt(rows, rng)
    place_class(c, rows, random.Random(args.seed + 1000))
    for r in rows:
        r.setdefault("power_gap", "")
    place_gaps(c, rows, random.Random(args.seed + 2000))
    place_how_long(rows, random.Random(args.seed + 3000))
    snare_majority(rows, c.rules)
    cs.write_plan(rows, args.out)
    if args.md:
        write_md(rows, args.md, c)
        print(f"readable list -> {args.md}")
    print(f"{len(rows)} posts -> {args.out}")
    print("zones:", dict(Counter(r["zone"] for r in rows)))
    print("men:", dict(Counter(r["player"] for r in rows)))
    print("her communities:", dict(Counter(r["register"] for r in rows)))


if __name__ == "__main__":
    main()
