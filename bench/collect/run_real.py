#!/usr/bin/env python3
"""Run a real repo's CI on all three tools, interleaved, capturing RAW payloads (parsed later by parse_real.py).

  run_real.py --trial 2026-12-19-real --rounds 3 --seed 7

Subject: a real repository that already has its own Jenkinsfile and workflow, plus a Harness translation of the same checks (bring your own).
Each round runs the three arms once each, in a fresh random order, strictly one at a time on the same host. The build host's CPU accounting
(steal, iowait) is sampled around each run.
"""
import argparse, csv, json, os, random, subprocess, sys, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import collect, hx  # noqa: E402

REPO = os.environ["BAKEOFF_REAL_REPO"]                      # ORG/REPO with the workflow ci.yml
JOB = os.environ["BAKEOFF_REAL_JENKINS_JOB"]                # the Jenkins job that runs its Jenkinsfile
HARNESS_PIPELINE = os.environ["BAKEOFF_REAL_HARNESS_PIPELINE"]  # the Harness pipeline identifier


def log(m):
    print(time.strftime("%H:%M:%S", time.gmtime()), m, flush=True)


def sh(*c):
    return subprocess.run(c, check=True, capture_output=True, text=True).stdout.strip()


def save(trial, name, obj):
    d = os.path.join("raw", trial); os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, name), "w") as f:
        f.write(obj if isinstance(obj, str) else json.dumps(obj, indent=1))


def actions(trial, rnd):
    t0 = time.time(); sh("gh", "workflow", "run", "ci.yml", "--repo", REPO); rid = None
    while rid is None and time.time() - t0 < 180:
        for line in sh("gh", "run", "list", "--repo", REPO, "--workflow", "ci.yml", "--event", "workflow_dispatch", "--limit", "5", "--json", "databaseId,createdAt", "-q", ".[]|[.databaseId,.createdAt]|@tsv").splitlines():
            i, c = line.split("\t")
            if collect.iso(c) >= t0 - 3:
                rid = i; break
        if rid is None: time.sleep(3)
    while time.time() - t0 < 6000:
        r = sh("gh", "run", "view", rid, "--repo", REPO, "--json", "status,conclusion", "-q", '[.status,.conclusion]|@tsv').split("\t")
        if r[0] == "completed": break
        time.sleep(15)
    save(trial, f"actions-{rid}.json", {"run": json.loads(sh("gh", "api", f"repos/{REPO}/actions/runs/{rid}")), "jobs": json.loads(sh("gh", "api", f"repos/{REPO}/actions/runs/{rid}/jobs"))["jobs"]})
    return rid, r[1]


def jget(path):
    return collect.ssh(f'PW=$(cat {collect.JENKINS_PW_FILE}); curl -gs -u "admin:$PW" "localhost:8080/job/{JOB}/{path}"')


def jenkins(trial, rnd):
    remote = r'''COLD="$1"; PW=$(cat __PWFILE__); J=$(mktemp); trap 'rm -f "$J"' EXIT
CR=$(curl -s -c "$J" -u "admin:$PW" localhost:8080/crumbIssuer/api/json | python3 -c 'import json,sys;d=json.load(sys.stdin);print(d["crumbRequestField"]+":"+d["crumb"])')
LOC=$(curl -s -b "$J" -u "admin:$PW" -H "$CR" -X POST -D - -o /dev/null "localhost:8080/job/__JOB__/build" | tr -d '\r' | awk 'tolower($1)=="location:"{print $2}')
N=""; for _ in $(seq 1 600); do N=$(curl -s -u "admin:$PW" "${LOC}api/json" | python3 -c 'import json,sys;d=json.load(sys.stdin);print((d.get("executable") or {}).get("number",""))' 2>/dev/null); [ -n "$N" ] && break; sleep 1; done
for _ in $(seq 1 1800); do R=$(curl -s -u "admin:$PW" "localhost:8080/job/__JOB__/$N/api/json?tree=building,result" | python3 -c 'import json,sys;d=json.load(sys.stdin);print("running" if d["building"] else d["result"])' 2>/dev/null); [ "$R" != running ] && [ -n "$R" ] && break; sleep 5; done
echo "$N $R"'''
    p = subprocess.run(["ssh", "-i", collect.SSH_KEY, "-o", "IdentitiesOnly=yes", "-o", "BatchMode=yes", collect.SSH_HOST, "bash", "-s", "--", "x"], input=remote.replace("__JOB__", JOB).replace("__PWFILE__", collect.JENKINS_PW_FILE).encode(), capture_output=True)
    n, result = p.stdout.decode().split()[:2]
    save(trial, f"jenkins-{n}.json", {"wfapi": json.loads(jget(f"{n}/wfapi/describe")), "api": json.loads(jget(f"{n}/api/json?tree=number,timestamp,duration,result,queueId")), "labels": json.loads(jget(f"{n}/api/json?tree=builtOn"))})
    save(trial, f"jenkins-{n}.log", jget(f"{n}/timestamps/?time=HH:mm:ss.S&appendLog"))
    return n, result.lower()


