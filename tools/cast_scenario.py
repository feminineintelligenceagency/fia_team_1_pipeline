"""
Casting + ledger: decide WHO is in each scenario and record it.

This is the piece that replaces source_stories.csv. Instead of being handed a
story, the pipeline is handed a cast:

    player type  x  victim type  x  setting  x  a person  x  which lines

and every one of those decisions is written to the ledger so the next run can
see what has already been made.

Why a ledger rather than a pre-enumerated matrix:
  * 153 pairs x demographics is far too large to enumerate usefully
  * a static matrix goes stale the moment the client ships a new vocabulary
  * coverage questions ("which pairs have no story yet?", "are we over-
    indexing on immigrant characters again?") become one pass over a csv
  * the seed is recorded, so any single scenario can be regenerated exactly

Selection is coverage-driven: a cell's score falls as that cell, that player
and that victim get used, so the batch spreads itself out instead of piling
onto Caregiver (who has six canonical predators against Rebel's one).

Usage:
  python -X utf8 tools/cast_scenario.py --n 6 --seed 7
  python -X utf8 tools/cast_scenario.py --n 6 --seed 7 --commit
  python -X utf8 tools/cast_scenario.py --coverage
"""
import argparse
import csv
import re
import datetime as dt
import hashlib
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from demographic_sampler import Sampler  # noqa: E402

csv.field_size_limit(10_000_000)

HERE = Path(__file__).parent
REPO = HERE.parent
VOCAB = REPO / "1_FIA_Vocabulary_PLAYER_AND_VICTIM_27Nov2026.csv"
GRID = HERE / "casting_grid.csv"
LEDGER = HERE / "ledger.csv"
TRANSPOSED_GLOB = "transposed_vocabulary*.csv"   # player lines, one file per tranche
TRANSPOSED_VICTIMS = HERE / "transposed_victim_vocabulary.csv"
SNIPPETS = REPO / "snippets.csv"
CULTURE_PROFILES = HERE / "culture_profiles.csv"   # v5: the modal person per culture
FAMILY_SURFACES = HERE / "family_surfaces.json"    # v5: one surface story per victim type
STORY_KERNELS = HERE / "story_kernels.csv"         # 11 Dec: many kernels per type; each post draws its own
PREMISES = HERE / "premises.csv"                   # 11 Dec evening: one-sentence premises per PLAYER type
PLAYER_FIT = HERE / "player_culture_fit.json"      # v5: player x culture weights, his tilt, how it shows

SETTINGS = ["romantic", "workplace", "friendship"]

# The client's vocabulary is romance-authored throughout: the romance sits in
# the situation rather than in keywords ("your photos", "my person", "stay in
# with me"), so it cannot be filtered out lexically. Workplace and friendship
# lines are therefore transposed from the same tell_mechanism and carry the
# same signal_strength, rather than salvaged from the romantic lines.
NON_ROMANTIC = {"workplace", "friendship"}

# How many vocabulary lines to hand the generator per scenario.
N_PLAYER_LINES = 12
N_VICTIM_LINES = 6

# Target signal mix. The client's letter says to ignore signal_strength; we are
# using it deliberately, because it is the only field that encodes "reads as
# ordinary, only an expert sees it". Mostly cover, some faint leak, rarely a
# clear leak. Falls back gracefully when a player's cover pool is thin
# (Avoidant Alex has 17 cover lines against 102 faint).
SIGNAL_MIX = {"cover": 0.60, "faint leak": 0.35, "clear leak": 0.05}

# Don't reuse a line that appeared in the last N scenarios. This is the direct
# fix for the measured repetition: dedup_check found 847 shared phrases, with
# verbatim vocabulary lines recurring across 8+ outputs because player
# vocabulary was never sampled at all.
RECENT_WINDOW = 25

LEDGER_FIELDS = [
    "scenario_id", "created_utc", "seed", "setting", "register",
    "player", "victim", "relation",
    "age_band", "race_ethnicity", "religion", "social_class",
    "nativity", "sexual_orientation", "gender_identity",
    "relationship_structure",
    "n_cover", "n_faint", "n_clear", "player_vocab_source",
    "player_line_ids", "victim_line_ids",
    "output_file", "status",
    # v5 additions. An older ledger without these columns is migrated on first
    # append (see append_ledger).
    "family", "casting_mode", "prompt_version", "model",
    "him_race_ethnicity", "him_nativity", "him_social_class", "him_age_band",
    "his_register", "zone", "presentation",
    # 11 Dec: the story kernel each post was written from (tools/story_kernels.csv).
    "kernel_id",
    # 11 Dec evening: the premise each post was written from (tools/premises.csv).
    "premise_id",
]


def line_id(row):
    """Stable id for a vocabulary row.

    quote_id exists on the 312 victim rows only, so player rows are keyed on a
    content hash. A hash survives re-ordering between client deliveries, which
    source_row_number would not.
    """
    qid = (row.get("quote_id") or "").strip()
    if qid:
        return qid
    seed = "|".join([
        (row.get("nickname") or "").strip(),
        (row.get("his_language") or "").strip(),
        (row.get("her_language") or "").strip(),
        (row.get("victim_statement") or "").strip(),
    ])
    return "H-" + hashlib.md5(seed.encode("utf-8")).hexdigest()[:12]


