#!/usr/bin/env python3
"""Push-to-start latency per arm, from real pushes to main. Durations are meaningless here (the three arms run concurrently after each
push); only the START time of each arm's run is used.

  webhook_latency.py --trial 2026-12-19-trial2 --pushes 5

Actions: GitHub's `push` event. Harness: a GitHub webhook posting to a custom Harness trigger (via Harness SaaS, nothing inbound on the LAN).
Jenkins: no inbound path, so SCM polling every minute (latency is uniform over 0-60 s plus the poll itself).
Clocks: push-end is the Mac's clock; run starts are each tool's own server-side clock (GitHub, Harness, the VM). Treat sub-second values
as noise.
"""
import argparse, os, subprocess, sys, time, csv, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import collect, hx  # noqa: E402

SERVICE = os.path.expanduser(os.environ["BAKEOFF_SERVICE_DIR"]); REPO = os.environ["BAKEOFF_REPO"]   # a local checkout and ORG/REPO of the service repository


def sh(*c, cwd=None):
    return subprocess.run(c, cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def jenkins_builds():
    out = collect.ssh(f'PW=$(cat {collect.JENKINS_PW_FILE}); curl -gs -u "admin:$PW" "localhost:8080/job/{collect.JENKINS_JOB}/api/json?tree=builds[number,timestamp,building]{{0,6}}"')
    return json.loads(out)["builds"]


def find_start(arm, t_from, sha):
    if arm == "actions":
        out = sh("gh", "run", "list", "--repo", REPO, "--workflow", "ci-actions.yml", "--event", "push", "--limit", "5", "--json", "databaseId,createdAt,headSha,status",
                 "-q", ".[]|[.databaseId,.createdAt,.headSha,.status]|@tsv")
        for line in out.splitlines():
            i, c, h, s = line.split("\t")
            if h.startswith(sha):
                return i, collect.iso(c), s
    if arm == "harness":
        r = hx.call("POST", "/pipeline/api/pipelines/execution/summary", params={"pipelineIdentifier": "bakeoff_service", "page": 0, "size": 5}, body={"filterType": "PipelineExecution"})
        for e in ((r.get("data") or {}).get("content") or []):
            if e["createdAt"] / 1000 >= t_from - 5:
                return e["planExecutionId"], e["createdAt"] / 1000, e["status"].lower()
    if arm == "jenkins":
        for b in jenkins_builds():
            if b["timestamp"] / 1000 >= t_from - 5:
                return str(b["number"]), b["timestamp"] / 1000, "running" if b["building"] else "done"
    return None


def idle():
    return not any(b["building"] for b in jenkins_builds()) and not sh("gh", "run", "list", "--repo", REPO, "--status", "in_progress", "--json", "databaseId", "-q", ".[].databaseId") \
        and not sh("gh", "run", "list", "--repo", REPO, "--status", "queued", "--json", "databaseId", "-q", ".[].databaseId")


def main():
    p = argparse.ArgumentParser(); p.add_argument("--trial", required=True); p.add_argument("--pushes", type=int, default=5); a = p.parse_args()
    path = os.path.join("results", a.trial, "webhook.csv"); os.makedirs(os.path.dirname(path), exist_ok=True)
    new = not os.path.exists(path)
    with open(path, "a", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["trial", "push", "arm", "run_id", "push_end_to_start_s"])
        for n in range(1, a.pushes + 1):
            t0 = time.time()
            while not idle() and time.time() - t0 < 420:
                time.sleep(10)
            time.sleep(5)
            open(os.path.join(SERVICE, "src/main.rs"), "a").write(f"// webhook-latency push {n} {int(time.time())}\n")
            sh("git", "add", "-A", cwd=SERVICE); sh("git", "commit", "-q", "-m", f"webhook latency push {n}", "-m", "Assisted-by: LLM", cwd=SERVICE)
            t_start = time.time(); sh("git", "push", "-q", "origin", "main", cwd=SERVICE); t_end = time.time()
            sha = sh("git", "rev-parse", "--short=12", "HEAD", cwd=SERVICE)
            print(f"push {n} {sha} pushed at {time.strftime('%H:%M:%S', time.gmtime(t_end))} (push itself took {t_end - t_start:.1f}s)", flush=True)
            got = {}
            while len(got) < 3 and time.time() - t_end < 240:
                for arm in ("actions", "harness", "jenkins"):
                    if arm not in got:
                        r = find_start(arm, t_start, sha)
                        if r:
                            got[arm] = r; print(f"   {arm:8} started {r[1] - t_end:6.1f}s after push (run {r[0]})", flush=True)
                            w.writerow([a.trial, n, arm, r[0], round(r[1] - t_end, 1)]); f.flush()
                time.sleep(2)
            for arm in ("actions", "harness", "jenkins"):
                if arm not in got:
                    print(f"   {arm:8} did NOT start within 4 minutes", flush=True); w.writerow([a.trial, n, arm, "", ""]); f.flush()


if __name__ == "__main__":
    main()
