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