def usable(row):
    """Letter: skip NO FIT canon_metaphor and CHECK review_status."""
    if (row.get("canon_metaphor") or "").strip().startswith("NO FIT"):
        return False
    if (row.get("review_status") or "").strip().startswith("CHECK"):
        return False
    return True


def _no_benign(r):
    """Lauren, 4 Dec: there is no 'benign contrast'. Toby and Bailey can cause
    serious harm; what is absent is predation. The vocabulary sheets still use
    the word in Toby's and Bailey's rows, and the model must not read it, so it
    is replaced on load (the sheets themselves are left as they are)."""
    nick = (r.get("nickname") or "").strip()
    for k, v in r.items():
        if not isinstance(v, str) or not re.search(r"benign", v, re.I):
            continue
        v = re.sub(r"benign contrast", "no predation", v, flags=re.I)
        if nick in ("Tornado Toby", "Blunt Bailey"):
            v = re.sub(r"benign", "non-predatory", v, flags=re.I)
        r[k] = v
    return r


def load_vocab():
    with open(VOCAB, encoding="utf-8-sig", newline="") as fh:
        rows = [r for r in csv.DictReader(fh) if usable(r)]
    players, victims = defaultdict(list), defaultdict(list)
    for r in rows:
        r["_id"] = line_id(r)
        _no_benign(r)
        if r.get("row_type") == "player":
            nick = (r.get("nickname") or "").strip()
            if nick and (r.get("his_language") or "").strip():
                players[nick].append(r)
        elif r.get("row_type") == "victim":
            vc = (r.get("victim_cluster") or "").strip()
            if vc:
                victims[vc].append(r)
    return players, victims


def load_transposed():
    """(nickname, setting) -> [rows], our workplace/friendship player lines.

    Globbed so new tranches can be dropped in as separate files without
    rewriting the ones already reviewed.
    """
    out = defaultdict(list)
    for path in sorted(HERE.glob(TRANSPOSED_GLOB)):
        with open(path, encoding="utf-8-sig", newline="") as fh:
            for r in csv.DictReader(fh):
                if not (r.get("his_language") or "").strip():
                    continue
                r["_id"] = (r.get("transposition_id") or "").strip()
                _no_benign(r)
                out[((r.get("nickname") or "").strip(),
                     (r.get("setting") or "").strip())].append(r)
    return out


def load_transposed_victims():
    """(victim_cluster, setting) -> [rows], her voice outside the romantic frame."""
    out = defaultdict(list)
    if not TRANSPOSED_VICTIMS.exists():
        return out
    with open(TRANSPOSED_VICTIMS, encoding="utf-8-sig", newline="") as fh:
        for r in csv.DictReader(fh):
            if not (r.get("her_language") or "").strip():
                continue
            r["_id"] = (r.get("transposition_id") or "").strip()
            out[((r.get("victim_cluster") or "").strip(),
                 (r.get("setting") or "").strip())].append(r)
    return out


def pick_weighted(rng, pairs):
    """Weighted choice over [(label, weight), ...]."""
    total = sum(w for _, w in pairs)
    if total <= 0:
        return pairs[0][0]
    x = rng.random() * total
    for label, w in pairs:
        x -= w
        if x <= 0:
            return label
    return pairs[-1][0]


def load_registers():
    """The ~21 cultural overlays in snippets.csv, with their row counts.

    The client's 'How to use this' tab flags this as open tracker row GRID-01:
    the overlay list had not been mapped onto the demographic base rates, and
    drawing 21 overlays evenly gives 'Old-Money WASP' about 4.8% against a real
    2% population share.

    Corpus depth is NOT a usable proxy for population share: it measures how
    much material we hold for a register, not how common it is, and weighting
    by it makes the problem worse rather than better (Old-Money WASP has the
    deepest corpus at 221 rows and the smallest real share at 2%). Until the
    GRID-01 mapping arrives we draw evenly with a coverage penalty, which
    reproduces the ~4.8% the client's own note describes instead of amplifying
    it, and the register is recorded in the ledger so the skew stays
    measurable at batch level.
    """
    if not SNIPPETS.exists():
        return []
    counts = Counter()
    with open(SNIPPETS, encoding="utf-8-sig", newline="") as fh:
        for r in csv.DictReader(fh):
            c = (r.get("culture") or "").strip()
            if c:
                counts[c] += 1
    return sorted(counts.items())


