"""Compare two batches of scenarios generated from the SAME casts.

Pairs outputs/<sid>_final.json (v3) with outputs_v4/<sid>_final.json (v4).
Because tools/replay_cast.py holds the cast, the demographics and the twelve
vocabulary lines fixed, every difference below is attributable to the prompt.

The measures are chosen against what the client actually objected to -
"unrealistic, very random, sounded very novel-like" - plus the three rules v4
made load-bearing:

  realism      direct quotes, staging, figurative language, sentence length
  structure    number of the player's moves, ends on a question
  tagging      snippet count, red-flag density, cultural/power share
  corpus       phrases shared between scenarios in the same batch

Usage:
  python -X utf8 tools/compare_prompts.py
  python -X utf8 tools/compare_prompts.py --old outputs --new outputs_v4
  python -X utf8 tools/compare_prompts.py --text S2-003
"""
import argparse
import collections
import glob
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).parent
REPO = HERE.parent

WC_MIN, WC_MAX = 280, 340
SNIP_MIN, SNIP_MAX = 17, 24

# Crude but directional. These are the constructions v4 bans outright under
# "No figurative language"; counting them is not proof of prose quality, it is
# a tripwire that tells us whether the ban is being honoured at all.
FIGURATIVE = re.compile(
    r"\b(like a|like the|as if|as though|felt like|it was like|sort of like)\b",
    re.IGNORECASE)

# "he grinned and said", "she set down her keys" - the staging v4 forbids.
STAGING = re.compile(
    r"\b(grinned|smirked|chuckled|sighed|shrugged|laughed|paused|leaned|"
    r"glanced|nodded)\b", re.IGNORECASE)


def words(t):
    return len(re.findall(r"\b\w+\b", t))


def load(d, sid):
    p = Path(d) / f"{sid}_final.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def measure(d):
    t = d["scenario"]["scenario_text"]
    snips = d.get("snippets", []) or []

    sents = [s for s in re.split(r"(?<=[.!?])\s+", t.strip()) if s.strip()]
    last = sents[-1] if sents else ""

    kinds = collections.Counter()
    traumas = collections.Counter()
    for s in snips:
        for k in s.get("kind_of_signal", []) or []:
            kinds[k] += 1
        for x in s.get("possible_trauma", []) or []:
            traumas[x] += 1

    n_tags = sum(kinds.values()) or 1
    cult_power = kinds["Cultural/Demographic Information"] + kinds["Power Information"]

    return {
        "words": words(t),
        "wc_ok": WC_MIN <= words(t) <= WC_MAX,
        "quotes": t.count("“") + t.count('"') // 2,
        "ends_q": last.endswith("?"),
        "q_words": words(last) if last.endswith("?") else None,
        "moves": len(d["scenario"].get("core_behaviors", []) or []),
        "snippets": len(snips),
        "snip_ok": SNIP_MIN <= len(snips) <= SNIP_MAX,
        "brf_pct": round(100 * kinds["Behavioral Red Flag"] / n_tags),
        "cult_power": cult_power,
        "trauma_nf_pct": round(100 * traumas["Not Found"] / (sum(traumas.values()) or 1)),
        "figurative": len(FIGURATIVE.findall(t)),
        "staging": len(STAGING.findall(t)),
        "em_dash": t.count("—"),
        "avg_sent": round(words(t) / max(len(sents), 1), 1),
        "warnings": len(d.get("validation_warnings", []) or []),
    }


def shared_phrases(batch, n=8):
    """8-word spans appearing in more than one scenario of the same batch.

    This is the measure that caught the original repetition problem: 847
    shared phrases across 162 scenarios, one closing line in 22% of them.
    """
    seen = collections.defaultdict(set)
    for sid, d in batch.items():
        w = re.sub(r"[^\w\s]", "", d["scenario"]["scenario_text"].lower()).split()
        for i in range(len(w) - n + 1):
            seen[" ".join(w[i:i + n])].add(sid)
    return {p: s for p, s in seen.items() if len(s) > 1}


