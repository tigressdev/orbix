"""Static import graph of frontend/src from main.tsx (static + dynamic import()). Prints unreachable modules."""
import re, sys, json
from pathlib import Path
SRC = Path(sys.argv[1]).resolve()
EXT = ['.ts', '.tsx', '/index.ts', '/index.tsx', '']
pat = re.compile(r"""(?:import|export)\s[^'"]*?from\s*['"]([^'"]+)['"]|import\(\s*['"]([^'"]+)['"]\s*\)|^\s*import\s*['"]([^'"]+)['"]""", re.M)
def resolve(frm, spec):
    if spec.startswith('@/'): base = SRC / spec[2:]
    elif spec.startswith('.'): base = (frm.parent / spec)
    else: return None
    for e in EXT:
        p = Path(str(base) + e)
        if p.is_file(): return p.resolve()
    return None
files = {p.resolve() for p in SRC.rglob('*') if p.suffix in ('.ts', '.tsx') and not p.name.endswith('.d.ts')}
edges = {}
for f in files:
    t = f.read_text(encoding='utf-8')
    edges[f] = {r for m in pat.finditer(t) for s in m.groups() if s for r in [resolve(f, s)] if r}
seen, stack = set(), [SRC / 'main.tsx']
while stack:
    f = stack.pop().resolve()
    if f in seen: continue
    seen.add(f); stack += edges.get(f, ())
un = sorted(f.relative_to(SRC).as_posix() for f in files - seen)
importers = {u: sorted(f.relative_to(SRC).as_posix() for f in files if (SRC/u).resolve() in edges[f]) for u in un}
print(json.dumps({"reachable": len(seen), "total": len(files), "unreachable": un, "imported_only_by": importers}, indent=1))
