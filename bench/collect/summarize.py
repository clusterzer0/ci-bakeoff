#!/usr/bin/env python3
"""Summarise a trial's CSVs as markdown tables. Standard library only.

  summarize.py results/2026-12-19-trial2 [--steal-flag 1.5]

Because the arms are interleaved by round, the most trustworthy comparison is the PAIRED difference within a round (same commit, same
minute-ish host conditions): arm minus actions, then the median over rounds. Unpaired medians are shown too. Runs whose host steal%
exceeded the flag are listed and also summarised separately.
"""
import argparse, collections, csv, os, statistics as st

p = argparse.ArgumentParser(); p.add_argument("dir"); p.add_argument("--steal-flag", type=float, default=1.5); a = p.parse_args()
runs = list(csv.DictReader(open(os.path.join(a.dir, "runs.csv"))))
stages = list(csv.DictReader(open(os.path.join(a.dir, "stages.csv"))))
num = lambda r, k: float(r[k]) if r[k] != "" else None
ARMS = ["actions", "harness", "jenkins"]


def rng(xs):
    return f"{st.median(xs):.1f} [{min(xs):.1f}–{max(xs):.1f}]" if xs else "-"


def table(rows, cols, head):
    print("| " + " | ".join(head) + " |"); print("|" + "---|" * len(head))
    for r in rows:
        print("| " + " | ".join(str(r[c]) for c in cols) + " |")
    print()


flagged = [r for r in runs if (num(r, "steal_pct") or 0) > a.steal_flag]
print(f"# Summary of {a.dir}\n")
print(f"{len(runs)} runs, {len({r['round'] for r in runs})} rounds; {len(flagged)} run(s) with host steal > {a.steal_flag}%.\n")

for kind in ("warm", "cold"):
    print(f"## {kind}: seconds, median [min–max]\n")
    out = []
    for arm in ARMS:
        rs = [r for r in runs if r["arm"] == arm and r["kind"] == kind and r["conclusion"] == "success"]
        oh = [num(r, "trigger_to_done_s") - num(r, "script_stage_sum_s") for r in rs]
        out.append({"arm": arm, "n": len(rs), "done": rng([num(r, "trigger_to_done_s") for r in rs]), "job": rng([num(r, "job_s") for r in rs]),
                    "script": rng([num(r, "script_stage_sum_s") for r in rs]), "over": rng(oh)})
    table(out, ["arm", "n", "done", "job", "script", "over"], ["arm", "n", "trigger→done", "job", "script time", "tool overhead (done − script)"])
    byround = collections.defaultdict(dict)
    for r in runs:
        if r["kind"] == kind and r["conclusion"] == "success":
            byround[r["round"]][r["arm"]] = num(r, "trigger_to_done_s")
    pr = []
    for arm in ("harness", "jenkins"):
        d = [v[arm] - v["actions"] for v in byround.values() if arm in v and "actions" in v]
        pr.append({"arm": arm, "rounds": len(d), "diff": rng(d), "faster": sum(1 for x in d if x < 0)})
    print(f"Paired within round, **arm minus actions** (trigger→done, seconds; negative = faster than Actions):\n")
    table(pr, ["arm", "rounds", "diff", "faster"], ["arm", "rounds", "median diff [min–max]", "rounds faster than Actions"])

print("## Stages: median tool seconds, warm / cold\n")
sg = collections.defaultdict(list)
kinds = {(r["arm"], r["run_id"]): r["kind"] for r in runs}
for s in stages:
    k = kinds.get((s["arm"], s["run_id"]))
    if k in ("warm", "cold") and s["tool_s"] != "" and s["rc"] in ("", "0"):
        sg[(s["stage"], s["arm"], k)].append(float(s["tool_s"]))
rows = []
for stg in ("checkout", "lint", "test", "build", "deploy-staging", "smoke-staging", "deploy-prod", "smoke-prod"):
    row = {"stage": stg}
    for arm in ARMS:
        w, c = sg.get((stg, arm, "warm")), sg.get((stg, arm, "cold"))
        row[arm] = f"{st.median(w):.1f} / {st.median(c):.1f}" if w and c else (f"{st.median(w):.1f} / -" if w else "-")
    rows.append(row)
table(rows, ["stage"] + ARMS, ["stage"] + ARMS)

print("## Failure handling\n")
fr = []
for kind, what in (("fail-test", "time to red (trigger→done)"), ("fail-smoke", "trigger→done incl. rollback")):
    for arm in ARMS:
        rs = [r for r in runs if r["arm"] == arm and r["kind"] == kind]
        if not rs:
            continue
        rb = [float(s["tool_s"] or s["script_s"]) for s in stages if s["arm"] == arm and s["stage"] == "rollback" and kinds.get((arm, s["run_id"])) == kind and (s["tool_s"] or s["script_s"])]
        fr.append({"kind": kind, "arm": arm, "n": len(rs), "failed": sum(1 for r in rs if r["conclusion"] == "failure"), "t": rng([num(r, "trigger_to_done_s") for r in rs]), "rb": rng(rb)})
table(fr, ["kind", "arm", "n", "failed", "t", "rb"], ["kind", "arm", "n", "ended red", "trigger→done", "rollback step"])

print("## Host contention (guest view over each run)\n")
hc = []
for arm in ARMS:
    rs = [r for r in runs if r["arm"] == arm]
    hc.append({"arm": arm, "steal": rng([num(r, "steal_pct") for r in rs if r["steal_pct"] != ""]), "iow": rng([num(r, "iowait_pct") for r in rs if r["iowait_pct"] != ""])})
table(hc, ["arm", "steal", "iow"], ["arm", "steal % median [min–max]", "iowait % median [min–max]"])
if flagged:
    print("Flagged runs: " + ", ".join(f"{r['arm']} round {r['round']} ({r['kind']}, steal {r['steal_pct']}%)" for r in flagged) + "\n")

wp = os.path.join(a.dir, "webhook.csv")
if os.path.exists(wp):
    print("## Push to run start (real pushes to main)\n")
    wr = list(csv.DictReader(open(wp)))
    rows = []
    for arm in ARMS:
        v = [float(r["push_end_to_start_s"]) for r in wr if r["arm"] == arm and r["push_end_to_start_s"] != ""]
        rows.append({"arm": arm, "n": len(v), "t": rng(v), "all": ", ".join(f"{x:.1f}" for x in v)})
    table(rows, ["arm", "n", "t", "all"], ["arm", "pushes", "seconds, median [min–max]", "each push"])
