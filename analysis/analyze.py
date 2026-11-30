"""Compare participants with the three models. Prints tables and writes analysis/results.json.

Usage:
  python3 backend/load_responses.py data/responses.csv > data/responses.json
  python3 analysis/analyze.py data/responses.json [--exclude-sid PREFIX ...] [--max-uncued 0.33]

--exclude-sid   drop participants whose id starts with PREFIX (e.g. the author's own run)
--max-uncued    drop participants who made more than this fraction of their checks on the uncued side
"""
import argparse
import json
import math
import os
import random
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(__file__))
import models as M

DECOY_TYPES = ("critical", "critical2")  # trials where the closest object cannot change the answer
TYPES = ("critical", "critical2", "congruent", "congruent2")


def mean(xs):
    xs = list(xs)
    return sum(xs) / len(xs) if xs else float("nan")


def load(path, exclude, max_uncued):
    sessions = json.load(open(path))
    keep, dropped = [], []
    for s in sessions:
        checks = [c for t in s["trials"] for c in t["checks"]]
        s["uncued_rate"] = mean(not c["onCuedSide"] for c in checks) if checks else 0.0
        why = None
        if not s["complete"]:
            why = "incomplete"
        elif any(s["sid"].startswith(p) for p in exclude):
            why = "excluded by id"
        elif max_uncued is not None and s["uncued_rate"] > max_uncued:
            why = "uncued-side checks %.0f%%" % (100 * s["uncued_rate"])
        (dropped if why else keep).append((s, why))
    return [s for s, _ in keep], dropped


def fit_models(trials):
    """Which model best describes one participant's first checks.

    Each model is given a lapse rate eps: on a fraction eps of trials the first check is a random one of the six objects.
        P(check object i) = (1 - eps) * P_model(i) + eps / 6
    eps is fit by maximum likelihood (grid search) separately for each model. The uniform model has no free parameter.
    Models are compared with BIC = k ln(n) - 2 ln(L); the smallest BIC wins. `margin` is the BIC gap to the runner-up
    (a gap under 2 means the two models are not really separable for this participant).
    `trials` is a list of (probability each model gives to the object actually checked first), one dict per trial.
    """
    n = len(trials)
    out = {}
    for m in M.MODELS:
        if m == "uniform":
            out[m] = {"loglik": sum(math.log(t[m]) for t in trials), "eps": None, "k": 0}
            continue
        best = max(((sum(math.log((1 - e) * t[m] + e * t["uniform"]) for t in trials), e) for e in [i / 200 for i in range(1, 200)]), key=lambda x: x[0])
        out[m] = {"loglik": best[0], "eps": best[1], "k": 1}
    for m in out:
        out[m]["bic"] = out[m]["k"] * math.log(n) - 2 * out[m]["loglik"]
    order = sorted(out, key=lambda m: out[m]["bic"])
    margin = out[order[1]]["bic"] - out[order[0]]["bic"]
    # models within 2 BIC points of the best one are counted as tied with it
    tied = [m for m in M.MODELS if out[m]["bic"] - out[order[0]]["bic"] < 2]
    return {"best": order[0], "runner_up": order[1], "margin": margin, "category": "+".join(tied), "n_trials": n, "models": out}


def count_categories(fits):
    """Number of participants per best-fitting model; tied models form their own category, e.g. 'task_directed+overlap_area'."""
    counts = {m: 0 for m in M.MODELS}
    for f in fits:
        counts[f["category"]] = counts.get(f["category"], 0) + 1
    return counts


def stopping(rows):
    """What people did once the answer was certain. `rows` need settled_at, settled_kind, seq, correct."""
    out = {}
    for kind in ("hit", "clear", "any"):
        r = [x for x in rows if x["settled_at"] is not None and (kind == "any" or x["settled_kind"] == kind)]
        now = [x for x in r if x["settled_at"] == len(x["seq"])]
        out[kind] = {"n": len(r), "answered_immediately": len(now), "checked_again": len(r) - len(now),
                     "immediate_rate": mean(x["settled_at"] == len(x["seq"]) for x in r),
                     "correct_when_settled": mean(x["correct"] for x in r)}
    open_ = [x for x in rows if x["settled_at"] is None]
    out["never_settled"] = {"n": len(open_), "checks_left": sum(len(x["seq"]) < M.MAX_CHECKS for x in open_),
                            "budget_used": sum(len(x["seq"]) >= M.MAX_CHECKS for x in open_), "correct": mean(x["correct"] for x in open_)}
    out["n_trials"] = len(rows)
    return out


def crossing(o):
    return 0.0 < o["p"] < 1.0


