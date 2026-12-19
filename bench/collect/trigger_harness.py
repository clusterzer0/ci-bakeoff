"""Trigger one execution of the bakeoff_service pipeline, wait, and print the plan execution id."""
import sys,time; sys.path.insert(0,__import__('os').path.dirname(__import__('os').path.abspath(__file__)))
import hx
cold = sys.argv[1]
inp=f"pipeline:\n  identifier: bakeoff_service\n  variables:\n    - name: cold\n      type: String\n      value: \"{cold}\"\n"
r=hx.call("POST","/pipeline/api/pipeline/execute/bakeoff_service",params={"moduleType":"ci"},body=inp,ctype="application/yaml")
pid=r["data"]["planExecution"]["uuid"]; t0=time.time()
while time.time()-t0<900:
    d=(hx.call("GET",f"/pipeline/api/pipelines/execution/v2/{pid}").get("data") or {}).get("pipelineExecutionSummary") or {}
    if d.get("status") in ("Success","Failed","Aborted","Errored","Expired"): print(pid, d["status"]); break
    time.sleep(5)
