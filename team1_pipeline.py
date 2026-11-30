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
PROMPT_PATH = HERE / "FIA_Construction_Prompt_v4.md"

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
WORD_COUNT_MAX = 340
WORD_COUNT_RETRIES = 2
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
                    "reasoning": {"type": "string"}
                },
                "required": ["quote", "kind_of_signal", "unes_traits", "unmet_need", "possible_trauma", "reasoning"]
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

    community_snippets = [r for r in community_df
                          if (r.get("culture") or "").strip() == register]
    if len(community_snippets) > 100:
        import random
        community_snippets = random.sample(community_snippets, 100)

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
            "player_type": cast["player"],
            "victim_type": cast["victim"],
            "pairing": cast["relation"],
            "vocabulary_source": cast["player_vocab_source"],
        },
        "primary_metaphors": metaphors,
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
            for r in player_lines if field(r, "his_language")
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


def build_user_message(cast, linguistic_profile_json, poles):
    poles_str = "\n".join(f"- {p}" for p in poles) if poles else "- None extracted"
    benign = cast["relation"] == "benign-control"

    person = ", ".join(filter(None, [
        cast.get("age_band"), cast.get("race_ethnicity"),
        cast.get("social_class"), cast.get("nativity"),
        cast.get("sexual_orientation"), cast.get("gender_identity"),
        cast.get("religion"), cast.get("relationship_structure"),
    ]))

    if benign:
        # The system prompt's benign section keys off the pairing being marked
        # benign-control, so state the marking in those words as well as
        # describing it.
        nature = f"""This pairing is marked '{cast['relation']}' in the casting grid.

This is a BENIGN CONTRAST scenario. The other person is NOT a
manipulator. Their behaviour may pattern-match to manipulation on the surface -
forgetfulness, bluntness, lateness, intense focus - but every cost falls on
them, nothing is transferred to her, and there is no second move behind what
they say. Do not write a manipulation story. Write an ordinary difficult
interaction that a careful reader could mistake for one."""
    else:
        nature = f"""The other person is a {cast['player']}. Her own type is
{cast['victim']}. This pairing is marked '{cast['relation']}' in the casting grid.

Her type is not a label to state. It shows only in what she notices, what she
excuses, and which of her strengths is being used against her."""

    return f"""
SCENARIO ID: {cast['scenario_id']}

============================================================
THE SITUATION
============================================================
Setting: {SETTING_FRAME.get(cast['setting'], cast['setting'])}

{nature}

============================================================
WHO SHE IS
============================================================
{person}
Cultural register: {cast['register']}

These are sampled from US population base rates. Let them shape texture -
how she speaks, what she worries about, who is around her - rather than
becoming the subject of the story. Do not write a story ABOUT her demographics.

============================================================
DIAGNOSTIC TRAIT EXTREMES (PATHOLOGICAL POLES)
============================================================
{poles_str}

============================================================
LINGUISTIC PROFILE
============================================================
{linguistic_profile_json}

Use `manipulation_vocabulary` for how the player operates and `victim_voice`
for how she thinks and what she reaches for. Dress both in
`community_vocabulary`.

SIGNAL DISCIPLINE. Each vocabulary line carries a signal_strength:
  - cover       : reads as completely ordinary. Most of the dialogue.
  - faint leak  : an expert notices. A couple of lines at most.
  - clear leak  : unmistakable. Rarely, and never more than one.

For background, this scenario was cast with {cast['n_cover']} cover,
{cast['n_faint']} faint leak and {cast['n_clear']} clear leak lines available.
The story must read as an unremarkable account of an ordinary week. A reader
with no training should finish it without concluding anything is wrong. A
clinician should be able to name the pattern. If a general reader would spot
the manipulation, the signal is too strong.

Use the vocabulary as source material, not as a script. Do not reproduce every
line, and do not reuse phrasing from the examples in the system prompt.
"""

# Models from gpt-5.5 onward reject an explicit temperature and accept only
# their default. Rather than hard-coding either behaviour, try with the
# configured temperature once and remember if the model refuses it.
_SUPPORTS_TEMPERATURE = True


def create_completion(**kwargs):
    """chat.completions.create, dropping temperature if the model rejects it."""
    global _SUPPORTS_TEMPERATURE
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
    
    return result


