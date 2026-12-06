"""Draws the four zones as a 2 x 2 picture (Lauren, 4 Dec 2026).

Across: how much it costs the woman writing the post.
Up: how much predation there is.

  python tools/draw_zones.py   ->  docs/zones.png
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, Rectangle

OUT = Path(__file__).resolve().parent.parent / "docs" / "zones.png"
OUT.parent.mkdir(exist_ok=True)

plt.rcParams["font.family"] = ["Inter", "DejaVu Sans"]
INK, MUTED = "#1f2430", "#5b6170"

import json, textwrap
RULES = json.load(open(Path(__file__).resolve().parent / "type_rules.json", encoding="utf-8"))


def names(zone):
    n = [k.split()[1] for k, v in RULES["types"].items() if zone in v.get("allowed_zones", [])]
    return textwrap.wrap("Types that can be here: " + ", ".join(n), 46)


QUADS = [
    # (x, y, title, colour, lines)
    (0, 1, "Snare", "#f6e7c8",
     ["Predation, but nothing used against her yet.",
      "The setup: love bombing, gifts, texting all day,",
      "taking over tasks, big promises, a phone.",
      "It feels like being chosen.",
      ""] + names("Snare")),
    (1, 1, "Danger Zone", "#f3cfcf",
     ["Predation, and it is already costing her.",
      "Something is used against her: a neg, a",
      "logical fallacy, a rule, a punishment,",
      "money or friends taken. He gains, she pays.",
      ""] + names("Danger Zone")),
    (0, 0, "Mismatch", "#dfe6ee",
     ["No predation, and little cost.",
      "He is just not that interested, or they",
      "want different things. Her hurt comes from",
      "the gap between what she wants and what",
      "he gives.",
      "", "No player type: he is not running a game,", "he is just not that into her."]),
    (1, 0, "High consequence,\nlow predation", "#d9ecdf",
     ["No predation, but a real, lasting cost.",
      "Like life with a partner who has ADHD, autism,",
      "depression, bipolar disorder or an addiction.",
      "He is not working her or using it against her.",
      ""] + names("High consequence, low predation")),
]

fig, ax = plt.subplots(figsize=(11, 9), dpi=200)
ax.set_xlim(-0.18, 2.05)
ax.set_ylim(-0.28, 2.12)
ax.axis("off")

for x, y, title, colour, lines in QUADS:
    ax.add_patch(Rectangle((x, y), 1, 1, facecolor=colour, edgecolor="white", linewidth=4))
    ax.text(x + 0.06, y + 0.9, title, fontsize=17, fontweight="bold", color=INK, va="top", linespacing=1.1)
    body_y = y + (0.68 if "\n" in title else 0.77)
    ax.text(x + 0.06, body_y, "\n".join(lines), fontsize=10.5, color=INK, va="top", linespacing=1.45)

# axes
arrow = dict(arrowstyle="-|>", mutation_scale=22, color=INK, linewidth=2)
ax.add_patch(FancyArrowPatch((0, -0.07), (2.0, -0.07), **arrow))
ax.add_patch(FancyArrowPatch((-0.07, 0), (-0.07, 2.0), **arrow))
ax.text(1.0, -0.15, "Consequences for the woman writing the post  (low  →  high)",
        ha="center", va="center", fontsize=12.5, color=INK)
ax.text(-0.13, 1.0, "Predation  (none  →  high)", rotation=90,
        ha="center", va="center", fontsize=12.5, color=INK)

ax.text(1.0, 2.08, "The four zones", ha="center", va="center", fontsize=20, fontweight="bold", color=INK)
ax.text(1.0, -0.245,
         "The names are the player types that can sit in each zone in this pipeline (tools/type_rules.json). "
         "The same man can appear in more than one zone.",
         ha="center", va="center", fontsize=9, color=MUTED)

fig.savefig(OUT, bbox_inches="tight", facecolor="white")
print(OUT)