def analyse_trial(t, cache):
    """Attach model predictions to one human trial. `cache` shares simulations between people who saw the same item."""
    key = (t["layout"], t["cue"]) if all("tx" in o for o in t["objects"]) and t.get("truthDraws") is None else None
    objs = M.prepare(t["objects"], t["cue"])
    if key is None or key not in cache:
        pred = {m: M.model_summary(m, objs) for m in M.MODELS}
        if key is not None:
            cache[key] = pred
    else:
        pred = cache[key]
    by_id = {o["id"]: o for o in objs}
    seq = [c["o"] for c in t["checks"]]
    first = by_id[seq[0]] if seq else None
    nearest = min(objs, key=lambda o: o["d"])
    # what an ideal responder would answer after the participant's own reveals
    rng = random.Random(hash((t["layout"], t["cue"], tuple(seq))) & 0xFFFFFFFF)
    ideal = mean(M.respond(objs, seq, rng) == t["truth"] for _ in range(50))
    # was the answer already settled when they stopped / did they keep checking after it was settled?
    settled_at = next((k for k in range(len(seq) + 1) if M.error(M.p_collide(objs, seq[:k])) < 1e-12), None)
    return {
        "objs": objs, "pred": pred, "first": first, "nearest": nearest, "seq": seq, "ideal": ideal,
        "settled_at": settled_at,
        # how the answer became certain: a checked object collides ("hit"), or everything that could collide was cleared ("clear")
        "settled_kind": None if settled_at is None else ("hit" if any(by_id[i]["hit"] for i in seq[:settled_at]) else "clear"),
        "first_crossing": bool(first and crossing(first)),
        "first_nearest": bool(first and first["id"] == nearest["id"]),
        "first_cued_side": bool(first and first["side"] == t["cue"]),
    }


def model_first_rate(pred, objs, test):
    """Probability that a model's first check satisfies `test` (0 when the model makes no check)."""
    by_id = {o["id"]: o for o in objs}
    return sum(p for i, p in pred["first"].items() if test(by_id[i]))


