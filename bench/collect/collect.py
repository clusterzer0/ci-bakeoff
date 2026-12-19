#!/usr/bin/env python3
"""Normalise one CI run into the bake-off CSV schema. Standard library only.

  collect.py actions --repo ORG/REPO --run 123 --kind cold --trial T
  collect.py harness --run <planExecutionId> --kind warm --trial T
  collect.py jenkins --run <build number> --kind warm --trial T

Writes results/<trial>/runs.csv (one row per run) and stages.csv (one row per stage per run), and the raw API payloads under
raw/<trial>/. Two clocks are kept on purpose: the tool's own view (queue, job and step times from its API) and the stage script's
BAKEOFF_METRIC lines (tool-neutral). Each run row also carries the build host's own view of contention over the run's window
(CPU steal, iowait, load) when the caller passes a `host` delta (see run_trial.py).
"""
import argparse, csv, json, os, re, subprocess, sys
from datetime import datetime

RUNS = ["arm", "trial", "run_id", "kind", "event", "sha", "conclusion", "trigger_to_job_start_s", "init_s", "job_s", "trigger_to_done_s",
        "script_stage_sum_s", "round", "steal_pct", "iowait_pct", "load1"]
STAGES = ["arm", "trial", "run_id", "kind", "stage", "tool_s", "script_s", "rc", "round"]
METRIC = re.compile(r"BAKEOFF_METRIC (\{.*?\})(?:\s|$)")
CONTRACT = ("lint", "test", "build", "deploy-staging", "smoke-staging", "deploy-prod", "smoke-prod", "rollback", "reset-cold")
# The build VM, reached over ssh for host counters and the Jenkins API. Set both; nothing is assumed.
SSH_KEY = os.environ.get("BAKEOFF_SSH_KEY", "")
SSH_HOST = os.environ.get("BAKEOFF_SSH_HOST", "")   # user@host
JENKINS_JOB = os.environ.get("BAKEOFF_JENKINS_JOB", "bakeoff-service")
JENKINS_PW_FILE = os.environ.get("BAKEOFF_JENKINS_PW_FILE", "/etc/bakeoff-jenkins/ADMIN_PASSWORD")


