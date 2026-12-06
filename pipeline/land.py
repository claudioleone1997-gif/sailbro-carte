# Terre emerse per quadrato, dai poligoni di terra di OpenStreetMap (osmdata.openstreetmap.de, già calcolati dalla
# linea di costa): per ogni quadrato la terra con un margine (serve per la fascia costiera e per le linee di costa
# continue tra quadrati) e l'elenco dei quadrati che hanno mare.
# Uso: land.py <terre.geojsonseq|geojson> <cartella di lavoro> [W S E N per limitare l'area]
import sys, json, os
from shapely.geometry import shape, box
from shapely.strtree import STRtree
from shapely.ops import unary_union
from shapely import wkb
from common import BOX, all_cells, cell_bbox, dump

SRC, WORK = sys.argv[1], sys.argv[2]
LIMIT = tuple(map(float, sys.argv[3:7])) if len(sys.argv) >= 7 else BOX
MARGIN = 0.2
# Quadrati con sola laguna: per i poligoni di terra OSM la laguna è terra, ma va disegnata (laguna nord di Venezia:
# Torcello, Burano nord, Lio Piccolo). Le altre lagune italiane stanno in quadrati che hanno anche mare.
LAGOON_CELLS = {"4550_1200"}
COAST_BAND = 0.14  # come la fascia costiera di osm.py
os.makedirs(f"{WORK}/land", exist_ok=True)

def read(path):
    """GeoJSON (FeatureCollection o geometria) oppure GeoJSONSeq (una feature per riga, come da ogr2ogr)."""
    if path.endswith(".geojson"):
        d = json.load(open(path))
        return [shape(ft["geometry"]) for ft in d["features"]] if d.get("type") == "FeatureCollection" else [shape(d)]
    out = []
    for line in open(path):
        line = line.strip().lstrip("\x1e")
        if line: out.append(shape(json.loads(line)["geometry"]))
    return out

geoms = read(SRC)
geoms = [g.buffer(0) for g in geoms if not g.is_empty]
tree = STRtree(geoms)
print("poligoni di terra", len(geoms), file=sys.stderr)

cells = []
W0, S0, E0, N0 = LIMIT
for cid in all_cells():
    W, S, E, N = cell_bbox(cid)
    if E <= W0 or W >= E0 or N <= S0 or S >= N0: continue
    big = box(W - MARGIN, S - MARGIN, E + MARGIN, N + MARGIN)
    near = [geoms[i] for i in tree.query(big)]
    land = unary_union([g.intersection(big) for g in near]) if near else big.difference(big)
    frame = box(W, S, E, N)
    sea = frame.area - land.intersection(frame).area
    if sea / frame.area < 0.001 and cid not in LAGOON_CELLS:
        # Quadrato tutto terra: si tiene solo se è nella fascia costiera (mare entro ~15 km), così strade, paesi e
        # cime della fascia costiera non si interrompono lungo una riga dritta al confine con i quadrati di mare.
        sea_near = big.difference(land)
        if sea_near.is_empty or frame.distance(sea_near) > COAST_BAND: continue
    open(f"{WORK}/land/{cid}.wkb", "wb").write(wkb.dumps(land))
    cells.append(cid)
dump(cells, f"{WORK}/cells.json")
print("quadrati con mare o fascia costiera", len(cells), file=sys.stderr)
