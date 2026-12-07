# Zone A/B/C/D delle aree marine protette che OpenStreetMap non ha, ricostruite dai punti dei decreti ministeriali
# (amp_zones.json: punti, perimetro e anelli di ogni zona). Ogni zona = anelli del decreto (o il resto del perimetro)
# meno le zone già elencate prima e meno la terra della carta. Si aggiungono ai quadrati pubblicati come aree «mpa»
# con il nome «Zona X · AMP … (dal decreto)»: l'app le mostra come le zone delle Egadi, con l'avviso che sono
# ricostruite e indicative. Idempotente: le zone «dal decreto» già presenti vengono sostituite.
# Uso: amp_zones.py <cartella pubblicata> [solo-anteprima.json]
import sys, json, gzip, os, re, hashlib, math
from shapely.geometry import Polygon, MultiPolygon, box
from shapely.ops import unary_union

OUT = sys.argv[1]
SPEC_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "amp_zones.json")
SPEC = json.load(open(SPEC_PATH))
TAG = "amp" + hashlib.sha1(open(SPEC_PATH, "rb").read()).hexdigest()[:6]

def coord(s):
    """«39 02.45» (gradi e primi decimali) o «42 08 16» (gradi primi secondi) → gradi decimali."""
    n = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", s)]
    return n[0] + n[1] / 60 + (n[2] / 3600 if len(n) > 2 else 0)

def ring(points, labels):
    pts = [(coord(points[l][1]), coord(points[l][0])) for l in labels]  # (lon, lat)
    p = Polygon(pts)
    return p if p.is_valid else p.buffer(0)

def land_for(bounds):
    W, S, E, N = bounds
    polys = []
    for f in os.listdir(f"{OUT}/cells"):
        cid = f[:-8]
        s, w = int(cid[:4]) / 100, int(cid[5:]) / 100
        if w > E or w + 0.5 < W or s > N or s + 0.5 < S: continue
        c = json.loads(gzip.decompress(open(f"{OUT}/cells/{f}", "rb").read()))
        for poly in c["data"]["land"][-1]:
            try:
                g = Polygon([(x, y) for y, x in poly[0]], [[(x, y) for y, x in r] for r in poly[1:]])
                polys.append(g if g.is_valid else g.buffer(0))
            except Exception: pass
        for a in c["features"]["areas"]:
            if a["k"] == "islet":
                for poly in a["g"]:
                    try: polys.append(Polygon([(x, y) for y, x in poly[0]]).buffer(0))
                    except Exception: pass
    return unary_union(polys) if polys else Polygon()

def osm_perimeter(pattern, bounds):
    """Perimetro già presente nei quadrati (area «mpa» di OpenStreetMap il cui nome contiene pattern)."""
    W, S, E, N = bounds
    rx = re.compile(pattern, re.I)
    polys = []
    for f in os.listdir(f"{OUT}/cells"):
        cid = f[:-8]
        s, w = int(cid[:4]) / 100, int(cid[5:]) / 100
        if w > E or w + 0.5 < W or s > N or s + 0.5 < S: continue
        c = json.loads(gzip.decompress(open(f"{OUT}/cells/{f}", "rb").read()))
        for a in c["features"]["areas"]:
            if a["k"] == "mpa" and a.get("src") != "decreto" and rx.search(a.get("n") or "") and not re.search(r"zona\s+[a-d]", a.get("n") or "", re.I):
                for poly in a["g"]:
                    try: polys.append(Polygon([(x, y) for y, x in poly[0]], [[(x, y) for y, x in r] for r in poly[1:]]).buffer(0))
                    except Exception: pass
    # i pezzi di quadrati vicini si sovrappongono di poco: la piccola dilatazione li salda
    return unary_union([q.buffer(1e-5) for q in polys]).buffer(-1e-5) if polys else None

def rings_of(g):
    out = []
    for p in (g.geoms if hasattr(g, "geoms") else [g]):
        if not isinstance(p, Polygon): continue
        if p.is_empty or p.area < 1e-9: continue
        out.append([[[round(y, 5), round(x, 5)] for x, y in p.exterior.coords]] + [[[round(y, 5), round(x, 5)] for x, y in r.coords] for r in p.interiors])
    return out

