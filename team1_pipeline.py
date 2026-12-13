"""FIA Scenario Generation Pipeline - combination-driven.

Scenarios are no longer seeded by a late-stage source story. Each run asks
tools/cast_scenario.py for a cast - player type, victim type, setting,
cultural register, a demographically sampled person, and the specific
vocabulary lines to use - generates from that, and writes the cast to the
ledger alongside the output filename.

The old flow (source_stories.csv -> classifier -> profile -> generator) has
been removed. The classifier is gone, because with no source story there is
nothing to classify: demographics, setting and register are now sampled
rather than inferred.
"""

import argparse
import csv
import os
import re
import json
import sys
import time
import datetime
from pathlib import Path
from collections import Counter

# Optional at import time so --dry-run (cast + prompt assembly, no API calls)
# runs with nothing installed. Both are required to actually generate.
try:
    from dotenv import load_dotenv
except ImportError:                                   # pragma: no cover
    def load_dotenv(*_a, **_k):
        return False
try:
    from openai import OpenAI
except ImportError:                                   # pragma: no cover
    OpenAI = None

csv.field_size_limit(10_000_000)

# ============================================================
# CONFIGURATION & SETUP
# ============================================================
HERE = Path(__file__).parent
load_dotenv(HERE / ".env")


def read_csv(path):
    """Minimal stand-in for pandas.read_csv: returns a list of dicts."""
    with open(path, encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))

sys.path.insert(0, str(HERE / "tools"))
from cast_scenario import Caster, append_ledger  # noqa: E402

# File Paths
CSV_PATH = HERE / "snippets.csv"
PROMPT_VERSION = "v5"
PROMPT_PATH = HERE / f"FIA_Construction_Prompt_{PROMPT_VERSION}.md"
METAPHORS_PATH = HERE / "2_FIA_Primary_Metaphors_LAKOFF_27Nov2026_v3.csv"
PRINCIPLES_PATH = HERE / "5_FIA_Victim_Type_Principles_26Nov2026.csv"   # her voice, strengths, blind spots (mostly draft)
TYPE_RULES_PATH = HERE / "tools" / "type_rules.json"   # allowed traits + trauma per type
FIA_TAGS_PATH = HERE / "tools" / "fia_tags.json"       # Notion red flags, abuse moves, power imbalances
N_COMMUNITY_ROWS = 12   # 6 Dec: was 30; the prompt asks for 2-3 markers, and a long list pushed the model to cram in jargon

# Output Directories
OUTPUTS_DIR = HERE / "outputs"
PROFILES_DIR = HERE / "profiles"
OUTPUTS_DIR.mkdir(exist_ok=True)
PROFILES_DIR.mkdir(exist_ok=True) 

# API Configuration
OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY")
# (OPENAI_CLASSIFIER_MODEL is gone with the classifier stage.)
# `or` not a get() default: an empty value in .env must fall back, not override.
GENERATOR_MODEL = os.environ.get("OPENAI_GENERATOR_MODEL") or "gpt-5.4-mini-2026-03-17"
if os.environ.get("FIA_BACKEND") == "claude":      # recorded in each output as "model"
    GENERATOR_MODEL = "claude-code:" + (os.environ.get("FIA_CLAUDE_MODEL") or "opus")

# Built lazily so --dry-run (cast + prompt assembly, no API calls) works
# without a key. Anything that actually calls the API goes through
# require_client() and fails loudly there instead.
client = (OpenAI(api_key=OPENAI_API_KEY)
          if (OPENAI_API_KEY and OpenAI is not None) else None)


def require_client():
    if OpenAI is None:
        raise EnvironmentError(
            "the 'openai' package is not installed - pip install -r requirements.txt")
    if client is None:
        raise EnvironmentError(
            "OPENAI_API_KEY not found in environment or .env file.")
    return client

# Generation Constraints
WORD_COUNT_MIN = 280
WORD_COUNT_MAX = 380      # 11 Dec: story first; the prompts ask for 300-360, a top-up may reach 380
WORD_COUNT_RETRIES = 0    # 6 Dec: length is handled in the validation loop, which now shows the model its own draft
SNIPPETS_MIN = 12         # 11 Dec: was 17. Tag only real signals; the story is not padded to fill a table
SNIPPETS_MAX = 24
VALIDATION_RETRIES = 2    # v5: a scenario that fails the hard checks is regenerated with the failure list, then dropped
GENERATION_TEMPERATURE = 0.7   # dropped automatically if the model refuses it

# ============================================================
# CONTROLLED VOCABULARIES 
# ============================================================
LEGAL_KINDS = {
    "Behavioral Red Flag", "Internal Red Flag",
    "Cultural/Demographic Information", "Power Information", "Loaded Language"
}
LEGAL_NEEDS = {
    "Connection", "Fairness", "Morality", "Reality",
    "Worth", "Autonomy", "Agency", "Safety", "Not Found"
}
LEGAL_TRAUMAS = {
    "Coercive Control", "Gaslighting (DARVO)", "Humiliation",
    "Betrayal / Exploitation", "Emotional Neglect", "Moral Injury",
    "Narcissistic Grandiosity", "Obsessive Attachment / Enmeshment",
    "Psychopathy / Terror", "Not Found"
}

def load_json(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)

_TR_ALL = load_json(TYPE_RULES_PATH) if TYPE_RULES_PATH.exists() else {}
TYPE_RULES = _TR_ALL.get("types", {})
ZONES = _TR_ALL.get("zones", {})
EARLY_DANGER_MOVES = set(json.loads((HERE / "tools" / "fia_tags.json").read_text(encoding="utf-8")).get("early_danger_moves", []))
SNARE_MOVES = (load_json(FIA_TAGS_PATH) or {}).get("snare_moves", [])
LOW_PREDATION_ZONES = ("High consequence, low predation", "Mismatch")


NO_PLAYER_ZONES = ("Mismatch",)
NO_PLAYER_LABEL = "No player (Mismatch)"


def no_player(cast):
    """Lauren, 6 Dec: in a Mismatch there is no player. Players play a game;
    a Mismatch is a man who is simply not that into her. The cast still keeps a
    type internally (it shaped who he is), but the model is not told it, gets
    none of the type's vocabulary, and the answer key says no player."""
    return ((cast or {}).get("zone") or "").strip() in NO_PLAYER_ZONES


NO_PLAYER_BLOCK = """There is NO PLAYER in this post. The person she is seeing is not running any
game and is not one of FIA's player types. They are simply less into her than she is
into them, or they want different things. They can be warm one week and distant the
next, busy, vague about the future, slow to text. What makes this a Mismatch and not a
player: they are honest about where she stands, they lower her hopes instead of
raising them, and they never use her hope, her guilt or her need to keep her. Her hurt
comes from the gap between what she wants and what they give. Wherever these
instructions say "the player", read "the person she is seeing"."""


def low_predation(cast):
    """Lauren, 4 Dec: what matters is whether he is working her, and that is
    the zone, not the man's type. A post in a low-predation zone can carry a
    serious cost (like life with a partner who is depressed or has bipolar
    disorder) but no predation or grooming. Old plans without a zone fall
    back on the casting-grid label."""
    zone = ((cast or {}).get("zone") or "").strip()
    if zone:
        return zone in LOW_PREDATION_ZONES
    return (cast or {}).get("relation") in ("non-predatory", "benign-control")
PRESENTATIONS = _TR_ALL.get("presentations", {})
FIA_TAGS = load_json(FIA_TAGS_PATH) if FIA_TAGS_PATH.exists() else {}
LEGAL_RED_FLAGS = set(FIA_TAGS.get("red_flags", []))
LEGAL_ABUSE_MOVES = set(FIA_TAGS.get("abuse_moves", []))
LEGAL_POWER = set(FIA_TAGS.get("power_imbalances", []))


