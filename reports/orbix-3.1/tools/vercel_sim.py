"""Simulate the Vercel Python function bundle: tracked files (HEAD) ∩ includeFiles − .vercelignore, then call every
read endpoint in-process with FI_HOSTED=1. Usage: vercel_sim.py <repo> <mode: bundle|full> [includeFiles override]"""
import fnmatch, json, os, subprocess, sys, tempfile, time
from pathlib import Path
repo, mode = Path(sys.argv[1]), sys.argv[2]
vj = json.loads((repo / "vercel.json").read_text(encoding="utf-8"))
inc = sys.argv[3] if len(sys.argv) > 3 else vj["functions"]["api/index.py"]["includeFiles"]
globs = inc.strip("{}").split(",")
ign = [l.strip() for l in (repo / ".vercelignore").read_text().splitlines() if l.strip() and not l.startswith("#")]
files = subprocess.run(["git", "-C", str(repo), "ls-tree", "-r", "HEAD", "--name-only"], capture_output=True, text=True, encoding="utf-8").stdout.split("\n")
def ignored(f): return any(fnmatch.fnmatch(f, g) or f.startswith(g.rstrip("/") + "/") or fnmatch.fnmatch(f, g.replace("**/", "*/")) for g in ign)
def wanted(f): return f == "api/index.py" or any(fnmatch.fnmatch(f, g.replace("**", "*")) for g in globs)
pick = [f for f in files if f and not ignored(f) and (mode == "full" or wanted(f))]
tmp = Path(tempfile.mkdtemp(prefix="vsim_"))
for f in pick:
    data = subprocess.run(["git", "-C", str(repo), "show", f"HEAD:{f}"], capture_output=True).stdout
    (tmp / f).parent.mkdir(parents=True, exist_ok=True); (tmp / f).write_bytes(data)
for k in ("FI_USERS", "FI_DB", "SERPAPI_KEY", "UPSTASH_REDIS_REST_URL", "KV_REST_API_URL"): os.environ.pop(k, None)
os.environ["FI_HOSTED"] = "1"; os.environ["FI_SESSION_SECRET"] = "sim-" + "x" * 30
sys.path.insert(0, str(tmp / "src")); os.chdir(tmp)
from flightintel import auth
os.environ["FI_USERS"] = json.dumps({"sim": {"name": "Sim", "hash": auth.hash_password("sim-pass-123"), "owner": True}})
from flightintel.webapp import App, dispatch
app = App(demo=False)
_, _, _, ex = dispatch(app, "POST", "/api/login", {"host": "x.vercel.app"}, json.dumps({"username": "sim", "password": "sim-pass-123"}).encode(), None, static=False)
COOKIE = dict(ex).get("Set-Cookie", "").split(";")[0]
def call(m, p, body=None):
    t = time.time()
    try:
        code, _, data, _ = dispatch(app, m, p, {"host": "x.vercel.app", "cookie": COOKIE}, json.dumps(body).encode() if body is not None else b"", None, static=False)
        j = json.loads(data)
    except Exception as e:
        return 599, {"error": repr(e)}, 0
    return code, j, round(time.time() - t, 2)
EP = [("GET", "/api/session"), ("GET", "/api/meta"), ("GET", "/api/state"), ("GET", "/api/trends"), ("GET", "/api/intel/pulse"), ("GET", "/api/intel/ca720"),
      ("GET", "/api/intel/gateways"), ("GET", "/api/intel/concierge"), ("GET", "/api/intel/opportunities"), ("GET", "/api/intel/payments"), ("GET", "/api/intel/explore"),
      ("GET", "/api/intel/itinerary"), ("GET", "/api/intel/itinerary/share"), ("GET", "/api/intel/itinerary/finance"), ("GET", "/api/intel/itinerary/finance/assumptions"),
      ("POST", "/api/intel/itinerary/finance/scenario", {"overrides": {"alternatives": {"G_SZ_SH": "T07"}}}),
      ("PUT", "/api/intel/itinerary/finance/assumptions", {"assumptions": []})]
out = {"mode": mode, "files": len(pick), "results": {}}
for e in EP:
    code, j, dt = call(*e)
    note = ""
    if isinstance(j, dict):
        if "error" in j: note = str(j["error"])[:140]
        elif e[1].endswith("/itinerary"): note = f"history={sum(1 for v in j.get('history', {}).values() if v.get('count'))} hotels_img={sum(1 for h in j.get('hotels', []) if h.get('image'))} fx={bool(j.get('ledger'))}"
        elif e[1].endswith("/finance"): note = f"fx={ {c: v['per_usd'] for c, v in j['fx']['currencies'].items()} } helenEUR={j['per_person'].get('Helen', {}).get('consumption', {}).get('projected', {}).get('EUR')}"
        elif e[1].endswith("/gateways"): note = f"keys={list(j)[:4]}"
        elif e[1].endswith("/pulse") or e[1].endswith("/trends"): note = f"keys={list(j)[:4]}"
    out["results"][" ".join(e[:2])] = [code, dt, note]
print(json.dumps(out, indent=1, ensure_ascii=False))
