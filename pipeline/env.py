# Dati ambientali e di pesca REALI (EMODnet Habitat/Geologia/Attività umane, OBIS, GBIF, GeoNames) + stime dalla
# batimetria (cigli, secche, zone di pesca), uniti agli oggetti OpenStreetMap di ogni quadrato senza doppioni.
# Stessa logica dell'area di prova (Egadi), quadrato per quadrato.
# Uso: env.py <lavoro> <cartella dati: emodnet/ species/ geonames/>   → <lavoro>/feat/<quadrato>.json e .buildings.json
import sys, json, gzip, glob, os, re, collections
import numpy as np
from shapely.geometry import shape, box, Point, LineString, mapping
from shapely.ops import unary_union, nearest_points, transform as _tr
from shapely.prepared import prep
from shapely.strtree import STRtree
from shapely import wkb
from common import cell_bbox, cell_of, r5, dump

WORK, DATA = sys.argv[1], sys.argv[2]
CELLS = json.load(open(f"{WORK}/cells.json"))
os.makedirs(f"{WORK}/feat", exist_ok=True)

def ll(g):
    """Geometria in gradi: alcuni servizi EMODnet rispondono in Web Mercator (metri)."""
    x0, y0, x1, y1 = g.bounds
    if max(abs(x0), abs(x1), abs(y0), abs(y1)) <= 180: return g
    return _tr(lambda x, y, z=None: (np.degrees(np.asarray(x) / 6378137.0), np.degrees(2 * np.arctan(np.exp(np.asarray(y) / 6378137.0)) - np.pi / 2)), g)

class Layer:
    """Un livello EMODnet (anche diviso in più file/blocchi), con indice spaziale."""
    def __init__(self, name):
        self.items, seen = [], set()
        for p in sorted(glob.glob(f"{DATA}/emodnet/{name}*.json.gz")) + sorted(glob.glob(f"{DATA}/emodnet/{name}*.json")):
            try: fs = json.load(gzip.open(p) if p.endswith(".gz") else open(p)).get("features", [])
            except Exception: continue
            for f in fs:
                if not f.get("geometry"): continue
                key = f.get("id") or json.dumps(f["geometry"])[:200]
                if key in seen: continue
                seen.add(key)
                try: g = ll(shape(f["geometry"]))
                except Exception: continue
                if g.geom_type in ("Polygon", "MultiPolygon"): g = g.buffer(0)
                if not g.is_empty: self.items.append((g, f.get("properties") or {}))
        self.tree = STRtree([g for g, _ in self.items]) if self.items else None
    def query(self, geom):
        return [self.items[i] for i in self.tree.query(geom)] if self.tree else []

L = {n: Layer(n) for n in ["emodnet_view:seagrass_eov_poly_2025", "emodnet_view:coralligenous_platforms_poly_2025", "emodnet_view:coralligenous_hab_poly_2025",
                         "gtk:seabed_substrate_100k", "gtk:seabed_substrate_250k", "emodnet:marineprotectedareas", "emodnet:munitionspoly",
                         "emodnet:sigcables", "emodnet:cicacables", "emodnet:bathingwaters", "emodnet:wwshipwrecks", "emodnet:heritageshipwrecks"]}
print({k: len(v.items) for k, v in L.items()}, file=sys.stderr)

def rings_of(g, tol):
    g = g.simplify(tol, preserve_topology=True)
    out = []
    for p in getattr(g, "geoms", [g]):
        if p.geom_type != "Polygon" or p.is_empty: continue
        rr = [[[r5(y), r5(x)] for x, y in r.coords] for r in [p.exterior] + list(p.interiors) if len(r.coords) >= 4]
        if rr: out.append(rr)
    return out

