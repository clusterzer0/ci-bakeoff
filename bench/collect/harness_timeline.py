#!/usr/bin/env python3
"""Split one Harness execution into: gap before each step, pre-script, script, post-script (from the graph and the step logs).

  harness_timeline.py <planExecutionId>
"""
import json, os, sys, urllib.parse, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import collect, hx  # noqa: E402

pid = sys.argv[1]
d = hx.call("GET", f"/pipeline/api/pipelines/execution/v2/{pid}", params={"renderFullBottomGraph": "true"})["data"]
summ, nodes = d["pipelineExecutionSummary"], d["executionGraph"]["nodeMap"]
steps = sorted([n for n in nodes.values() if n.get("startTs") and n.get("stepType") in ("Run", "liteEngineTask")], key=lambda n: n["startTs"])
prev_end = summ["startTs"]
print(f"{'step':16}{'gap before':>11}{'pre-script':>11}{'script':>8}{'post-script':>12}{'step total':>11}")
for n in steps:
    s, e = n["startTs"], n["endTs"]; gap = (s - prev_end) / 1000; prev_end = e
    pre = sc = post = None
    if n["stepType"] == "Run":
        q = urllib.parse.urlencode({"accountID": hx.ACCT, "key": n["logBaseKey"]})
        t = urllib.request.urlopen(urllib.request.Request(f"https://app.harness.io/gateway/log-service/blob?{q}", headers={"x-api-key": hx._pat}), timeout=60).read().decode()
        outs = []
        for line in t.splitlines():
            try: outs.append(json.loads(line).get("out", ""))
            except ValueError: pass
        md = collect.metrics_from(outs).get(n["name"])
        if md: pre, sc, post = (md["start_ms"] - s) / 1000, (md["end_ms"] - md["start_ms"]) / 1000, (e - md["end_ms"]) / 1000
    f = lambda x: f"{x:9.1f}" if x is not None else "        -"
    print(f"{n['identifier']:16}{gap:11.1f}{f(pre):>11}{f(sc):>8}{f(post):>12}{(e - s) / 1000:11.1f}")
