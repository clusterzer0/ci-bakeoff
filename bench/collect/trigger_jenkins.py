"""Trigger one build of the Jenkins job on the build VM (loopback API, over ssh), wait, print `<build-number> <result>`.
Needs BAKEOFF_SSH_HOST and BAKEOFF_SSH_KEY (see collect.py)."""
import subprocess,sys,os
cold = sys.argv[1]
remote = r'''set -eu
COLD="$1"; PW=$(cat __PWFILE__); J=$(mktemp); trap 'rm -f "$J"' EXIT
CR=$(curl -s -c "$J" -u "admin:$PW" localhost:8080/crumbIssuer/api/json | python3 -c 'import json,sys;d=json.load(sys.stdin);print(d["crumbRequestField"]+":"+d["crumb"])')
LOC=$(curl -s -b "$J" -u "admin:$PW" -H "$CR" -X POST -D - -o /dev/null "localhost:8080/job/__JOB__/buildWithParameters?cold=$COLD" | tr -d '\r' | awk 'tolower($1)=="location:"{print $2}')
N=""
for _ in $(seq 1 120); do
  N=$(curl -s -u "admin:$PW" "${LOC}api/json" | python3 -c 'import json,sys;d=json.load(sys.stdin);print((d.get("executable") or {}).get("number",""))')
  [ -n "$N" ] && break; sleep 1
done
[ -n "$N" ] || { echo "no build number" >&2; exit 1; }
for _ in $(seq 1 600); do
  R=$(curl -s -u "admin:$PW" "localhost:8080/job/__JOB__/$N/api/json?tree=building,result" | python3 -c 'import json,sys;d=json.load(sys.stdin);print("running" if d["building"] else d["result"])')
  [ "$R" != running ] && break; sleep 3
done
echo "$N $R"'''
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import collect
remote = remote.replace("__JOB__", collect.JENKINS_JOB).replace("__PWFILE__", collect.JENKINS_PW_FILE)
p=subprocess.run(["ssh","-i",collect.SSH_KEY,"-o","IdentitiesOnly=yes","-o","BatchMode=yes",collect.SSH_HOST,"bash","-s","--",cold],input=remote.encode(),capture_output=True)
print(p.stdout.decode().strip(), p.stderr.decode().strip()[:300])
