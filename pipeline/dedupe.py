# Doppioni della carta: oggetti dello stesso tipo quasi nello stesso punto (di solito lo stesso oggetto arrivato da
# due fonti, es. OSM + EMODnet) diventano uno solo, il più completo; i nomi segnaposto («N/A») si tolgono.
# Due oggetti si uniscono solo se i nomi sono compatibili (uno manca o è contenuto nell'altro): grotte numerate,
# relitti «1» e «2», cale diverse restano tutte. Le rovine e le specie di pesca non si toccano (spesso oggetti diversi molto vicini); scogli, relitti e ostruzioni
# solo se praticamente coincidenti. Si può rilanciare: se non c'è nulla da togliere il quadrato non cambia.
# Uso: dedupe.py <cartella pubblicata> [--report file.tsv] [--dry]
import sys, json, gzip, os, math

OUT = sys.argv[1]
REPORT = sys.argv[sys.argv.index("--report") + 1] if "--report" in sys.argv else None
DRY = "--dry" in sys.argv
NEVER = {"ruin", "species"}
RADIUS = {"rock": 5, "wreck": 5, "obstruction": 5, "shoal": 5, "mooring": 3, "buoy": 3, "beacon": 3}
DEFAULT_M = 15
PLACEHOLDER = {"n/a", "na", "n.a.", "unknown", "sconosciuto", "-", "?"}

def placeholder(n): return isinstance(n, str) and n.strip().lower() in PLACEHOLDER
def score(p):
    return len(p.get("i") or []) * 2 + (5 if p.get("major") else 0) + (3 if p.get("n") and not placeholder(p.get("n")) else 0) + len(str(p.get("c") or "")) / 100
STOP = {"is", "isola", "isolotto", "isolotti", "parrocchia", "chiesa", "cappella", "di", "del", "della", "delle", "dei", "degli", "dello", "il", "lo", "la", "le", "gli", "l", "d", "san", "santa", "s", "santo"}
def tokens(n):
    import re
    return {t for t in re.findall(r"[a-zà-ÿ0-9]+", n.lower()) if t not in STOP}
def same_name(a, b):
    """Nomi compatibili: uno manca, oppure le parole di uno stanno tutte nell'altro (es. «Filicudi» e «I. Filicudi»)."""
    if not a or not b or placeholder(a) or placeholder(b): return True
    ta, tb = tokens(a), tokens(b)
    return ta <= tb or tb <= ta
def dist_m(a, b):
    la = math.radians((a[0] + b[0]) / 2)
    return math.hypot((a[0] - b[0]) * 111_320, (a[1] - b[1]) * 111_320 * math.cos(la))

def dedupe(points, report, cid):
    for p in points:
        if placeholder(p.get("n")):
            report.append((cid, p["k"], "nome tolto", p.get("n"), "", 0)); p.pop("n", None)
    keep, drop = list(points), set()
    by_kind = {}
    for idx, p in enumerate(keep):
        if p["k"] not in NEVER: by_kind.setdefault(p["k"], []).append(idx)
    for k, idxs in by_kind.items():
        r = RADIUS.get(k, DEFAULT_M)
        idxs.sort(key=lambda i: keep[i]["p"][0])
        for a_pos, i in enumerate(idxs):
            if i in drop: continue
            for j in idxs[a_pos + 1:]:
                if keep[j]["p"][0] - keep[i]["p"][0] > r / 111_000: break
                if j in drop: continue
                d = dist_m(keep[i]["p"], keep[j]["p"])
                if d > r or not same_name(keep[i].get("n"), keep[j].get("n")): continue
                win, lose = (i, j) if score(keep[i]) >= score(keep[j]) else (j, i)
                if not keep[win].get("n") and keep[lose].get("n"): keep[win]["n"] = keep[lose]["n"]
                report.append((cid, k, "doppione tolto", keep[lose].get("n") or "", keep[win].get("n") or "", round(d, 1)))
                drop.add(lose)
                if lose == i: break
    return [p for n, p in enumerate(keep) if n not in drop]

man_path = f"{OUT}/manifest.json"
manifest = json.load(open(man_path))
report, touched = [], 0
for cid, info in manifest["cells"].items():
    path = f"{OUT}/cells/{cid}.json.gz"
    if not os.path.exists(path): continue
    c = json.loads(gzip.decompress(open(path, "rb").read()))
    before = len(report)
    pts = c["features"]["points"]
    c["features"]["points"] = dedupe(pts, report, cid)
    if len(report) == before: continue
    touched += 1
    if DRY: continue
    parts = info["version"].split("+")
    info["version"] = c["version"] = "+".join([parts[0], "u1", *[x for x in parts[1:] if x != "u1"]]) if "u1" not in parts else info["version"] + "u"
    gz = gzip.compress(json.dumps(c, separators=(",", ":"), ensure_ascii=False).encode(), 9, mtime=0)
    open(path, "wb").write(gz)
    info["bytes"] = len(gz)
if not DRY: json.dump(manifest, open(man_path, "w"), separators=(",", ":"))
if REPORT:
    with open(REPORT, "w") as f:
        f.write("quadrato\ttipo\tazione\tnome tolto\tnome tenuto\tdistanza m\n")
        for r in report: f.write("\t".join(str(x) for x in r) + "\n")
removed = sum(1 for r in report if r[2] == "doppione tolto")
print(f"doppioni tolti {removed}, nomi segnaposto tolti {len(report) - removed}, quadrati aggiornati {touched}", file=sys.stderr)
