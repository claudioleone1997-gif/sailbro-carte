# OpenStreetMap/OpenSeaMap (GeoJSONSeq esportato da osmium) → oggetti della carta nautica SailBro, smistati nei
# quadrati in una sola passata. Stessa logica e stesse regole dell'area di prova (Egadi), per tutto il riquadro.
# Uso: osm.py <lavoro> <osm.geojsonseq[.gz] | cartella di osm_split.py> [parte di N, es. 0 4]   (servono cells.json e land/*.wkb da land.py)
# Con la cartella smistata per quadrato ogni processo prende un blocco contiguo di quadrati (contesti calcolati una volta).
import sys, json, gzip, re, os, glob
from functools import lru_cache
from shapely.geometry import shape, Point, box
from shapely.prepared import prep
from shapely import wkb
import shapely, resource
from common import cell_bbox, cell_of, cells_for_bounds, r5

WORK, SRC = sys.argv[1], sys.argv[2]
PART, PARTS = (int(sys.argv[3]), int(sys.argv[4])) if len(sys.argv) >= 5 else (0, 1)  # lavoro diviso tra più processi
CELLS = set(json.load(open(f"{WORK}/cells.json")))
os.makedirs(f"{WORK}/osm", exist_ok=True)
BAND = 0.14        # fascia costiera ~15 km nell'entroterra: strade, cime, punti cospicui, uso del suolo
NEAR = 0.05        # ~5 km: vie urbane e strade sterrate
BUILD = 0.025      # ~2,5 km dalla costa: edifici
COAST_SIMPLIFY_OVER = 60000

# Pochi contesti in memoria: le righe di un blocco sono al massimo 7-8 quadrati (bastano per i vicini) e i
# contesti delle coste grandi (Sardegna) pesano molto; con 64 per processo il server di GitHub finiva la memoria.
@lru_cache(maxsize=16)
def ctx(cid):
    land = wkb.loads(open(f"{WORK}/land/{cid}.wkb", "rb").read()).buffer(0)
    # Coste frastagliatissime (Gallura e Maddalena: centinaia di migliaia di vertici): allargarle di 15 km esauriva
    # la memoria del server. Solo oltre la soglia si semplificano di ~30 m prima dei calcoli delle fasce; sotto la
    # soglia (tutte le coste normali, es. Egadi ~10.000 vertici) il calcolo resta identico.
    if shapely.get_num_coordinates(land) > COAST_SIMPLIFY_OVER:
        print(cid, "costa semplificata", shapely.get_num_coordinates(land), file=sys.stderr)
        land = land.simplify(0.0003, preserve_topology=True).buffer(0)
    coast = land.boundary
    lb = land.buffer(0.001)
    return {
        "land_p": prep(land), "land_buf": lb, "land_buf_p": prep(lb),
        "band": prep(land.intersection(coast.buffer(BAND)).buffer(0.002)),
        "near": prep(land.intersection(coast.buffer(NEAR)).buffer(0.002)),
        "build": prep(land.intersection(coast.buffer(BUILD)).buffer(0.002)),
        # ritaglio con margine: linee e contorni continuano oltre il bordo (il disegno li taglia esattamente),
        # così tra quadrati vicini non compaiono tratti lungo il confine
        "frame": box(*cell_bbox(cid)).buffer(0.03, join_style=2),
    }

ABBR = [(r"^Punta\b", "P.ta"), (r"^Capo\b", "C.po"), (r"^Isolotto\b", "I.to"), (r"^Isola\b", "I."), (r"^Scoglio\b", "Sc.o"), (r"^Scogli\b", "Sc.li"),
        (r"^Torre\b", "T.re"), (r"^Monte\b", "M."), (r"^Porto\b", "P.to"), (r"^Faro\b", "Faro"), (r"^Secca\b", "Secca")]
def abbr(n):
    for a, b in ABBR: n = re.sub(a, b, n)
    return n
COL = {"white": "W", "red": "R", "green": "G", "yellow": "Y", "blue": "Bu", "orange": "Or", "violet": "Vi"}
def light(t):
    g = lambda k: t.get(f"seamark:light:{k}") or t.get(f"seamark:light:1:{k}")
    ch = g("character")
    if not ch: return None
    grp = g("group"); col = "".join(COL.get(c, "") for c in (g("colour") or "").split(";"))
    per, hei, rng = g("period"), g("height"), g("range")
    head = f"{ch}{'('+grp+')' if grp else ''}{(' '+col) if col and col != 'W' else ''}"
    return " ".join(x for x in [head, per and per + "s", hei and hei + "m", rng and rng + "M"] if x)
