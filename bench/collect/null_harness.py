import sys,time,statistics as st; sys.path.insert(0,'.')
import hx
ident=sys.argv[1]; n=int(sys.argv[2])
res=[]
for k in range(n):
    r=hx.call("POST",f"/pipeline/api/pipeline/execute/{ident}",params={"moduleType":"ci"},body="pipeline:\n  identifier: "+ident+"\n",ctype="application/yaml")
    if r.get("status")!="SUCCESS": print("trigger failed:",str(r)[:400]); break
    pid=r["data"]["planExecution"]["uuid"]; t0=time.time()
    while time.time()-t0<600:
        d=hx.call("GET",f"/pipeline/api/pipelines/execution/v2/{pid}",params={"renderFullBottomGraph":"true"}).get("data") or {}
        s=(d.get("pipelineExecutionSummary") or {})
        if s.get("status") in ("Success","Failed","Aborted","Errored","Expired"): break
        time.sleep(3)
    nodes=d["executionGraph"]["nodeMap"]
    runs=sorted([x for x in nodes.values() if x.get("stepType")=="Run" and x.get("startTs")],key=lambda x:x["startTs"])
    lite=next((x for x in nodes.values() if x.get("identifier")=="liteEngineTask"),None)
    first,last=runs[0]["startTs"],runs[-1]["endTs"]
    per=(last-first)/1000/len(runs)
    init=(lite["endTs"]-lite["startTs"])/1000 if lite else 0
    tot=(s["endTs"]-s["startTs"])/1000
    res.append((tot,init,per))
    print(f"{ident} run {k+1}: status={s['status']} total={tot:.1f}s stage-init={init:.1f}s 10 steps={(last-first)/1000:.1f}s => {per:.2f}s per step",flush=True)
if res: print(f"{ident} MEDIAN: total {st.median(r[0] for r in res):.1f}s, init {st.median(r[1] for r in res):.1f}s, per step {st.median(r[2] for r in res):.2f}s")
