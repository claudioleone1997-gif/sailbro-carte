# Quadrati «leggeri» per gli zoom 8–10 dell'app: solo ciò che la carta disegna fino a zoom 10, così da lontano si
# scaricano pochi KB per quadrato invece di decine di MB (edifici, campi, strade locali…). Il disegno resta identico:
# stesse regole di nautical-chart-draw.ts (livelli 0–1, zone, isolotti/moli, aeroporti, grandi lagune,
# traghetti, moli, strade principali; tutti i punti). Da zoom 11 l'app usa il quadrato completo.
# Uso: lite.py <cartella pubblicata>   (crea lo/<id>.json.gz e scrive "lo" nel manifest)
import sys, json, gzip, os

OUT = sys.argv[1]
ZONES = {"mpa", "restricted_area", "military", "anchorage", "marine_farm", "cable_area", "swim", "bathing", "tss_zone", "tss_caution"}
LINES = {"ferry", "pier", "tss_lane", "tss_line"}
ROAD_MIN = [0, 9, 10, 12, 13, 14, 14]

def big(a):  # stesso test dell'app: lago/laguna oltre ~5 km
    for poly in a["g"]:
        la = [p[0] for p in poly[0]]; lo = [p[1] for p in poly[0]]
        if max(la) - min(la) > 0.05 or max(lo) - min(lo) > 0.06: return True
    return False

def keep_area(a):
    k = a["k"]
    return k in ZONES or k in ("islet", "pier", "airport") or (k == "water" and big(a))

def keep_line(l):
    if l["k"] in LINES: return True
    if l["k"] == "road":
        c = l.get("c")
        c = 5 if c is None else c
        return (ROAD_MIN[c] if 0 <= c < len(ROAD_MIN) else 14) <= 10
    return False

def lite(cell):
    d = dict(cell["data"])
    cut = lambda levels: [x if i <= 1 else [] for i, x in enumerate(levels)]
    for k in ("land", "coast"):
        if d.get(k) is not None: d[k] = cut(d[k])
    d["depthAreas"] = {b: cut(v) for b, v in d["depthAreas"].items()}
    d["contours"] = {b: cut(v) for b, v in d["contours"].items()}
    d["soundings"] = []
    f = cell["features"]
    feats = {"points": f["points"], "lines": [l for l in f["lines"] if keep_line(l)], "areas": [a for a in f["areas"] if keep_area(a)]}
    return {**cell, "data": d, "features": feats, "buildings": [], "lite": True}

man_path = f"{OUT}/manifest.json"
manifest = json.load(open(man_path))
os.makedirs(f"{OUT}/lo", exist_ok=True)
done = 0
for cid, info in manifest["cells"].items():
    src, dst = f"{OUT}/cells/{cid}.json.gz", f"{OUT}/lo/{cid}.json.gz"
    if not os.path.exists(src): continue
    if info.get("lo") and info.get("loVersion") == info["version"] and os.path.exists(dst): continue
    gz = gzip.compress(json.dumps(lite(json.loads(gzip.decompress(open(src, "rb").read()))), separators=(",", ":"), ensure_ascii=False).encode(), 9, mtime=0)
    open(dst, "wb").write(gz)
    info["lo"], info["loVersion"] = len(gz), info["version"]
    done += 1
json.dump(manifest, open(man_path, "w"), separators=(",", ":"))
tot = sum(c.get("lo", 0) for c in manifest["cells"].values())
print("quadrati leggeri", done, "nuovi; totale MB", round(tot / 1e6, 1), file=sys.stderr)