def type_rule(player_type):
    """type_rules.json entry for a player, matched case-insensitively
    (the casting grid says 'Pity-Party Parker', the sheet 'Pity-party Parker')."""
    want = player_type.lower().strip()
    for k, v in TYPE_RULES.items():
        if k.lower().strip() == want:
            return v
    return None


def load_metaphors(player_type):
    """v5: the type's canon metaphors from the Primary Metaphors file. The file
    was listed as an input since v3 but never read (Lauren found the same gap
    on 4 Nov). Names and one-line descriptions only; the model is told they
    describe how the player thinks, not lines to use."""
    if not METAPHORS_PATH.exists():
        return []
    want = player_type.lower().strip()
    out = []
    for r in read_csv(METAPHORS_PATH):
        if (r.get("row_type") == "player"
                and (r.get("nickname_or_victim_type") or "").lower().strip() == want):
            out.append({"metaphor": r.get("canon_metaphor", ""),
                        "lakoff": r.get("Proposed Name (Lakoff form)", ""),
                        "description": (r.get("Pattern Description") or "")[:300]})
    return out


def load_victim_principles(victim_type):
    """v5: the Victim Type Principles (26 Nov) for her type: voice principles,
    strengths and blind spots as short statements. Most rows are still marked
    draft; the status is passed through so a reviewer can see it. Lauren's 30
    Nov complaint about the reference set was that the women's voices were not
    written from these."""
    if not PRINCIPLES_PATH.exists():
        return {}
    want = victim_type.lower().strip()
    out = {"voice principle": [], "strength": [], "blind spot": []}
    for r in read_csv(PRINCIPLES_PATH):
        if (r.get("type") or "").lower().strip() == want and r.get("kind") in out:
            out[r["kind"]].append(r.get("statement", "").strip())
    return out


def log(stage, msg):
    print(f"[{stage.upper()}] {msg}")

def word_count(text: str) -> int:
    return len(re.findall(r'\b\w+\b', text))

# ============================================================
# SCHEMAS
# ============================================================
# Schema for the Generator. (The Stage 1 classifier schema is gone: its four
# outputs - demographics, geographic setting, cultural context and ideological
# register - now come from the sampler instead of from an LLM reading a story.)
GENERATOR_SCHEMA = {
    "type": "object",
    "properties": {
        "scenario_id": {"type": "string"},
        "player_type": {"type": "string"},
        "architecture_name": {"type": "string"},
        "culture": {"type": "string"},
        "demographics": {"type": "string"},
        "geographic_setting": {"type": "string", "description": "Where the scenario is set: city or region and environment type"},
        "core_behaviors": {"type": "array", "items": {"type": "string"}},
        "satellite_signals": {"type": "string", "description": "Satellite signals observed in the scenario"},
        "dismissible_red_flags": {"type": "string", "description": "Why each red flag is dismissible to the narrator"},
        "scenario": {
            "type": "string",
            "description": "The 280-340 word first-person narrative."
        },
        "snippets": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "quote": {"type": "string"},
                    "kind_of_signal": {"type": "array", "items": {"type": "string"}, "description": "Signal types from: Behavioral Red Flag, Internal Red Flag, Cultural/Demographic Information, Power Information, Loaded Language"},
                    "unes_traits": {"type": "array", "items": {"type": "string"}},
                    "unmet_need": {"type": "array", "items": {"type": "string"}},
                    "possible_trauma": {"type": "array", "items": {"type": "string"}},
                    "red_flags": {"type": "array", "items": {"type": "string"}, "description": "0-2 exact names from FIA's red flag list, only on the player's behaviour or words"},
                    "abuse_moves": {"type": "array", "items": {"type": "string"}, "description": "0-2 exact names from FIA's abuse technique list, only on the player's behaviour or words"},
                    "power_imbalances": {"type": "array", "items": {"type": "string"}, "description": "0-2 exact names from FIA's power imbalance list"},
                    "cultural_source": {"type": "string", "description": "for a cultural snippet: the community vocabulary entry it comes from, or 'none'"},
                    "reasoning": {"type": "string"}
                },
                "required": ["quote", "kind_of_signal", "unes_traits", "unmet_need", "possible_trauma", "red_flags", "abuse_moves", "power_imbalances", "cultural_source", "reasoning"]
            }
        }
    },
    "required": ["scenario_id", "player_type", "architecture_name", "culture", "demographics", "geographic_setting", "core_behaviors", "satellite_signals", "dismissible_red_flags", "scenario", "snippets"]
}

# ============================================================
# CORE PIPELINE FUNCTIONS
# ============================================================

def build_linguistic_profile(cast, player_lines, victim_lines, community_df):
    """Assemble the profile for one cast.

    Unlike the old version this receives the EXACT vocabulary rows the caster
    selected, rather than re-querying the whole CSV. That is the fix for the
    measured repetition: previously every scenario for a given player type got
    all 96-180 of its lines in identical csv order, so the model kept reaching
    for the same ones (dedup_check found 847 shared phrases across 162
    outputs, with single vocabulary lines recurring in 8+ files).
    """
    scenario_id = cast["scenario_id"]
    register = cast["register"]

    import random

    def community_for(culture, n):
        rows = [r for r in community_df if (r.get("culture") or "").strip() == culture]
        if len(rows) > n:
            rows = random.sample(rows, n)
        # v5: send what the writer needs (the phrase, its type, what it means),
        # not the status and notes columns
        return [{"snippet": r.get("snippet", ""), "type": r.get("type", ""),
                 "translation": r.get("translation", "")} for r in rows]

    his_register = cast.get("his_register") or register
    community_snippets = community_for(register, N_COMMUNITY_ROWS)
    # v5: his scene is not hers. Manosphere lines are his; she is the woman
    # he is talking to, from her own community.
    his_community = community_for(his_register, N_COMMUNITY_ROWS) if his_register != register else []

    def field(row, *names):
        for n in names:
            v = row.get(n)
            if v is not None and str(v).strip() and str(v) != "nan":
                return str(v).strip()
        return ""

    metaphors, seen = [], set()
    for row in player_lines:
        m = field(row, "canon_metaphor", "primary_metaphor", "source_pattern")
        if m and m not in seen and not m.startswith(("NO FIT", "baseline")):
            seen.add(m)
            metaphors.append(m)

    profile = {
        "scenario_metadata": {
            "scenario_id": scenario_id,
            "setting": cast["setting"],
            "target_register": register,
            "player_type": NO_PLAYER_LABEL if no_player(cast) else cast["player"],
            "victim_type": cast["victim"],
            "pairing": cast.get("relation", ""),
            "vocabulary_source": cast["player_vocab_source"],
        },
        "primary_metaphors": metaphors,
        "player_canon_metaphors": [] if no_player(cast) else load_metaphors(cast["player"]),
        "victim_voice_principles": load_victim_principles(cast["victim"]),
        "manipulation_vocabulary": [
            {
                # Named to match the construction prompt, which refers to this
                # field as `tell_mechanism`, and the vocabulary CSV column.
                "tell_mechanism": field(r, "tell_mechanism") or "Unknown",
                "his_language": field(r, "his_language"),
                "her_experience": field(r, "her_experience"),
                "expert_notices": field(r, "what_expert_notices"),
                "signal_strength": field(r, "signal_strength"),
                "phase": field(r, "phase"),
            }
            for r in player_lines if field(r, "his_language") and not no_player(cast)
        ],
        "victim_voice": [
            {
                "her_language": field(r, "her_language", "victim_statement"),
                "statement_kind": field(r, "statement_kind") or "voice sample",
                "metaphor": field(r, "canon_metaphor"),
                "expert_notices": field(r, "what_expert_notices"),
            }
            for r in victim_lines if field(r, "her_language", "victim_statement")
        ],
        "community_vocabulary": community_snippets,
        "his_community_vocabulary": his_community,
    }

    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    clean_type = cast["player"].replace(" ", "")
    profile_path = PROFILES_DIR / f"profile_{scenario_id}_{clean_type}_{ts}.json"
    with open(profile_path, "w", encoding="utf-8") as f:
        json.dump(profile, f, indent=2, ensure_ascii=False)

    return profile, profile_path

