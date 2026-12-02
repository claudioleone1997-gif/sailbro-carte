# File finali della carta: un file compresso per quadrato (fondali + oggetti + edifici) e il manifest con quadrati,
# dimensioni e settori, pubblicati su GitHub Pages e scaricati dall'app.
# Uso: assemble.py <lavoro> <uscita> <versione>
import sys, json, gzip, os, glob
from common import SECTORS, sectors_of, cell_bbox

WORK, OUT, VERSION = sys.argv[1], sys.argv[2], sys.argv[3]
os.makedirs(f"{OUT}/cells", exist_ok=True)
manifest = {"version": VERSION, "format": 1, "cells": {}, "sectors": [{"id": k, "name": n, "bbox": list(b)} for k, n, b in SECTORS]}
# Quadrati già pubblicati (aggiornamento parziale per settore): restano nel manifest.
if os.path.exists(f"{OUT}/manifest.json"):
    manifest["cells"] = json.load(open(f"{OUT}/manifest.json")).get("cells", {})
for path in sorted(glob.glob(f"{WORK}/bathy/*.json")):
    if path.endswith(".est.json"): continue
    cid = os.path.basename(path)[:-5]
    if not os.path.exists(f"{WORK}/feat/{cid}.json"): continue
    cell = {"id": cid, "bbox": list(cell_bbox(cid)), "version": VERSION, "data": json.load(open(path)),
            "features": json.load(open(f"{WORK}/feat/{cid}.json")), "buildings": json.load(open(f"{WORK}/feat/{cid}.buildings.json"))["areas"]}
    raw = json.dumps(cell, separators=(",", ":"), ensure_ascii=False).encode()
    gz = gzip.compress(raw, 9, mtime=0)
    open(f"{OUT}/cells/{cid}.json.gz", "wb").write(gz)
    manifest["cells"][cid] = {"bytes": len(gz), "sectors": sectors_of(cid), "version": VERSION}
json.dump(manifest, open(f"{OUT}/manifest.json", "w"), separators=(",", ":"))
tot = sum(c["bytes"] for c in manifest["cells"].values())
print("quadrati", len(manifest["cells"]), "MB", round(tot / 1e6, 1), file=sys.stderr)

# Indice leggero per l'assistente: punti di pesca e perimetri delle aree protette di tutti i quadrati pubblicati.
from shapely.geometry import Polygon
def simp(poly, tol=0.001):
    out = []
    for ring in poly:
        try:
            p = Polygon([(x, y) for y, x in ring]).simplify(tol, preserve_topology=True)
            out.append([[round(y, 4), round(x, 4)] for x, y in p.exterior.coords])
        except Exception: pass
    return [r for r in out if len(r) >= 4]
points, areas, seen = [], [], set()
for path in sorted(glob.glob(f"{OUT}/cells/*.json.gz")):
    c = json.loads(gzip.decompress(open(path, "rb").read()))
    W, S, E, N = c["bbox"]
    for p in c["features"]["points"]:
        if p["k"] == "species" and W <= p["p"][1] < E and S <= p["p"][0] < N: points.append(p)
    for a in c["features"]["areas"]:
        if a["k"] != "mpa" or not a.get("n"): continue
        g = [simp(poly) for poly in a["g"]]
        key = (a["n"], json.dumps(g)[:300])
        if key in seen: continue
        seen.add(key); areas.append({"k": "mpa", "n": a["n"], "g": [x for x in g if x]})
json.dump({"points": points, "lines": [], "areas": areas}, open(f"{OUT}/fishing.json", "w"), separators=(",", ":"), ensure_ascii=False)
print("indice pesca", len(points), "aree protette", len(areas), file=sys.stderr)