def load_grid():
    if not GRID.exists():
        sys.exit("casting_grid.csv missing - run tools/build_casting_grid.py first")
    with open(GRID, encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def load_ledger():
    if not LEDGER.exists():
        return []
    with open(LEDGER, encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def _migrate_ledger():
    """Rewrite an older ledger with the current columns (new ones left blank)."""
    if not LEDGER.exists():
        return
    with open(LEDGER, encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames == LEDGER_FIELDS:
            return
        old = list(reader)
    with open(LEDGER, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=LEDGER_FIELDS, extrasaction="ignore")
        w.writeheader()
        for r in old:
            w.writerow({k: r.get(k, "") for k in LEDGER_FIELDS})


def append_ledger(rows):
    _migrate_ledger()
    new = not LEDGER.exists()
    with open(LEDGER, "a", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=LEDGER_FIELDS, extrasaction="ignore")
        if new:
            w.writeheader()
        w.writerows([{k: r.get(k, "") for k in LEDGER_FIELDS} for r in rows])


# ---------------------------------------------------------------------------
# v5: culture first, person conditioned on culture
# ---------------------------------------------------------------------------

def _weights(spec):
    """'White:60|Asian:30' -> [('White', 60.0), ('Asian', 30.0)]"""
    out = []
    for part in (spec or "").split("|"):
        if ":" in part:
            k, v = part.rsplit(":", 1)
            out.append((k.strip(), float(v)))
    return out


def load_culture_profiles():
    """culture -> row of culture_profiles.csv.

    Lauren's rule (4 Nov 2026): culture is the parent variable. Each culture
    has a modal person (structural fields: race, religion, nativity) and the
    variable fields (age, class) are sampled around a centre, never pinned.
    If the file is missing the caster falls back to the old independent draw
    and says so.
    """
    if not CULTURE_PROFILES.exists():
        return {}
    with open(CULTURE_PROFILES, encoding="utf-8-sig", newline="") as fh:
        return {r["culture"].strip(): r for r in csv.DictReader(fh)}


def load_family_surfaces():
    if not FAMILY_SURFACES.exists():
        return {}
    import json
    with open(FAMILY_SURFACES, encoding="utf-8") as fh:
        d = json.load(fh)
    return {k: v for k, v in d.items() if not k.startswith("_")}


def load_story_kernels():
    """11 Dec (Lauren): one shared surface story per type made every post of a type
    the same story (a family event, so: cake). tools/story_kernels.csv holds many
    concrete situations per type; status 'cut' is never used. Returns
    {family: [(kernel_id, kernel), ...]} in file order."""
    if not STORY_KERNELS.exists():
        return {}
    out = {}
    with open(STORY_KERNELS, encoding="utf-8-sig", newline="") as fh:
        for r in csv.DictReader(fh):
            fam, kid, text = ((r.get(k) or "").strip() for k in ("family", "kernel_id", "kernel"))
            if fam and kid and text and (r.get("status") or "").strip().lower() != "cut":
                out.setdefault(fam, []).append((kid, text))
    return out


def load_premises():
    """11 Dec evening (Lauren): a story holds together when it grows from one
    situation in which this player's first small sign shows up by itself and
    she has a decision to make. tools/premises.csv holds those one-sentence
    premises per PLAYER type, for Lauren to approve; status 'cut' is never used.
    Returns {player_type: [(premise_id, premise), ...]} in file order."""
    if not PREMISES.exists():
        return {}
    out = {}
    with open(PREMISES, encoding="utf-8-sig", newline="") as fh:
        for r in csv.DictReader(fh):
            pt, pid, text = ((r.get(k) or "").strip() for k in ("player_type", "premise_id", "premise"))
            if pt and pid and text and (r.get("status") or "").strip().lower() != "cut":
                out.setdefault(pt.lower(), []).append((pid, text))
    return out


# v5: how often, when his register is one a woman can belong to, she is drawn
# from a different community anyway (Lauren, 4 Nov: 17-20 % of couples are
# interracial; cross-community is a little wider than that).
CROSS_CULTURE_SHARE = 0.25
LOW_ZONES = ("High consequence, low predation", "Mismatch")

CLASS_LADDER = ["Lower class", "Working class", "Middle class",
                "Upper-middle class", "Upper class"]
AGE_LADDER = ["18-24", "25-34", "35-44", "45-54", "55-64", "65+"]


TYPE_RULES_PATH = HERE / "type_rules.json"


def load_type_rules():
    if not TYPE_RULES_PATH.exists():
        return {}
    import json
    with open(TYPE_RULES_PATH, encoding="utf-8") as fh:
        return json.load(fh)


def allowed_zones(rules, player):
    want = player.lower().strip()
    for k, v in (rules.get("types") or {}).items():
        if k.lower().strip() == want:
            return v.get("allowed_zones") or []
    return []


def zone_phases(rules, zone):
    return ((rules.get("zones") or {}).get(zone) or {}).get("vocab_phase") or None


def load_player_fit():
    if not PLAYER_FIT.exists():
        return {}
    import json
    with open(PLAYER_FIT, encoding="utf-8") as fh:
        return json.load(fh)


def fit_lookup(fit, player):
    want = player.lower().strip()
    for k, v in fit.get("types", {}).items():
        if k.lower().strip() == want:
            return v
    return None


def culture_group(fit, culture):
    for g, members in fit.get("groups", {}).items():
        if culture in members:
            return g
    return None


def fit_weight(fit, player, culture, victim=None):
    """3 typical, 1 possible, 0.1 rare; 1 when nothing is known.
    Player fit times victim fit, so a culture has to suit both of them."""
    g = culture_group(fit, culture)
    w = 1.0
    t = fit_lookup(fit, player) if player else None
    if t:
        if culture in t.get("culture_overrides", {}):
            w *= float(t["culture_overrides"][culture])
        elif g:
            w *= float(t.get("weights", {}).get(g, 1.0))
    v = (fit.get("victims") or {}).get(victim or "", None)
    if v:
        if culture in v.get("overrides", {}):
            w *= float(v["overrides"][culture])
        elif g:
            w *= float(v.get(g, 1.0))
    return w


def him_for_culture(rng, profile, her, tilt):
    """His structural fields: from the culture's profile, then multiplied by
    the player type's tilt (Lauren's priors, e.g. Marley toward lower class
    and raised outside the US; Drew toward white, US-born, middle class)."""
    def tilted(pairs, key):
        t = (tilt or {}).get(key, {})
        return [(k, w * float(t.get(k, 1.0))) for k, w in pairs]
    race = pick_weighted(rng, tilted(_weights(profile["race_weights"]), "race_ethnicity"))
    nat = pick_weighted(rng, tilted(_weights(profile["nativity_weights"]), "nativity"))
    # class: around hers, one step either way, then the tilt
    i = CLASS_LADDER.index(her["social_class"]) if her.get("social_class") in CLASS_LADDER else 2
    cls_pairs = [(CLASS_LADDER[j], 1.0 if j == i else 0.35)
                 for j in range(len(CLASS_LADDER)) if abs(j - i) <= 1]
    cls = pick_weighted(rng, tilted(cls_pairs, "social_class"))
    # age: same band or one up (Lauren wants real age gaps in the set, so the
    # upper band gets real weight), then the tilt
    a = AGE_LADDER.index(her["age_band"]) if her.get("age_band") in AGE_LADDER else 1
    age_pairs = [(AGE_LADDER[a], 1.0)]
    if a + 1 < len(AGE_LADDER):
        age_pairs.append((AGE_LADDER[a + 1], 0.6))
    if a + 2 < len(AGE_LADDER):
        age_pairs.append((AGE_LADDER[a + 2], 0.15))
    age = pick_weighted(rng, tilted(age_pairs, "age_band"))
    return {"him_race_ethnicity": race, "him_nativity": nat,
            "him_social_class": cls, "him_age_band": age}


def person_for_culture(rng, profile, base_person):
    """Overwrite the independently sampled person with the culture's modal
    person. Orientation, gender identity and relationship structure stay as
    the base sampler drew them (they are not culture-structural), except that
    a culture whose register is about dating men keeps her heterosexual.
    """
    p = dict(base_person)
    p["race_ethnicity"] = pick_weighted(rng, _weights(profile["race_weights"]))
    p["religion"] = profile["religion"].strip()
    p["nativity"] = pick_weighted(rng, _weights(profile["nativity_weights"]))
    p["age_band"] = pick_weighted(rng, _weights(profile["age_weights"]))
    centre = profile["class_center"].strip()
    if centre in CLASS_LADDER:
        i = CLASS_LADDER.index(centre)
        # median with equal variance either way: 60 % centre, 20 % each side
        step = pick_weighted(rng, [(-1, 20), (0, 60), (1, 20)])
        p["social_class"] = CLASS_LADDER[min(max(i + step, 0), len(CLASS_LADDER) - 1)]
    p["region_hint"] = profile.get("region_hint", "").strip()
    if (profile.get("relationship_structure") or "").strip():
        p["relationship_structure"] = profile["relationship_structure"].strip()
    return p


class Caster:
    def __init__(self, seed=None, force_setting=None, exclude_benign=False,
                 family=None, canon_only=True, culture_first=True):
        # force_setting overrides the balancer. Use it when a batch has to be
        # a particular setting (for example to feed the background prompt,
        # which is written for romantic scenarios only). exclude_benign drops
        # the contrast types, which the background prompt cannot anchor to.
        #
        # v5 (4 Dec 2026):
        #   family       one victim type; only her canon players and the two
        #                non-predatory types are cast, and every scenario in the
        #                batch shares that family's surface story
        #   canon_only   never cast a 'plausible' cell (Lauren, 30 Nov: build
        #                high lock-match families, do not scatter)
        #   culture_first choose the culture first and sample the person
        #                from that culture's profile (Lauren, 4 Nov)
        self.force_setting = force_setting
        self.exclude_benign = exclude_benign
        self.family = family
        self.canon_only = canon_only
        self.culture_first = culture_first
        self.seed = seed
        self.rng = random.Random(seed)
        self.players, self.victims = load_vocab()
        self.transposed = load_transposed()
        self.transposed_victims = load_transposed_victims()
        self.grid = load_grid()
        self.registers = load_registers()
        self.history = load_ledger()
        self.sampler = Sampler(seed=seed)
        self.culture_profiles = load_culture_profiles() if culture_first else {}
        self.surfaces = load_family_surfaces()
        self.kernels = load_story_kernels()
        self.kernel_uses = Counter(h.get("kernel_id", "") for h in self.history if h.get("kernel_id"))
        self.premises = load_premises()
        self.premise_uses = Counter(h.get("premise_id", "") for h in self.history if h.get("premise_id"))
        self.fit = load_player_fit()
        self.rules = load_type_rules()
        self.zone_uses = Counter()
        self.families = [f.strip() for f in (family or "").split(",") if f.strip()]
        victims = {c["victim"] for c in self.grid}
        for f in self.families:
            if f not in victims:
                sys.exit(f"unknown victim type for --family: {f!r}")
        self._fam_i = 0
        if culture_first and not self.culture_profiles:
            print("[cast] WARNING tools/culture_profiles.csv missing: person "
                  "will be drawn independently of culture (old behaviour)")

        self.cell_uses = Counter()
        self.player_uses = Counter()
        self.victim_uses = Counter()
        self.setting_uses = Counter()
        self.register_uses = Counter()
        self.recent_ids = []
        for h in self.history:
            self.cell_uses[(h["player"], h["victim"])] += 1
            self.player_uses[h["player"]] += 1
            self.victim_uses[h["victim"]] += 1
            self.setting_uses[h.get("setting", "")] += 1
            self.register_uses[h.get("register", "")] += 1
        for h in self.history[-RECENT_WINDOW:]:
            self.recent_ids += (h.get("player_line_ids") or "").split()
            self.recent_ids += (h.get("victim_line_ids") or "").split()

        n = len(self.history)
        self.next_num = n + 1

    # -- selection ---------------------------------------------------------

    def available(self, player, setting):
        """Can this player be cast in this setting yet?

        Romantic uses the client's vocabulary directly. Workplace and
        friendship need our transposed lines, which exist for only some
        players so far - casting a player without them would hand the
        generator romance-locked dialogue for an office scene.
        """
        if setting in NON_ROMANTIC:
            return len(self.transposed.get((player, setting), [])) >= N_PLAYER_LINES
        return bool(self.players.get(player))

    def victim_available(self, victim, setting):
        if setting in NON_ROMANTIC:
            return bool(self.transposed_victims.get((victim, setting)))
        return bool(self.victims.get(victim))

    def score(self, cell, setting):
        """Down-weight what we've already used, across all three axes."""
        p, v = cell["player"], cell["victim"]
        w = float(cell["sample_weight"])
        if not self.victim_available(v, setting) or not self.available(p, setting):
            return 0.0
        if self.exclude_benign and cell["relation"] in ("non-predatory", "benign-control"):
            return 0.0
        if self.canon_only and cell["relation"] == "plausible":
            return 0.0
        fam = getattr(self, "_current_family", None) or (self.families[0] if self.families else None)
        if fam and v != fam:
            return 0.0
        # Full harmonic decay on every axis. The earlier /2 damping was too
        # soft for small batches: with one prior use a player's weight only
        # fell to 2/3, so a six-scenario batch could land the same player
        # three times. Benign players feel this most, because Toby and Bailey
        # between them hold all 18 benign cells.
        return w / ((1 + self.cell_uses[(p, v)])
                    * (1 + self.victim_uses[v])
                    * (1 + self.player_uses[p]))

    def pick_cell(self, setting):
        scored = [(c, self.score(c, setting)) for c in self.grid]
        scored = [(c, s) for c, s in scored if s > 0]
        if not scored:
            return None
        total = sum(s for _, s in scored)
        x = self.rng.random() * total
        for c, s in scored:
            x -= s
            if x <= 0:
                return c
        return scored[-1][0]

    def pick_register(self, player=None, victim=None):
        """v5: culture drawn by fit to the player (Lauren's priors) times the
        coverage penalty, so a family does not land the same culture twice
        and a type lands where he is typical more often than where he is rare."""
        if not self.registers:
            return ""
        names = [name for name, _depth in self.registers]
        if self.culture_profiles:
            # only cultures we can build a person for, and never a 'hers'-only
            # community as the player's register
            names = [n for n in names if n in self.culture_profiles
                     and (self.culture_profiles[n].get("register_of") or "both").strip() != "hers"]
        weighted = [(name, (fit_weight(self.fit, player, name, victim) if player else 1.0)
                           / (1 + self.register_uses[name])) for name in names]
        return pick_weighted(self.rng, weighted)

    def pick_her_register(self, his_register, victim):
        """v5: her community. If his register is one of the 'his' scenes
        (Red Pill, Black Manosphere, MAGA, ...), she comes from one of the
        communities listed for it in culture_profiles.csv, weighted by her
        type. Otherwise she shares his community, except one time in four,
        when she is drawn from any community by her type's fit."""
        prof = self.culture_profiles.get(his_register, {})
        if (prof.get("register_of") or "both").strip() == "his" and prof.get("her_cultures_if_his"):
            pairs = [(c, w * fit_weight(self.fit, None, c, victim))
                     for c, w in _weights(prof["her_cultures_if_his"]) if c in self.culture_profiles]
            return pick_weighted(self.rng, pairs) if pairs else his_register
        if self.rng.random() < CROSS_CULTURE_SHARE:
            names = [n for n in self.culture_profiles
                     if (self.culture_profiles[n].get("register_of") or "both").strip() != "his"
                     and n != his_register]
            pairs = [(n, fit_weight(self.fit, None, n, victim) / (1 + self.register_uses[n])) for n in names]
            return pick_weighted(self.rng, pairs) if pairs else his_register
        return his_register

    def pick_setting(self):
        if self.force_setting:
            return self.force_setting
        least = min(self.setting_uses.get(s, 0) for s in SETTINGS)
        return self.rng.choice([s for s in SETTINGS
                                if self.setting_uses.get(s, 0) == least])

    def pick_player_lines(self, player, setting, n=N_PLAYER_LINES, phases=None):
        source = (self.transposed[(player, setting)]
                  if setting in NON_ROMANTIC else self.players[player])
        # v5: the zone decides the phase of the lines (Snare draws the
        # opening-phase lines, Danger Zone the relational ones)
        if phases:
            phased = [r for r in source if (r.get("phase") or "").strip() in phases]
            if len(phased) >= n:
                source = phased
        pool = [r for r in source if r["_id"] not in self.recent_ids]
        if len(pool) < n:
            pool = list(source)
        by_sig = defaultdict(list)
        for r in pool:
            by_sig[(r.get("signal_strength") or "").strip()].append(r)
        for v in by_sig.values():
            self.rng.shuffle(v)

        chosen = []
        for sig, share in SIGNAL_MIX.items():
            want = round(n * share)
            chosen += by_sig.get(sig, [])[:want]
        # non-predatory players have no cover/faint/clear grading at all
        if len(chosen) < n:
            rest = [r for r in pool if r not in chosen]
            self.rng.shuffle(rest)
            chosen += rest[:n - len(chosen)]
        return chosen[:n]

    def pick_victim_lines(self, victim, setting, benign_only=False,
                          n=N_VICTIM_LINES):
        source = (self.transposed_victims[(victim, setting)]
                  if setting in NON_ROMANTIC else self.victims[victim])

        # A benign player and a victim describing a manipulator do not belong
        # in the same scenario: her blind-spot lines presuppose one. Benign
        # contrast scenarios draw from her strengths only.
        if benign_only:
            strengths = [r for r in source
                         if (r.get("statement_kind") or "").strip() != "blind spot"]
            if strengths:
                # Take fewer lines rather than fall back to blind spots: there
                # are only ~3 strengths per type per setting, and a blind spot
                # in a benign scenario invents a manipulator who isn't there.
                source = strengths
                n = min(n, len(strengths))

        pool = [r for r in source if r["_id"] not in self.recent_ids]
        if len(pool) < n:
            pool = list(source)
        by_kind = defaultdict(list)
        for r in pool:
            by_kind[(r.get("statement_kind") or "").strip()].append(r)
        for v in by_kind.values():
            self.rng.shuffle(v)
        chosen, kinds = [], list(by_kind)
        i = 0
        while len(chosen) < n and any(by_kind.values()):
            k = kinds[i % len(kinds)]
            if by_kind[k]:
                chosen.append(by_kind[k].pop())
            i += 1
        return chosen[:n]

    def pick_kernel(self, family, setting="romantic"):
        """The least-used kernel of this type (ledger plus this run), ties at random.
        Kernels are written for dating; other settings keep the family surface.
        Returns (kernel_id, kernel), or ("", "") if the type has none."""
        opts = self.kernels.get(family or "", [])
        if not opts or (setting or "romantic") != "romantic":
            return "", ""
        low = min(self.kernel_uses[k] for k, _ in opts)
        kid, text = self.rng.choice([(k, t) for k, t in opts if self.kernel_uses[k] == low])
        self.kernel_uses[kid] += 1
        return kid, text

    def kernel_for_plan_row(self, row):
        """A plan row keeps a kernel_id it names (text re-read, so edits apply) and a
        situation someone wrote by hand. A row with the old shared family surface, or
        none, draws a kernel."""
        family = (row.get("family") or row.get("victim") or "").strip()
        kid = (row.get("kernel_id") or "").strip()
        if kid:
            text = dict(self.kernels.get(family, [])).get(kid)
            if text:
                self.kernel_uses[kid] += 1
                return kid, text
            return kid, (row.get("family_surface") or "").strip()
        surface = (row.get("family_surface") or "").strip()
        if surface and surface != (self.surfaces.get(family) or "").strip():
            return "", surface
        new_kid, text = self.pick_kernel(family, row.get("setting") or "romantic")
        return (new_kid, text) if new_kid else ("", surface)

    def pick_premise(self, player):
        """The least-used premise for this player type (ledger plus this run), ties
        at random. Returns (premise_id, premise), or ("", "") if the type has none
        yet; the story step then writes one (story_first.make_premise)."""
        opts = self.premises.get((player or "").strip().lower(), [])
        if not opts:
            return "", ""
        low = min(self.premise_uses[k] for k, _ in opts)
        pid, text = self.rng.choice([(k, t) for k, t in opts if self.premise_uses[k] == low])
        self.premise_uses[pid] += 1
        return pid, text

    def premise_for_plan_row(self, row):
        """A plan row keeps a premise_id it names (text re-read, so Lauren's edits to
        tools/premises.csv apply) and a premise written into the row by hand.
        Otherwise it draws one."""
        pid = (row.get("premise_id") or "").strip()
        own = (row.get("premise") or "").strip()
        if pid:
            text = dict(self.premises.get((row.get("player") or "").strip().lower(), [])).get(pid)
            if text:
                self.premise_uses[pid] += 1
                return pid, text
            return pid, own
        if own:
            return "", own
        return self.pick_premise(row.get("player"))

    def cast_from_plan(self, plan_row):
        """v5: take an approved row from a plan CSV and only draw the
        vocabulary lines for it. Everything a human approved stays as is."""
        row = {k: "" for k in LEDGER_FIELDS}
        row.update(plan_row)
        player, victim, setting = row["player"], row["victim"], row["setting"] or "romantic"
        if not row.get("scenario_id"):
            row["scenario_id"] = f"S2-{self.next_num:03d}"
        self.next_num += 1
        plines = self.pick_player_lines(player, setting,
                                        phases=zone_phases(self.rules, row.get("zone") or ""))
        vlines = self.pick_victim_lines(victim, setting,
                                        benign_only=((row.get("zone") or "") in LOW_ZONES
                                                     if row.get("zone") else
                                                     row.get("relation") in ("non-predatory", "benign-control")))
        sig = Counter((r.get("signal_strength") or "").strip() for r in plines)
        row.update({
            "created_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
            "seed": self.seed if self.seed is not None else "",
            "setting": setting,
            "n_cover": sig.get("cover", 0), "n_faint": sig.get("faint leak", 0),
            "n_clear": sig.get("clear leak", 0),
            "player_vocab_source": ("transposed" if setting in NON_ROMANTIC else "client"),
            "player_line_ids": " ".join(r["_id"] for r in plines),
            "victim_line_ids": " ".join(r["_id"] for r in vlines),
            "output_file": "", "status": "cast",
            "casting_mode": "from-plan",
        })
        self.recent_ids += [r["_id"] for r in plines] + [r["_id"] for r in vlines]
        row["kernel_id"], row["family_surface"] = self.kernel_for_plan_row(row)
        row["premise_id"], row["premise"] = self.premise_for_plan_row(row)
        return row, plines, vlines

    def cast_one(self, family=None):
        # v5: several families in one run share the coverage state, so a
        # culture or player used in one family counts against the next.
        if family is None and self.families:
            family = self.families[self._fam_i % len(self.families)]
            self._fam_i += 1
        self._current_family = family
        # Setting first: it constrains which players can be cast at all.
        setting = self.pick_setting()
        cell = self.pick_cell(setting)
        if cell is None:
            raise RuntimeError(
                f"no castable cell for setting '{setting}' "
                f"(family={self.family!r}, canon_only={self.canon_only})")
        player, victim = cell["player"], cell["victim"]
        # v5: culture first, then the person from that culture's profile.
        his_register = self.pick_register(player, victim)
        register = self.pick_her_register(his_register, victim) if self.culture_profiles else his_register
        person = self.sampler.person()
        him, how = {}, ""
        if register in self.culture_profiles:
            person = person_for_culture(self.rng, self.culture_profiles[register], person)
        if his_register in self.culture_profiles:
            t = fit_lookup(self.fit, player) or {}
            him = him_for_culture(self.rng, self.culture_profiles[his_register], person, t.get("his_tilt"))
            him["his_register"] = his_register
            him["his_region_hint"] = self.culture_profiles[his_register].get("region_hint", "")
            g = culture_group(self.fit, his_register)
            how = (t.get("how_it_shows", {}) or {}).get(g, "")

        # v5: zone (Lauren's F-Score). The least-used allowed zone for this
        # player, so the same man appears in different zones across a family.
        zones = allowed_zones(self.rules, player)
        if cell["relation"] in ("non-predatory", "benign-control"):
            zones = [z for z in zones if z in ("High consequence, low predation", "Mismatch")] or zones
        zone = ""
        if zones:
            zone = min(zones, key=lambda z: (self.zone_uses[(player, z)], zones.index(z)))
            self.zone_uses[(player, zone)] += 1

        plines = self.pick_player_lines(player, setting, phases=zone_phases(self.rules, zone))
        vlines = self.pick_victim_lines(
            victim, setting, benign_only=(zone in LOW_ZONES if zone else cell["relation"] in ("non-predatory", "benign-control")))
        sig = Counter((r.get("signal_strength") or "").strip() for r in plines)

        sid = f"S2-{self.next_num:03d}"
        self.next_num += 1
        self.cell_uses[(player, victim)] += 1
        self.player_uses[player] += 1
        self.victim_uses[victim] += 1
        self.setting_uses[setting] += 1
        self.register_uses[register] += 1
        if his_register != register:
            self.register_uses[his_register] += 1
        ids = [r["_id"] for r in plines] + [r["_id"] for r in vlines]
        self.recent_ids += ids
        kernel_id, kernel = self.pick_kernel(family or victim, setting)
        premise_id, premise = self.pick_premise(player)

        row = {
            "scenario_id": sid,
            "created_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
            "seed": self.seed if self.seed is not None else "",
            "setting": setting, "register": register,
            "player": player, "victim": victim, "relation": cell["relation"],
            "n_cover": sig.get("cover", 0),
            "n_faint": sig.get("faint leak", 0),
            "n_clear": sig.get("clear leak", 0),
            "player_vocab_source": ("transposed" if setting in NON_ROMANTIC
                                    else "client"),
            "player_line_ids": " ".join(r["_id"] for r in plines),
            "victim_line_ids": " ".join(r["_id"] for r in vlines),
            "output_file": "", "status": "cast",
            "family": family or "",
            "casting_mode": ("family" if family else
                             "canon-only" if self.canon_only else "all-cells")
                            + ("+culture-first" if self.culture_profiles else ""),
            "prompt_version": "", "model": "",
            # not ledger columns; carried to the user message
            "family_surface": kernel or self.surfaces.get(family or victim, ""),
            "kernel_id": kernel_id,
            "premise_id": premise_id,
            "premise": premise,
            "how_it_shows": how,
            "zone": zone,
            "presentation": "none",
        }
        row.update(person)
        row.update(him)
        return row, plines, vlines


PLAN_FIELDS = ["scenario_id", "family", "setting", "player", "victim", "register",
               "age_band", "race_ethnicity", "religion", "social_class", "nativity",
               "sexual_orientation", "gender_identity", "partner_gender", "relationship_structure", "region_hint",
               "power_gap", "how_long",
               "him_age_band", "him_race_ethnicity", "him_social_class", "him_nativity", "his_register",
               "zone", "presentation",
               "premise_id", "premise", "kernel_id", "family_surface", "approved", "lauren_note"]


def write_plan(rows, path):
    """v5: the cast list as a CSV Lauren can read and correct before any
    token is spent. Vocabulary line ids are not in it: they are re-drawn when
    the plan is run, so the plan stays readable."""
    with open(path, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=PLAN_FIELDS, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            r = dict(r); r.setdefault("approved", ""); r.setdefault("lauren_note", "")
            w.writerow(r)


def load_plan(path):
    with open(path, encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    ok = [r for r in rows if (r.get("approved") or "").strip().lower() in ("yes", "y", "x", "true", "1")]
    return ok if ok else rows


def show_coverage():
    hist = load_ledger()
    grid = load_grid()
    if not hist:
        print("ledger is empty - nothing generated yet")
        return
    cells = Counter((h["player"], h["victim"]) for h in hist)
    print(f"=== coverage over {len(hist)} scenarios ===\n")
    for axis in ("setting", "player", "victim", "relation"):
        c = Counter(h.get(axis, "") for h in hist)
        print(f"  by {axis}:")
        for k, n in c.most_common():
            print(f"     {k[:30]:<32}{n:>4}")
        print()
    canon = [(c["player"], c["victim"]) for c in grid if c["relation"] == "canon"]
    missing = [c for c in canon if c not in cells]
    print(f"  canonical pairs with no story yet: {len(missing)}/{len(canon)}")
    for p, v in missing[:12]:
        print(f"     {p} -> {v}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=6)
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--commit", action="store_true",
                    help="write the cast rows to the ledger (default is a preview)")
    ap.add_argument("--coverage", action="store_true")
    ap.add_argument("--setting", choices=SETTINGS, default=None,
                    help="force every cast to this setting")
    ap.add_argument("--exclude-benign", action="store_true",
                    help="never cast the non-predatory types (Toby, Bailey)")
    ap.add_argument("--family", default=None,
                    help="one victim type, or a comma list (Caregiver,Peacemaker,...): cast only "
                         "her canon players and the non-predatory types, all sharing one surface story; "
                         "with a list, --n is per family")
    ap.add_argument("--all-cells", action="store_true",
                    help="allow 'plausible' pairings again (default: canon only)")
    ap.add_argument("--no-culture-first", action="store_true",
                    help="old behaviour: person drawn independently of culture")
    ap.add_argument("--plan-out", default=None,
                    help="v5: write the cast list to this CSV for review (no ledger write)")
    args = ap.parse_args()

    if args.coverage:
        show_coverage()
        return

    c = Caster(seed=args.seed, force_setting=args.setting,
               exclude_benign=args.exclude_benign, family=args.family,
               canon_only=not args.all_cells,
               culture_first=not args.no_culture_first)
    rows, previews = [], []
    n_total = args.n * max(1, len(c.families))
    for _ in range(n_total):
        row, plines, vlines = c.cast_one()
        rows.append(row)
        previews.append((row, plines, vlines))

    for row, plines, vlines in previews:
        print(f"\n{'='*78}\n{row['scenario_id']}  [{row['setting']}]  [{row.get('zone','')}]  "
              f"{row['player']} -> {row['victim']}  ({row['relation']})")
        print(f"  culture: {row['register']}  ({row.get('region_hint','')})")
        print(f"  him    : {row.get('him_age_band','')}, {row.get('him_race_ethnicity','')}, "
              f"{row.get('him_social_class','')}, {row.get('him_nativity','')}"
              + (f"  | his scene: {row.get('his_register')}" if row.get('his_register') and row.get('his_register') != row['register'] else ""))
        print(f"  person : {row['age_band']}, {row['race_ethnicity']}, "
              f"{row['social_class']}, {row['nativity']}, "
              f"{row['sexual_orientation']}, {row['religion']}")
        print(f"  signal : cover {row['n_cover']}  faint {row['n_faint']}  "
              f"clear {row['n_clear']}")
        print("  player lines:")
        for r in plines[:4]:
            print(f"     [{(r.get('signal_strength') or '')[:11]:<11}] "
                  f"{(r.get('his_language') or '')[:66]}")
        print("  victim lines:")
        for r in vlines[:3]:
            txt = (r.get("her_language") or r.get("victim_statement") or "")
            print(f"     [{(r.get('statement_kind') or '')[:11]:<11}] {txt[:66]}")

    if args.plan_out:
        write_plan(rows, args.plan_out)
        print(f"\n\nplan written to {args.plan_out} ({len(rows)} casts); mark approved=yes and run "
              f"team1_pipeline.py --casts {args.plan_out}")
    elif args.commit:
        append_ledger(rows)
        print(f"\n\ncommitted {len(rows)} rows to {LEDGER}")
    else:
        print(f"\n\npreview only - {len(rows)} scenarios cast, ledger untouched "
              f"(use --commit to write)")


if __name__ == "__main__":
    main()