# The Players CSV column headings do not all match the trait table in the
# construction prompt. Mapped here rather than edited in the client's file.
#   "Goal Persistance"    -> the prompt (v3 and v4) spells it Persistence
#   "Empathy (Affective)" -> split on "(" already yields "Empathy"; listed for
#                            clarity because the prompt's table says "Empathy"
# Openness and Perseverance appear in the prompt's table but have no column in
# the CSV, so they can never be drawn as a pole. One for Lauren.
CANONICAL_TRAIT = {
    "Goal Persistance": "Goal Persistence",
}


def get_allowed_traits(player_type, rows):
    """v5: the six tags the player may carry: the sheet's three High Traits
    and three Low Traits (tools/type_rules.json). Falls back to the old
    7-or-more / 3-or-less poles if the type is missing from the rules file,
    and says so, because that rule allows 14 to 28 traits per type."""
    rule = type_rule(player_type)
    if rule and rule.get("allowed_traits"):
        return list(rule["allowed_traits"])
    log("traits", f"{player_type}: not in type_rules.json, falling back to score poles")
    return get_pathological_poles(player_type, rows)


def get_pathological_poles(player_type, rows):
    want = player_type.lower().strip()
    row = next((r for r in rows
                if (r.get("Player Type") or "").lower().strip() == want), None)
    if row is None:
        return []

    poles = []
    for col in row.keys():
        if col and '(' in col and '10' in col and '0' in col:
            val = str(row[col])
            nums = re.findall(r'\d+', val)
            if not nums: continue
            avg_val = sum(int(n) for n in nums) / len(nums)
            
            trait_name = col.split('(')[0].strip()
            # The construction prompt requires tags in `TraitName-high` /
            # `TraitName-low` form and (v4) requires every trait tagged on the
            # player to be one of these poles. Emit the exact tag rather than
            # "Accountability: High", so there is no translation step to get
            # wrong. CANONICAL_TRAIT fixes the source CSV's spellings, which
            # do not all match the prompt's trait table.
            trait_name = CANONICAL_TRAIT.get(trait_name, trait_name)
            if avg_val >= 7:
                poles.append(f"{trait_name}-high")
            elif avg_val <= 3:
                poles.append(f"{trait_name}-low")
    return poles

SETTING_FRAME = {
    "romantic": "an early-stage romantic relationship",
    "workplace": "a working relationship - a manager, a senior colleague or a peer",
    "friendship": "a relatively new friendship",
}