ROWS = [
    ("words", "words", "280-340"),
    ("quotes", "direct quotes", "max 2"),
    ("ends_q", "ends on a question", "yes"),
    ("moves", "player's moves", "3-4"),
    ("snippets", "snippets", "17-24"),
    ("brf_pct", "% tags Behavioral Red Flag", ""),
    ("cult_power", "cultural + power snippets", "min 3"),
    ("figurative", "figurative constructions", "0"),
    ("staging", "staging verbs", "0"),
    ("em_dash", "em dashes", "0"),
    ("avg_sent", "avg words/sentence", ""),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--old", default="outputs")
    ap.add_argument("--new", default="outputs_v4")
    ap.add_argument("--text", help="print both versions of one scenario and stop")
    a = ap.parse_args()

    old_dir, new_dir = REPO / a.old, REPO / a.new
    sids = sorted(Path(p).name.replace("_final.json", "")
                  for p in glob.glob(str(new_dir / "*_final.json")))
    sids = [s for s in sids if (old_dir / f"{s}_final.json").exists()]
    if not sids:
        sys.exit(f"no paired scenarios between {a.old}/ and {a.new}/")

    if a.text:
        for label, d in (("v3 ORIGINAL", load(old_dir, a.text)),
                         ("v4 REPLAY", load(new_dir, a.text))):
            if not d:
                continue
            m = measure(d)
            print(f"\n{'='*70}\n{label}  |  {d['player_type']} -> {d['victim_type']} "
                  f"({d['pairing']}, {d['setting']})")
            print(f"{m['words']} words, {m['quotes']} quotes, "
                  f"{m['moves']} moves, {m['snippets']} snippets\n{'='*70}")
            print(d["scenario"]["scenario_text"])
        return

    old = {s: load(old_dir, s) for s in sids}
    new = {s: load(new_dir, s) for s in sids}
    mo = {s: measure(d) for s, d in old.items()}
    mn = {s: measure(d) for s, d in new.items()}

    print(f"\nPAIRED ON IDENTICAL CASTS: {len(sids)} scenarios "
          f"({a.old}/ vs {a.new}/)\n")
    w = 30
    print(f"{'measure':<{w}} {'target':>9} {'v3':>9} {'v4':>9}   change")
    print("-" * (w + 42))
    for key, label, target in ROWS:
        if key == "ends_q":
            o = sum(1 for s in sids if mo[s][key])
            n = sum(1 for s in sids if mn[s][key])
            ov, nv = f"{o}/{len(sids)}", f"{n}/{len(sids)}"
            delta = "fixed" if n == len(sids) and o < n else ""
        else:
            o = sum(mo[s][key] for s in sids) / len(sids)
            n = sum(mn[s][key] for s in sids) / len(sids)
            ov, nv = f"{o:.1f}", f"{n:.1f}"
            delta = f"{n - o:+.1f}"
        print(f"{label:<{w}} {target:>9} {ov:>9} {nv:>9}   {delta}")

    print()
    for key, label, lo, hi in (("words", "in word range", WC_MIN, WC_MAX),
                               ("snippets", "in snippet range", SNIP_MIN, SNIP_MAX)):
        o = sum(1 for s in sids if lo <= mo[s][key] <= hi)
        n = sum(1 for s in sids if lo <= mn[s][key] <= hi)
        print(f"{label:<{w}} {'':>9} {o:>7}/{len(sids)} {n:>7}/{len(sids)}")

    so, sn = shared_phrases(old), shared_phrases(new)
    print(f"\n{'8-word phrases shared':<{w}} {'0':>9} {len(so):>9} {len(sn):>9}")
    for p, s in list(sn.items())[:3]:
        print(f"    v4 shares: '{p}' in {sorted(s)}")

    print("\nPER SCENARIO (v3 -> v4)\n")
    hdr = f"{'id':<8} {'cast':<42} {'words':>11} {'quotes':>9} {'moves':>8} {'snips':>9}  ends?"
    print(hdr)
    print("-" * len(hdr))
    for s in sids:
        c = f"{old[s]['player_type']} -> {old[s]['victim_type']} ({old[s]['setting']})"
        print(f"{s:<8} {c[:42]:<42} "
              f"{mo[s]['words']:>4}->{mn[s]['words']:<6} "
              f"{mo[s]['quotes']:>3}->{mn[s]['quotes']:<5} "
              f"{mo[s]['moves']:>3}->{mn[s]['moves']:<4} "
              f"{mo[s]['snippets']:>3}->{mn[s]['snippets']:<5} "
              f"{'no' if not mo[s]['ends_q'] else 'yes'}->"
              f"{'yes' if mn[s]['ends_q'] else 'no'}")


if __name__ == "__main__":
    main()