def harness(trial, rnd):
    body = f"pipeline:\n  identifier: {HARNESS_PIPELINE}\n  properties:\n    ci:\n      codebase:\n        build:\n          type: branch\n          spec:\n            branch: main\n"
    r = hx.call("POST", f"/pipeline/api/pipeline/execute/{HARNESS_PIPELINE}", params={"moduleType": "ci"}, body=body, ctype="application/yaml")
    if r.get("status") != "SUCCESS":
        raise RuntimeError(f"harness trigger failed: {str(r)[:400]}")
    pid = r["data"]["planExecution"]["uuid"]; t0 = time.time()
    while time.time() - t0 < 6000:
        d = hx.call("GET", f"/pipeline/api/pipelines/execution/v2/{pid}", params={"renderFullBottomGraph": "true"}).get("data") or {}
        s = d.get("pipelineExecutionSummary") or {}
        if s.get("status") in ("Success", "Failed", "Aborted", "Errored", "Expired"): break
        time.sleep(10)
    save(trial, f"harness-{pid}.json", d)
    return pid, s["status"].lower()


ARMS = {"actions": actions, "jenkins": jenkins, "harness": harness}


def main():
    p = argparse.ArgumentParser(); p.add_argument("--trial", required=True); p.add_argument("--rounds", type=int, default=3); p.add_argument("--seed", type=int, default=1); p.add_argument("--first-round", type=int, default=1)
    a = p.parse_args(); rnd = random.Random(a.seed)
    path = os.path.join("results", a.trial, "real-runs.csv"); os.makedirs(os.path.dirname(path), exist_ok=True)
    new = not os.path.exists(path)
    with open(path, "a", newline="") as f:
        w = csv.writer(f)
        if new: w.writerow(["trial", "round", "arm", "run_id", "result", "t_trigger_epoch", "t_done_epoch", "wall_s", "steal_pct", "iowait_pct", "load1"])
        for n in range(a.first_round, a.first_round + a.rounds):
            order = list(ARMS); rnd.shuffle(order); log(f"round {n} order={order}")
            for arm in order:
                before = collect.host_snapshot(); t0 = time.time()
                try:
                    rid, result = ARMS[arm](a.trial, n)
                except Exception as e:  # keep going: one broken arm must not lose the others
                    log(f"  {arm} FAILED TO RUN: {e}"); rid, result = "", "error"
                t1 = time.time(); h = collect.host_delta(before, collect.host_snapshot())
                log(f"  {arm:8} run={rid} result={result} wall={t1 - t0:6.0f}s steal={h['steal_pct']}% iowait={h['iowait_pct']}%")
                w.writerow([a.trial, n, arm, rid, result, round(t0, 1), round(t1, 1), round(t1 - t0, 1), h["steal_pct"], h["iowait_pct"], h["load1"]]); f.flush()
    log("real-load trial complete")


if __name__ == "__main__":
    main()
