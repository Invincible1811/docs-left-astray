"""Draws the figures of the final report.

Usage:
    python make_figures.py

Writes PNG files to the Figures folder beside this script. Figures 4 to 7 read the
result files in D-I - Analysis; values that exist only in a results table are quoted
below with the file they come from.
"""
import csv
import shutil
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

HERE = Path(__file__).parent
ANALYSIS = HERE.parent / "D-I - Analysis"
OUT = HERE / "Figures"
OUT.mkdir(exist_ok=True)

# Okabe and Ito (2008) colour-blind-safe palette
BLUE, GREEN, VERMILLION, ORANGE, SKY, PURPLE, YELLOW = (
    "#0072B2", "#009E73", "#D55E00", "#E69F00", "#56B4E9", "#CC79A7", "#F0E442")
INK, GREY, LIGHT = "#222222", "#666666", "#D4D4D4"
plt.rcParams.update({"font.family": "serif", "font.serif": ["Times New Roman", "DejaVu Serif"],
                     "font.size": 10, "axes.edgecolor": GREY, "axes.labelcolor": INK,
                     "xtick.color": INK, "ytick.color": INK, "savefig.dpi": 300})


def box(ax, x, y, w, h, title, body, face):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.008,rounding_size=0.012",
                                fc=face, ec=GREY, lw=0.8))
    ax.text(x + w / 2, y + h - 0.022, title, ha="center", va="top", fontsize=8.6, weight="bold", color=INK)
    ax.text(x + w / 2, y + h - 0.062, body, ha="center", va="top", fontsize=7.2, color=INK, linespacing=1.25)


def arrow(ax, a, b, text=None, rad=0.0):
    ax.add_patch(FancyArrowPatch(a, b, arrowstyle="-|>", mutation_scale=9, lw=0.9, color=INK,
                                 connectionstyle=f"arc3,rad={rad}", shrinkA=1, shrinkB=1))
    if text:
        ax.text((a[0] + b[0]) / 2, (a[1] + b[1]) / 2 + 0.012, text, ha="center", fontsize=6.8,
                style="italic", color=GREY)


def figure_overview():
    """Figure 1: workflow of the study, from data sources to answers."""
    fig, ax = plt.subplots(figsize=(10, 6.2))
    ax.set_xlim(-0.012, 1.0)
    ax.set_ylim(0.08, 1.0)
    ax.axis("off")
    src, col, proc, ana = "#E8F1F8", "#F3F3F3", "#F3F3F3", "#E6F4EF"
    for x, label in ((0.08, "Data sources"), (0.29, "Collection"), (0.5, "Processing"),
                     (0.715, "Analysis and evaluation"), (0.93, "Answers")):
        ax.text(x, 0.985, label, ha="center", va="top", fontsize=9, weight="bold", color=GREY)
    W, H = 0.17, 0.17
    box(ax, 0.0, 0.76, W, H, "SEART GitHub Search", "40,225 projects: Python,\nJavaScript, TypeScript;\n"
        "≥100 stars, ≥200 commits,\nactive, licensed, not forks", src)
    box(ax, 0.0, 0.50, W, H, "GitHub", "Full Git history of\neach project; REST API\nfor language bytes", src)
    box(ax, 0.0, 0.16, W, 0.2, "Baselines", "DOCER (Tan et al., 2024),\nrun unchanged;\nREADU (Baek et al., 2026),\n"
        "run on the 119 commits\nof the hand check", src)
    box(ax, 0.205, 0.76, W, H, "Sampling", "Fixed random order;\n369 screened, 149 excluded;\n200 study + 20\n"
        "development projects", col)
    box(ax, 0.205, 0.50, W, H, "Cloning and traversal", "Full clones; 208,562\nfirst-parent commits;\n"
        "author data discarded", col)
    box(ax, 0.415, 0.76, W, H, "Claims and checks", "13,097 README versions;\n26,250 claims of 7 types;\n"
        "static check whenever the\nREADME or evidence changes", proc)
    box(ax, 0.415, 0.50, W, H, "Drift events", "Four conditions name the\nbreaking commit; triage;\n"
        "523 events in 93 projects", proc)
    box(ax, 0.415, 0.24, W, 0.19, "Build and lock", "Rules, triage filters,\nLLM judges and repair\n"
        "prompts built on the 20\ndevelopment projects;\nlocked 17 Dec 2026", "#FFF3DF")
    box(ax, 0.63, 0.76, W, H, "Empirical analysis", "Wilson and bootstrap\nintervals, chi-square;\n"
        "Kaplan–Meier, log-rank,\nCliff's delta", ana)
    box(ax, 0.63, 0.50, W, H, "Hand check", "150 items labelled blind\nby both researchers;\n"
        "precision, recall, F1,\nMcNemar; ablations", ana)
    box(ax, 0.63, 0.24, W, 0.19, "Repair evaluation", "31 fixed drift events;\n3 models × 2 prompts;\n"
        "blind marks, METEOR,\nF1, exact match", ana)
    for y, rq, sub in ((0.82, "RQ1", "Prevalence"), (0.70, "RQ2", "Persistence"), (0.555, "RQ3", "Detection"),
                       (0.30, "RQ4", "Repair")):
        ax.add_patch(FancyBboxPatch((0.875, y), 0.11, 0.07, boxstyle="round,pad=0.006,rounding_size=0.01",
                                    fc="white", ec=BLUE, lw=1.0))
        ax.text(0.93, y + 0.048, rq, ha="center", fontsize=8.6, weight="bold", color=BLUE)
        ax.text(0.93, y + 0.018, sub, ha="center", fontsize=7.2, color=INK)
    arrow(ax, (0.17, 0.845), (0.205, 0.845))
    arrow(ax, (0.29, 0.76), (0.29, 0.67))
    arrow(ax, (0.17, 0.585), (0.205, 0.585))
    arrow(ax, (0.375, 0.585), (0.415, 0.82))
    arrow(ax, (0.50, 0.76), (0.50, 0.67))
    arrow(ax, (0.585, 0.585), (0.63, 0.82))
    arrow(ax, (0.585, 0.585), (0.63, 0.585))
    arrow(ax, (0.50, 0.43), (0.50, 0.50))
    ax.text(0.508, 0.462, "locked tool", fontsize=6.8, style="italic", color=GREY, va="center")
    ax.plot([0.17, 0.607, 0.607], [0.20, 0.20, 0.535], color=INK, lw=0.9)
    arrow(ax, (0.607, 0.535), (0.63, 0.535))
    arrow(ax, (0.585, 0.56), (0.63, 0.36))
    arrow(ax, (0.80, 0.86), (0.875, 0.855))
    arrow(ax, (0.80, 0.80), (0.875, 0.735))
    arrow(ax, (0.80, 0.585), (0.875, 0.59))
    arrow(ax, (0.80, 0.335), (0.875, 0.335))
    ax.text(0.5, 0.115, "Development projects are used only to build the rules and prompts; every result is "
            "measured on the 200 study projects with the locked tool.", ha="center", fontsize=7.6,
            style="italic", color=GREY)
    fig.savefig(OUT / "Figure 1 - Study overview.png", bbox_inches="tight", facecolor="white")
    plt.close(fig)