def pt(g):
    p = g if g.geom_type == "Point" else g.representative_point() if g.geom_type in ("Polygon", "MultiPolygon") else g.interpolate(0.5, normalized=True)
    return [r5(p.y), r5(p.x)]
def lines_of(g, tol):
    g = g.simplify(tol)
    if g.geom_type in ("Polygon", "MultiPolygon"): g = g.boundary
    return [[[r5(y), r5(x)] for x, y in p.coords] for p in getattr(g, "geoms", [g]) if p.geom_type == "LineString" and len(p.coords) >= 2]
def rings_of(g, tol):
    g = g.simplify(tol)
    out = []
    for p in getattr(g, "geoms", [g]):
        if p.geom_type != "Polygon": continue
        out.append([[[r5(y), r5(x)] for x, y in p.exterior.coords]] + [[[r5(y), r5(x)] for x, y in i.coords] for i in p.interiors])
    return out

WRECK_CAT = {"dangerous": "pericoloso", "non-dangerous": "non pericoloso", "distributed_remains": "resti sparsi", "mast_showing": "albero affiorante",
             "hull_showing": "scafo affiorante", "superstructure_showing": "sovrastrutture affioranti"}
COLNAME = {"white": "bianco", "red": "rosso", "green": "verde", "yellow": "giallo", "blue": "blu", "orange": "arancio", "violet": "viola", "black": "nero"}
def info(t, kind):
    rows = []
    def row(label, v, unit=""):
        if v not in (None, ""): rows.append([label, f"{v}{unit}"])
    g = lambda k: t.get(f"seamark:light:{k}") or t.get(f"seamark:light:1:{k}")
    if kind == "wreck":
        row("Categoria", WRECK_CAT.get(t.get("seamark:wreck:category", ""), t.get("seamark:wreck:category")))
        row("Profondità", t.get("seamark:wreck:value_of_sounding") or t.get("depth") or t.get("seamark:wreck:depth"), " m")
        row("Tipo", t.get("wreck:type") or t.get("historic:wreck_type") or t.get("ship:type"))
        row("Affondato", t.get("wreck:date_sunk") or t.get("historic:date") or t.get("start_date"))
        row("Carico", t.get("wreck:cargo"))
        row("Lunghezza", t.get("wreck:length") or t.get("length"), " m")
        row("Visibile", "a bassa marea" if t.get("wreck:visible_at_low_tide") == "yes" else None)
        row("Note", t.get("description") or t.get("note"))
    if kind in ("light", "buoy", "beacon"):
        row("Caratteristica", light(t))
        row("Colore", ", ".join(COLNAME.get(c, c) for c in (g("colour") or "").split(";") if c) or None)
        row("Periodo", g("period"), " s")
        row("Sequenza", g("sequence"))
        row("Altezza luce", g("height"), " m")
        row("Portata", g("range"), " M")
        row("N. elenco fari", t.get("seamark:light:reference") or t.get("seamark:reference") or t.get("ref"))
        row("Settore", f"{g('sector_start')}°–{g('sector_end')}°" if g("sector_start") and g("sector_end") else None)
        row("Gestore", t.get("operator"))
    if kind in ("castle", "tower", "church", "ruin", "cave", "antenna", "peak", "landmark", "farm", "dive"):
        row("Quota", t.get("ele"), " m")
        row("Altezza", t.get("height"), " m")
        row("Periodo", t.get("historic:period") or t.get("start_date") or t.get("construction_date"))
        row("Tutela", "bene vincolato" if t.get("heritage") else None)
        row("Note", t.get("description"))
        row("Sito web", t.get("website") or t.get("contact:website"))
    return rows

# Uscite per quadrato, scritte a blocchi (righe JSON: {"_": "p"|"l"|"a"|"b", ...}).
buf = {}
def put(cid, rec):
    if cid not in CELLS: return
    buf.setdefault(cid, []).append(rec)
    if len(buf[cid]) >= 2000: flush(cid)