def build_user_message(cast, linguistic_profile_json, allowed_traits, profile_has_her_vocab=True,
                       include_tag_lists=True):
    """include_tag_lists=False: the message for the story-only call (step 3a)."""
    if no_player(cast):
        allowed_traits = []
    traits_str = ("\n".join(f"- {p}" for p in allowed_traits) if allowed_traits
                  else "- any trait tag that fits the person she is seeing, with -high or -low (there is no player type here)")
    benign = low_predation(cast)
    rule = {} if no_player(cast) else (type_rule(cast["player"]) or {})
    trauma = rule.get("trauma", [])
    trauma_str = ("\n".join(f"- {t}" for t in trauma) if trauma
                  else "- none: this post is low-predation, possible_trauma is [\"Not Found\"] throughout")

    person = ", ".join(filter(None, [
        cast.get("age_band"), cast.get("race_ethnicity"),
        cast.get("social_class"), cast.get("nativity"),
        cast.get("sexual_orientation"), cast.get("gender_identity"),
        cast.get("religion"), cast.get("relationship_structure"),
    ]))
    region = cast.get("region_hint") or ""
    surface = cast.get("family_surface") or ""
    him = ", ".join(filter(None, [cast.get("him_age_band"), cast.get("him_race_ethnicity"),
                                  cast.get("him_social_class"), cast.get("him_nativity")]))
    his_register = cast.get("his_register") or cast.get("register") or ""
    his_line = ""
    if his_register and his_register != cast.get("register"):
        his_line = (f"The player's own community is different from hers: {his_register}"
                    + (f" (typical places: {cast.get('his_region_hint')})" if cast.get("his_region_hint") else "")
                    + ". The player's words and references come from `his_community_vocabulary`; hers come from "
                      "`community_vocabulary`. She does not talk the way the player's scene talks. How the two "
                      "communities meet is part of the story. Never name the player's scene in the post: it shows "
                      "only in the player's phrases and actions, so someone who knows it would recognise it and an "
                      "ordinary reader sees someone with strong opinions.")
    # 4 Dec: the per-group "how it shows" lines carried one community's details
    # (kugel, the commodore's dinner) into others and the type's worst move
    # into low-predation zones. Not used; his community vocabulary does this.
    how = ""
    who_block = ""
    if (cast.get("power_gap") or "").strip():
        who_block += ("\nThere is a LARGE POWER GAP between them: " + cast["power_gap"].strip() + ". "
                      "It shows through their ages, jobs and backgrounds in the opening line and through "
                      "what happens: what she can and cannot do, what she risks, who others side with. "
                      "Never state it as a fact or a list (whose name is on the house, who earns more, "
                      "who holds the papers); she would not write that. In the Danger Zone the player's first "
                      "small move lands where the gap gives them leverage. In a Snare the setup works "
                      "through the gap: help with money, papers or work, a world she can only enter "
                      "through the player; on the surface it reads as generosity. In High consequence or "
                      "Mismatch it still costs her, but the player does not use it against her. "
                      "Tag it in power_imbalances with an exact FIA name.\n")
    if (cast.get("partner_gender") or "").strip().lower() == "woman":
        who_block += ("\nThe player in this post is a WOMAN: she and the poster are a lesbian couple. "
                      "Write the player as a woman (she, her). The player's type works the same way in a woman.\n")
    if (cast.get("gender_identity") or "").strip().lower() == "transgender":
        who_block += ("\nThe poster is a trans woman. That is part of her life and can show in a detail, "
                      "the way her age or her job does. It is not what the post is about, and it is not "
                      "the player's lever unless the type and the zone make it one.\n")

    if benign:
        # v5: Lauren, 4 Dec. There is no "benign control". A low-predation post
        # can have serious consequences and be very hard to live with, as with
        # a partner who is depressed or has bipolar disorder; what is absent
        # is predation or grooming.
        nature = f"""The other person is {'the person she is seeing (no player type)' if no_player(cast) else 'a ' + cast['player']}. Her own type is
{cast['victim']}.

In this post the player is NOT working her: no predation, no grooming, nothing
the player gains at her expense. That does not make it light. What the player does can cost her
a great deal and be very hard to live with, the way life with a partner who
is depressed or has bipolar disorder can be: a forgotten commitment she had
to cover, money lost to an impulse, a blunt remark that turned her family
against her, a pattern that wears her down. Let the cost be real. What is
missing is the move: the player does not turn it back on her, does not use it to gain
ground, and does not make her the problem. The player may put it right, or plainly be
unable to. She is upset or worn out, and she has a real question at the end."""
    else:
        nature = f"""The other person is {'the person she is seeing (no player type)' if no_player(cast) else 'a ' + cast['player']}. Her own type is
{cast['victim']}.

Her type is not a label to state. It shows only in what she notices, what she
excuses, and which of her strengths is being used against her."""

    surface_block = ""
    premise = (cast.get("premise") or "").strip()
    if premise:
        # 11 Dec evening: each post grows from one premise for its player type
        # (tools/premises.csv), in which his first small sign shows by itself.
        surface_block = f"""
============================================================
THE PREMISE (this post's situation{', ' + cast['premise_id'].strip() if (cast.get('premise_id') or '').strip() else ''})
============================================================
{premise}

The whole post grows from this one situation. The player shows only the first,
smallest sign of his type, the kind that has a kind reading.
"""
    elif surface and (cast.get("kernel_id") or "").strip():
        # 11 Dec: each post has its own story kernel (tools/story_kernels.csv).
        surface_block = f"""
============================================================
THE STORY KERNEL (this post's own situation, {cast['kernel_id'].strip()})
============================================================
{surface}

This describes only the situation; what the player does in it is decided by
THE ZONE below, and the player's type shows in how the player behaves inside it.
Other posts in this family use other situations of the same kind.
"""
    elif surface:
        surface_block = f"""
============================================================
THE SURFACE STORY (shared by every scenario in this family)
============================================================
{surface}

Write this story. It describes only the situation; what the player does in it
is decided by THE ZONE below, and the player's type shows in how the player
behaves inside it, not in a different kind of event. Scenarios in one family should sound alike
on the surface and differ in the details an expert would notice.
"""

    zone = (cast.get("zone") or "").strip()
    zone_block = ""
    z = ZONES.get(zone) if zone else None
    if z:
        snare_line = ""
        if SNARE_MOVES and (z.get("snare_only") or z.get("needs_non_snare_move")):
            which = "The only abuse_moves allowed here are" if z.get("snare_only") else "These are snare moves and do not count as the abuse this zone needs"
            snare_line = f"{which}: {', '.join(SNARE_MOVES)}.\n"
        zone_block = f"""
============================================================
THE ZONE: {zone}
============================================================
{z['meaning']}
The post must: {z['post_must']}
The post must not: {z['post_must_not']}
If a reader were asked what this relationship looks like in a year, the right answer is: {z['prediction']}.
Write the week so that answer is the true one, without ever saying it.
{snare_line}"""
    pres = (cast.get("presentation") or "none").strip()
    pres_block = ""
    if pres and pres != "none" and PRESENTATIONS.get(pres):
        pres_block = f"""
============================================================
THE PLAYER'S PRESENTATION
============================================================
{PRESENTATIONS[pres]}
"""

    tag_lists = ""
    if include_tag_lists and LEGAL_RED_FLAGS and LEGAL_ABUSE_MOVES and LEGAL_POWER:
        tag_lists = f"""
============================================================
FIA TAG LISTS (exact names; anything else is rejected)
============================================================
red_flags ({len(LEGAL_RED_FLAGS)}):
{"; ".join(sorted(LEGAL_RED_FLAGS))}

abuse_moves ({len(LEGAL_ABUSE_MOVES)}):
{"; ".join(sorted(LEGAL_ABUSE_MOVES))}

power_imbalances ({len(LEGAL_POWER)}):
{"; ".join(sorted(LEGAL_POWER))}
"""

    return f"""
SCENARIO ID: {cast['scenario_id']}

============================================================
THE SITUATION
============================================================
Setting: {SETTING_FRAME.get(cast['setting'], cast['setting'])}

{nature}
{surface_block}{zone_block}{pres_block}
============================================================
WHO SHE IS
============================================================
{person}
Cultural register: {cast['register']}{(" (typical places: " + region + ")") if region else ""}
{("How long they have been together: " + cast["how_long"]) if cast.get("how_long") else ""}

{"There are no vocabulary rows for her community; write it from what you know of such women. " if not profile_has_her_vocab else ""}The person was drawn to fit the cultural register. Let the register shape how
she talks, where things happen, who is around her and what the player talks
about. A reader should be able to tell which community this post comes from.
Do not write a story ABOUT her demographics.

============================================================
WHO THE PLAYER IS
============================================================
{him if him else "choose to fit the cast and the register"}
{his_line}
{("How this type usually shows in the player's community: " + how) if how else ""}
{who_block}
The player's type is recognisable from what the player does, never from where
the player's family is from. Use the line above for the lever and the register
the player would use here, and give the player an ordinary job and standing
that fit the community.

============================================================
WHO THIS TYPE IS (FIA's description, in Lauren's words)
============================================================
{NO_PLAYER_BLOCK if no_player(cast) else (rule.get("plain_description", "") + chr(10) + "How to tell this type from the neighbours: " + rule.get("tell_apart", "") + ((chr(10) + "What this type mainly leaves her feeling: " + rule["effect_on_her"]) if rule.get("effect_on_her") else ""))}

============================================================
THE PLAYER'S ALLOWED TRAITS (the only unes_traits tags permitted on the player)
============================================================
{traits_str}

============================================================
THE PLAYER'S TRAUMA PATTERN (the only possible_trauma values permitted)
============================================================
{trauma_str}

============================================================
LINGUISTIC PROFILE
============================================================
{linguistic_profile_json}

Use `manipulation_vocabulary` and `player_canon_metaphors` to understand how
the player operates and thinks; `victim_voice_principles` (how a woman of her
type writes, what she is good at, what she misses) and `victim_voice` for how
she thinks and what she reaches for; and `community_vocabulary` for the words
and references of her community. These are a menu, not a checklist: use only the
two or three that fit what happens, explain any a stranger would not know by
what it is (never by what it says about class, status or the player), and leave the
rest out. Her voice principles decide her sentences:
two women of different types in the same situation must not sound alike.

SIGNAL DISCIPLINE. Each vocabulary line carries a signal_strength:
  - cover       : reads as completely ordinary. Most of the dialogue.
  - faint leak  : an expert notices. A couple of lines at most.
  - clear leak  : an expert names it at once; an untrained reader still finds it
                  sweet or normal. Rarely, and never more than one.

The story must read as an unremarkable account of an ordinary week. A reader
with no training should finish it without concluding anything is wrong. A
clinician should be able to name the pattern.

Use the vocabulary as source material, not as a script. Do not reproduce any
line, and do not reuse phrasing from the examples in the system prompt.
{tag_lists}"""


# Models from gpt-5.5 onward reject an explicit temperature and accept only
# their default. Rather than hard-coding either behaviour, try with the
# configured temperature once and remember if the model refuses it.
_SUPPORTS_TEMPERATURE = True


def create_completion(**kwargs):
    """chat.completions.create, dropping temperature if the model rejects it."""
    global _SUPPORTS_TEMPERATURE
    if os.environ.get("FIA_BACKEND") == "claude":   # Claude on Lauren's subscription, see claude_backend.py
        import claude_backend
        return claude_backend.complete(**kwargs)
    if not _SUPPORTS_TEMPERATURE:
        kwargs.pop("temperature", None)
    try:
        return require_client().chat.completions.create(**kwargs)
    except Exception as e:
        if "temperature" in str(e) and "temperature" in kwargs:
            _SUPPORTS_TEMPERATURE = False
            log("model", f"{kwargs.get('model')} does not accept an explicit "
                         f"temperature; using its default for this run")
            kwargs.pop("temperature", None)
            return require_client().chat.completions.create(**kwargs)
        raise


def generate_scenario(system_prompt: str, user_message: str):
    """Calls the model to generate the scenario and snippets via structured output."""
    response = create_completion(
        model=GENERATOR_MODEL,
        temperature=GENERATION_TEMPERATURE,
        max_completion_tokens=16384,   # reasoning models spend completion budget before emitting text
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_message}
        ],
        response_format={
            "type": "json_schema",
            "json_schema": {
                "name": "scenario_output",
                "schema": GENERATOR_SCHEMA,
                "strict": False
            }
        }
    )

    raw_json_str = response.choices[0].message.content
    result_dict = json.loads(raw_json_str)
    return result_dict, raw_json_str