def figure_event():
    """Figure 2: the four conditions that define a drift event."""
    fig, ax = plt.subplots(figsize=(9, 2.9))
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 3)
    ax.axis("off")
    ax.plot([0.4, 9.6], [1.6, 1.6], color=LIGHT, lw=2, zorder=1)
    points = [(1.2, "", GREY, ""), (2.6, "c−1", GREEN, "instruction\npasses its check"),
              (4.0, "c", VERMILLION, "fails; the commit\nchanged the evidence file;\nREADME line unchanged"),
              (5.6, "", GREY, ""), (6.8, "", GREY, ""), (8.4, "f", BLUE, "line edited or removed,\n"
                                                                       "or check passes again")]
    for x, lab, colr, text in points:
        ax.scatter([x], [1.6], s=150 if lab else 50, color=colr, zorder=3)
        if lab:
            ax.text(x, 1.95, lab, ha="center", fontsize=11, weight="bold", color=colr)
            ax.text(x, 1.2, text, ha="center", va="top", fontsize=8, color=INK, linespacing=1.2)
    ax.annotate("", xy=(8.4, 2.55), xytext=(4.0, 2.55),
                arrowprops=dict(arrowstyle="<->", color=VERMILLION, lw=1.2))
    ax.text(6.2, 2.65, "drift event: duration in days and commits (censored if still open)",
            ha="center", fontsize=8.5, color=VERMILLION)
    ax.text(0.4, 2.0, "first-parent\ncommits", fontsize=7.5, color=GREY, va="bottom")
    fig.savefig(OUT / "Figure 2 - Drift event.png", bbox_inches="tight", facecolor="white")
    plt.close(fig)


def figure_tool():
    """Figure 3: the steps of the released tool."""
    steps = [("1 Extract", "claims of\n7 types", BLUE), ("2 Link", "evidence\nfile", BLUE),
             ("3 Replay", "history,\ncommit by commit", BLUE), ("4 Attribute", "four\nconditions", BLUE),
             ("5 Triage", "duplicates,\nbuilt-ins, generated", BLUE), ("6 Judge", "LLM agent,\n3 runs, majority", GREEN),
             ("7 Suggest", "repair with\nthe code change", GREEN), ("8 Review", "person accepts,\nedits or rejects", ORANGE)]
    fig, ax = plt.subplots(figsize=(10, 1.9))
    ax.set_xlim(0, 8)
    ax.set_ylim(0, 1.6)
    ax.axis("off")
    for i, (t, s, c) in enumerate(steps):
        ax.add_patch(FancyBboxPatch((i + 0.06, 0.35), 0.86, 0.95, boxstyle="round,pad=0.01,rounding_size=0.05",
                                    fc="white", ec=c, lw=1.3))
        ax.text(i + 0.49, 1.15, t, ha="center", va="top", fontsize=8.8, weight="bold", color=c)
        ax.text(i + 0.49, 0.85, s, ha="center", va="top", fontsize=7.4, color=INK, linespacing=1.2)
        if i < 7:
            arrow(ax, (i + 0.92, 0.82), (i + 1.06, 0.82))
    ax.text(2.5, 0.12, "Rule-based detection: no language model, no cost", ha="center", fontsize=8, color=BLUE)
    ax.text(6.5, 0.12, "Language model and human decision", ha="center", fontsize=8, color=GREEN)
    fig.savefig(OUT / "Figure 3 - ASTRAY steps.png", bbox_inches="tight", facecolor="white")
    plt.close(fig)