def flush(cid):
    with open(f"{WORK}/osm/{cid}.{PART}.jsonl", "a") as f:
        for r in buf.pop(cid, []): f.write(json.dumps(r, separators=(",", ":"), ensure_ascii=False) + "\n")

T = {}; G = None; HOME = None; P = None
def add(kind, p=None, **kw):
    d = {"k": kind, "p": p or P, **{k: v for k, v in kw.items() if v not in (None, "")}}
    rows = info(T, kind)
    if rows: d["i"] = rows
    w = T.get("wikipedia") or (f"wikidata:{T['wikidata']}" if T.get("wikidata") else None)
    if w and kind not in ("place", "bay", "island"): d["w"] = w
    put(cell_of(d["p"][0], d["p"][1]), {"_": "p", **d})
def per_cell(geom, fn, clip=None):
    """Linee e aree: ritagliate su ogni quadrato che toccano (e, se serve, sulla terra del quadrato)."""
    for cid in cells_for_bounds(*geom.bounds):
        if cid not in CELLS: continue
        c = ctx(cid)
        g = geom.intersection(c["frame"])
        if clip == "land" and not g.is_empty: g = g if c["land_buf_p"].contains(g) else g.intersection(c["land_buf"])
        if g.is_empty: continue
        fn(cid, g)
def area(rec, geom, tol, clip=None, building=False):
    def fn(cid, g):
        rr = rings_of(g, tol)
        if rr: put(cid, {"_": "b" if building else "a", **rec, "g": rr})
    per_cell(geom, fn, clip)
def line(rec, geom, tol, clip=None):
    def fn(cid, g):
        ll = lines_of(g, tol)
        if ll: put(cid, {"_": "l", **rec, "g": ll})
    per_cell(geom, fn, clip)

def source():
    if os.path.isdir(SRC):  # quadrati in ordine, divisi in blocchi contigui di dimensione simile tra i processi
        files = sorted(glob.glob(f"{SRC}/*.jsonl")); sizes = [os.path.getsize(f) for f in files]
        tot, acc = sum(sizes) or 1, 0
        for f, z in zip(files, sizes):
            if min(PARTS - 1, int(PARTS * (acc + z / 2) / tot)) == PART: yield from open(f)
            acc += z
    else:
        op = gzip.open if SRC.endswith(".gz") else open
        for i, raw in enumerate(op(SRC, "rt")):
            if i % PARTS == PART: yield raw