def ask_json(system, user, temperature=GENERATION_TEMPERATURE):
    """One JSON-object call (story steps and readers). Retries once on bad JSON."""
    last = None
    for _ in range(2):
        r = create_completion(model=GENERATOR_MODEL, temperature=temperature,
                              max_completion_tokens=8000,   # reasoning models spend budget before the text
                              messages=[{"role": "system", "content": system},
                                        {"role": "user", "content": user}],
                              response_format={"type": "json_object"})
        try:
            return json.loads(r.choices[0].message.content or "")
        except json.JSONDecodeError as e:
            last = e
            log("model", "answer was not valid JSON, asking once more")
    raise last


def scenario_text_of(result: dict) -> str:
    """The narrative as a string, whatever shape the model returned.

    GENERATOR_SCHEMA declares `scenario` as a string and the prompt's Step 12
    now matches that. Models occasionally still nest it, so coerce rather than
    crash: a shape mismatch should cost a warning, not a whole batch.
    """
    s = result.get("scenario", "")
    if isinstance(s, dict):
        s = s.get("scenario_text") or s.get("scenario") or ""
    return s if isinstance(s, str) else str(s)


def flatten_nested_scenario(result: dict) -> dict:
    """If the model nested metadata under `scenario`, lift it to the top level."""
    s = result.get("scenario")
    if isinstance(s, dict):
        text = s.get("scenario_text") or s.get("scenario") or ""
        for k, v in s.items():
            if k not in ("scenario_text", "scenario") and k not in result:
                result[k] = v
        result["scenario"] = text
        log("normalize", "model nested the scenario object; flattened to schema shape")
    for snip in result.get("snippets", []) or []:
        if isinstance(snip, dict) and "quote" not in snip and "snippet_text" in snip:
            snip["quote"] = snip.pop("snippet_text")
    return result


def regenerate_until_in_range(result: dict, raw: str, system_prompt: str, user_msg: str):
    """Forces the word count into the 280-340 sweet spot."""
    scenario_text = scenario_text_of(result)
    current_wc = word_count(scenario_text)
    attempts = 0

    while (current_wc < WORD_COUNT_MIN or current_wc > WORD_COUNT_MAX) and attempts < WORD_COUNT_RETRIES:
        attempts += 1
        log("word-count", f"Attempt {attempts}: count is {current_wc}. Regenerating...")
        
        correction = f"\n\nCRITICAL FIX: Your previous scenario was {current_wc} words. You MUST write strictly between {WORD_COUNT_MIN} and {WORD_COUNT_MAX} words."
        
        try:
            response = create_completion(
                model=GENERATOR_MODEL,
                temperature=0.6,
                max_completion_tokens=16384,   # reasoning models spend completion budget before emitting text
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_msg + correction}
                ],
                response_format={
                    "type": "json_schema",
                    "json_schema": {
                        "name": "scenario_output",
                        "schema": GENERATOR_SCHEMA,
                        "strict": False
                    }
                }
            )
            
            raw = response.choices[0].message.content
            result = json.loads(raw)
            scenario_text = scenario_text_of(result)
            current_wc = word_count(scenario_text)
        except Exception as e:
            log("error", f"API or JSON decode failed on retry: {str(e)}")
            break

    if WORD_COUNT_MIN <= current_wc <= WORD_COUNT_MAX:
        log("word-count", f"SUCCESS! Word count settled at {current_wc}.")
    else:
        log("word-count", f"WARNING: Failed to hit word count target. Final count: {current_wc}.")

    return result, raw

def normalize_result(result: dict) -> dict:
    """Normalizes types in the generator output to ensure schema consistency."""
    # satellite_signals: if Claude returned a list, join to string
    ss = result.get('satellite_signals', '')
    if isinstance(ss, list):
        result['satellite_signals'] = '; '.join(str(s) for s in ss)
    
    # dismissible_red_flags: if Claude returned a list, join to string
    drf = result.get('dismissible_red_flags', '')
    if isinstance(drf, list):
        result['dismissible_red_flags'] = '; '.join(str(s) for s in drf)
    
    # kind_of_signal in snippets: if Claude returned a string, wrap in list
    for snip in result.get('snippets', []):
        kos = snip.get('kind_of_signal', [])
        if isinstance(kos, str):
            snip['kind_of_signal'] = [kos]
        # 6 Dec: the prompt lists needs as "Connection — empathy & mutual
        # understanding"; the model sometimes copies the whole line. Keep the
        # name before the dash. Same for any list field given as one string.
        for key in ('unmet_need', 'possible_trauma', 'unes_traits', 'red_flags', 'abuse_moves', 'power_imbalances'):
            v = snip.get(key)
            if isinstance(v, str):
                v = [x for x in re.split(r";\s*", v) if x.strip()]
            if isinstance(v, list):
                if key == 'unmet_need':
                    v = [re.split(r"\s+[—–-]\s+", str(x))[0].strip() for x in v]
                snip[key] = [str(x).strip() for x in v]
    
    return result