def experiment1(sessions):
    cache = {}
    rows = []  # one row per human trial
    for s in sessions:
        for t in s["trials"]:
            a = analyse_trial(t, cache)
            rows.append({"sid": s["sid"], "group": s["group"], "type": t["cuedType"], "layout": t["layout"], "cue": t["cue"],
                         "correct": t["correct"], "n_checks": t["nChecks"], **a})
    out = {"n_participants": len(sessions), "n_trials": len(rows)}

    def block(name, sel):
        r = [x for x in rows if sel(x)]
        nearest_id = lambda x: x["nearest"]["id"]
        res = {
            "n_trials": len(r),
            "human": {
                "first_crossing": mean(x["first_crossing"] for x in r),
                "first_nearest": mean(x["first_nearest"] for x in r),
                "first_cued_side": mean(x["first_cued_side"] for x in r),
                "accuracy": mean(x["correct"] for x in r),
                "n_checks": mean(x["n_checks"] for x in r),
                "accuracy_ideal_given_own_checks": mean(x["ideal"] for x in r),
            },
        }
        for m in M.MODELS:
            res[m] = {
                "first_crossing": mean(model_first_rate(x["pred"][m], x["objs"], crossing) for x in r),
                "first_nearest": mean(model_first_rate(x["pred"][m], x["objs"], lambda o, x=x: o["id"] == nearest_id(x)) for x in r),
                "first_cued_side": mean(model_first_rate(x["pred"][m], x["objs"], lambda o, x=x: o["side"] == x["cue"]) for x in r),
                "accuracy": mean(x["pred"][m]["accuracy"] for x in r),
                "n_checks": mean(x["pred"][m]["n_checks"] for x in r),
            }
        out[name] = res
        return res

    block("all", lambda x: True)
    block("closest_cannot_change", lambda x: x["type"] in DECOY_TYPES)
    block("closest_is_informative", lambda x: x["type"] not in DECOY_TYPES)
    for ty in TYPES:
        block("type_" + ty, lambda x, ty=ty: x["type"] == ty)

    # per participant: mean probability the model gives to the participant's own first check
    # (task_directed and nearest put all their probability on one object unless there is a tie; uniform gives 1/6)
    per = {}
    for s in sessions:
        r = [x for x in rows if x["sid"] == s["sid"]]
        d = [x for x in r if x["type"] in DECOY_TYPES]
        settled = [x for x in r if x["settled_at"] is not None]
        per[s["sid"]] = {
            "group": s["group"], "touch": s.get("coarsePointer", False), "uncued_rate": s["uncued_rate"],
            "accuracy": mean(x["correct"] for x in r), "n_checks": mean(x["n_checks"] for x in r),
            "first_crossing": mean(x["first_crossing"] for x in r),
            "decoy_trials_first_nearest": mean(x["first_nearest"] for x in d),
            "critical_first_nearest": mean(x["first_nearest"] for x in r if x["type"] == "critical"),
            "critical2_first_nearest": mean(x["first_nearest"] for x in r if x["type"] == "critical2"),
            "agree": {m: mean(x["pred"][m]["first"].get(x["first"]["id"], 0.0) if x["first"] else float(not x["pred"][m]["first"]) for x in r) for m in M.MODELS},
            "agree_decoy_trials": {m: mean(x["pred"][m]["first"].get(x["first"]["id"], 0.0) if x["first"] else float(not x["pred"][m]["first"]) for x in d) for m in M.MODELS},
            # plain counts on the trials where the closest object cannot change the answer
            "decoy_first_counts": {"could_collide": sum(x["first_crossing"] for x in d), "nearest": sum(x["first_nearest"] and not x["first_crossing"] for x in d),
                                   "other": sum(not x["first_crossing"] and not x["first_nearest"] for x in d), "n": len(d)},
            "fit": fit_models([{m: (x["pred"][m]["first"].get(x["first"]["id"], 0.0) if m != "uniform" else 1.0 / len(x["objs"])) for m in M.MODELS} for x in r if x["first"]]),
            "stopped_when_settled": mean(x["settled_at"] == len(x["seq"]) for x in settled),
            "n_settled": len(settled),
            "answered_unsettled_with_checks_left": sum(1 for x in r if x["settled_at"] is None and len(x["seq"]) < M.MAX_CHECKS),
            "strategy": s.get("strategy", ""),
        }
    out["participants"] = per
    out["stopping"] = stopping(rows)
    for s in sessions:
        per[s["sid"]]["stopping"] = stopping([x for x in rows if x["sid"] == s["sid"]])
    out["best_model_counts"] = count_categories(p["fit"] for p in per.values())

    # cue effect on the same layout: does the side of the first check follow the cue?
    side = defaultdict(lambda: defaultdict(list))
    for x in rows:
        if x["first"]:
            side[x["layout"]][x["cue"]].append(x["first"]["side"] == "L")
    both = {k: v for k, v in side.items() if "L" in v and "R" in v}
    out["cue_effect"] = {
        "layouts_seen_under_both_cues": len(both),
        "first_check_on_left_when_left_cued": mean(mean(v["L"]) for v in both.values()),
        "first_check_on_left_when_right_cued": mean(mean(v["R"]) for v in both.values()),
        "observations_per_item": {"min": min(len(v) for k in side.values() for v in k.values()), "max": max(len(v) for k in side.values() for v in k.values())},
    }
    return out