def figure_types():
    """Figure 4: drift rate by claim type (from rq1_by_type.csv)."""
    rows = list(csv.DictReader(open(ANALYSIS / "RQ1 RQ2" / "rq1_by_type.csv", encoding="utf-8")))
    rows.sort(key=lambda r: float(r["rate"]))
    fig, ax = plt.subplots(figsize=(7, 3.4))
    names = [r["name"] for r in rows]
    rates = [100 * float(r["rate"]) for r in rows]
    ax.barh(names, rates, color=BLUE, height=0.6)
    for i, r in enumerate(rows):
        ax.text(rates[i] + 0.15, i, f"{rates[i]:.1f}%  ({r['drifted']} of {int(r['claims']):,} claims)",
                va="center", fontsize=8.5, color=INK)
    ax.set_xlim(0, 12)
    ax.set_xlabel("Internal claims that drifted at least once (%)")
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    fig.savefig(OUT / "Figure 4 - Drift by claim type.png", bbox_inches="tight", facecolor="white")
    plt.close(fig)


def figure_detection():
    """Figure 6: weighted precision, recall and F1.

    Values: D-I - Analysis/Hand Check/RQ3 Results.md, READU Run/READU Results.md (locked rule),
    LLM Judges/Judge Results.md (D5, J2 DeepSeek V4 Pro).
    """
    tools = ["DOCER", "READU", "ASTRAY", "ASTRAY + judge"]
    values = {"Precision": [0.12, 0.47, 0.89, 0.96], "Recall": [0.38, 0.65, 0.70, 0.70],
              "F1": [0.19, 0.54, 0.78, 0.81]}
    colours = {"Precision": BLUE, "Recall": ORANGE, "F1": GREEN}
    fig, ax = plt.subplots(figsize=(7, 3.3))
    w = 0.25
    for k, (m, vals) in enumerate(values.items()):
        xs = [i + (k - 1) * w for i in range(len(tools))]
        ax.bar(xs, vals, w, label=m, color=colours[m])
        for x, v in zip(xs, vals):
            ax.text(x, v + 0.015, f"{v:.2f}", ha="center", fontsize=8)
    ax.set_xticks(range(len(tools)), tools)
    ax.set_ylim(0, 1.08)
    ax.set_ylabel("Weighted estimate")
    ax.legend(frameon=False, ncol=3, loc="upper left")
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    fig.savefig(OUT / "Figure 6 - Detection compared.png", bbox_inches="tight", facecolor="white")
    plt.close(fig)


def figure_repair():
    """Figure 7: correct repairs of 31 events. Values: D-I - Analysis/RQ4 Repair/RQ4 Results.md."""
    models = ["DeepSeek V4.1 Flash", "DeepSeek V4 Pro", "Qwen2.5-Coder-7B"]
    r1, r2 = [27, 27, 21], [14, 15, 16]
    fig, ax = plt.subplots(figsize=(7, 3.1))
    w = 0.36
    for k, (vals, lab, c) in enumerate(((r1, "R1: with the code change", BLUE),
                                         (r2, "R2: without the code change", SKY))):
        xs = [i + (k - 0.5) * w for i in range(3)]
        ax.bar(xs, vals, w, label=lab, color=c)
        for x, v in zip(xs, vals):
            ax.text(x, v + 0.4, f"{v} ({100 * v / 31:.0f}%)", ha="center", fontsize=8)
    ax.set_xticks(range(3), models)
    ax.set_ylim(0, 33)
    ax.set_ylabel("Repairs accepted by both researchers (of 31)")
    ax.legend(frameon=False, loc="upper right")
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    fig.savefig(OUT / "Figure 7 - Repairs.png", bbox_inches="tight", facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    figure_overview()
    figure_event()
    figure_tool()
    figure_types()
    shutil.copyfile(ANALYSIS / "RQ1 RQ2" / "Figure - Time to fix (Kaplan-Meier).png",
                    OUT / "Figure 5 - Time to fix.png")
    figure_detection()
    figure_repair()
    print("Figures written to", OUT)