def validate(result: dict, cast: dict = None) -> list:
    """Hard checks. Anything returned here FAILS the scenario (v5).

    Lauren's standing rule (4 Nov, 29 Nov): a wrong tag fails at the gate and
    is regenerated, not shipped with a flag.
    """
    issues = []
    snippets = result.get('snippets', [])
    if not snippets:
        return ["CRITICAL: No snippets generated in output"]

    player = (cast or {}).get("player", result.get("player_type", ""))
    rule = {} if no_player(cast) else (type_rule(player) or {})
    allowed_traits = set(rule.get("allowed_traits", []))
    allowed_trauma = set(rule.get("trauma", []))
    benign = low_predation(cast) if cast else rule.get("benign", False)
    HIS = {"Behavioral Red Flag", "Loaded Language"}

    n_cp = 0
    n_brf = 0
    for i, snip in enumerate(snippets):
        sid = f"snippet[{i}]"
        signals = snip.get('kind_of_signal', [])
        if isinstance(signals, str):
            signals = [signals]
        if not signals or signals == ["Not Found"]:
            issues.append(f"{sid}: kind_of_signal is empty")
        for sig in signals:
            if sig not in LEGAL_KINDS:
                issues.append(f"{sid}: invalid kind_of_signal '{sig}'")
        about_player = any(k in HIS for k in signals)
        if any(k in ("Cultural/Demographic Information", "Power Information") for k in signals):
            n_cp += 1
        if "Behavioral Red Flag" in signals:
            n_brf += 1

        for n in snip.get('unmet_need', []):
            if n not in LEGAL_NEEDS:
                issues.append(f"{sid}: invalid unmet_need '{n}'")

        for t in snip.get('possible_trauma', []):
            if t not in LEGAL_TRAUMAS:
                issues.append(f"{sid}: invalid possible_trauma '{t}'")
            elif t != "Not Found":
                if benign:
                    issues.append(f"{sid}: possible_trauma '{t}' in a low-predation post")
                elif allowed_trauma and t not in allowed_trauma:
                    issues.append(f"{sid}: possible_trauma '{t}' is not {player}'s pattern "
                                  f"(allowed: {', '.join(sorted(allowed_trauma))})")

        traits = [t for t in snip.get('unes_traits', []) if t != "Not Found"]
        for trait in traits:
            if not (trait.endswith("-high") or trait.endswith("-low")):
                issues.append(f"{sid}: unes_trait '{trait}' missing -high/-low suffix")
            elif allowed_traits and trait not in allowed_traits:
                issues.append(f"{sid}: unes_trait '{trait}' is not one of {player}'s six "
                              f"(allowed: {', '.join(allowed_traits)})")
        if traits and not about_player:
            issues.append(f"{sid}: traits tagged on a snippet that is not about the player "
                          f"({', '.join(signals)})")

        # v5: Notion names, at most 2 each, only on the player's behaviour or words
        for field, legal in (("red_flags", LEGAL_RED_FLAGS), ("abuse_moves", LEGAL_ABUSE_MOVES),
                             ("power_imbalances", LEGAL_POWER)):
            vals = [v for v in (snip.get(field) or []) if v and v != "Not Found"]
            if len(vals) > 2:
                issues.append(f"{sid}: more than 2 {field}")
            for v in vals:
                if legal and v.strip() not in legal:
                    issues.append(f"{sid}: {field} '{v}' is not an exact FIA name")
            if field != "power_imbalances" and vals and not about_player:
                issues.append(f"{sid}: {field} on a snippet that is not about the player")
            if benign and field == "abuse_moves" and vals:
                issues.append(f"{sid}: abuse_moves in a low-predation post")

    if n_cp < 3:
        issues.append(f"only {n_cp} Cultural/Demographic or Power snippets (min 3)")
    if benign and not (cast or {}).get("zone") and n_brf > 3:
        issues.append(f"low-predation post has {n_brf} Behavioral Red Flags (max 3)")

    # v5: zone rules (Lauren's F-Score)
    zone = ((cast or {}).get("zone") or "").strip()
    z = ZONES.get(zone) if zone else None
    if z:
        n_moves = sum(1 for sn in snippets for v in (sn.get("abuse_moves") or []) if v and v != "Not Found")
        n_trauma = sum(1 for sn in snippets for v in (sn.get("possible_trauma") or []) if v and v != "Not Found")
        if n_moves < z.get("min_abuse_moves", 0):
            issues.append(f"{zone}: no abuse move tagged, but this zone requires at least {z['min_abuse_moves']}")
        if n_moves > z.get("max_abuse_moves", 99):
            issues.append(f"{zone}: {n_moves} abuse moves tagged (max {z['max_abuse_moves']} in this zone)")
        if not z.get("allow_trauma", True) and n_trauma:
            issues.append(f"{zone}: possible_trauma tagged {n_trauma} times; none allowed in this zone")
        if n_brf > z.get("max_brf", 99):
            issues.append(f"{zone}: {n_brf} Behavioral Red Flags (max {z['max_brf']} in this zone)")
        snare = set(SNARE_MOVES)
        if z.get("early_only"):
            late = sorted({v for sn in snippets for v in (sn.get("abuse_moves") or [])
                           if v and v != "Not Found" and v not in snare and v not in EARLY_DANGER_MOVES})
            if late:
                issues.append(f"{zone}: later-stage moves not allowed in this set: {', '.join(late)}")
        moves = [v for sn in snippets for v in (sn.get("abuse_moves") or []) if v and v != "Not Found"]
        if z.get("snare_only"):
            for v in moves:
                if v not in snare:
                    issues.append(f"{zone}: '{v}' is already abuse, not a snare move; this post belongs in the Danger Zone or the move must go")
            # 6 Dec: no ban on possible_trauma here. possible_trauma is what the
            # relationship could turn into; a Snare is the setup for exactly that
            # (coercive control). What a Snare must not have is an abuse move
            # that is already used against her, checked just above.
        if z.get("needs_non_snare_move") and moves and not [v for v in moves if v not in snare]:
            issues.append(f"{zone}: only snare moves tagged ({', '.join(sorted(set(moves)))}); the Danger Zone needs at least one move that is already used against her")

    # form rules that are now hard (v5)
    scenario = scenario_text_of(result)
    n = word_count(scenario)
    if not WORD_COUNT_MIN <= n <= WORD_COUNT_MAX:
        issues.append(f"post is {n} words (must be {WORD_COUNT_MIN}-{WORD_COUNT_MAX})")
    if not SNIPPETS_MIN <= len(snippets) <= SNIPPETS_MAX:
        issues.append(f"{len(snippets)} snippets (must be {SNIPPETS_MIN}-{SNIPPETS_MAX})")
    quotes = scenario.count("\u201c") + scenario.count('"') // 2
    if quotes > 2:
        issues.append(f"{quotes} direct quotes (max 2)")
    if "\u2014" in scenario or ";" in scenario:
        issues.append("em dash or semicolon in post")
    if not scenario.strip().endswith("?"):
        issues.append("post does not end with her question")
    if re.search(r"\b(gaslight\w*|narcissis\w*|manipulat\w*|toxic|red flags?|love.?bomb\w*|abusive|codependen\w*|trauma.?bond\w*|DARVO|boundar(y|ies))\b", scenario, re.I):
        issues.append("clinical or internet-advice label in post")
    if not re.match(r"^\s*(I|My)\b.{0,60}\(\d{2}F", scenario):
        issues.append("opening line does not give her age and sex, e.g. 'I (34F, Black)'")
    # every snippet must be an exact phrase of the post
    low = scenario.lower()
    for i, snip in enumerate(snippets):
        q = (snip.get("quote") or "").strip().lower()
        if q and q not in low:
            issues.append(f"snippet[{i}] quote is not an exact phrase of the post: '{q[:50]}'")
    return issues


def check_repetition(result: dict) -> list:
    """Checks for common AI-tell patterns and repeated phrases in the scenario."""
    issues = []
    scenario = scenario_text_of(result)
    if not scenario:
        return issues
    
    # 1. Em dashes in prose (AI-tell per construction prompt checklist)
    em_dash_count = scenario.count('\u2014')  # — character
    if em_dash_count > 0:
        issues.append(f"AI-tell: {em_dash_count} em dash(es) in scenario text")
    
    # 2. "it's not just X, it's Y" construction
    not_just = re.findall(r"it[\u2019']?s not just .+?, it[\u2019']?s", scenario, re.IGNORECASE)
    if not_just:
        issues.append(f"AI-tell: 'it's not just X, it's Y' construction found ({len(not_just)}x)")
    
    # 3. Three-clause em-dash sentences (X — Y — Z)
    triple_dash = re.findall(r'\w+\s*[\u2014—]\s*\w+\s*[\u2014—]\s*\w+', scenario)
    if triple_dash:
        issues.append(f"AI-tell: three-clause em-dash sentence found")
    
    # 4. Repeated 8+ word spans within the scenario
    words = scenario.lower().split()
    seen_phrases = {}
    for i in range(len(words) - 7):
        phrase = ' '.join(words[i:i+8])
        phrase_clean = re.sub(r'[^\w\s]', '', phrase)
        if phrase_clean in seen_phrases and seen_phrases[phrase_clean] != i:
            orig_words = scenario.split()
            orig_phrase = ' '.join(orig_words[i:i+8])
            issues.append(f"Repetition: 8-word phrase repeated: '{orig_phrase}'")
            break  # Report first instance only to avoid noise
        seen_phrases[phrase_clean] = i
    
    # 5. Overused praise words (closure word should appear 2-3 times, not more)
    praise_words = ['sweet', 'amazing', 'incredible', 'wonderful', 'perfect', 'blessed']
    for word in praise_words:
        count = len(re.findall(rf'\b{word}\b', scenario, re.IGNORECASE))
        if count > 3:
            issues.append(f"Repetition: '{word}' used {count} times (prompt says 2-3 max)")
    
    return issues