# --- Avvistamenti di specie (OBIS + GBIF) e nomi GeoNames, smistati per quadrato
SP = {"Epinephelus_marginatus": ("Cernia", "tana"), "Muraena_helena": ("Murena", "tana"), "Conger_conger": ("Grongo", "tana"),
      "Octopus_vulgaris": ("Polpo", "tana"), "Sciaena_umbra": ("Corvina", "tana"), "Scorpaena_scrofa": ("Scorfano", "tana"),
      "Seriola_dumerili": ("Ricciola", "passo"), "Sphyraena_viridensis": ("Barracuda", "passo"), "Dentex_dentex": ("Dentice", "passo"),
      "Sarda_sarda": ("Palamita", "passo"), "Thunnus_thynnus": ("Tonno", "passo"), "Coryphaena_hippurus": ("Lampuga", "passo"), "Xiphias_gladius": ("Pesce spada", "passo"),
      "Diplodus_sargus": ("Sarago", "fondo"), "Diplodus_vulgaris": ("Sarago fasciato", "fondo"), "Sparus_aurata": ("Orata", "fondo"),
      "Dicentrarchus_labrax": ("Spigola", "fondo"), "Mullus_surmuletus": ("Triglia di scoglio", "fondo"), "Pagellus_erythrinus": ("Pagello", "fondo"),
      "Lithognathus_mormyrus": ("Mormora", "fondo"), "Spondyliosoma_cantharus": ("Tanuta", "fondo"), "Pagrus_pagrus": ("Pagro", "fondo"),
      "Sepia_officinalis": ("Seppia", "fondo"), "Loligo_vulgaris": ("Calamaro", "fondo")}
occ = collections.defaultdict(list); seen = set()
for path in sorted(glob.glob(f"{DATA}/species/*.json.gz")):
    base = os.path.basename(path)[:-8]
    src, sp = base.split("-", 1)
    sp = re.sub(r"-\d+$", "", sp)  # pagine: gbif-Seriola_dumerili-2
    if sp not in SP: continue
    try: d = json.load(gzip.open(path))
    except Exception: continue
    for r in (d.get("results") if isinstance(d, dict) else d) or []:
        la, lo = r.get("decimalLatitude"), r.get("decimalLongitude")
        if la is None or lo is None: continue
        unc = r.get("coordinateUncertaintyInMeters")
        if unc and float(unc) > 1500: continue
        key = (sp, round(la, 4), round(lo, 4), str(r.get("eventDate") or r.get("date_year") or ""))
        if key in seen: continue  # stesso dato su OBIS e GBIF
        seen.add(key)
        occ[cell_of(la, lo)].append((sp, la, lo, src.upper()))
GN = {"SHOL": "shoal", "SHLU": "shoal", "RF": "shoal", "RFU": "shoal", "RFSU": "shoal", "BNK": "shoal", "BNKU": "shoal", "SMU": "shoal", "HLLU": "shoal", "RDGU": "shoal",
      "RK": "rock", "RKS": "rock", "RKSU": "rock", "RKU": "rock", "CAPE": "cape", "PT": "cape", "PROM": "cape", "BAY": "bay", "COVE": "bay", "BGHT": "bay", "INLT": "bay",
      "ISL": "islet", "ISLS": "islet", "ISLT": "islet", "STRT": "strait", "CHN": "strait", "ANCH": "anchorage", "CNYU": "shoal"}
names = collections.defaultdict(list)
for path in glob.glob(f"{DATA}/geonames/*.tsv*"):
    op = gzip.open if path.endswith(".gz") else open
    for row in op(path, "rt", encoding="utf-8"):
        c = row.rstrip("\n").split("\t")
        if len(c) < 8 or c[7] not in GN: continue
        la, lo = float(c[4]), float(c[5])
        names[cell_of(la, lo)].append({"k": GN[c[7]], "p": [r5(la), r5(lo)], "n": c[1], "src": "GeoNames"})
print("avvistamenti", sum(len(v) for v in occ.values()), "nomi", sum(len(v) for v in names.values()), file=sys.stderr)

LET = {"1": "F", "2": "S", "3": "G", "4": "M", "5": "R"}
def folk(p):
    m = re.match(r"(\d)", p.get("folk_5cl_txt") or "")
    return LET.get(m.group(1)) if m else None
