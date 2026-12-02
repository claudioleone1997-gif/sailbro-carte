# Fasce costiere per l'estrazione OpenStreetMap: terra entro ~15 km dalla costa (strade, centri, uso del suolo,
# punti cospicui) ed entro ~2,5 km (edifici). Servono a osmium per non esportare tutta l'Italia interna.
# Uso: band.py <terre.geojsonseq> <uscita15.geojson> <uscita2.geojson>
import sys, json
from shapely.geometry import shape, mapping
from shapely.ops import unary_union
SRC, OUT15, OUT2 = sys.argv[1:4]
land = unary_union([shape(json.loads(l.strip().lstrip("\x1e"))["geometry"]).buffer(0) for l in open(SRC) if l.strip()])
coast = land.boundary.simplify(0.002)
for dist, out in ((0.15, OUT15), (0.03, OUT2)):
    band = coast.buffer(dist, 6).simplify(0.005)
    json.dump({"type": "Feature", "properties": {}, "geometry": mapping(band)}, open(out, "w"))
    print(out, round(band.area, 2), file=sys.stderr)
