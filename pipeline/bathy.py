# Fondali e terra di un quadrato: linee di profondità e fasce azzurre dalle STESSE linee (griglia EMODnet ~115 m
# ricampionata ×4 e levigata), scandagli (il valore più prudente per blocco), terra e linea di costa dai poligoni
# OSM a 4 livelli di dettaglio, e le stime per la pesca (cigli, secche). Il quadrato si calcola su una finestra
# più larga (margine allineato alla griglia EMODnet) e poi si ritaglia: le linee continuano senza tagli tra quadrati.
# Uso: bathy.py <lavoro> <id quadrato> <geotiff della finestra> <W S E N della finestra>
import sys, json, math, os
import numpy as np
from PIL import Image
from skimage import measure
from skimage.filters import gaussian
from skimage.transform import resize
from shapely.geometry import LineString, Polygon, Point, box
from shapely.ops import polygonize, unary_union
from shapely.prepared import prep
from shapely import wkb
from common import cell_bbox, dump, r5

WORK, CID, TIF = sys.argv[1], sys.argv[2], sys.argv[3]
GW, GS, GE, GN = map(float, sys.argv[4:8])     # finestra della griglia (quadrato + margine)
W, S, E, N = cell_bbox(CID)
frame = box(W, S, E, N)
os.makedirs(f"{WORK}/bathy", exist_ok=True); os.makedirs(f"{WORK}/grid", exist_ok=True)

raw = np.array(Image.open(TIF), dtype=np.float64)
raw[~np.isfinite(raw)] = 0
raw[np.abs(raw) > 20000] = 0          # nessun dato
d = -raw                               # profondità positiva (terra ≤ 0)
k = 4
D = gaussian(resize(d, (d.shape[0] * k, d.shape[1] * k), order=1, mode="edge", anti_aliasing=False), sigma=2.2, preserve_range=True)
h, w = D.shape
P = 3
DP = np.pad(D, P, mode="edge")
lon = lambda c: GW + (c - P + 0.5) * (GE - GW) / w
lat = lambda r: GN - (r - P + 0.5) * (GN - GS) / h
def depth_at(la, lo):
    r = int((GN - la) / (GN - GS) * h); c = int((lo - GW) / (GE - GW) * w)
    return D[min(max(r, 0), h - 1), min(max(c, 0), w - 1)]

land_all = wkb.loads(open(f"{WORK}/land/{CID}.wkb", "rb").read())
land = land_all.intersection(frame.buffer(0.02, join_style=2))

LEVELS = [2, 5, 10, 20, 50, 100, 200, 500, 1000]
TOL = [0.004, 0.0012, 0.0004, 0.00015]
# Riempimenti (terra e fasce azzurre) un poco oltre il bordo: il disegno li taglia sul bordo del quadrato allineato
# ai pixel, così tra quadrati vicini non resta il filo chiaro dell'antialiasing. Le linee restano sul quadrato.
OVER = 0.004
wframe = frame.buffer(OVER, join_style=2)
lines_of = lambda g: [x for x in getattr(g, "geoms", [g]) if x.geom_type == "LineString" and len(x.coords) >= 2]
contours, shallower = {}, {}
for L in LEVELS:
    wide_lines = []
    if D.max() >= L:
        for cs in measure.find_contours(DP, L):
            if len(cs) < 4: continue
            wide_lines += lines_of(LineString([(lon(c), lat(r)) for r, c in cs]).intersection(wframe))
    per_lines, per_polys = [], []
    for tol in TOL:
        wl = [l.simplify(tol) for l in wide_lines]
        wl = [l for l in wl if l.length > tol * 4]
        # linee disegnate = stesse linee semplificate dei bordi delle fasce, tagliate sul quadrato
        per_lines.append([[[r5(y), r5(x)] for x, y in x.coords] for l in wl for x in lines_of(l.intersection(frame))])
        faces = polygonize(unary_union(wl + [wframe.exterior]))
        per_polys.append(unary_union([f for f in faces if depth_at(f.representative_point().y, f.representative_point().x) < L]))
    if any(per_lines): contours[str(L)] = per_lines
    shallower[L] = per_polys

def rings(g, tol=None, min_area=0.0):
    if tol: g = g.simplify(tol, preserve_topology=True)
    out = []
    for p in getattr(g, "geoms", [g]):
        if p.is_empty or not isinstance(p, Polygon) or p.area < min_area: continue
        out.append([[[r5(y), r5(x)] for x, y in p.exterior.coords]] + [[[r5(y), r5(x)] for x, y in i.coords] for i in p.interiors])
    return out
bands = {}
for lo_, hi in [(0, 2), (2, 5), (5, 10), (10, 20)]:
    bands[f"{lo_}-{hi}"] = [rings(shallower[hi][i] if lo_ == 0 else shallower[hi][i].difference(shallower[lo_][i])) for i in range(4)]