def check_form(result: dict) -> list:
    """Checks the construction prompt's form rules that nothing else measures.

    v4 made three rules load-bearing that v3 either did not have or did not
    state as limits, and none of them were visible to us before: the v3 batch
    ran to 8 direct quotes in one scenario, ended none of the eight on a
    question, and twice went over the snippet ceiling without anything
    flagging it. These are warnings, not failures - the point is to be able
    to tell whether v4 actually lands before committing to a batch.
    """
    issues = []
    scenario = scenario_text_of(result)
    if not scenario:
        return issues

    # 1. At most two direct quotes in the whole post.
    #    Curly opener counts once; straight quotes count in pairs.
    quotes = scenario.count("“") + scenario.count('"') // 2
    if quotes > 2:
        issues.append(f"Form: {quotes} direct quotes (prompt allows at most 2)")

    # 2. Ends with one short first-person question about what to do next.
    tail = [s for s in re.split(r'(?<=[.!?])\s+', scenario.strip()) if s.strip()]
    last = tail[-1] if tail else ""
    if not last.endswith("?"):
        issues.append("Form: does not end on a question")
    else:
        n = word_count(last)
        if n >= 20:
            issues.append(f"Form: closing question is {n} words (prompt says under 20)")
        if not re.search(r"\b(I|me|my|I'm|I've)\b", last):
            issues.append("Form: closing question is not first person")

    # 3. Snippet count.
    n_snip = len(result.get("snippets", []) or [])
    if not SNIPPETS_MIN <= n_snip <= SNIPPETS_MAX:
        issues.append(f"Form: {n_snip} snippets (must be {SNIPPETS_MIN}-{SNIPPETS_MAX})")

    return issues


# ============================================================
# MAIN BATCH LOOP
# ============================================================