def iso(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()


def sh(*cmd):
    return subprocess.run(cmd, check=True, capture_output=True, text=True).stdout


def ssh(remote):
    if not SSH_HOST or not SSH_KEY:
        raise SystemExit("set BAKEOFF_SSH_HOST (user@host of the build VM) and BAKEOFF_SSH_KEY (path to its ssh key)")
    return subprocess.run(["ssh", "-i", SSH_KEY, "-o", "IdentitiesOnly=yes", "-o", "BatchMode=yes", SSH_HOST, remote],
                          check=True, capture_output=True, text=True).stdout


def append(path, header, rows):
    new = not os.path.exists(path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(header)
        w.writerows(rows)


def host_snapshot():
    """The build host's own CPU accounting: aggregate /proc/stat counters and the 1-minute load."""
    out = ssh("head -1 /proc/stat; cut -d' ' -f1 /proc/loadavg").splitlines()
    return {"cpu": [int(x) for x in out[0].split()[1:9]], "load1": float(out[1])}


def host_delta(before, after):
    """steal% and iowait% over the window (fields: user nice system idle iowait irq softirq steal)."""
    d = [b - a for a, b in zip(before["cpu"], after["cpu"])]
    total = sum(d) or 1
    return {"steal_pct": round(100 * d[7] / total, 2), "iowait_pct": round(100 * d[4] / total, 2), "load1": after["load1"]}


def host_cols(a):
    h = getattr(a, "host", None) or {}
    return [getattr(a, "round", ""), h.get("steal_pct", ""), h.get("iowait_pct", ""), h.get("load1", "")]


def finish(a, arm, runrow_core, srows):
    rnd = getattr(a, "round", "")
    append(os.path.join("results", a.trial, "runs.csv"), RUNS, [runrow_core + host_cols(a)])
    append(os.path.join("results", a.trial, "stages.csv"), STAGES, [r + [rnd] for r in srows])
    print(",".join(map(str, runrow_core + host_cols(a))))
    for r in srows:
        print("  ", r[4], "tool", r[5], "script", r[6], "rc", r[7])


def metrics_from(lines):
    out = {}
    for line in lines:
        m = METRIC.search(line)
        if m:
            d = json.loads(m.group(1)); out[d["stage"]] = d
    return out


def actions(a):
    run = json.loads(sh("gh", "api", f"repos/{a.repo}/actions/runs/{a.run}"))
    jobs = json.loads(sh("gh", "api", f"repos/{a.repo}/actions/runs/{a.run}/jobs"))["jobs"]
    log = sh("gh", "run", "view", str(a.run), "--repo", a.repo, "--log")
    rawdir = os.path.join("raw", a.trial); os.makedirs(rawdir, exist_ok=True)
    json.dump({"run": run, "jobs": jobs}, open(os.path.join(rawdir, f"actions-{a.run}.json"), "w"), indent=1)
    metrics = metrics_from(log.splitlines())
    job = jobs[0]
    created = iso(run["created_at"]); started = iso(job["started_at"]); done = iso(job["completed_at"])
    steps = {s["name"]: s for s in job["steps"]}
    srows, ssum = [], 0.0
    for name, s in steps.items():
        if s.get("conclusion") == "skipped":
            continue
        if name.startswith("Run actions/checkout"):
            name = "checkout"
        if name != "checkout" and name not in CONTRACT:
            continue
        tool = iso(s["completed_at"]) - iso(s["started_at"]) if s.get("completed_at") and s.get("started_at") else None
        md = metrics.get(name); sc = (md["end_ms"] - md["start_ms"]) / 1000 if md else None
        if sc is not None and name != "reset-cold":
            ssum += sc
        srows.append(["actions", a.trial, a.run, a.kind, name, None if tool is None else round(tool, 1), None if sc is None else round(sc, 2), md["rc"] if md else ""])
    su = steps.get("Set up job")
    init = iso(su["completed_at"]) - iso(su["started_at"]) if su else 0.0
    core = ["actions", a.trial, a.run, a.kind, run["event"], run["head_sha"][:12], run["conclusion"], round(started - created, 1), round(init, 1),
            round(done - started, 1), round(done - created, 1), round(ssum, 1)]
    finish(a, "actions", core, srows)


def harness(a):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import urllib.parse, urllib.request
    import hx  # token reader; the token never leaves that module
    d = hx.call("GET", f"/pipeline/api/pipelines/execution/v2/{a.run}", params={"renderFullBottomGraph": "true"})["data"]
    summ, nodes = d["pipelineExecutionSummary"], d["executionGraph"]["nodeMap"]
    rawdir = os.path.join("raw", a.trial); os.makedirs(rawdir, exist_ok=True)
    json.dump(d, open(os.path.join(rawdir, f"harness-{a.run}.json"), "w"), indent=1)
    created, start, end = summ["createdAt"] / 1000, summ["startTs"] / 1000, summ["endTs"] / 1000
    lite = next((n for n in nodes.values() if n.get("identifier") == "liteEngineTask"), None)
    lite_start = lite["startTs"] / 1000 if lite else start
    init = (lite["endTs"] - lite["startTs"]) / 1000 if lite else 0.0
    srows, ssum = [], 0.0
    for n in sorted((n for n in nodes.values() if n.get("stepType") == "Run"), key=lambda n: n.get("startTs") or 0):
        if n.get("status") == "Skipped" or not n.get("startTs"):
            continue
        q = urllib.parse.urlencode({"accountID": hx.ACCT, "key": n["logBaseKey"]})
        req = urllib.request.Request(f"https://app.harness.io/gateway/log-service/blob?{q}", headers={"x-api-key": hx._pat})
        text = urllib.request.urlopen(req, timeout=60).read().decode()
        outs = []
        for line in text.splitlines():  # the log service returns one JSON object per line; the step output is in "out"
            try:
                outs.append(json.loads(line).get("out", ""))
            except ValueError:
                pass
        md = metrics_from(outs).get(n["name"])
        sc = (md["end_ms"] - md["start_ms"]) / 1000 if md else None
        if sc is not None and n["name"] != "reset-cold":
            ssum += sc
        end_ts = n.get("endTs") or n["startTs"]
        srows.append(["harness", a.trial, a.run, a.kind, n["name"], round((end_ts - n["startTs"]) / 1000, 1), None if sc is None else round(sc, 2), md["rc"] if md else ""])
    status = summ["status"].lower()
    core = ["harness", a.trial, a.run, a.kind, "manual", "", "success" if status == "success" else "failure", round(lite_start - created, 1), round(init, 1),
            round(end - lite_start, 1), round(end - created, 1), round(ssum, 1)]
    finish(a, "harness", core, srows)


def jenkins(a):
    def jget(path):
        return ssh(f'PW=$(cat {JENKINS_PW_FILE}); curl -s -u "admin:$PW" "localhost:8080/job/{JENKINS_JOB}/{a.run}/{path}"')
    wf = json.loads(jget("wfapi/describe")); console = jget("consoleText")
    rawdir = os.path.join("raw", a.trial); os.makedirs(rawdir, exist_ok=True)
    json.dump({"wfapi": wf}, open(os.path.join(rawdir, f"jenkins-{a.run}.json"), "w"), indent=1)
    metrics = metrics_from(console.splitlines())
    queue = wf.get("queueDurationMillis", 0) / 1000; dur = wf["durationMillis"] / 1000
    srows, ssum, seen = [], 0.0, set()
    for st in wf["stages"]:
        name = "checkout" if st["name"] == "Declarative: Checkout SCM" else st["name"]
        if name.startswith("Declarative: Post") or st.get("status") == "NOT_EXECUTED":
            continue
        seen.add(name)
        md = metrics.get(name); sc = (md["end_ms"] - md["start_ms"]) / 1000 if md else None
        if sc is not None and name != "reset-cold":
            ssum += sc
        srows.append(["jenkins", a.trial, a.run, a.kind, name, round(st["durationMillis"] / 1000, 1), None if sc is None else round(sc, 2), md["rc"] if md else ""])
    for name, md in metrics.items():  # e.g. rollback, which runs in a post block and is not a pipeline stage
        if name not in seen:
            sc = (md["end_ms"] - md["start_ms"]) / 1000
            ssum += sc if name != "reset-cold" else 0
            srows.append(["jenkins", a.trial, a.run, a.kind, name, "", round(sc, 2), md["rc"]])
    sha = re.search(r"Checking out Revision ([0-9a-f]{12})", console)
    core = ["jenkins", a.trial, a.run, a.kind, "manual", sha.group(1) if sha else "", "success" if wf["status"].lower() == "success" else "failure", round(queue, 1), 0.0, round(dur, 1), round(queue + dur, 1), round(ssum, 1)]
    finish(a, "jenkins", core, srows)


def main():
    p = argparse.ArgumentParser(); sub = p.add_subparsers(dest="arm", required=True)
    for name, fn in (("actions", actions), ("harness", harness), ("jenkins", jenkins)):
        s = sub.add_parser(name)
        if name == "actions":
            s.add_argument("--repo", required=True)
        for f in ("--run", "--kind", "--trial"):
            s.add_argument(f, required=True)
        s.add_argument("--round", default="")
        s.set_defaults(fn=fn)
    args = p.parse_args(); args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
