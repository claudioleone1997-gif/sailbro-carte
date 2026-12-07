#!/usr/bin/env python3
"""Località costiere per la chat di SailBro (riconoscere «Trapani», «San Vito Lo Capo» anche senza internet).

Da GeoNames (CC BY 4.0): centri abitati (classe P) e isole (ISL/ISLS) dentro il riquadro della carta
(35.3–47.2 N, 6.4–19.4 E) entro 3 km dalla costa, oppure fuori dalla terraferma di Natural Earth 10m (pubblico
dominio): così restano anche le isole piccole che Natural Earth non disegna (Ponza, Ventotene…).
Nome in italiano quando GeoNames lo ha (Napoli, non Naples); l'altro nome resta come sinonimo.
Uscita: JSON compatto [[nome, lat, lon, tipo, abitanti, sinonimo?], …], tipo "p" = località, "i" = isola.

Uso: gazetteer.py <land.geojson> <out.json> <GeoNames XX.txt>… [--alt <alternateNamesV2 XX.txt>…]
"""
import json, math, sys
from shapely.geometry import shape, Point, LineString, Polygon, MultiPolygon
from shapely.prepared import prep
from shapely.ops import unary_union
from shapely.strtree import STRtree

S, W, N, E = 35.3, 6.4, 47.2, 19.4
KM = 3.0

def tx(lon, lat):  # equirettangolare locale: 1 unità = 1 grado di latitudine
    return (lon * math.cos(math.radians(lat)), lat)

def main():
    args = sys.argv[1:]
    alt_files = args[args.index("--alt") + 1:] if "--alt" in args else []
    args = args[: args.index("--alt")] if "--alt" in args else args
    land_path, out_path, *sources = args
    italian = {}
    for af in alt_files:
        for row in open(af, encoding="utf-8"):
            c = row.rstrip("\n").split("\t")
            if len(c) >= 5 and c[2] == "it" and not (len(c) > 7 and c[7] == "1") and not (len(c) > 6 and c[6] == "1"):
                if c[1] not in italian or (len(c) > 4 and c[4] == "1"):
                    italian[c[1]] = c[3]
    polys, lines = [], []
    for f in json.load(open(land_path))["features"]:
        g = shape(f["geometry"])
        for pg in (g.geoms if isinstance(g, MultiPolygon) else [g]):
            b = pg.bounds
            if b[2] < W - 1 or b[0] > E + 1 or b[3] < S - 1 or b[1] > N + 1:
                continue
            t = Polygon([tx(x, y) for x, y in pg.exterior.coords], [[tx(x, y) for x, y in r.coords] for r in pg.interiors])
            polys.append(t)
            lines.append(LineString(t.exterior.coords))
            lines.extend(LineString(r.coords) for r in t.interiors)
    land = prep(unary_union(polys))
    tree = STRtree(lines)
    lim = KM / 111.0
    out, seen = [], set()
    for src in sources:
        for row in open(src, encoding="utf-8"):
            c = row.rstrip("\n").split("\t")
            if len(c) < 15:
                continue
            name, fclass, fcode = c[1], c[6], c[7]
            lat, lon, pop = float(c[4]), float(c[5]), int(c[14] or 0)
            if not (S <= lat <= N and W <= lon <= E):
                continue
            if fclass == "P" and fcode not in ("PPLH", "PPLQ", "PPLW"):
                kind = "p"
            elif fclass == "T" and fcode in ("ISL", "ISLS"):
                kind = "i"
            else:
                continue
            p = Point(tx(lon, lat))
            near = tree.query(p.buffer(lim))
            if land.contains(p) and not any(lines[i].distance(p) <= lim for i in near):
                continue
            it = italian.get(c[0])
            if it and it != name:
                name, alias = it, name
            else:
                alias = None
            key = (name.lower(), round(lat, 2), round(lon, 2))
            if key in seen:
                continue
            seen.add(key)
            out.append([name, round(lat, 4), round(lon, 4), kind, pop] + ([alias] if alias else []))
    out.sort(key=lambda r: (-r[4], r[0]))
    json.dump(out, open(out_path, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(f"{len(out)} località → {out_path}")

if __name__ == "__main__":
    main()
