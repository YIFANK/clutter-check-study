"""Write the result tables from analysis/results.json as CSV and LaTeX (booktabs) files in analysis/tables/.
Usage: python3 analysis/tables.py"""
import csv
import json
import os

HERE = os.path.dirname(__file__)
OUT = os.path.join(HERE, "tables")
os.makedirs(OUT, exist_ok=True)
R = json.load(open(os.path.join(HERE, "results.json")))
R1, R2 = R["experiment1"], R["experiment2"]
NAMES = [("human", "People"), ("task_directed", "Task-directed"), ("overlap_area", "Largest overlap"), ("nearest", "Nearest-first"), ("uniform", "Uniform")]


def pct(v):
    return "" if v is None else "%.0f" % (100 * v)


def write(name, header, rows, caption):
    with open(os.path.join(OUT, name + ".csv"), "w", newline="") as f:
        csv.writer(f).writerows([header] + rows)
    esc = lambda x: str(x).replace("%", "\\%").replace("_", "\\_").replace("&", "\\&")
    lines = ["% " + caption, "\\begin{tabular}{l" + "c" * (len(header) - 1) + "}", "\\toprule", " & ".join(esc(h) for h in header) + " \\\\", "\\midrule"]
    lines += [" & ".join(esc(c) for c in r) + " \\\\" for r in rows]
    lines += ["\\bottomrule", "\\end{tabular}"]
    open(os.path.join(OUT, name + ".tex"), "w").write("\n".join(lines) + "\n")


for block, label in (("all", "all trials"), ("closest_cannot_change", "trials where the closest object cannot change the answer"), ("closest_is_informative", "trials where the closest object is informative")):
    b = R1[block]
    rows = [[lab, pct(b[k]["first_crossing"]), pct(b[k]["first_nearest"]), pct(b[k]["first_cued_side"]), pct(b[k]["accuracy"]), "%.2f" % b[k]["n_checks"]] for k, lab in NAMES]
    write("exp1_" + block, ["", "1st check could collide (%)", "1st check nearest (%)", "1st check on cued side (%)", "Accuracy (%)", "Checks per trial"], rows,
          "Experiment 1, %s: %d participants, %d trials" % (label, R1["n_participants"], b["n_trials"]))

rows = []
for sid, p in R1["participants"].items():
    a, d = p["agree"], p["agree_decoy_trials"]
    rows.append([sid[:4], "A" if p["group"] == 0 else "B", "yes" if p["touch"] else "no", pct(p["accuracy"]), "%.2f" % p["n_checks"], pct(p["uncued_rate"]),
                 pct(p["critical_first_nearest"]), pct(p["critical2_first_nearest"]),
                 pct(a["task_directed"]), pct(a["overlap_area"]), pct(a["nearest"]), pct(d["task_directed"]), pct(d["overlap_area"]), pct(d["nearest"]), pct(p["stopped_when_settled"])])
write("exp1_participants", ["Participant", "Group", "Touch", "Accuracy (%)", "Checks per trial", "Checks on uncued side (%)", "Decoy first, free (%)", "Decoy first, costly (%)",
                            "TD: all (%)", "Overlap: all (%)", "Nearest: all (%)", "TD: decoy trials (%)", "Overlap: decoy trials (%)", "Nearest: decoy trials (%)", "Stopped when settled (%)"], rows,
      "Experiment 1 per participant. Model columns: mean probability the model gives to the participant's first check.")

rows = [[sid[:4], p["fit"]["category"].replace("+", " / "), "%.1f" % p["fit"]["margin"]] + ["%.1f" % p["fit"]["models"][k]["bic"] for k, _ in NAMES[1:]] for sid, p in R1["participants"].items()]
write("exp1_best_model", ["Participant", "Best model", "BIC gap to runner-up"] + ["BIC: " + lab for _, lab in NAMES[1:]], rows,
      "Experiment 1: best-fitting model per participant (lapse-rate likelihood on first checks; models within 2 BIC points are tied)")

rows = []
for sid, p in list(R1["participants"].items()) + [("All", {"stopping": R1["stopping"]})]:
    t = p["stopping"]
    rows.append([sid[:4], "%d / %d" % (t["hit"]["answered_immediately"], t["hit"]["n"]), "%d / %d" % (t["clear"]["answered_immediately"], t["clear"]["n"]),
                 t["never_settled"]["checks_left"], t["never_settled"]["budget_used"]])
write("exp1_stopping", ["Participant", "Answered right away after a collision was found", "Answered right away after everything was cleared",
                        "Answered while open, check left", "Answered while open, no check left"], rows,
      "Experiment 1: what people did once the answer was certain (trials answered without a further check / trials where the answer became certain)")

c = R1["cue_effect"]
write("exp1_cue_effect", ["", "First check on the left side (%)"], [["Left site cued", pct(c["first_check_on_left_when_left_cued"])], ["Right site cued", pct(c["first_check_on_left_when_right_cued"])]],
      "Experiment 1 cue effect over %d layouts seen under both cues" % c["layouts_seen_under_both_cues"])

if R2.get("n_participants"):
    h = R2["human"]
    rows = [["People", pct(h["first_nearest"]), pct(h["first_top_p"]), pct(h["first_top_area"]), pct(h["first_biggest"]), pct(h["correct"]), ""]]
    rows += [[lab, pct(R2[k]["first_nearest"]), pct(R2[k]["first_top_p"]), "", "", pct(R2[k]["accuracy"]), pct(R2[k]["agree"])] for k, lab in NAMES[1:]]
    write("exp2_summary", ["", "1st check nearest (%)", "1st check most likely to collide (%)", "1st check largest overlap (%)", "1st check biggest region (%)", "Accuracy (%)", "Mean probability given to people's 1st check (%)"], rows,
          "Experiment 2: %d participants, %d trials" % (R2["n_participants"], R2["n_trials"]))
    rows = [[sid[:4], pct(q["first_nearest"]), pct(q["first_top_p"]), pct(q["first_top_area"]), pct(q["first_biggest"]), pct(q["correct"]), "%.2f" % q["n_checks"]] for sid, q in R2["participants"].items()]
    write("exp2_participants", ["Participant", "1st check nearest (%)", "1st check most likely (%)", "1st check largest overlap (%)", "1st check biggest region (%)", "Accuracy (%)", "Checks per trial"], rows, "Experiment 2 per participant")
print("wrote", ", ".join(sorted(os.listdir(OUT))))