def experiment2(sessions):
    cache, rows = {}, []
    for s in sessions:
        for t in s["trials"]:
            a = analyse_trial(t, cache)
            X = [o for o in a["objs"] if crossing(o)]
            top_p, big_u, top_a = max(X, key=lambda o: o["p"]), max(X, key=lambda o: o["u"]), max(X, key=lambda o: o["area"])
            f = a["first"]
            rows.append({"sid": s["sid"], "correct": t["correct"], "n_checks": t["nChecks"], "k": len(X), "first_id": f["id"] if f else None,
                         "first_nearest": bool(f and f["id"] == a["nearest"]["id"]), "first_top_p": bool(f and f["id"] == top_p["id"]),
                         "first_biggest": bool(f and f["id"] == big_u["id"]), "first_top_area": bool(f and f["id"] == top_a["id"]), "first_crossing": a["first_crossing"],
                         "top_area_is_top_p": top_a["id"] == top_p["id"], "top_area_is_biggest": top_a["id"] == big_u["id"], "layout": t["layout"],
                         "top_p_is_biggest": top_p["id"] == big_u["id"], "ideal": a["ideal"],
                         "pred": a["pred"], "objs": a["objs"], "top_p": top_p["id"], "nearest": a["nearest"]["id"],
                         "settled_at": a["settled_at"], "settled_kind": a["settled_kind"], "seq": a["seq"]})
    if not rows:
        return {"n_participants": 0}
    res = {"n_participants": len(sessions), "n_trials": len(rows),
           "human": {k: mean(x[k] for x in rows) for k in ("first_nearest", "first_top_p", "first_top_area", "first_biggest", "first_crossing", "correct", "n_checks", "ideal")},
           "rules_disagree": {name: {"n_trials": sum(sel(x) for x in rows), "n_layouts": len({x["layout"] for x in rows if sel(x)}),
                                     "first_top_p": mean(x["first_top_p"] for x in rows if sel(x)), "first_top_area": mean(x["first_top_area"] for x in rows if sel(x)),
                                     "first_biggest": mean(x["first_biggest"] for x in rows if sel(x))}
                              for name, sel in (("top_area_vs_top_p", lambda x: not x["top_area_is_top_p"]), ("top_area_vs_biggest", lambda x: not x["top_area_is_biggest"]),
                                                ("top_p_vs_biggest", lambda x: not x["top_p_is_biggest"]))},
           "trials_where_top_p_is_not_biggest": {"n": sum(not x["top_p_is_biggest"] for x in rows),
                                                 "first_top_p": mean(x["first_top_p"] for x in rows if not x["top_p_is_biggest"]),
                                                 "first_biggest": mean(x["first_biggest"] for x in rows if not x["top_p_is_biggest"])}}
    for m in M.MODELS:
        res[m] = {"first_nearest": mean(x["pred"][m]["first"].get(x["nearest"], 0.0) for x in rows),
                  "first_top_p": mean(x["pred"][m]["first"].get(x["top_p"], 0.0) for x in rows),
                  "accuracy": mean(x["pred"][m]["accuracy"] for x in rows),
                  "agree": mean(x["pred"][m]["first"].get(x["first_id"], 0.0) for x in rows if x["first_id"] is not None)}
    res["stopping"] = stopping(rows)
    fits = {s["sid"]: fit_models([{m: (x["pred"][m]["first"].get(x["first_id"], 0.0) if m != "uniform" else 1.0 / len(x["objs"])) for m in M.MODELS} for x in rows if x["sid"] == s["sid"] and x["first_id"] is not None]) for s in sessions}
    res["fits"] = fits
    res["best_model_counts"] = count_categories(fits.values())
    res["participants"] = {s["sid"]: {k: mean(x[k] for x in rows if x["sid"] == s["sid"]) for k in ("first_nearest", "first_top_p", "first_top_area", "first_biggest", "correct", "n_checks")} | {"strategy": s.get("strategy", "")} for s in sessions}
    return res


def pct(v):
    return "  -  " if v != v else "%4.0f%%" % (100 * v)


