"""Tiny Harness API helper. The API key comes from the environment (HARNESS_API_KEY, a personal access token or a service account
token) and is never printed. HARNESS_PROJECT is the project identifier; HARNESS_ORG defaults to "default"."""
import json, os, urllib.parse, urllib.request
_pat = os.environ.get("HARNESS_API_KEY", "").strip()
if not _pat:
    raise SystemExit("set HARNESS_API_KEY (a Harness token) and HARNESS_PROJECT (the project identifier)")
ACCT = _pat.split(".")[1]   # the account id is the second dot-separated part of a token
SCOPE = {"accountIdentifier": ACCT, "orgIdentifier": os.environ.get("HARNESS_ORG", "default"), "projectIdentifier": os.environ["HARNESS_PROJECT"]}
def call(method, path, params=None, body=None, ctype="application/json", base="https://app.harness.io"):
    q = urllib.parse.urlencode({**SCOPE, **(params or {})})
    data = body if isinstance(body, (bytes, type(None))) else (body.encode() if isinstance(body, str) else json.dumps(body).encode())
    req = urllib.request.Request(f"{base}{path}?{q}", data=data, method=method, headers={"x-api-key": _pat, "content-type": ctype})
    try:
        with urllib.request.urlopen(req, timeout=60) as r: return json.load(r)
    except urllib.error.HTTPError as e:
        try: return {"_http": e.code, **json.loads(e.read().decode())}
        except Exception: return {"_http": e.code}
