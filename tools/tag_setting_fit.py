"""
Tag vocabulary lines by which story setting they can appear in.

Settings: R = romantic, W = workplace, F = friendship.

Pass 1 (this script) is deterministic keyword matching. It only makes a call
when a line contains an unambiguous marker. Everything else is left as
AMBIGUOUS for human/LLM adjudication in pass 2.

Output is a SIDECAR csv keyed on a stable row id, so the client's vocabulary
file is never modified and our tags survive the next delivery.

Usage:
  python -I tools/tag_setting_fit.py --input <vocab.csv> --out <sidecar.csv>
"""
import argparse, csv, hashlib, re, sys
from collections import Counter

csv.field_size_limit(10_000_000)

# ---- markers -------------------------------------------------------------
# Phrases that lock a line to one setting. Deliberately conservative:
# a false AMBIGUOUS costs a human glance, a false tag corrupts the pool.

ROMANCE = [
    r"\bgirlfriend\b", r"\bboyfriend\b", r"\bwife\b", r"\bhusband\b",
    r"\bfianc(e|e\u0301|ee)\b", r"\bmarry\b", r"\bmarried\b", r"\bmarriage\b",
    r"\bwedding\b", r"\bengaged to\b", r"\bdating\b", r"\bon a date\b",
    r"\bmy ex\b", r"\byour ex\b", r"\bin bed\b", r"\bsleep with\b",
    r"\bsleeping with\b", r"\bhave sex\b", r"\bsexual\b", r"\bkiss(ed|ing)?\b",
    r"\bmaking love\b", r"\bcuddl", r"\bnaked\b", r"\bmove in with\b",
    r"\bmoving in\b", r"\bour (place|apartment|bed)\b",
    r"\bi love you\b", r"\bfalling for you\b", r"\bin love with\b",
    r"\b(babe|baby|sweetheart|sweetie|honey|darling)\b",
    r"\bi want a .{0,30}\bwoman\b", r"\blooking for a .{0,30}\bwoman\b",
    r"\bthe kind of woman\b", r"\brelationship with me\b",
    r"\bromantic\b", r"\bintimacy\b", r"\bsoulmate\b",
]

WORKPLACE = [
    r"\bmy boss\b", r"\byour boss\b", r"\bmanager\b", r"\bcoworker\b",
    r"\bco-worker\b", r"\bcolleague\b", r"\bthe team\b", r"\bthis team\b",
    r"\bon my team\b", r"\bthe office\b", r"\bat work\b", r"\bthe client\b",
    r"\bdeadline\b", r"\bpromotion\b", r"\bpromoted\b", r"\bperformance review\b",
    r"\b\bHR\b", r"\bsalary\b", r"\ba raise\b", r"\bthe project\b",
    r"\bmy shift\b", r"\bthe meeting\b", r"\bstandup\b", r"\bdirect report\b",
    r"\bhired\b", r"\bfired\b", r"\bquit my job\b",
]

FRIENDSHIP = [
    r"\bbest friend\b", r"\bbest mate\b", r"\bfriend group\b",
    r"\bour friends\b", r"\bwe'?ve been friends\b", r"\bgroup chat\b",
    r"\bthe girls\b", r"\broommate\b", r"\bhousemate\b",
]

SETS = {"R": ROMANCE, "W": WORKPLACE, "F": FRIENDSHIP}
COMPILED = {k: [re.compile(p, re.I) for p in v] for k, v in SETS.items()}

TEXT_CANDIDATES = ["his_language", "her_language", "quote", "text",
                   "victim_statement", "her_experience"]


def hits(text):
    found = {}
    for key, pats in COMPILED.items():
        m = [p.pattern for p in pats if p.search(text)]
        if m:
            found[key] = m
    return found


def verdict(found):
    """Conservative: only call it when exactly one setting's markers fire."""
    if not found:
        return "ANY", ""          # no lock markers -> portable
    if len(found) == 1:
        k = next(iter(found))
        return f"{k}_ONLY", ";".join(found[k])
    return "AMBIGUOUS", ";".join(f"{k}:{','.join(v)}" for k, v in found.items())


def row_id(row, text, idx):
    for c in ("quote_id", "id", "row_id"):
        if row.get(c, "").strip():
            return row[c].strip()
    seed = (row.get("nickname", "") + "|" + row.get("victim_cluster", "")
            + "|" + text)
    return "H-" + hashlib.md5(seed.encode("utf-8")).hexdigest()[:12]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--text-col", default=None)
    args = ap.parse_args()

    with open(args.input, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        sys.exit("no rows")

    cols = [c for c in rows[0].keys() if c]
    text_col = args.text_col
    if not text_col:
        for c in TEXT_CANDIDATES:
            if c in cols:
                text_col = c
                break
    if not text_col:
        sys.exit(f"no text column found; columns are: {cols}")

    counts, out, blank = Counter(), [], 0
    for i, r in enumerate(rows):
        text = (r.get(text_col) or "").strip()
        if not text:
            blank += 1
            continue
        f_ = hits(text)
        v, markers = verdict(f_)
        counts[v] += 1
        out.append({
            "row_id": row_id(r, text, i),
            "nickname": r.get("nickname", ""),
            "victim_cluster": r.get("victim_cluster", ""),
            "signal_strength": r.get("signal_strength", ""),
            "text": text,
            "setting_fit": v,
            "matched": markers,
        })

    with open(args.out, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0].keys()))
        w.writeheader()
        w.writerows(out)

    total = sum(counts.values())
    print(f"text column : {text_col}")
    print(f"rows        : {len(rows)}  (blank text: {blank}, tagged: {total})")
    print("-" * 46)
    for k, n in counts.most_common():
        print(f"  {k:<12} {n:>6}  {n/total*100:5.1f}%")
    print("-" * 46)
    needs = counts["R_ONLY"] + counts["W_ONLY"] + counts["F_ONLY"] + counts["AMBIGUOUS"]
    print(f"portable as-is        : {counts['ANY']}")
    print(f"needs pass 2 / rewrite: {needs}")
    print(f"\nwrote {args.out}")


if __name__ == "__main__":
    main()