def validate(result: dict) -> list:
    """Validates the output tags against the controlled legal vocabularies."""
    issues = []
    
    # Check for missing snippets
    snippets = result.get('snippets', [])
    if not snippets:
        issues.append("CRITICAL: No snippets generated in output")
        return issues
    
    for i, snip in enumerate(snippets):
        sid = f"snippet[{i}]"
        
        # Validate kind_of_signal (expected: array after normalization)
        signals = snip.get('kind_of_signal', [])
        if isinstance(signals, str):
            signals = [signals]
        for sig in signals:
            if sig not in LEGAL_KINDS:
                issues.append(f"{sid}: invalid kind_of_signal '{sig}'")
            
        for n in snip.get('unmet_need', []):
            if n not in LEGAL_NEEDS:
                issues.append(f"{sid}: invalid unmet_need '{n}'")
                
        for t in snip.get('possible_trauma', []):
            if t not in LEGAL_TRAUMAS:
                issues.append(f"{sid}: invalid possible_trauma '{t}'")
                
        for trait in snip.get('unes_traits', []):
            if trait != "Not Found" and not (trait.endswith("-high") or trait.endswith("-low")):
                issues.append(f"{sid}: unes_trait '{trait}' missing -high/-low suffix")
                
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
    if not 17 <= n_snip <= 24:
        issues.append(f"Form: {n_snip} snippets (prompt says 17-24)")

    return issues


# ============================================================
# MAIN BATCH LOOP
# ============================================================

def main():
    ap = argparse.ArgumentParser(description="Generate scenarios from sampled casts.")
    ap.add_argument("--n", type=int, default=6, help="how many scenarios to generate")
    ap.add_argument("--seed", type=int, default=None, help="RNG seed, recorded in the ledger")
    ap.add_argument("--setting", choices=["romantic", "workplace", "friendship"],
                    default=None, help="force every scenario to this setting")
    ap.add_argument("--exclude-benign", action="store_true",
                    help="never cast the benign contrast types")
    ap.add_argument("--dry-run", action="store_true",
                    help="cast and build prompts but make no API calls")
    args = ap.parse_args()

    print("Initializing FIA Batch Pipeline (combination-driven)...")

    with open(PROMPT_PATH, "r", encoding="utf-8") as f:
        system_prompt = f.read()

    community_df = read_csv(CSV_PATH)
    typologies_df = read_csv(
        HERE / "Player Typologies and Dimensions-AI Agent May 2026 - Players.csv")

    caster = Caster(seed=args.seed, force_setting=args.setting,
                    exclude_benign=args.exclude_benign)
    log("cast", f"ledger holds {len(caster.history)} prior scenarios")

    for _ in range(args.n):
        cast, player_lines, victim_lines = caster.cast_one()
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

                # STEP 2: Get Pathological Poles
                log("step 2", "Extracting pathological poles from typologies...")
                poles = get_pathological_poles(cast["player"], typologies_df)

                # STEP 3: Generate
                profile_json_string = json.dumps(profile_dict, indent=2)
                user_msg = build_user_message(cast, profile_json_string, poles)

                if args.dry_run:
                    out = PROFILES_DIR / f"usermsg_{scenario_id}.txt"
                    out.write_text(user_msg, encoding="utf-8")
                    log("DRY RUN", f"prompt written to {out.name}, no API call made")
                    cast["status"] = "dry-run"
                    append_ledger([cast])
                    success = True
                    continue

                log("step 3", "Generating scenario & snippets...")
                result, raw = generate_scenario(system_prompt, user_msg)
                
                # STEP 4: Check Word Count Constraints
                log("step 4", "Validating word count constraints...")
                result, raw = regenerate_until_in_range(result, raw, system_prompt, user_msg)
                
                # Normalize shape first, then types
                result = flatten_nested_scenario(result)
                result = normalize_result(result)
                
                # STEP 4.5: Validate Controlled Vocabulary
                log("step 4.5", "Validating controlled vocabularies against legal tags...")
                issues = validate(result)
                if issues:
                    log("VALIDATION WARNING", f"{len(issues)} tag issues in {scenario_id}:")
                    for issue in issues:
                        print(f"  -> {issue}")
                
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
                    "player_type": cast["player"],
                    "victim_type": cast["victim"],
                    "setting": cast["setting"],
                    "pairing": cast["relation"],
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
                    "cast": {k: cast[k] for k in (
                        "setting", "register", "player", "victim", "relation",
                        "age_band", "race_ethnicity", "religion", "social_class",
                        "nativity", "sexual_orientation", "gender_identity",
                        "relationship_structure", "seed",
                        "n_cover", "n_faint", "n_clear", "player_vocab_source",
                    )},
                    "snippets": result.get("snippets", []),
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
                if "429" in error_msg or "RESOURCE_EXHAUSTED" in error_msg or "503" in error_msg or "UNAVAILABLE" in error_msg:
                    rate_limit_retries += 1
                    log("RATE LIMIT HIT", f"Sleeping for 60 seconds to reset quota... (Attempt {rate_limit_retries}/5)")
                    time.sleep(60)
                else:
                    log("FATAL ERROR", f"Failed on {scenario_id}: {error_msg}")
                    import traceback
                    traceback.print_exc()
                    cast["status"] = "failed"
                    append_ledger([cast])
                    break # Break the while loop if it's a normal code error, move to next cast

if __name__ == "__main__":
    main()