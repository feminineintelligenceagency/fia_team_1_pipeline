"""
Build the casting grid: every player x victim pairing, marked from the data.

The pairing evidence is already in the vocabulary. Player rows with
phase == 'target-search' carry a victim_cluster naming the victim type that
player hunts. We derive the grid from that rather than hand-authoring it, so
it stays correct when the client ships a new vocabulary.

Cell relations
  canon          - the data says this player targets this victim
  plausible      - no evidence either way; allowed but down-weighted
  non-predatory - player is not predatory: Toby, Bailey (no target-search rows)

Per the client's 'Combination rules' tab we DOWN-WEIGHT rather than
hard-exclude: GRID-08 already found an assumed exclusion that was wrong.

Usage:
  python -X utf8 tools/build_casting_grid.py
"""
import csv, sys
from collections import Counter, defaultdict
from pathlib import Path

csv.field_size_limit(10_000_000)

HERE = Path(__file__).parent
REPO = HERE.parent
VOCAB = REPO / "1_FIA_Vocabulary_PLAYER_AND_VICTIM_27Nov2026.csv"
OUT = HERE / "casting_grid.csv"

# Per-cell sampling weights. These are per CELL, not per category, so the
# arithmetic matters: there are 20 canon cells, 115 plausible and 18 benign
# (Toby and Bailey each pair with all 9 victim types). Weighting benign at 1.0
# put a non-predatory player in half of a six-scenario batch.
#
#   canon      20 x 1.00  = 20.0   -> ~48% of draws
#   plausible 115 x 0.15  = 17.25  -> ~41%
#   benign     18 x 0.25  =  4.5   -> ~11%  (roughly 1 in 9)
#
# Plausible stays non-zero on purpose: the client's Combination rules tab says
# down-weight rather than hard-exclude, and three victim types (Achiever,
# Intellectual, Leader) have no canonical predator at all, so canon-only
# sampling would make them unreachable.
W_CANON, W_PLAUSIBLE, W_BENIGN = 1.0, 0.15, 0.25


def usable(r):
    """Letter: skip NO FIT canon_metaphor and CHECK review_status."""
    if (r.get("canon_metaphor") or "").strip().startswith("NO FIT"):
        return False
    if (r.get("review_status") or "").strip().startswith("CHECK"):
        return False
    return True


def main():
    if not VOCAB.exists():
        sys.exit(f"missing vocabulary: {VOCAB}")
    rows = list(csv.DictReader(open(VOCAB, encoding="utf-8-sig")))

    players = sorted({(r.get("nickname") or "").strip()
                      for r in rows if r.get("row_type") == "player"
                      and (r.get("nickname") or "").strip()})
    victims = sorted({(r.get("victim_cluster") or "").strip()
                      for r in rows if r.get("row_type") == "victim"
                      and (r.get("victim_cluster") or "").strip()})

    # evidence: player -> victim -> number of target-search rows
    target = defaultdict(Counter)
    benign = set()
    for r in rows:
        if r.get("row_type") != "player":
            continue
        if (r.get("phase") or "").strip() != "target-search":
            continue
        vc = (r.get("victim_cluster") or "").strip()
        nick = (r.get("nickname") or "").strip()
        if vc == "none-benign":
            benign.add(nick)
        elif vc:
            target[nick][vc] += 1

    # vocabulary depth per side
    p_lines, p_sig = Counter(), defaultdict(Counter)
    v_lines = Counter()
    for r in rows:
        if not usable(r):
            continue
        if r.get("row_type") == "player":
            n = (r.get("nickname") or "").strip()
            p_lines[n] += 1
            p_sig[n][(r.get("signal_strength") or "").strip()] += 1
        elif r.get("row_type") == "victim":
            v_lines[(r.get("victim_cluster") or "").strip()] += 1

    out = []
    for p in players:
        for v in victims:
            if p in benign:
                rel, w, sup = "non-predatory", W_BENIGN, 0
            elif target[p][v]:
                rel, w, sup = "canon", W_CANON, target[p][v]
            else:
                rel, w, sup = "plausible", W_PLAUSIBLE, 0
            out.append({
                "player": p, "victim": v, "relation": rel,
                "sample_weight": w, "support_rows": sup,
                "player_lines": p_lines[p],
                "player_cover": p_sig[p].get("cover", 0),
                "player_faint": p_sig[p].get("faint leak", 0),
                "player_clear": p_sig[p].get("clear leak", 0),
                "victim_lines": v_lines[v],
            })

    with open(OUT, "w", encoding="utf-8", newline="") as f:
        w_ = csv.DictWriter(f, fieldnames=list(out[0].keys()))
        w_.writeheader()
        w_.writerows(out)

    # ---- console matrix ----
    sym = {"canon": "##", "plausible": " .", "non-predatory": "bb"}
    print(f"{len(players)} players x {len(victims)} victims = {len(out)} cells\n")
    hdr = "".join(f"{v[:4]:>5}" for v in victims)
    print(f"{'':<22}{hdr}")
    for p in players:
        line = "".join(
            f"{sym[next(c['relation'] for c in out if c['player']==p and c['victim']==v)]:>5}"
            for v in victims)
        print(f"{p[:21]:<22}{line}")
    tally = Counter(c["relation"] for c in out)
    print("\n  ## canon   . plausible   bb non-predatory")
    for k, n in tally.most_common():
        print(f"   {k:<16} {n:>4}  ({n/len(out)*100:.0f}%)")

    uncovered = [v for v in victims
                 if not any(c["relation"] == "canon" and c["victim"] == v for c in out)]
    if uncovered:
        print(f"\n  victim types with NO canonical predator: {', '.join(uncovered)}")
    print(f"\nwrote {OUT}")


if __name__ == "__main__":
    main()
