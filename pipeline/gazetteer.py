#!/usr/bin/env python3
"""Località costiere per la chat di SailBro (riconoscere «Trapani», «San Vito Lo Capo» anche senza internet).

Da GeoNames (CC BY 4.0): centri abitati (classe P) entro 3 km dalla costa e isole (ISL/ISLS) dentro il riquadro
della carta (35.3–47.2 N, 6.4–19.4 E). Costa da Natural Earth 10m (pubblico dominio).
Uscita: JSON compatto [[nome, lat, lon, tipo, abitanti], …], tipo "p" = località, "i" = isola; più abitati prima.

Uso: gazetteer.py <coastline.geojson> <out.json> <GeoNames XX.txt>…
"""
import json, math, sys
from shapely.geometry import shape, Point, LineString, MultiLineString
from shapely.strtree import STRtree

S, W, N, E = 35.3, 6.4, 47.2, 19.4
KM = 3.0

def tx(lon, lat):  # equirettangolare locale: 1 unità = 1 grado di latitudine
    return (lon * math.cos(math.radians(lat)), lat)

def main():
    coast_path, out_path, *sources = sys.argv[1:]
    lines = []
    for f in json.load(open(coast_path))["features"]:
        g = shape(f["geometry"])
        for ln in (g.geoms if isinstance(g, MultiLineString) else [g]):
            xs = [c for c in ln.coords if W - 1 <= c[0] <= E + 1 and S - 1 <= c[1] <= N + 1]
            if len(xs) >= 2:
                lines.append(LineString([tx(x, y) for x, y in ln.coords]))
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
            if not any(lines[i].distance(p) <= lim for i in near):
                continue
            key = (name.lower(), round(lat, 2), round(lon, 2))
            if key in seen:
                continue
            seen.add(key)
            out.append([name, round(lat, 4), round(lon, 4), kind, pop])
    out.sort(key=lambda r: (-r[4], r[0]))
    json.dump(out, open(out_path, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(f"{len(out)} località → {out_path}")

if __name__ == "__main__":
    main()
