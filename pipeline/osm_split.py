# Smista gli oggetti OpenStreetMap (GeoJSONSeq di osmium) in un file per quadrato, in base al centro del loro
# ingombro: così osm.py lavora un quadrato alla volta e calcola terra e fasce costiere di ogni quadrato una volta sola.
# Uso: osm_split.py <osm.geojsonseq[.gz]> <cartella uscita> [W S E N: solo gli oggetti che toccano questo riquadro]
import sys, json, gzip, os
from common import cell_of

SRC, OUT = sys.argv[1], sys.argv[2]
LIM = tuple(map(float, sys.argv[3:7])) if len(sys.argv) >= 7 else None
PAD = 0.05
os.makedirs(OUT, exist_ok=True)
def bounds(c, b):
    if isinstance(c[0], (int, float)):
        x, y = c[0], c[1]
        if x < b[0]: b[0] = x
        if x > b[2]: b[2] = x
        if y < b[1]: b[1] = y
        if y > b[3]: b[3] = y
    else:
        for s in c: bounds(s, b)
buf, n = {}, 0
def flush(cid):
    with open(f"{OUT}/{cid}.jsonl", "a") as f: f.writelines(buf.pop(cid, []))
op = gzip.open if SRC.endswith(".gz") else open
for raw in op(SRC, "rt"):
    s = raw.strip().lstrip("\x1e")
    if not s: continue
    try:
        g = json.loads(s)["geometry"]
        b = [1e9, 1e9, -1e9, -1e9]
        if g["type"] == "GeometryCollection":
            for x in g["geometries"]: bounds(x["coordinates"], b)
        else: bounds(g["coordinates"], b)
    except Exception: continue
    if b[0] > b[2]: continue
    if LIM and (b[2] < LIM[0] - PAD or b[0] > LIM[2] + PAD or b[3] < LIM[1] - PAD or b[1] > LIM[3] + PAD): continue
    cid = cell_of((b[1] + b[3]) / 2, (b[0] + b[2]) / 2)
    buf.setdefault(cid, []).append(s + "\n"); n += 1
    if len(buf[cid]) >= 5000: flush(cid)
for cid in list(buf): flush(cid)
print("oggetti smistati", n, "quadrati", len(os.listdir(OUT)), file=sys.stderr)
