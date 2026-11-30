"""Draw the figures from analysis/results.json (run analyze.py first). Each figure is a separate file.  Usage: python3 analysis/figures.py"""
import json
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = os.path.dirname(__file__)
R = json.load(open(os.path.join(HERE, "results.json")))["experiment1"]
INK, MUTED, GRID = "#0b0b0b", "#52514e", "#e3e2dd"
WHO = [("human", "People", "#52514e"), ("task_directed", "Task-directed", "#2a78d6"), ("overlap_area", "Largest overlap", "#eb6834"), ("nearest", "Nearest-first", "#1baf7a"), ("uniform", "Uniform", "#eda100")]
BLOCKS = [("all", "All trials"), ("closest_cannot_change", "Closest object\ncannot change the answer"), ("closest_is_informative", "Closest object\nis informative")]
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "axes.edgecolor": GRID, "axes.labelcolor": MUTED, "xtick.color": MUTED, "ytick.color": MUTED, "text.color": INK})


def style(ax):
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.yaxis.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    ax.tick_params(length=0)


def grouped(ax, key, title):
    w = 0.15
    for j, (who, label, col) in enumerate(WHO):
        vals = [100 * R[b][who][key] for b, _ in BLOCKS]
        xs = [i + (j - (len(WHO) - 1) / 2) * (w + 0.02) for i in range(len(BLOCKS))]
        ax.bar(xs, vals, w, color=col, label=label, linewidth=0)
        for x, v in zip(xs, vals):
            ax.text(x, v + 1.5, "%.0f" % v, ha="center", va="bottom", fontsize=7.5, color=INK)
    ax.set_xticks(range(len(BLOCKS)))
    ax.set_xticklabels([l for _, l in BLOCKS])
    ax.set_ylim(0, 112)
    ax.set_yticks([0, 25, 50, 75, 100])
    ax.set_ylabel("% of trials")
    ax.set_title(title, loc="left", fontsize=10, fontweight="bold")
    style(ax)


# one figure per measure, each saved to its own file
for key, title, fname in (("first_crossing", "First check is an object that could collide", "fig_first_check.png"),
                          ("accuracy", "Fits / collides answer is correct", "fig_accuracy.png")):
    fig, ax = plt.subplots(figsize=(6.6, 4.1))
    grouped(ax, key, title)
    ax.legend(frameon=False, ncol=5, loc="upper left", bbox_to_anchor=(0, -0.2), handlelength=1, columnspacing=1.2)
    fig.tight_layout()
    fig.savefig(os.path.join(HERE, fname), dpi=200)
    plt.close(fig)

# how many participants each model fits best (see fit_models in analyze.py for the rule)
LABEL = {m: l for m, l, _ in WHO}
COLOR = {m: c for m, _, c in WHO}


def best_model_figure(counts, n, title, fname):
    cats = [m for m, _, _ in WHO[1:]] + sorted(k for k in counts if "+" in k)
    # put a tie between two models right after the first of them
    cats = sorted(cats, key=lambda k: ([m for m, _, _ in WHO].index(k.split("+")[0]), "+" in k))
    cats = [k for k in cats if "+" not in k or counts.get(k, 0) > 0]
    fig, ax = plt.subplots(figsize=(1.25 * len(cats) + 1.6, 3.9))
    for x, k in enumerate(cats):
        v = counts.get(k, 0)
        ax.bar(x, v, 0.62, color=COLOR.get(k, "#8a8983"), linewidth=0)
        ax.text(x, v + 0.12, str(v), ha="center", va="bottom", fontsize=9, color=INK)
    names = [LABEL[k].replace(" ", "\n").replace("-", "-\n") if k in LABEL else "Tied:\n" + " /\n".join(LABEL[m].lower() for m in k.split("+")) for k in cats]
    ax.set_xticks(range(len(cats)))
    ax.set_xticklabels(names)
    ax.set_ylim(0, max(counts.values()) + 1.2)
    ax.set_yticks(range(0, max(counts.values()) + 2, 1 if n <= 12 else 2))
    ax.set_ylabel("number of participants (of %d)" % n)
    ax.set_title(title, loc="left", fontsize=10, fontweight="bold")
    style(ax)
    fig.tight_layout()
    fig.savefig(os.path.join(HERE, fname), dpi=200)
    plt.close(fig)


best_model_figure(R["best_model_counts"], R["n_participants"], "Experiment 1: best-fitting model per participant", "fig_best_model.png")

# per participant: what the first check was on the trials where the closest object cannot change the answer
P = sorted(R["participants"].items(), key=lambda kv: (-kv[1]["decoy_first_counts"]["could_collide"], kv[1]["decoy_first_counts"]["other"]))
CATS = [("could_collide", "An object that could collide", "#2a78d6"), ("nearest", "The nearest object (cannot collide)", "#eb6834"), ("other", "Something else", "#b5b4ae")]
fig, ax = plt.subplots(figsize=(7.2, 0.36 * len(P) + 1.7))
for i, (sid, p) in enumerate(P):
    y, left, c = len(P) - 1 - i, 0, p["decoy_first_counts"]
    for key, label, col in CATS:
        if c[key]:
            ax.barh(y, c[key], 0.68, left=left, color=col, edgecolor="white", linewidth=1.2)
            ax.text(left + c[key] / 2, y, str(c[key]), ha="center", va="center", fontsize=8, color="white" if key != "other" else INK)
        left += c[key]