n = 0; bad = 0
def handle(raw):
    global T, G, P, HOME, n
    raw = raw.strip().lstrip("\x1e")
    if not raw: return
    f = json.loads(raw)
    T = f.get("properties") or {}
    try: G = shape(f["geometry"])
    except Exception: return
    if G.is_empty: return
    # Poligoni OSM difettosi (bordi che si intrecciano): riparati prima delle operazioni geometriche.
    if not G.is_valid and G.geom_type in ("Polygon", "MultiPolygon"): G = G.buffer(0)
    if G.is_empty: return
    P = pt(G)
    HOME = cell_of(P[0], P[1])
    near_cells = [c for c in cells_for_bounds(*G.bounds) if c in CELLS]
    if not near_cells: return
    n += 1
    c = ctx(HOME) if HOME in CELLS else ctx(near_cells[0])
    t, g = T, G
    st = t.get("seamark:type", ""); nat = t.get("natural", ""); name = t.get("seamark:name") or t.get("name")
    nm = abbr(name) if name else None
    q = Point(P[1], P[0]); inland = c["land_p"].contains(q); in_band = c["band"].contains(q)
    poly = g.geom_type in ("Polygon", "MultiPolygon"); lin = g.geom_type in ("LineString", "MultiLineString")
    # --- mare: isole, scogli, secche, punte, cale
    if t.get("place") in ("island", "islet") or nat == "islet":
        if name: add("island" if t.get("place") == "island" else "islet", n=nm)
        if poly and g.area < 2e-5: area({"k": "islet"}, g, 0.00001)
    elif nat == "cape": add("cape", n=nm)
    elif nat in ("bay", "strait"): add(nat, n=nm)
    elif nat == "rock" or st == "rock": add("rock", n=nm)
    elif nat in ("reef", "shoal"): add("shoal", n=nm)
    elif nat == "beach" and name and in_band: add("beach", n=nm)
    elif nat == "cliff" and name: add("cliff", n=nm)
    # --- segnalamenti
    elif st.startswith("light") or (st == "landmark" and light(t)) or t.get("man_made") == "lighthouse":
        add("light", n=nm, c=light(t), major=1 if st == "light_major" or t.get("man_made") == "lighthouse" else None)
    elif st.startswith("buoy_") or st.startswith("beacon_"):
        add("buoy" if st.startswith("buoy") else "beacon", n=nm, t=st.split("_", 1)[1], cat=t.get(f"seamark:{st}:category"), col=t.get(f"seamark:{st}:colour"), sh=t.get(f"seamark:{st}:shape"), c=light(t))
    elif st == "wreck": add("wreck", n=nm, cat=t.get("seamark:wreck:category"))
    elif st == "obstruction": add("obstruction", n=nm)
    elif st == "anchorage" and g.geom_type == "Point": add("anchorage", n=nm)
    elif st == "mooring": add("mooring", n=nm)
    elif st == "harbour" or t.get("leisure") == "marina" or t.get("harbour") == "yes":
        add("marina" if t.get("leisure") == "marina" or t.get("seamark:harbour:category") == "marina" else "harbour", n=nm)
    elif st == "small_craft_facility" and re.fullmatch("((slipway|boat_hoist);?)+", (t.get("seamark:small_craft_facility:category") or "").replace(" ", "")): add("slipway", n=nm)  # varo e alaggio, non un porto
    elif st == "small_craft_facility" and t.get("seamark:small_craft_facility:category") == "fuel_station": add("fuel", n=nm)
    elif st == "small_craft_facility": add("marina", n=nm, t=t.get("seamark:small_craft_facility:category"))  # l'app sceglie il simbolo dalla categoria
    elif st == "fuel_station" or t.get("waterway") == "fuel" or (t.get("amenity") == "fuel" and (t.get("boat") == "yes" or t.get("fuel:boat") == "yes")): add("fuel", n=nm)
    elif t.get("leisure") == "slipway": add("slipway")
    elif t.get("amenity") == "ferry_terminal": add("ferry", n=nm)
    elif nat == "cave_entrance" and (in_band or not inland): add("cave", n=nm)
    elif (t.get("sport") == "scuba_diving" or t.get("amenity") == "dive_centre" or t.get("shop") == "dive") and in_band: add("dive", n=nm)
    elif nat in ("arch", "stack") and name: add("islet" if nat == "stack" else "cliff", n=nm)
    # --- aree e linee in mare
    if st in ("restricted_area", "marine_farm", "anchorage", "cable_area", "pipeline_area", "seaplane_landing_area") and poly:
        area({"k": st, "n": nm, "r": t.get(f"seamark:{st}:restriction") or t.get("seamark:restricted_area:restriction")}, g, 0.0001)
    if (t.get("boundary") == "protected_area" or t.get("leisure") == "nature_reserve") and poly and (not inland or "marin" in (name or "").lower() or re.match(r"(?i)zona [a-d]\b", name or "")):
        area({"k": "mpa", "n": nm, "z": t.get("protection_title") or t.get("zone")}, g, 0.0002)
    if t.get("landuse") == "aquaculture" or "tonnara" in (name or "").lower(): add("farm", n=nm)
    if t.get("leisure") == "swimming_area" and poly: area({"k": "swim", "n": nm}, g, 0.00004)
    if st in ("cable_submarine", "pipeline_submarine") or (t.get("power") == "cable" and t.get("location") in ("underwater", "submarine")) or t.get("submarine") == "yes":
        line({"k": "cable" if "pipeline" not in st else "pipeline", "n": nm}, g, 0.0002)
    if t.get("route") == "ferry" and lin: line({"k": "ferry", "n": nm}, g, 0.0002)
    if st in ("navigation_line", "recommended_track") and lin: line({"k": "track", "n": t.get(f"seamark:{st}:orientation")}, g, 0.0001)
    if t.get("man_made") in ("pier", "breakwater", "groyne"):
        if poly: area({"k": "pier"}, g, 0.00002)
        else: line({"k": "pier"}, g, 0.00002)
    # --- terra (solo fascia costiera ~15 km): centri, strade, cime, punti cospicui, uso del suolo
    if in_band:
        if t.get("place") in ("city", "town", "village", "hamlet", "suburb") and name:
            add("place", n=name, rank={"city": 1, "town": 2, "village": 3, "suburb": 4, "hamlet": 4}[t["place"]])
        if nat in ("peak", "hill", "volcano") and (t.get("ele") or name):
            add("peak", n=abbr(name) if name else None, e=re.sub(r"[^0-9.]", "", t.get("ele", "")) or None)
        mm = t.get("man_made"); tw = t.get("tower:type")
        if mm in ("mast", "communications_tower") or (mm == "tower" and tw in ("communication", "lighting", None)) or t.get("telecom"):
            add("antenna" if mm in ("mast", "communications_tower") or tw == "communication" else "tower", n=nm)
        elif mm in ("chimney", "water_tower", "windmill", "crane", "cross"): add("landmark", n=nm, t=mm)
        elif t.get("historic") in ("castle", "tower", "fort", "watchtower") or (mm == "tower" and tw == "defensive"): add("castle", n=nm)
        elif t.get("amenity") == "place_of_worship" or t.get("building") in ("church", "cathedral", "chapel"):
            if g.geom_type == "Point" or g.area >= 2e-8: add("church", n=nm)
        if t.get("power") == "generator" and t.get("generator:source") == "wind": add("wind")
        lu = t.get("landuse"); le = t.get("leisure"); aw = t.get("aeroway")
        if poly and t.get("building") and t.get("building") not in ("church", "cathedral", "chapel") and g.area > 2.5e-9:
            if c["build"].contains(q): area({"k": "building"}, g, 0.000015, building=True)
        elif poly and (lu == "forest" or nat == "wood"): area({"k": "wood"}, g, 0.00008)
        elif poly and (nat in ("scrub", "heath", "grassland") or le in ("park", "golf_course", "stadium", "pitch") or lu == "cemetery"):
            area({"k": "cemetery" if lu == "cemetery" else "green"}, g, 0.00008)
        elif poly and lu in ("farmland", "meadow", "allotments") and g.area < 4e-5: area({"k": "farmland"}, g, 0.00004)
        elif poly and lu in ("vineyard", "orchard", "olive_grove"): area({"k": "vineyard"}, g, 0.00008)
        elif poly and lu in ("industrial", "commercial", "retail", "port", "railway", "military", "quarry", "greenhouse_horticulture"): area({"k": "industrial"}, g, 0.00008)
        elif poly and aw in ("aerodrome", "apron", "runway"): area({"k": "airport", "n": nm if aw == "aerodrome" else None}, g, 0.00005)
        elif poly and nat == "water" and t.get("water") not in ("salt_pool", "salt_pond", "salt") and lu != "salt_pond": area({"k": "water"}, g, 0.00005)
        if t.get("railway") in ("rail", "narrow_gauge", "light_rail") and lin: line({"k": "rail"}, g, 0.00008, clip="land")
        if t.get("waterway") in ("river", "stream", "canal") and lin: line({"k": "river"}, g, 0.00008, clip="land")
        if t.get("historic") in ("archaeological_site", "ruins") and name: add("ruin", n=nm)
        hw = t.get("highway")
        cls = {"motorway": 1, "trunk": 1, "primary": 2, "secondary": 2, "tertiary": 3, "unclassified": 4, "residential": 5, "living_street": 5, "pedestrian": 5, "service": 5, "track": 6}.get(hw or "")
        if cls and lin and (cls <= 4 or c["near"].contains(q)):
            line({"k": "road", "c": cls}, g, 0.00006 if cls >= 4 else 0.0001, clip="land")
        if lu == "residential" and poly: area({"k": "town"}, g, 0.0001)
        if lu == "salt_pond" and poly: area({"k": "salt"}, g, 0.0001)
    if n % 200000 == 0: print("oggetti", n, file=sys.stderr)
for raw in source():
    try: handle(raw)
    except Exception as e:  # un oggetto OSM difettoso non deve fermare tutto il blocco
        bad += 1
        if bad <= 20: print("oggetto saltato:", type(e).__name__, str(e)[:160], file=sys.stderr)
for cid in list(buf): flush(cid)
print("oggetti letti", n, "saltati", bad, "memoria max MB", resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024, file=sys.stderr)