TYPES = {"steam ship": "piroscafo", "motor vessel": "motonave", "submarine": "sommergibile", "sailing vessel": "veliero", "tanker": "petroliera",
         "fishing vessel": "peschereccio", "aircraft": "aereo", "tug": "rimorchiatore", "destroyer": "cacciatorpediniere", "barge": "chiatta"}
def norm(n):
    """Nome senza parole generiche (isola, punta, capo… e abbreviazioni) per riconoscere i doppioni."""
    n = re.sub(r"\b(isolotto|isole|isola|punta|capo|scoglio|scogli|cala|i|ito|pta|p|ta|cpo|c|po|sco|scli|li|di|del|dello|della|dei|degli|delle|lo|la|il)\b", " ", (n or "").lower().replace(".", " "))
    return re.sub(r"[^a-z]", "", n)
def near(a, b, dd): return abs(a["p"][0] - b["p"][0]) < dd and abs(a["p"][1] - b["p"][1]) < dd * 1.3

def process(cid):
    W, S, E, N = cell_bbox(cid)
    frame = box(W, S, E, N)
    land_all = wkb.loads(open(f"{WORK}/land/{cid}.wkb", "rb").read()).buffer(0)
    land = land_all.intersection(frame.buffer(0.01, join_style=2))
    from shapely.geometry import LineString as _LS
    land_p = prep(land); sea = frame.difference(land)
    coast = land.boundary if not land.is_empty and land.boundary is not None else _LS()
    gz = np.load(f"{WORK}/grid/{cid}.npz"); D = gz["D"]; GW, GS, GE, GN_ = gz["win"]; h, w = D.shape
    def depth_at(la, lo):
        r = int((GN_ - la) / (GN_ - GS) * h); c = int((lo - GW) / (GE - GW) * w)
        return float(D[min(max(r, 0), h - 1), min(max(c, 0), w - 1)])
    est_b = json.load(open(f"{WORK}/bathy/{cid}.est.json"))
    points, lines, areas = [], [], []
    q = lambda n: L[n].query(frame)

    # Habitat: posidonia e coralligeno, solo in mare.
    seag = unary_union([g for g, _ in q("emodnet_view:seagrass_eov_poly_2025")]).intersection(sea) if q("emodnet_view:seagrass_eov_poly_2025") else None
    if seag is not None and not seag.is_empty: areas.append({"k": "seagrass", "n": "Posidonia (EMODnet)", "g": rings_of(seag, 0.0002)})
    corl = [g for n in ("emodnet_view:coralligenous_platforms_poly_2025", "emodnet_view:coralligenous_hab_poly_2025") for g, _ in q(n)]
    cor = unary_union(corl).intersection(sea) if corl else None
    if cor is not None and not cor.is_empty: areas.append({"k": "coralligenous", "n": "Coralligeno (EMODnet)", "g": rings_of(cor, 0.0002)})
    # Tipo di fondale: 1:100k dove c'è, altrimenti 1:250k.
    fine = [(g, folk(p)) for g, p in q("gtk:seabed_substrate_100k")]
    fine_u = unary_union([g for g, _ in fine]) if fine else None
    coarse = [(g.difference(fine_u) if fine_u is not None else g, folk(p)) for g, p in q("gtk:seabed_substrate_250k")]
    for g, s in fine + coarse:
        if not s: continue
        for poly in getattr(g.intersection(sea), "geoms", [g.intersection(sea)]):
            if poly.geom_type != "Polygon" or poly.area < 2e-6: continue
            rr = rings_of(poly, 0.0005)
            if rr: areas.append({"k": "substrate", "s": s, "g": rr})
    # Zone: area marina protetta, munizioni, cavi, balneazione.
    fm = frame.buffer(0.03, join_style=2)  # margine: il contorno della zona non segue il bordo del quadrato
    for g, p in q("emodnet:marineprotectedareas"):
        g = g.intersection(fm)
        if not g.is_empty: areas.append({"k": "mpa", "n": p.get("name"), "g": rings_of(g, 0.0003)})
    for g, p in q("emodnet:munitionspoly"):
        g = g.intersection(fm)
        if not g.is_empty: areas.append({"k": "military", "n": "Zona munizioni (EMODnet)", "r": "Divieto di ancoraggio e pesca a strascico", "g": rings_of(g, 0.0003)})
    for g, p in q("emodnet:sigcables") + q("emodnet:cicacables"):
        g = g.intersection(fm)
        parts = [x for x in getattr(g, "geoms", [g]) if x.geom_type == "LineString"]
        if parts: lines.append({"k": "cable", "n": p.get("name"), "g": [[[r5(y), r5(x)] for x, y in x.simplify(0.0003).coords] for x in parts]})
    bw = [g for g, _ in q("emodnet:bathingwaters") if fm.contains(g)]
    land_m = land_all.intersection(fm); coast_m = land_m.boundary if not land_m.is_empty else None
    if bw and coast_m is not None and not coast_m.is_empty:
        band = unary_union([coast_m.intersection(g.buffer(0.007)).buffer(0.0022) for g in bw]).intersection(fm.difference(land_m))
        if not band.is_empty: areas.append({"k": "bathing", "n": "Balneazione (stima, 200 m)", "r": "Fascia di rispetto in stagione balneare: verifica l'ordinanza", "g": rings_of(band, 0.0002)})
    # Relitti EMODnet.
    for g, pr in q("emodnet:wwshipwrecks"):
        if not frame.contains(g): continue
        na = lambda k: None if str(pr.get(k) or "n/a").strip().lower() in ("n/a", "", "0", "0.0", "unknown") else str(pr.get(k)).strip()
        ds = na("date_sunk")
        if ds and re.fullmatch(r"\d{8}", ds): ds = f"{ds[6:]}/{ds[4:6]}/{ds[:4]}"
        tp = na("type")
        rows = [[a, b] for a, b in [
            ("Categoria", "pericoloso" if (pr.get("wreck_cate") or "").startswith("Dangerous") else "non pericoloso" if "Non" in (pr.get("wreck_cate") or "") else None),
            ("Fondale", f"{na('water_dept')} m" if na("water_dept") else None), ("Profondità relitto", f"{na('depth')} m" if na("depth") else None),
            ("Tipo", TYPES.get((tp or "").lower(), tp)), ("Bandiera", na("flag")), ("Lunghezza", f"{na('length')} m" if na("length") else None),
            ("Larghezza", f"{na('width')} m" if na("width") else None), ("Pescaggio", f"{na('draught')} m" if na("draught") else None),
            ("Stazza", f"{na('tonnage')} t" if na("tonnage") else None), ("Carico", na("cargo")), ("Affondato", ds),
            ("Circostanze (EMODnet, testo originale)", (na("circumstan") or "")[:400] or None)] if b]
        points.append({"k": "wreck", "p": [r5(g.y), r5(g.x)], "n": (pr.get("name") or "").title() or None, "e": na("water_dept"),
                       "t": "dangerous" if (pr.get("wreck_cate") or "").startswith("Dangerous") else None, "src": "EMODnet (archivio relitti)", "i": rows})
    for g, pr in q("emodnet:heritageshipwrecks"):
        if not frame.contains(g): continue
        rows = [[a, b] for a, b in [("Profondità", f"{pr.get('least_depth')}–{pr.get('max_depth')} m" if (pr.get("max_depth") or 0) > 0 else None),
                ("Epoca", pr.get("sink_yr") or None), ("Contesto", None if pr.get("sink_context") in (None, "n/a") else pr.get("sink_context")), ("Tutela", "patrimonio culturale subacqueo")] if b]
        points.append({"k": "wreck", "p": [r5(g.y), r5(g.x)], "n": f"Relitto storico {pr.get('name')}", "src": "EMODnet (patrimonio culturale)", "i": rows})

    # Pesci: avvistamenti reali raggruppati in celle di ~1 km, un simbolo per categoria (tana, passo, fondo).
    sea_in = sea.buffer(-0.0012); land_b = prep(land.buffer(0.0008))
    def to_sea(la, lo):
        p = Point(lo, la)
        if not land_b.contains(p) or sea_in.is_empty: return la, lo
        m = nearest_points(sea_in, p)[0]
        return m.y, m.x
    groups_c = collections.defaultdict(lambda: {"sp": collections.Counter(), "lat": [], "lon": [], "src": set()})
    for sp, la, lo, src in occ.get(cid, []):
        p = Point(lo, la)
        if land_p.contains(p) and coast.distance(p) > 0.002: continue   # avvistamento a terra: scartato
        c = groups_c[(round(la / 0.01), round(lo / 0.012))]
        c["sp"][sp] += 1; c["lat"].append(la); c["lon"].append(lo); c["src"].add(src)
    for c in groups_c.values():
        la, lo = sum(c["lat"]) / len(c["lat"]), sum(c["lon"]) / len(c["lon"])
        groups = collections.defaultdict(list)
        for sp, n in c["sp"].most_common(): groups[SP[sp][1]].append((SP[sp][0], n))
        order = [k for k in ("tana", "passo", "fondo") if k in groups]
        for i, cat in enumerate(order):
            qa, qo = to_sea(la, lo + (i - (len(order) - 1) / 2) * 0.0035)
            points.append({"k": "species", "p": [r5(qa), r5(qo)], "sp": [nm for nm, _ in groups[cat]], "sc": [n for _, n in groups[cat]], "cat": cat,
                           "rank": sum(n for _, n in groups[cat]), "src": "/".join(sorted(c["src"]))})

    # Stime dalla batimetria: cigli e secche (dal passo bathy), poi zone di pesca stimate.
    cig = [LineString([(x, y) for y, x in l]) for l in est_b["cigli"] if len(l) >= 2]
    if cig: lines.append({"k": "ciglio", "n": "Ciglio (stima da batimetria)", "g": est_b["cigli"]})
    for la, lo, dep in est_b["secche"]:
        points.append({"k": "shoal", "p": [la, lo], "n": f"Secca {dep} m (stima)", "e": str(dep), "src": "stima EMODnet"})
    taken = [(p["p"][0], p["p"][1]) for p in points if p["k"] == "species"]
    est = collections.Counter()
    def spot(pt, cat, sp, why, dmin, dmax, cap=60):
        la, lo = pt.y, pt.x
        if not (S < la < N and W < lo < E) or land_p.contains(pt) or est[why] >= cap: return
        dep = depth_at(la, lo)
        if not (dmin <= dep <= dmax): return
        if any(abs(la - a) < 0.012 and abs(lo - b) < 0.015 for a, b in taken): return
        taken.append((la, lo)); est[why] += 1
        points.append({"k": "species", "p": [r5(la), r5(lo)], "sp": sp, "cat": cat, "e": str(int(round(dep))), "t": why, "src": "stima SailBro (habitat EMODnet + batimetria)"})
    def grid_in(g, step):
        if g is None or g.is_empty: return []
        x0, y0, x1, y1 = g.bounds; pg = prep(g); out = []
        y = y0 + step / 2
        while y < y1:
            x = x0 + step / 2
            while x < x1:
                pt = Point(x, y)
                if pg.contains(pt): out.append(pt)
                x += step
            y += step
        return out
    for p in [p for p in points if p["k"] == "shoal"]: spot(Point(p["p"][1], p["p"][0]), "passo", ["Ricciola", "Dentice", "Barracuda"], "secca", 4, 45)
    for l in cig:
        n = max(1, int(l.length / 0.012))
        for i in range(n): spot(l.interpolate((i + 0.5) / n, normalized=True), "passo", ["Dentice", "Ricciola", "Palamita"], "ciglio", 15, 120)
    if cor is not None: [spot(x, "tana", ["Cernia", "Scorfano", "Murena"], "coralligeno", 20, 90) for x in grid_in(cor, 0.02)]
    near_coast = coast.buffer(0.025)
    for g, s in fine + coarse:
        gs = g.intersection(sea)
        if s == "R": [spot(x, "tana", ["Polpo", "Murena", "Corvina"], "roccia", 3, 45) for x in grid_in(gs.intersection(near_coast), 0.01)]
        if s == "S": [spot(x, "fondo", ["Mormora", "Orata", "Triglia di scoglio"], "sabbia", 2, 40) for x in grid_in(gs, 0.02)]
        if s == "F": [spot(x, "fondo", ["Pagello", "Pagro"], "fango", 60, 200, 25) for x in grid_in(gs, 0.05)]
    if seag is not None and not seag.is_empty:
        edge = seag.boundary
        for i in range(1, int(edge.length / 0.02) + 1): spot(edge.interpolate(i * 0.02), "fondo", ["Sarago", "Seppia", "Calamaro"], "posidonia", 18, 38)
    for p in points:
        if p["k"] == "species" and "e" not in p and depth_at(p["p"][0], p["p"][1]) >= 1: p["e"] = str(int(round(depth_at(p["p"][0], p["p"][1]))))

    # Oggetti OpenStreetMap/OpenSeaMap del quadrato, poi unione senza doppioni (OSM ha la priorità).
    base = {"points": [], "lines": [], "areas": []}; buildings = []
    if os.path.exists(f"{WORK}/osm/{cid}.jsonl"):
        for row in open(f"{WORK}/osm/{cid}.jsonl"):
            r = json.loads(row); t = r.pop("_")
            {"p": base["points"], "l": base["lines"], "a": base["areas"], "b": buildings}[t].append(r)
    kept = []
    for x in sorted(base["points"], key=lambda x: -len(json.dumps(x))):
        if x.get("n") and any(k["k"] == x["k"] and k.get("n") == x.get("n") and near(k, x, 0.005) for k in kept): continue
        if x["k"] == "light" and not x.get("c") and any(k["k"] in ("light", "beacon", "buoy") and k.get("c") and near(k, x, 0.0015) for k in kept): continue
        kept.append(x)
    base["points"] = kept
    osm_w = [p for p in kept if p["k"] == "wreck"]; osm_sh = [p for p in kept if p["k"] in ("shoal", "rock")]
    points = [p for p in points if not (p["k"] == "wreck" and any(near(p, x, 0.003) for x in osm_w)) and not (p["k"] == "shoal" and any(near(p, x, 0.006) for x in osm_sh))]
    named = [x for x in kept if x.get("n")]; nn = {norm(x["n"]) for x in named}
    for g in names.get(cid, []):
        if g["k"] == "islet" and re.match(r"(?i)isole\b", g["n"]): continue
        if norm(g["n"]) in nn or any(x["k"] == g["k"] and near(g, x, 0.003) for x in named): continue
        points.append(g)
    real = [p for p in points if p["k"] == "shoal" and p.get("src") == "GeoNames"]
    for p in [p for p in points if p["k"] == "shoal" and str(p.get("src", "")).startswith("stima")]:
        r = next((x for x in real if near(p, x, 0.008)), None)
        if r: r.setdefault("e", p.get("e")); p["drop"] = 1
    points = [p for p in points if not p.get("drop")]
    out = {"points": [p for p in kept + points if S - 0.001 <= p["p"][0] <= N + 0.001 and W - 0.001 <= p["p"][1] <= E + 0.001],
           "lines": [l for l in base["lines"] + lines if l["g"]], "areas": [a for a in base["areas"] + areas if a["g"]]}
    dump(out, f"{WORK}/feat/{cid}.json")
    dump({"points": [], "lines": [], "areas": buildings}, f"{WORK}/feat/{cid}.buildings.json")
    return len(out["points"]), len(out["lines"]), len(out["areas"]), len(buildings), dict(est)

only = set(sys.argv[3:])
for cid in CELLS:
    if only and cid not in only: continue
    if not os.path.exists(f"{WORK}/grid/{cid}.npz"): print(cid, "senza batimetria: saltato", file=sys.stderr); continue
    print(cid, process(cid), file=sys.stderr)
