#!/usr/bin/env python3
"""Turn the raw payloads of a real-repo trial into tables. Standard library only.

  parse_real.py results/2026-12-19-real [raw/2026-12-19-real]

Output: <results>/real-detail.csv, one row per run: arm, round, run, result, wall_s, then the same buckets for every tool:
  work_rust_s / work_msrv_s / work_deny_s   time inside the check commands themselves (what the project actually asked for)
  tool_wait_s      time the tool spent before the first check command started (queue for the runner, agent/container start, clone, init)
  cache_s          time spent restoring and saving caches (Actions only)
  between_s        wall time not inside a check command and not in the two buckets above (job hand-offs, checkout, post steps, serialization)
"""
import csv, json, os, re, sys
from datetime import datetime

res = sys.argv[1]; raw = sys.argv[2] if len(sys.argv) > 2 else res.replace("results", "raw", 1)
iso = lambda s: datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()


def actions(rid, wall):
    d = json.load(open(os.path.join(raw, f"actions-{rid}.json"))); run, jobs = d["run"], d["jobs"]
    t_trig = iso(run["created_at"]); first = min(iso(j["started_at"]) for j in jobs); work = {}; cache = 0.0; per_job = {}
    for j in jobs:
        key = "rust" if j["name"].startswith("rust") else "msrv" if j["name"].startswith("msrv") else "deny"
        w = 0.0
        for s in j["steps"]:
            if not (s.get("started_at") and s.get("completed_at")): continue
            dur = iso(s["completed_at"]) - iso(s["started_at"])
            if s["name"].startswith("Run cargo") or s["name"].startswith('Run cargo "'): w += dur
            if "actions/cache" in s["name"]: cache += dur
        work[key] = w; per_job[key] = (iso(j["completed_at"]) - iso(j["started_at"]), iso(j["started_at"]) - iso(j["created_at"]))
    # time before any check command ran: first job start minus run creation (the runner picking the run up)
    return {"work_rust_s": work.get("rust", 0), "work_msrv_s": work.get("msrv", 0), "work_deny_s": work.get("deny", 0),
            "tool_wait_s": first - t_trig, "cache_s": cache, "notes": "jobs run one after another on one runner; cache_s = restore + save"}


def jenkins(n, wall):
    log = [l for l in open(os.path.join(raw, f"jenkins-{n}.log")).read().splitlines() if re.match(r"\d\d:\d\d:\d\d", l)]
    t = lambda l: (lambda h, m, s: int(h) * 3600 + int(m) * 60 + float(s))(*l.split()[0].split(":"))
    stack, spans, prev_stage = [], {}, False
    for l in log:
        if not l[:2].isdigit(): continue
        parts = l.split(None, 1); body = parts[1] if len(parts) > 1 else ""
        if body.startswith("[Pipeline] stage"): prev_stage = True; continue
        m = re.match(r"\[Pipeline\] \{ \((.*)\)$", body)
        if m and prev_stage: stack.append((m.group(1), t(l)))
        elif body.startswith("[Pipeline] // stage") and stack:
            name, t0 = stack.pop(); spans[name] = (t0, t(l))
        prev_stage = False
    g = lambda pre: next(((b - a) for k, (a, b) in spans.items() if k.startswith(pre)), 0.0)
    first_cmd = next((t(l) for l in log if l[:2].isdigit() and "rustup toolchain install" in l), None)
    start = t(log[0]); rust_a = next((a for k, (a, b) in spans.items() if k.startswith("rust (")), None)
    return {"work_rust_s": g("rust ("), "work_msrv_s": g("msrv"), "work_deny_s": g("deny"),
            "tool_wait_s": (rust_a - start) if rust_a else 0.0, "cache_s": 0.0,
            "notes": "stage times include the container's own toolchain install; tool_wait = job start to the rust stage (preflight node + agent + docker image start)"}


def harness(pid, wall):
    d = json.load(open(os.path.join(raw, f"harness-{pid}.json"))); summ, nodes = d["pipelineExecutionSummary"], d["executionGraph"]["nodeMap"]
    byid = {n.get("identifier"): n for n in nodes.values() if n.get("startTs")}
    dur = lambda i: (byid[i]["endTs"] - byid[i]["startTs"]) / 1000 if i in byid and byid[i].get("endTs") else 0.0
    first = min((byid[i]["startTs"] for i in ("rust",) if i in byid), default=summ["startTs"])
    return {"work_rust_s": dur("rust"), "work_msrv_s": dur("msrv"), "work_deny_s": dur("deny"), "tool_wait_s": (first - summ["createdAt"]) / 1000, "cache_s": 0.0,
            "notes": "step durations include the container start and the in-container toolchain install; tool_wait = created to first step (init + clone)"}


P = {"actions": actions, "jenkins": jenkins, "harness": harness}
rows = []
for r in csv.DictReader(open(os.path.join(res, "real-runs.csv"))):
    if not r["run_id"] or r["result"] in ("error",): continue
    try: x = P[r["arm"]](r["run_id"], float(r["wall_s"]))
    except Exception as e: x = {"notes": f"parse error: {e}"}
    wall = float(r["wall_s"]); work = sum(x.get(k, 0) for k in ("work_rust_s", "work_msrv_s", "work_deny_s"))
    x["between_s"] = max(0.0, wall - work - x.get("tool_wait_s", 0) - x.get("cache_s", 0))
    rows.append({"arm": r["arm"], "round": r["round"], "run_id": r["run_id"], "result": r["result"], "wall_s": round(wall), "steal_pct": r["steal_pct"], **{k: round(v) if isinstance(v, float) else v for k, v in x.items()}})
cols = ["arm", "round", "run_id", "result", "wall_s", "work_rust_s", "work_msrv_s", "work_deny_s", "tool_wait_s", "cache_s", "between_s", "steal_pct", "notes"]
with open(os.path.join(res, "real-detail.csv"), "w", newline="") as f:
    w = csv.DictWriter(f, cols, extrasaction="ignore"); w.writeheader(); w.writerows(rows)
for r in rows: print({k: r.get(k) for k in cols[:-1]})
