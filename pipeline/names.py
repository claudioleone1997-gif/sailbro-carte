# Nomi della costa per la ricerca dell'app (Cerca, VICINI, «+ Piano»): un file unico names.json.gz con i punti con
# nome già presenti nei quadrati pubblicati, solo quelli utili dal mare. Porti, cale, capi, isolotti, secche, fari…
# stanno già nella fascia costiera; torri, chiese, castelli, antenne e cime solo entro 2 km dalla riva, i paesi entro
# 1 km. Niente nomi in caratteri arabi (Tunisia/Libia) se non hanno anche la forma latina, niente stime/EMODnet.
# Uso: names.py <cartella pubblicata>   (scrive names.json.gz e "names" nel manifest)
import sys, os, json, gzip, re, math
from shapely.geometry import Polygon, Point
from shapely.ops import unary_union
from shapely.strtree import STRtree

OUT = sys.argv[1]
# tipo della carta → codice dell'app
KIND = {
    "harbour": "port", "marina": "port", "anchorage": "anch", "bay": "bay", "beach": "beach", "cape": "cape",
    "island": "island", "islet": "islet", "rock": "rock", "shoal": "shoal", "wreck": "wreck", "light": "light",
    "beacon": "beacon", "cave": "cave", "cliff": "cliff", "strait": "strait",
    "tower": "tower", "castle": "castle", "church": "church", "landmark": "landmark", "antenna": "antenna",
    "peak": "peak", "place": "place",
}
NEAR_SHORE_M = {"tower": 2000, "castle": 2000, "church": 2000, "landmark": 2000, "antenna": 2000, "peak": 2000, "place": 1000}
ARABIC = re.compile(r"[؀-ۿݐ-ݿﭐ-﷿ﹰ-﻿]")
LATIN = re.compile(r"[A-Za-zÀ-ÿĀ-ž]")
SKIP = re.compile(r"\((stima|EMODnet)|^(phare|radar|no\.?\s*\d+|faro|fanale)$", re.I)


def clean(name: str):
    n = " ".join(str(name).split())
    if ARABIC.search(n):
        parts = [p.strip() for p in re.split(r"[/|;]", n) if p.strip() and not ARABIC.search(p) and LATIN.search(p)]
        if not parts: return None
        n = parts[0]
    if not LATIN.search(n) or len(n) < 2 or SKIP.search(n): return None
    return n[:60]


def where(g):
    if "p" in g: return g["p"]
    rings = g.get("g")
    try:
        ring = rings[0][0]
        la = [p[0] for p in ring]; lo = [p[1] for p in ring]
        return [(min(la) + max(la)) / 2, (min(lo) + max(lo)) / 2]
    except Exception:  # noqa: BLE001
        return None


def land_of(data):
    polys = []
    levels = data.get("land") or []
    for poly in (levels[-1] if levels else []):
        try:
            outer = [(p[1], p[0]) for p in poly[0]]
            if len(outer) >= 4: polys.append(Polygon(outer, [[(p[1], p[0]) for p in h] for h in poly[1:] if len(h) >= 4]).buffer(0))
        except Exception:  # noqa: BLE001
            pass
    return polys


def main():
    man_path = os.path.join(OUT, "manifest.json")
    man = json.load(open(man_path))
    rows, cells = [], sorted(f for f in os.listdir(os.path.join(OUT, "cells")) if f.endswith(".json.gz"))
    for f in cells:
        d = json.loads(gzip.decompress(open(os.path.join(OUT, "cells", f), "rb").read()))
        feats = d.get("features") or {}
        cand = []
        for lst in feats.values():
            if not isinstance(lst, list): continue
            for g in lst:
                if not isinstance(g, dict) or not g.get("n") or g.get("k") not in KIND: continue
                n = clean(g["n"]); p = where(g)
                if n and p: cand.append((n, g["k"], p))
        if not cand: continue
        shore = None
        if any(k in NEAR_SHORE_M for _, k, _ in cand):
            polys = land_of(d.get("data") or {})
            shore = STRtree([pl.boundary for pl in polys]) if polys else None
            bounds = [pl.boundary for pl in polys]
        for n, k, (lat, lon) in cand:
            lim = NEAR_SHORE_M.get(k)
            if lim:
                if shore is None: continue
                kx = math.cos(math.radians(lat))
                pt = Point(lon, lat)
                near = shore.query(pt.buffer(lim / 111320 / max(kx, 0.2)))
                dmin = min((bounds[i].distance(pt) for i in near), default=None)
                if dmin is None or dmin * 111320 * kx > lim: continue
            rows.append([n, KIND[k], round(lat, 5), round(lon, 5)])
    # Doppioni: stesso nome e tipo entro ~1 km (stesso punto in due quadrati, o nodo e area).
    rows.sort(key=lambda r: (r[1], r[0].lower(), r[2], r[3]))
    out = []
    for r in rows:
        dup = False
        for o in reversed(out[-8:]):
            if o[1] == r[1] and o[0].lower() == r[0].lower() and abs(o[2] - r[2]) < 0.01 and abs(o[3] - r[3]) < 0.013:
                dup = True; break
        if not dup: out.append(r)
    body = json.dumps({"version": man.get("version"), "rows": out}, ensure_ascii=False, separators=(",", ":")).encode()
    with open(os.path.join(OUT, "names.json.gz"), "wb") as fh: fh.write(gzip.compress(body, 9))
    man["names"] = "names.json.gz"
    json.dump(man, open(man_path, "w"), ensure_ascii=False, separators=(",", ":"))
    by = {}
    for r in out: by[r[1]] = by.get(r[1], 0) + 1
    print(f"nomi: {len(out)} ({len(body) // 1024} KB, {os.path.getsize(os.path.join(OUT, 'names.json.gz')) // 1024} KB gz)", sorted(by.items(), key=lambda x: -x[1]))


try:
    main()
except Exception as e:  # noqa: BLE001  i nomi non devono mai bloccare la pubblicazione della carta
    print(f"nomi della costa non aggiornati: {e}")
