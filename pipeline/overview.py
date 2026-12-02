# Carta base di tutto il riquadro (leggera): terra dai poligoni OSM semplificati, linee dei 200 e 1000 m
# (Natural Earth), nomi dei mari e delle terre. L'app la scarica da GitHub Pages (overview.json) e la usa dove non
# c'è la carta di dettaglio. Uso: overview.py <terre.geojsonseq> <cartella NE bathymetry> <uscita>
import sys, json
from shapely.geometry import shape, box
from shapely.ops import unary_union
from common import BOX
SRC, NE, OUT = sys.argv[1:4]
W, S, E, N = BOX
frame = box(W - 0.5, S - 0.5, E + 0.5, N + 0.5)
r4 = lambda v: round(v, 4)
land = unary_union([shape(json.loads(l.strip().lstrip("\x1e"))["geometry"]).buffer(0) for l in open(SRC) if l.strip()]).intersection(frame)
def polys(g, tol, min_area):
    g = g.simplify(tol, preserve_topology=True); out = []
    for p in getattr(g, "geoms", [g]):
        if p.geom_type != "Polygon" or p.area < min_area: continue
        out.append([[[r4(y), r4(x)] for x, y in p.exterior.coords]] + [[[r4(y), r4(x)] for x, y in i.coords] for i in p.interiors if i.length > tol * 20])
    return out
def lines(g, tol):
    g = g.simplify(tol)
    return [[[r4(y), r4(x)] for x, y in p.coords] for p in getattr(g, "geoms", [g]) if p.geom_type == "LineString" and len(p.coords) > 2]
contours = {}
for lv, n in (("200", "ne_10m_bathymetry_K_200"), ("1000", "ne_10m_bathymetry_J_1000")):
    try:
        deep = unary_union([shape(f["geometry"]).buffer(0).intersection(frame) for f in json.load(open(f"{NE}/{n}.geojson"))["features"]])
        contours[lv] = lines(deep.boundary.intersection(frame).difference(land.buffer(0.01)), 0.01)
    except Exception as e:
        print("linee", lv, e, file=sys.stderr)
NAMES = [("Mar Tirreno", 39.9, 12.3, "sea"), ("Mar Ionio", 37.6, 18.2, "sea"), ("Mar Adriatico", 42.6, 15.6, "sea"), ("Mar Ligure", 43.7, 8.9, "sea"),
         ("Canale di Sicilia", 36.9, 12.4, "sea"), ("Mar di Sardegna", 40.2, 7.4, "sea"), ("Mar Mediterraneo", 35.9, 16.8, "sea"),
         ("Sicilia", 37.55, 14.2, "land"), ("Sardegna", 40.05, 9.05, "land"), ("Corsica", 42.15, 9.1, "land"), ("Italia", 42.4, 13.0, "land"),
         ("Malta", 35.92, 14.4, "land"), ("Croazia", 44.9, 15.6, "land"), ("Tunisia", 35.9, 9.6, "land")]
out = {"bbox": [W, S, E, N], "land": [polys(land, 0.02, 4e-4), polys(land, 0.004, 2e-5)], "contours": contours,
       "names": [[n, la, lo, t] for n, la, lo, t in NAMES], "source": "© OpenStreetMap (poligoni di terra) · Natural Earth"}
json.dump(out, open(OUT, "w"), separators=(",", ":"))
print("carta base", {k: sum(len(p[0]) for p in v) for k, v in zip(("z<=7", "z>7"), out["land"])}, file=sys.stderr)