def report(r1, r2, dropped):
    print("EXPERIMENT 1: %d participants, %d trials" % (r1["n_participants"], r1["n_trials"]))
    for s, why in dropped:
        print("  dropped %s (exp %s): %s" % (s["sid"], s.get("exp", 1), why))
    for name, label in (("all", "all trials"), ("closest_cannot_change", "closest object cannot change the answer"), ("closest_is_informative", "closest object is informative")):
        b = r1[name]
        print("\n%s (%d trials)" % (label, b["n_trials"]))
        print("  %-15s %10s %10s %10s %9s %8s" % ("", "1st cross", "1st near", "1st cued", "accuracy", "checks"))
        for who in ("human",) + M.MODELS:
            x = b[who]
            print("  %-15s %10s %10s %10s %9s %8.2f" % (who, pct(x["first_crossing"]), pct(x["first_nearest"]), pct(x["first_cued_side"]), pct(x["accuracy"]), x["n_checks"]))
        print("  ideal response given participants' own checks: %s" % pct(b["human"]["accuracy_ideal_given_own_checks"]))
    print("\nper participant (mean probability each model gives to the participant's first check; decoy = trials where closest cannot change the answer)")
    print("  %-9s %3s %5s %6s | %-23s | %-23s | %9s %9s | %s" % ("sid", "grp", "acc", "uncued", "all: TD area near unif", "decoy: TD area near unif", "crit near", "crit2 near", "stopped when settled"))
    for sid, p in r1["participants"].items():
        a, d = p["agree"], p["agree_decoy_trials"]
        print("  %-9s %3s %5s %6s | %5s %5s %5s %5s | %5s %5s %5s %5s | %9s %9s | %s of %d; unsettled+checks left: %d" % (
            sid, p["group"], pct(p["accuracy"]), pct(p["uncued_rate"]), pct(a["task_directed"]), pct(a["overlap_area"]), pct(a["nearest"]), pct(a["uniform"]),
            pct(d["task_directed"]), pct(d["overlap_area"]), pct(d["nearest"]), pct(d["uniform"]), pct(p["critical_first_nearest"]), pct(p["critical2_first_nearest"]),
            pct(p["stopped_when_settled"]), p["n_settled"], p["answered_unsettled_with_checks_left"]))
    print("\nbest-fitting model per participant (lapse-rate likelihood on first checks, compared by BIC)")
    for sid, p in r1["participants"].items():
        f = p["fit"]
        print("  %-9s %-28s (BIC gap to %s: %.1f)  " % (sid, f["category"], f["runner_up"], f["margin"]) + "  ".join("%s %.1f" % (m[:4], f["models"][m]["bic"]) for m in M.MODELS))
    print("  counts: " + ", ".join("%s %d" % kv for kv in r1["best_model_counts"].items()))
    print_stopping("Experiment 1", r1["stopping"])
    print("  per participant: answered immediately / trials where the answer became certain  (hit | clear) ; answered while still open with checks left")
    for sid, p in r1["participants"].items():
        t = p["stopping"]
        print("    %-9s %2d/%2d | %2d/%2d ; %d" % (sid, t["hit"]["answered_immediately"], t["hit"]["n"], t["clear"]["answered_immediately"], t["clear"]["n"], t["never_settled"]["checks_left"]))
    c = r1["cue_effect"]
    print("\ncue effect on layouts seen under both cues (%d layouts; %d-%d people per layout x cue):" % (c["layouts_seen_under_both_cues"], c["observations_per_item"]["min"], c["observations_per_item"]["max"]))
    print("  first check on the LEFT side: %s when left is cued, %s when right is cued" % (pct(c["first_check_on_left_when_left_cued"]), pct(c["first_check_on_left_when_right_cued"])))
    print("\nEXPERIMENT 2: %d participants" % r2["n_participants"])
    if r2["n_participants"]:
        h = r2["human"]
        print("  human  first check: nearest %s, most likely to collide %s, largest overlap area %s, biggest region %s | accuracy %s (ideal given own checks %s)" % (pct(h["first_nearest"]), pct(h["first_top_p"]), pct(h["first_top_area"]), pct(h["first_biggest"]), pct(h["correct"]), pct(h["ideal"])))
        for name, d in r2["rules_disagree"].items():
            print("  where %s pick different objects (%d trials, %d layouts): most likely %s, largest overlap %s, biggest region %s" % (name.replace("_", " "), d["n_trials"], d["n_layouts"], pct(d["first_top_p"]), pct(d["first_top_area"]), pct(d["first_biggest"])))
        for sid, q in r2["participants"].items():
            print("  %-9s most likely %s, largest overlap %s, biggest %s, nearest %s | accuracy %s | %s" % (sid, pct(q["first_top_p"]), pct(q["first_top_area"]), pct(q["first_biggest"]), pct(q["first_nearest"]), pct(q["correct"]), q["strategy"][:60]))
        print_stopping("Experiment 2", r2["stopping"])
        for sid, f in r2["fits"].items():
            print("  %-9s %s" % (sid, f["category"]))
        print("  counts: " + ", ".join("%s %d" % kv for kv in r2["best_model_counts"].items()))
        for m in M.MODELS:
            print("  %-14s first check: nearest %s, most likely %s | accuracy %s | mean probability given to people's first check %s" % (m, pct(r2[m]["first_nearest"]), pct(r2[m]["first_top_p"]), pct(r2[m]["accuracy"]), pct(r2[m]["agree"])))


def print_stopping(name, t):
    print("\nwhat people did once the answer was certain (%s, %d trials)" % (name, t["n_trials"]))
    for kind, label in (("hit", "a checked object collides"), ("clear", "everything that could collide is cleared")):
        k = t[kind]
        print("  %-42s %3d trials: answered immediately %s, checked again %d, answer correct %s" % (label, k["n"], pct(k["immediate_rate"]), k["checked_again"], pct(k["correct_when_settled"])))
    u = t["never_settled"]
    print("  answer never became certain                %3d trials: %d with a check left, %d with both checks used; answer correct %s" % (u["n"], u["checks_left"], u["budget_used"], pct(u["correct"])))


def strip(o):
    if isinstance(o, dict):
        return {str(k): strip(v) for k, v in o.items()}
    if isinstance(o, float) and o != o:
        return None
    return o


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("responses")
    ap.add_argument("--exclude-sid", nargs="*", default=[])
    ap.add_argument("--max-uncued", type=float, default=None)
    ap.add_argument("--out", default=os.path.join(os.path.dirname(__file__), "results.json"))
    a = ap.parse_args()
    kept, dropped = load(a.responses, a.exclude_sid, a.max_uncued)
    r1 = experiment1([s for s in kept if s.get("exp", 1) != 2])
    r2 = experiment2([s for s in kept if s.get("exp", 1) == 2])
    report(r1, r2, dropped)
    json.dump(strip({"experiment1": r1, "experiment2": r2, "dropped": [[s["sid"], w] for s, w in dropped]}), open(a.out, "w"), indent=1)