# Terra (riempimento) e linea di costa (solo la costa vera, non il bordo del quadrato).
land_in = land.intersection(wframe)
land_lod = [rings(land_in, 0.003, 4e-6), rings(land_in, 0.0008, 4e-7), rings(land_in, 0.0002), rings(land_in, 0.00004)]
coast_lod = []
# La costa si semplifica su un ritaglio poco più largo del quadrato (che fonde anche i tasselli dei poligoni OSM) e
# solo dopo si taglia sul quadrato: semplificando la terra già ritagliata, il bordo del quadrato si "piegava" e
# compariva come linea di costa lungo i confini tra quadrati.
wide = land  # già ritagliata con 0,02° di margine (vedi sopra)
for tol in (0.003, 0.0008, 0.0002, 0.00004):
    b = wide.simplify(tol, preserve_topology=True).boundary if not wide.is_empty else None
    c = b.intersection(frame) if b is not None else None
    coast_lod.append([] if c is None else [[[r5(y), r5(x)] for x, y in p.coords] for p in getattr(c, "geoms", [c]) if p.geom_type == "LineString" and len(p.coords) >= 2])

# Scandagli: fitti vicino alla costa (blocchi ~350 m), radi al largo (~900 m); il punto più basso del blocco.
rh, rw = raw.shape
rlon = lambda c: GW + (c + 0.5) * (GE - GW) / rw
rlat = lambda r: GN - (r + 0.5) * (GN - GS) / rh
near = prep(land_all.buffer(0.04)); landp = prep(land_all.buffer(0.0014)); fp = prep(frame)
sound = []
for B, test in ((3, True), (8, False)):
    for r0 in range(0, rh, B):
        for c0 in range(0, rw, B):
            la, lo_ = rlat(r0 + B / 2), rlon(c0 + B / 2)
            if not (S <= la < N and W <= lo_ < E): continue
            if near.contains(Point(lo_, la)) != test: continue
            blk = d[r0:r0 + B, c0:c0 + B]
            m = np.where(blk >= 1.0, blk, np.inf)
            if not np.isfinite(m).any(): continue
            i = np.unravel_index(np.argmin(m), m.shape)
            p = Point(rlon(c0 + i[1]), rlat(r0 + i[0]))
            if landp.contains(p) or not fp.contains(p): continue
            v = float(m[i])
            sound.append([round(p.y, 4), round(p.x, 4), math.floor(v * 10) / 10 if v < 31 else int(round(v))])

# Stime per la pesca: cigli (scarpate ripide lungo le batimetriche) e secche (alti fondali isolati).
dy = (GN - GS) / h * 111000; dx = (GE - GW) / w * 111000 * math.cos(math.radians((S + N) / 2))
gy, gx = np.gradient(D, dy, dx)
slope = np.hypot(gx, gy)
cig = []
for L in (20, 30, 40, 50, 60, 80, 100, 130):
    if D.max() < L: continue
    for cs in measure.find_contours(D, L):
        run = []
        for r, c in cs:
            if slope[int(min(r, h - 1)), int(min(c, w - 1))] > 0.10: run.append((lon(c + P), lat(r + P)))
            else:
                if len(run) >= 6: cig.append(LineString(run))
                run = []
        if len(run) >= 6: cig.append(LineString(run))
lp = prep(land_all)
cig = [l.intersection(frame) for l in cig if l.length > 0.004 and not lp.intersects(l)]
cig = [l for l in cig if not l.is_empty and l.geom_type == "LineString"]
from scipy import ndimage
mn = ndimage.minimum_filter(D, size=9); big = ndimage.maximum_filter(D, size=25)
shoals = []
for r, c in zip(*np.where((D == mn) & (D > 3) & (D < 45) & (big - D > 12))):
    p = Point(lon(c + P), lat(r + P))
    if not fp.contains(p) or land_all.distance(p) < 0.006: continue
    shoals.append([r5(p.y), r5(p.x), int(round(D[r, c]))])

data = {"bbox": [W, S, E, N], "lodZoom": [8, 10, 12], "land": land_lod, "coast": coast_lod, "depthAreas": bands, "contours": contours,
        "soundings": sound, "source": "Fondali © EMODnet Bathymetry · costa © OpenStreetMap"}
dump(data, f"{WORK}/bathy/{CID}.json")
dump({"cigli": [[[r5(y), r5(x)] for x, y in l.simplify(0.0002).coords] for l in cig], "secche": shoals}, f"{WORK}/bathy/{CID}.est.json")
np.savez_compressed(f"{WORK}/grid/{CID}.npz", D=D.astype(np.float32), win=np.array([GW, GS, GE, GN]))
print(CID, "linee", {k: len(v[3]) for k, v in contours.items()}, "scandagli", len(sound), "cigli", len(cig), "secche", len(shoals), file=sys.stderr)
