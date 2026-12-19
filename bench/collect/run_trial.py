#!/usr/bin/env python3
"""Run an interleaved, randomised bake-off trial: every round, one shared commit, all three arms in a fresh random order.

  run_trial.py --trial 2026-12-19-trial2 --plan warm,warm,cold,fail-test,fail-smoke --seed 7

Round kinds: warm (caches kept), cold (this arm's caches cleared first), fail-test (ci/inject=test: fail before deploy),
fail-smoke (ci/inject=smoke-prod: deploy, fail the production smoke test, roll back). Arms run strictly one at a time.
Each run is bracketed by a snapshot of the build host's CPU accounting so contention (steal, iowait) is recorded with the run.
"""
import argparse, os, random, subprocess, sys, time
from types import SimpleNamespace

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import collect  # noqa: E402

SERVICE = os.path.expanduser(os.environ["BAKEOFF_SERVICE_DIR"])   # a local checkout of the service repository
REPO = os.environ["BAKEOFF_REPO"]                                  # ORG/REPO on GitHub
DONE = ("success", "failure", "cancelled", "timed_out")


def sh(*c, cwd=None):
    return subprocess.run(c, cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def log(msg):
    print(time.strftime("%H:%M:%S", time.gmtime()), msg, flush=True)


def commit_round(tag, inject):
    with open(os.path.join(SERVICE, "src/main.rs"), "a") as f:
        f.write(f"// {tag}\n")
    path = os.path.join(SERVICE, "ci/inject")
    if inject:
        open(path, "w").write(inject + "\n")
    elif os.path.exists(path):
        os.remove(path)
    sh("git", "add", "-A", cwd=SERVICE)
    sh("git", "commit", "-q", "-m", f"{tag} [skip ci]", "-m", "Assisted-by: LLM", cwd=SERVICE)
    sh("git", "push", "-q", "origin", "main", cwd=SERVICE)
    return sh("git", "rev-parse", "--short=12", "HEAD", cwd=SERVICE)


def run_actions(cold):
    t0 = time.time()
    sh("gh", "workflow", "run", "ci-actions.yml", "--repo", REPO, "-f", f"cold={str(cold).lower()}")
    rid = None
    while rid is None and time.time() - t0 < 120:
        out = sh("gh", "run", "list", "--repo", REPO, "--workflow", "ci-actions.yml", "--event", "workflow_dispatch", "--limit", "5",
                 "--json", "databaseId,createdAt", "-q", ".[]|[.databaseId,.createdAt]|@tsv")
        for line in out.splitlines():
            i, c = line.split("\t")
            if collect.iso(c) >= t0 - 3:
                rid = i; break
        if rid is None:
            time.sleep(2)
    while time.time() - t0 < 1800:
        r = sh("gh", "run", "view", rid, "--repo", REPO, "--json", "status,conclusion", "-q", '[.status,.conclusion]|@tsv').split("\t")
        if r[0] == "completed":
            return rid, r[1]
        time.sleep(4)
    raise RuntimeError("actions run timed out")


def run_harness(cold):
    import hx
    inp = f'pipeline:\n  identifier: bakeoff_service\n  variables:\n    - name: cold\n      type: String\n      value: "{str(cold).lower()}"\n'
    r = hx.call("POST", "/pipeline/api/pipeline/execute/bakeoff_service", params={"moduleType": "ci"}, body=inp, ctype="application/yaml")
    pid = r["data"]["planExecution"]["uuid"]; t0 = time.time()
    while time.time() - t0 < 1800:
        d = (hx.call("GET", f"/pipeline/api/pipelines/execution/v2/{pid}").get("data") or {}).get("pipelineExecutionSummary") or {}
        if d.get("status") in ("Success", "Failed", "Aborted", "Errored", "Expired"):
            return pid, d["status"].lower()
        time.sleep(3)
    raise RuntimeError("harness run timed out")


def run_jenkins(cold):
    out = subprocess.run([sys.executable, "-I", os.path.join(HERE, "trigger_jenkins.py"), str(cold).lower()], capture_output=True, text=True).stdout.split()
    return out[0], out[1].lower()


ARMS = {"actions": run_actions, "harness": run_harness, "jenkins": run_jenkins}
KINDS = {"warm": ("warm", None), "cold": ("cold", None), "fail-test": ("fail-test", "test"), "fail-smoke": ("fail-smoke", "smoke-prod")}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--trial", required=True); p.add_argument("--plan", required=True); p.add_argument("--seed", type=int, default=1)
    p.add_argument("--arms", default="actions,harness,jenkins")
    a = p.parse_args()
    rnd = random.Random(a.seed)
    plan = a.plan.split(",")
    if os.environ.get("BAKEOFF_SHUFFLE_ROUNDS", "1") == "1":
        rnd.shuffle(plan)
    arms = a.arms.split(",")
    log(f"trial {a.trial}: {len(plan)} rounds, order of kinds {plan}, seed {a.seed}")
    for n, kind in enumerate(plan, 1):
        label, inject = KINDS[kind]
        sha = commit_round(f"{a.trial} round {n} {label}", inject)
        order = arms[:]; rnd.shuffle(order)
        log(f"round {n}/{len(plan)} kind={label} commit={sha} arm order={order}")
        for arm in order:
            before = collect.host_snapshot(); t0 = time.time()
            rid, result = ARMS[arm](kind == "cold")
            host = collect.host_delta(before, collect.host_snapshot())
            log(f"  {arm:8} {label:10} run={rid} result={result} wall={time.time() - t0:5.1f}s steal={host['steal_pct']}% iowait={host['iowait_pct']}%")
            ns = SimpleNamespace(repo=REPO, run=rid, kind=label, trial=a.trial, round=n, host=host)
            {"actions": collect.actions, "harness": collect.harness, "jenkins": collect.jenkins}[arm](ns)
    commit_round(f"{a.trial} done: clear injection", None)
    log("trial complete")


if __name__ == "__main__":
    main()