for key, label, col in CATS:  # legend entries
    ax.barh(-5, 0, color=col, label=label)
n_decoy = P[0][1]["decoy_first_counts"]["n"]
ax.set_ylim(-0.6, len(P) - 0.4)
ax.set_yticks(range(len(P)))
ax.set_yticklabels([sid[:4] for sid, _ in P][::-1], fontfamily="DejaVu Sans Mono")
ax.set_xlim(0, n_decoy)
ax.set_xticks(range(0, n_decoy + 1, 3))
ax.set_xlabel("number of trials (of %d per participant)" % n_decoy)
ax.set_title("First check when the closest object cannot change the answer", loc="left", fontsize=10, fontweight="bold")
for sp in ("top", "right", "left"):
    ax.spines[sp].set_visible(False)
ax.tick_params(length=0)
ax.legend(frameon=False, ncol=3, loc="upper left", bbox_to_anchor=(-0.02, -0.22), handlelength=1, columnspacing=1.2, fontsize=8)
fig.tight_layout()
fig.savefig(os.path.join(HERE, "fig_participants.png"), dpi=200)
plt.close(fig)

# what people did once the answer was certain
T = R["stopping"]
KINDS = [("hit", "A checked object\ncollides"), ("clear", "Everything that could\ncollide is cleared")]
fig, ax = plt.subplots(figsize=(5.2, 3.9))
for x, (k, label) in enumerate(KINDS):
    v = 100 * T[k]["immediate_rate"]
    ax.bar(x, v, 0.55, color="#2a78d6", linewidth=0)
    ax.text(x, v + 1.5, "%.0f%%" % v, ha="center", va="bottom", fontsize=9, color=INK)
    ax.text(x, 4, "%d of %d trials" % (T[k]["answered_immediately"], T[k]["n"]), ha="center", va="bottom", fontsize=8, color="white")
ax.set_xticks(range(len(KINDS)))
ax.set_xticklabels([l for _, l in KINDS])
ax.set_xlim(-0.6, len(KINDS) - 0.4)
ax.set_ylim(0, 112)
ax.set_yticks([0, 25, 50, 75, 100])
ax.set_ylabel("% answered without another check")
ax.set_title("Once the answer is certain, do people answer right away?", loc="left", fontsize=10, fontweight="bold")
style(ax)
fig.tight_layout()
fig.savefig(os.path.join(HERE, "fig_stopping.png"), dpi=200)
fig = plt.figure()
plt.close(fig)

# Experiment 2: one figure per measure
R2 = json.load(open(os.path.join(HERE, "results.json")))["experiment2"]
if R2.get("n_participants"):
    def exp2_bars(values, title, fname, ylabel="% of trials"):
        fig, ax = plt.subplots(figsize=(5.6, 3.9))
        for j, (who, label, col) in enumerate(WHO):
            ax.bar(j, values[who], 0.62, color=col, linewidth=0)
            ax.text(j, values[who] + 1.5, "%.0f" % values[who], ha="center", va="bottom", fontsize=8, color=INK)
        ax.set_xticks(range(len(WHO)))
        ax.set_xticklabels([l.replace(" ", "\n").replace("-", "-\n") for _, l, _ in WHO])
        ax.set_ylim(0, 112)
        ax.set_yticks([0, 25, 50, 75, 100])
        ax.set_ylabel(ylabel)
        ax.set_title(title, loc="left", fontsize=10, fontweight="bold")
        style(ax)
        fig.tight_layout()
        fig.savefig(os.path.join(HERE, fname), dpi=200)
        plt.close(fig)

    h = R2["human"]
    exp2_bars({"human": 100 * h["first_top_p"], **{m: 100 * R2[m]["first_top_p"] for m, _, _ in WHO[1:]}},
              "Experiment 2: first check is the object most likely to collide", "fig_exp2_first_most_likely.png")
    exp2_bars({"human": 100 * h["first_nearest"], **{m: 100 * R2[m]["first_nearest"] for m, _, _ in WHO[1:]}},
              "Experiment 2: first check is the nearest object", "fig_exp2_first_nearest.png")
    best_model_figure(R2["best_model_counts"], R2["n_participants"], "Experiment 2: best-fitting model per participant", "fig_exp2_best_model.png")
    exp2_bars({"human": 100 * h["correct"], **{m: 100 * R2[m]["accuracy"] for m, _, _ in WHO[1:]}},
              "Experiment 2: fits / collides answer is correct", "fig_exp2_accuracy.png")
print("wrote fig_first_check.png, fig_accuracy.png, fig_best_model.png, fig_participants.png, fig_stopping.png and the fig_exp2_*.png files")