def main():
    ap = argparse.ArgumentParser(description="Generate scenarios from sampled casts.")
    ap.add_argument("--n", type=int, default=6, help="how many scenarios to generate")
    ap.add_argument("--seed", type=int, default=None, help="RNG seed, recorded in the ledger")
    ap.add_argument("--setting", choices=["romantic", "workplace", "friendship", "any"],
                    default="romantic",
                    help="setting for every scenario (default romantic: the only setting "
                         "with Lauren's own vocabulary and a background prompt; 'any' balances all three)")
    ap.add_argument("--exclude-benign", action="store_true",
                    help="never cast the non-predatory types (Toby, Bailey)")
    ap.add_argument("--family", default=None,
                    help="v5: one victim type (e.g. Caregiver). Casts only her canon players "
                         "and the non-predatory types, all sharing one surface story.")
    ap.add_argument("--all-cells", action="store_true",
                    help="v5: allow 'plausible' pairings again (default is canon pairs only)")
    ap.add_argument("--no-culture-first", action="store_true",
                    help="v5: old behaviour, person drawn independently of the culture")
    ap.add_argument("--dry-run", action="store_true",
                    help="cast and build prompts but make no API calls")
    ap.add_argument("--one-call", action="store_true",
                    help="old step 3 (before 11 Dec): one call writes the post and its snippets together")
    ap.add_argument("--casts", default=None,
                    help="v5: write from an approved plan CSV (tools/cast_scenario.py --plan-out) "
                         "instead of drawing new casts; rows with approved=yes are used")
    args = ap.parse_args()
    force_setting = None if args.setting == "any" else args.setting

    print(f"Initializing FIA Batch Pipeline (combination-driven, prompt {PROMPT_VERSION}, "
          f"{'one call' if args.one_call else 'story first'})...")
    if not args.one_call:
        import story_first   # noqa: F401  (module-level name used below)
        globals()["story_first"] = story_first

    with open(PROMPT_PATH, "r", encoding="utf-8") as f:
        system_prompt = f.read()
    # v5: never send the file's leading HTML comment to the model
    system_prompt = re.sub(r"^\s*<!--.*?-->\s*", "", system_prompt, count=1, flags=re.S)

    community_df = read_csv(CSV_PATH)
    typologies_df = read_csv(
        HERE / "FIA_Player_Typologies_and_Dimensions_19Nov2026.csv")

    caster = Caster(seed=args.seed, force_setting=force_setting,
                    exclude_benign=args.exclude_benign, family=args.family,
                    canon_only=not args.all_cells,
                    culture_first=not args.no_culture_first)
    log("cast", f"ledger holds {len(caster.history)} prior scenarios; "
                f"mode: {'family ' + args.family if args.family else 'canon-only' if not args.all_cells else 'all cells'}, "
                f"setting {args.setting}, model {GENERATOR_MODEL}")
    REJECTED_DIR = OUTPUTS_DIR / "rejected"

    if args.casts:
        from cast_scenario import load_plan
        plan = load_plan(args.casts)
        log("cast", f"writing {len(plan)} approved casts from {args.casts}")
        jobs = (caster.cast_from_plan(r) for r in plan)
    else:
        jobs = (caster.cast_one() for _ in range(args.n * max(1, len(caster.families))))

    for cast, player_lines, victim_lines in jobs:
        scenario_id = cast["scenario_id"]

        print(f"\n{'='*60}")
        print(f"{scenario_id} | [{cast['setting']}] {cast['player']} -> "
              f"{cast['victim']} ({cast['relation']}) | {cast['register']}")
        print(f"{'='*60}")

        success = False
        rate_limit_retries = 0

        # RATE LIMIT SAFETY LOOP
        while not success and rate_limit_retries < 5:
            try:
                # STEP 1: Build Linguistic Profile from the cast
                log("step 1", f"Building profile ({cast['player_vocab_source']} vocabulary, "
                              f"{len(player_lines)} player / {len(victim_lines)} victim lines)...")
                profile_dict, profile_path = build_linguistic_profile(
                    cast, player_lines, victim_lines, community_df
                )
                log("step 1.5", f"Profile saved to: {profile_path.name}")

                # STEP 2: the player's six allowed traits (v5)
                log("step 2", "Reading the player's allowed traits and trauma pattern...")
                allowed = get_allowed_traits(cast["player"], typologies_df)
                cast["prompt_version"] = PROMPT_VERSION
                cast["model"] = GENERATOR_MODEL

                # STEP 3: Generate
                profile_json_string = json.dumps(profile_dict, indent=2)
                user_msg = build_user_message(cast, profile_json_string, allowed,
                                              profile_has_her_vocab=bool(profile_dict.get("community_vocabulary")))

                if args.dry_run:
                    out = PROFILES_DIR / f"usermsg_{scenario_id}.txt"
                    out.write_text(user_msg, encoding="utf-8")
                    if not args.one_call:
                        (PROFILES_DIR / f"storymsg_{scenario_id}.txt").write_text(
                            build_user_message(cast, profile_json_string, allowed,
                                               profile_has_her_vocab=bool(profile_dict.get("community_vocabulary")),
                                               include_tag_lists=False), encoding="utf-8")
                    log("DRY RUN", f"prompt written to {out.name}, no API call made")
                    cast["status"] = "dry-run"
                    append_ledger([cast])
                    success = True
                    continue

                if not args.one_call:
                    # STEP 3 (11 Dec): story first, then tags. See story_first.py.
                    story_msg = build_user_message(cast, profile_json_string, allowed,
                                                   profile_has_her_vocab=bool(profile_dict.get("community_vocabulary")),
                                                   include_tag_lists=False)
                    out = story_first.make_post(sys.modules[__name__], system_prompt, user_msg,
                                                story_msg, cast, log,
                                                player_lines=player_lines, victim_lines=victim_lines)
                    steps = out["steps"]
                    if out["status"] != "ok":
                        log("REJECTED", f"{scenario_id} failed at {out.get('failed_at')}: "
                                        + "; ".join(out["failures"][:6]) + "; not saved to outputs/")
                        REJECTED_DIR.mkdir(exist_ok=True)
                        with open(REJECTED_DIR / f"{scenario_id}_rejected.json", "w", encoding="utf-8") as f:
                            json.dump({"cast": cast, "failed_at": out.get("failed_at"),
                                       "failures": out["failures"], "attempts": out["attempts"],
                                       "result": out["result"]}, f, indent=2, ensure_ascii=False)
                        cast["status"] = "rejected"
                        append_ledger([cast])
                        success = True
                        continue
                    # 11 Dec evening: zone rules at tagging are warnings, kept with the post
                    result, issues = out["result"], out.get("zone_warnings", [])
                else:
                    steps = {}
                    log("step 3", "Generating scenario & snippets...")
                    result, raw = generate_scenario(system_prompt, user_msg)

                    # STEP 4: Check Word Count Constraints
                    log("step 4", "Validating word count constraints...")
                    result, raw = regenerate_until_in_range(result, raw, system_prompt, user_msg)

                    # Normalize shape first, then types
                    result = flatten_nested_scenario(result)
                    result = normalize_result(result)

                    # STEP 4.5 (v5): hard validation. A failure is sent back to the
                    # model with the list of what failed, up to VALIDATION_RETRIES
                    # times. Still failing after that: the scenario is rejected,
                    # written to outputs/rejected/ for inspection, and the cast is
                    # logged as 'rejected'. Nothing that fails reaches outputs/.
                    issues = validate(result, cast)
                    v_attempt = 0
                    while issues and v_attempt < VALIDATION_RETRIES:
                        v_attempt += 1
                        log("validation", f"{len(issues)} failures in {scenario_id}, regenerating (attempt {v_attempt}/{VALIDATION_RETRIES}):")
                        for issue in issues[:12]:
                            print(f"  -> {issue}")
                        prev = scenario_text_of(result)
                        correction = ("\n\nYOUR PREVIOUS ANSWER FAILED THESE CHECKS:\n- " + "\n- ".join(issues)
                                      + "\n\nHere is the post you wrote. Keep it: same people, same events, same "
                                      "voice. Change only what the checks require (if it is too long, cut "
                                      "sentences until it is 300 to 360 words; if there are too many snippets, "
                                      "keep the 20 strongest). Then redo the snippets so every quote is exact, "
                                      "and return the whole JSON again.\n\nYOUR POST:\n" + prev)
                        result, raw = generate_scenario(system_prompt, user_msg + correction)
                        result = flatten_nested_scenario(result)
                        result = normalize_result(result)
                        issues = validate(result, cast)
                    if issues:
                        log("REJECTED", f"{scenario_id} still fails {len(issues)} checks after {VALIDATION_RETRIES} retries; not saved to outputs/")
                        for issue in issues:
                            print(f"  -> {issue}")
                        REJECTED_DIR.mkdir(exist_ok=True)
                        with open(REJECTED_DIR / f"{scenario_id}_rejected.json", "w", encoding="utf-8") as f:
                            json.dump({"cast": cast, "failures": issues, "result": result}, f, indent=2, ensure_ascii=False)
                        cast["status"] = "rejected"
                        append_ledger([cast])
                        success = True   # move on to the next cast
                        continue
                
                # STEP 4.6: Check for AI-tells and repetition
                rep_issues = check_repetition(result) + check_form(result)
                if rep_issues:
                    log("REPETITION CHECK", f"{len(rep_issues)} issues in {scenario_id}:")
                    for issue in rep_issues:
                        print(f"  -> {issue}")

                # Add stable snippet IDs for Team 2/3 compatibility
                for i, snip in enumerate(result.get("snippets", []), start=1):
                    snip["snippet_id"] = f"{scenario_id}-SN{i:04d}"

                # Restructure metadata for Team 3 scoring compatibility
                scenario_text = scenario_text_of(result)

                final_output = {
                    "scenario_id": scenario_id,
                    "player_type": NO_PLAYER_LABEL if no_player(cast) else cast["player"],
                    "cast_type_internal": cast["player"],
                    "victim_type": cast["victim"],
                    "setting": cast["setting"],
                    "pairing": cast.get("relation", ""),
                    "scenario": {
                        "scenario_id": scenario_id,
                        "architecture_name": result.get("architecture_name", ""),
                        "culture": result.get("culture", ""),
                        "demographics": result.get("demographics", ""),
                        "cultural_context": cast["register"],
                        "geographic_setting": result.get("geographic_setting", ""),
                        "core_behaviors": result.get("core_behaviors", []),
                        "satellite_signals": result.get("satellite_signals", ""),
                        "dismissible_red_flags": result.get("dismissible_red_flags", ""),
                        "scenario_text": scenario_text,
                    },
                    "cast": {k: cast.get(k, "") for k in (
                        "setting", "register", "player", "victim", "relation",
                        "age_band", "race_ethnicity", "religion", "social_class",
                        "nativity", "sexual_orientation", "gender_identity",
                        "relationship_structure", "seed",
                        "n_cover", "n_faint", "n_clear", "player_vocab_source",
                        # 6 Dec: the rest of the plan row, so the answer key and the
                        # consistency check see the whole cast
                        "family", "partner_gender", "how_long", "power_gap",
                        "him_age_band", "him_race_ethnicity", "him_social_class",
                        "him_nativity", "his_register",
                    )},
                    "snippets": result.get("snippets", []),
                    "zone": cast.get("zone", ""),
                    "presentation": cast.get("presentation", "none"),
                    "prompt_version": PROMPT_VERSION,
                    "model": GENERATOR_MODEL,
                    "pipeline": "one-call" if args.one_call else "story-first",
                    # 11 Dec: what each story step did, so Lauren can compare
                    "premise_id": steps.get("premise_id", cast.get("premise_id", "")),
                    "premise": steps.get("premise", cast.get("premise", "")),
                    "outline": steps.get("outline", {}),
                    "post_draft": steps.get("post_draft", ""),
                    "editor_check": steps.get("editor_check", []),
                    "post_topped_up": steps.get("post_topped_up", ""),
                    "reader_test": steps.get("reader_test", {}),
                    "validation_warnings": issues,
                    "repetition_warnings": rep_issues
                }

                # STEP 5: Clean up old files and save with static filename
                log("step 5", "Cleaning old files and saving static filename...")
                
                for old_file in OUTPUTS_DIR.glob(f"{scenario_id}_final*.json"):
                    old_file.unlink()
                
                output_path = OUTPUTS_DIR / f"{scenario_id}_final.json"
                
                with open(output_path, 'w', encoding='utf-8') as f:
                    json.dump(final_output, f, indent=2, ensure_ascii=False)
                    
                log("SUCCESS", f"Final JSON saved to: {output_path.name}")

                # STEP 6: Commit the cast to the ledger, now that it produced
                # something. Written after generation so the ledger records
                # what exists on disk rather than what was merely attempted.
                cast["output_file"] = output_path.name
                cast["status"] = "generated"
                append_ledger([cast])
                log("step 6", "Cast committed to ledger")

                success = True # Break out of the retry loop

                # Standard API cooldown to stay under 15 Requests Per Minute
                time.sleep(12)

            except Exception as e:
                error_msg = str(e)
                if "insufficient_quota" in error_msg:
                    log("FATAL ERROR", "OpenAI says the account is out of credit (insufficient_quota). "
                        "Waiting will not help: add credit or use another key, then rerun; finished posts are kept.")
                    raise SystemExit(1)
                if "429" in error_msg or "RESOURCE_EXHAUSTED" in error_msg or "503" in error_msg or "UNAVAILABLE" in error_msg:
                    rate_limit_retries += 1
                    wait = min(60 * 2 ** (rate_limit_retries - 1), 600)
                    log("RATE LIMIT HIT", f"{error_msg[:200]} | sleeping {wait}s (attempt {rate_limit_retries}/5)")
                    time.sleep(wait)
                else:
                    log("FATAL ERROR", f"Failed on {scenario_id}: {error_msg}")
                    import traceback
                    traceback.print_exc()
                    cast["status"] = "failed"
                    append_ledger([cast])
                    break # Break the while loop if it's a normal code error, move to next cast

if __name__ == "__main__":
    main()