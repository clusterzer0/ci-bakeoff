#!/usr/bin/env python3
"""Summarise a real-repo trial (results/<trial>/real-detail.csv) as markdown. Standard library only."""
import csv, collections, statistics as st, sys
rows = list(csv.DictReader(open(sys.argv[1] + "/real-detail.csv")))
ok = [r for r in rows if r["result"] == "success"]
bad = [r for r in rows if r["result"] != "success"]
num = lambda r, k: float(r[k] or 0)
print("# Real-repo trial: a private Rust workspace, rust + msrv + deny checks\n")
print(f"{len(ok)} green runs, {len(bad)} that did not produce a valid result (listed below).\n")
print("## Per run, seconds\n")
print("| arm | round | wall | rust | msrv | deny | before first check | cache | between checks | host steal % |\n|---|---|---|---|---|---|---|---|---|---|")
for r in sorted(ok, key=lambda r: (r["arm"], int(r["round"]))):
    print(f"| {r['arm']} | {r['round']} | **{r['wall_s']}** | {r['work_rust_s']} | {r['work_msrv_s']} | {r['work_deny_s']} | {r['tool_wait_s']} | {r['cache_s']} | {r['between_s']} | {r['steal_pct']} |")
print("\n## Medians of the green runs (Actions split: round 1 had no cache, later rounds restored it)\n")
g = collections.defaultdict(list)
for r in ok:
    key = (r["arm"] + (" (no cache, first run)" if r["arm"] == "actions" and r["round"] == "1" else " (cache restored)" if r["arm"] == "actions" else ""))
    g[key].append(r)
print("| arm | n | wall | rust | msrv | deny | before first check | cache | between checks |\n|---|---|---|---|---|---|---|---|---|")
for k in sorted(g):
    rs = g[k]; m = lambda c: f"{st.median(num(r, c) for r in rs):.0f}"
    print(f"| {k} | {len(rs)} | **{m('wall_s')}** | {m('work_rust_s')} | {m('work_msrv_s')} | {m('work_deny_s')} | {m('tool_wait_s')} | {m('cache_s')} | {m('between_s')} |")
print("\n## Same work, adjusted for what the host kept between runs\n")
print("The Actions runner's user kept `~/.cargo/bin/cargo-deny` and a preinstalled stable toolchain from earlier attempts; the Jenkins and Harness containers start clean every run (the repo's own Jenkinsfile is built that way). Removing the `deny` check from the totals puts the arms on the same footing:\n")
print("| arm | wall without the deny check | note |\n|---|---|---|")
for k in sorted(g):
    rs = g[k]; w = st.median(num(r, "wall_s") - num(r, "work_deny_s") for r in rs)
    print(f"| {k} | {w:.0f} | |")
if bad:
    print("\n## Runs that did not produce a valid result (kept as evidence of setup friction)\n")
    for r in bad: print(f"- {r['arm']} round {r['round']}: {r['result']}, {r['wall_s']} s")