def coast_band(P, spec, land):
    """Fascia di mare entro spec["m"] metri dalla costa dell'isola/costa che contiene spec["near"], ritagliata da spec["clip"]."""
    from shapely.geometry import Point
    from shapely import affinity
    lat, lon = coord(spec["near"][0]), coord(spec["near"][1])
    pt = Point(lon, lat)
    parts = list(land.geoms) if hasattr(land, "geoms") else [land]
    isl = min(parts, key=lambda q: q.distance(pt))
    k = math.cos(math.radians(lat))
    # buffer in metri: si lavora in un piano dove 1 unità ≈ 1 grado di latitudine in entrambe le direzioni
    flat = affinity.scale(isl, xfact=k, yfact=1, origin=(lon, lat))
    band = affinity.scale(flat.buffer(spec["m"] / 111320, 32), xfact=1 / k, yfact=1, origin=(lon, lat))
    return band.intersection(ring(P, spec["clip"])) if spec.get("clip") else band

def build():
    areas = []  # (nome, geometria, zona)
    for aid, a in SPEC.items():
        P = a["points"]
        lons = [coord(v[1]) for v in P.values()]; lats = [coord(v[0]) for v in P.values()]
        land = land_for((min(lons) - 0.2, min(lats) - 0.2, max(lons) + 0.2, max(lats) + 0.2))
        shape = lambda r: coast_band(P, r, land) if isinstance(r, dict) else ring(P, r)
        perim = unary_union([ring(P, r) for r in a["perimeter"]]) if a.get("perimeter") else None
        if a.get("perimeter_osm"):
            perim = osm_perimeter(a["perimeter_osm"], (min(lons) - 0.2, min(lats) - 0.2, max(lons) + 0.2, max(lats) + 0.2))
            if perim is None: sys.exit(f"{aid}: perimetro OSM «{a['perimeter_osm']}» non trovato")
        done = []
        zones = []
        for z in a["zones"]:
            g = perim if z.get("rest") else unary_union([shape(r) for r in z["rings"]])
            if perim is not None: g = g.intersection(perim)
            if done: g = g.difference(unary_union(done))
            done.append(g)
            zones.append((z["zone"], g))
        for zn, g in zones:
            areas.append((f"Zona {zn} · {a['short']} (dal decreto, {a['source']})", g.difference(land)))
        if perim is not None and a.get("add_perimeter"):
            areas.append((f"{a['name']} (dal decreto, {a['source']})", perim.difference(land)))
    return areas

areas = build()
if len(sys.argv) > 2:
    json.dump([{"n": n, "g": rings_of(g)} for n, g in areas], open(sys.argv[2], "w"))
    sys.exit(0)

man_path = f"{OUT}/manifest.json"
manifest = json.load(open(man_path))
touched = 0
for cid, info in manifest["cells"].items():
    path = f"{OUT}/cells/{cid}.json.gz"
    if not os.path.exists(path): continue
    s, w = int(cid[:4]) / 100, int(cid[5:]) / 100
    frame = box(w, s, w + 0.5, s + 0.5).buffer(0.03, join_style=2)
    mine = [(n, g.intersection(frame)) for n, g in areas if g.intersects(frame)]
    c = None
    raw = open(path, "rb").read()
    c = json.loads(gzip.decompress(raw))
    had = any(x.get("src") == "decreto" for x in c["features"]["areas"])
    if not mine and not had: continue
    c["features"]["areas"] = [x for x in c["features"]["areas"] if x.get("src") != "decreto"] + [
        {"k": "mpa", "n": n, "src": "decreto", "g": rings_of(g)} for n, g in mine if not g.is_empty]
    base = info["version"].split("+")[0]
    info["version"] = c["version"] = f"{base}+{TAG}" if mine else base
    gz = gzip.compress(json.dumps(c, separators=(",", ":"), ensure_ascii=False).encode(), 9, mtime=0)
    open(path, "wb").write(gz)
    info["bytes"] = len(gz)
    touched += 1
json.dump(manifest, open(man_path, "w"), separators=(",", ":"))
print("zone AMP dai decreti:", len(areas), "aree; quadrati aggiornati", touched, file=sys.stderr)
