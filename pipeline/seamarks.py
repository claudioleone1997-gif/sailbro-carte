# Aggiunge ai quadrati già pubblicati gli oggetti nautici di seamarks.json (OpenSeaMap, vedi seamarks_fetch.py):
#  - schemi di separazione del traffico: corsie (tss_lane, il verso della linea è quello del traffico), zone e linee di
#    separazione (tss_zone, tss_line), zone di precauzione (tss_caution);
#  - piattaforme (platform), imbarco piloti (pilot), altezze libere di ponti e cavi aerei (clearance, "e" = metri);
#  - scogli: livello dell'acqua ("wl": submerged, covers, awash, dry);
#  - fari a settori: "sec" = [da, a, colore, portata], rilevamenti dal mare in senso orario, e caratteristica unita;
#  - fari, boe, mede, scogli, relitti e ostruzioni che nel quadrato mancano (fuori dai ritagli degli estratti OSM).
# Idempotente: gli oggetti aggiunti hanno src «OpenSeaMap» e a ogni giro vengono sostituiti.
# Uso: seamarks.py <cartella pubblicata> [riquadro W,S,E,N per una prova]     (prima di lite.py)
import sys, json, gzip, os, hashlib, math, re
from shapely.geometry import LineString, Point, Polygon, box
from common import BOX, cells_for_bounds, cell_of, r5

OUT = sys.argv[1]
HERE = os.path.dirname(os.path.abspath(__file__)); SRC = os.path.join(HERE, "seamarks.json")
AREA = tuple(map(float, sys.argv[2].split(","))) if len(sys.argv) > 2 else BOX
TAG = "s" + hashlib.sha1(open(SRC, "rb").read() + open(os.path.abspath(__file__), "rb").read()).hexdigest()[:6]
MARK = "OpenSeaMap"
COL = {"white": "W", "red": "R", "green": "G", "yellow": "Y", "blue": "Bu", "orange": "Or", "violet": "Vi"}
COLNAME = {"white": "bianco", "red": "rosso", "green": "verde", "yellow": "giallo", "blue": "blu", "orange": "arancio", "violet": "viola"}
WL = {"submerged": "sempre sommerso", "covers": "copre e scopre con la marea", "awash": "a fior d'acqua", "dry": "sempre emerso", "always_dry": "sempre emerso", "always_submerged": "sempre sommerso", "partly_submerged": "in parte sommerso"}
WRECK = {"dangerous": "pericoloso", "non-dangerous": "non pericoloso", "distributed_remains": "resti sparsi", "mast_showing": "albero affiorante", "hull_showing": "scafo affiorante", "hull_visible": "scafo affiorante", "superstructure_showing": "sovrastrutture affioranti"}

def num(v):
    m = re.match(r"\s*(\d+(?:[.,]\d+)?)", str(v or ""))
    return float(m.group(1).replace(",", ".")) if m else None
fmt = lambda v: f"{v:g}"
def clean(d): return {k: v for k, v in d.items() if v not in (None, "", [])}

def light(t):
    """(caratteristica unita, righe della scheda, settori) dalle luci seamark:light[:n]:*."""
    L = []
    if t.get("seamark:light:character"): L.append({k[14:]: v for k, v in t.items() if k.startswith("seamark:light:") and not k[14].isdigit()})
    for n in range(1, 25):
        d = {k.split(":", 3)[3]: v for k, v in t.items() if k.startswith(f"seamark:light:{n}:")}
        if d: L.append(d)
    if not L: return None, [], []
    same = lambda k: list(dict.fromkeys(x[k] for x in L if x.get(k)))
    ch = L[0].get("character")
    secs = []
    for x in L:
        a, b = num(x.get("sector_start")), num(x.get("sector_end"))
        if a is not None and b is not None and x.get("colour") and a % 360 != b % 360: secs.append([a, b, x["colour"].split(";")[0], num(x.get("range"))])
    rows, c = [], None
    if ch:
        # Settori della stessa luce: caratteristica unita, come sulle carte (Fl(2) WRG 10s 8–5M). Luci diverse: una accanto all'altra.
        def one(xs):
            col = "".join(dict.fromkeys(COL.get(k, "") for x in xs for k in (x.get("colour") or "").split(";")))
            r = sorted({num(x.get("range")) for x in xs if num(x.get("range"))}, reverse=True); x = xs[0]
            return " ".join(q for q in [f"{x['character']}{'(' + x['group'] + ')' if x.get('group') else ''}{' ' + col if col and col != 'W' else ''}",
                x.get("period") and x["period"] + "s", x.get("height") and x["height"] + "m", r and (fmt(r[0]) if len(r) == 1 else f"{fmt(r[0])}–{fmt(r[-1])}") + "M"] if q)
        groups = {}
        for x in L:
            if x.get("character"): groups.setdefault((x["character"], x.get("group"), x.get("period")), []).append(x)
        c = " + ".join(one(v) for v in groups.values())
        rows.append(["Caratteristica", c])
    cols = list(dict.fromkeys(k for x in L for k in (x.get("colour") or "").split(";") if k))
    if cols: rows.append(["Colore", ", ".join(COLNAME.get(k, k) for k in cols)])
    for lab, k, u in (("Periodo", "period", " s"), ("Sequenza", "sequence", ""), ("Altezza luce", "height", " m"), ("Portata", "range", " M")):
        v = same(k)
        if v: rows.append([lab, " / ".join(v) + u])
    ref = t.get("seamark:light:reference") or t.get("seamark:reference")
    if ref: rows.append(["N. elenco fari", ref])
    for col in dict.fromkeys(s[2] for s in secs):  # una riga per colore: «117°–3°; 25°–58° dal mare»
        rows.append([f"Settore {COLNAME.get(col, col)}", "; ".join(f"{fmt(a)}°–{fmt(b)}°" for a, b, k, _ in secs if k == col) + " dal mare"])
    if t.get("operator"): rows.append(["Gestore", t["operator"]])
    return c, rows, secs

data = json.load(open(SRC))
pts, areas, lines, rocks, lights = [], [], [], [], []
def centre(g):
    if len(g) == 1: return g[0]
    if len(g) > 3 and g[0] == g[-1]:
        p = Polygon([(x, y) for y, x in g]).buffer(0)
        if not p.is_empty: q = p.representative_point(); return [r5(q.y), r5(q.x)]
    q = LineString([(x, y) for y, x in g]).interpolate(0.5, normalized=True)
    return [r5(q.y), r5(q.x)]
for e in data:
    t, g = e["t"], e["g"]; st = t.get("seamark:type", ""); n = t.get("seamark:name") or t.get("name"); p = centre(g)
    closed = len(g) > 3 and g[0] == g[-1]
    base = clean({"p": p, "n": n, "src": MARK})
    if st.startswith("separation_") or st in ("precautionary_area", "inshore_traffic_zone", "two-way_route"):
        if closed: areas.append(({"k": "tss_caution" if st == "precautionary_area" else "tss_zone"}, clean({"n": n, "r": t.get("seamark:restricted_area:restriction")}), g))
        elif len(g) > 1: lines.append(({"k": "tss_lane" if st == "separation_lane" else "tss_line"}, clean({"n": n}), g))
    elif st == "platform":
        c, rows, _ = light(t); h = num(t.get("seamark:platform:height"))
        pts.append(clean({**base, "k": "platform", "c": c, "i": rows + ([["Altezza", f"{fmt(h)} m"]] if h else [])}))
    elif st == "pilot_boarding": pts.append({**base, "k": "pilot"})
    elif st in ("bridge", "cable_overhead"):
        v = [num(t.get(k)) for k in (f"seamark:{st}:clearance_height_safe", f"seamark:{st}:vertical_clearance_safe", f"seamark:{st}:clearance_height_closed", f"seamark:{st}:clearance_height", f"seamark:{st}:vertical_clearance", "maxheight" if st == "bridge" and t.get("seamark:type") else "")]
        v = [x for x in v if x]; h = min(v) if v else None
        moving = t.get("seamark:bridge:category") in ("opening", "swing", "lifting", "bascule", "drawbridge", "pontoon", "transporter")
        rows = [["Altezza libera", f"{fmt(h)} m" if h else "non nota: verificare"]] + ([["Tipo", "ponte apribile"]] if moving else [])
        pts.append(clean({**base, "k": "clearance", "t": "bridge" if st == "bridge" else "cable", "e": fmt(h) if h else None, "i": rows}))
    elif st == "rock":
        wl = t.get("seamark:rock:water_level") or t.get("seamark:obstruction:water_level"); d = num(t.get("seamark:rock:value_of_sounding"))
        rocks.append(clean({**base, "k": "rock", "wl": wl if wl in WL else None, "i": ([["Livello", WL[wl]]] if wl in WL else []) + ([["Profondità", f"{fmt(d)} m"]] if d is not None else [])}))
    elif st in ("wreck", "obstruction"):
        d = num(t.get(f"seamark:{st}:value_of_sounding") or t.get("depth"))
        cat = WRECK.get(t.get("seamark:wreck:category", ""))
        rocks.append(clean({**base, "k": st, "i": ([["Categoria", cat]] if cat else []) + ([["Profondità", f"{fmt(d)} m"]] if d is not None else [])}))
    else:
        c, rows, secs = light(t)
        isl = st.startswith("light") or (st == "landmark" and c) or t.get("man_made") == "lighthouse"
        if st.startswith(("buoy_", "beacon_")):
            k = "buoy" if st.startswith("buoy") else "beacon"
            lights.append(clean({**base, "k": k, "t": st.split("_", 1)[1], "cat": t.get(f"seamark:{st}:category"), "col": t.get(f"seamark:{st}:colour"), "sh": t.get(f"seamark:{st}:shape"), "c": c, "i": rows, "sec": secs}))
        elif isl and c:
            lights.append(clean({**base, "k": "light", "major": 1 if st == "light_major" or t.get("man_made") == "lighthouse" else None, "c": c, "i": rows, "sec": secs}))

def on_land(d, p):
    pt = Point(p[1], p[0])
    return any(Polygon([(x, y) for y, x in r[0]], [[(x, y) for y, x in h] for h in r[1:]]).buffer(0).covers(pt) for r in d["land"][-1])
def dist(a, b): return math.hypot((a[0] - b[0]) * 111320, (a[1] - b[1]) * 111320 * math.cos(math.radians(a[0])))
by = {}
for kind, L in (("a", areas), ("l", lines)):
    for rec in L:
        ys = [y for y, _ in rec[2]]; xs = [x for _, x in rec[2]]
        for cid in cells_for_bounds(min(xs) - .03, min(ys) - .03, max(xs) + .03, max(ys) + .03): by.setdefault(cid, []).append((kind, rec))
for kind, L in (("p", pts), ("r", rocks), ("f", lights)):
    for rec in L: by.setdefault(cell_of(*rec["p"]), []).append((kind, rec))

man_path = f"{OUT}/manifest.json"; manifest = json.load(open(man_path)); tot = {}
def inc(k): tot[k] = tot.get(k, 0) + 1
W0, S0, E0, N0 = AREA
for cid, info in manifest["cells"].items():
    path = f"{OUT}/cells/{cid}.json.gz"; s, w = int(cid[:4]) / 100, int(cid[5:]) / 100
    if not os.path.exists(path) or w >= E0 or w + 0.5 <= W0 or s >= N0 or s + 0.5 <= S0: continue
    c = json.loads(gzip.decompress(open(path, "rb").read())); f = c["features"]; before = json.dumps(f)
    P = f["points"] = [p for p in f["points"] if p.get("src") != MARK]
    for k in ("areas", "lines"): f[k] = [a for a in f[k] if not a["k"].startswith("tss_")]
    # ritaglio con margine: il disegno taglia esattamente sul bordo del quadrato
    frame = box(w, s, w + 0.5, s + 0.5).buffer(0.03, join_style=2)
    near = lambda rec, kinds, m: min((q for q in P if q["k"] in kinds and dist(q["p"], rec["p"]) <= m), key=lambda q: dist(q["p"], rec["p"]), default=None)
    for kind, rec in by.get(cid, []):
        if kind in "al":
            head, extra, g = rec; xy = [(x, y) for y, x in g]
            geo = (Polygon(xy).buffer(0) if kind == "a" else LineString(xy)).intersection(frame)
            parts = [q for q in getattr(geo, "geoms", [geo]) if not q.is_empty and q.geom_type == ("Polygon" if kind == "a" else "LineString")]
            if not parts: continue
            rnd = lambda co: [[r5(y), r5(x)] for x, y in co]
            f["areas" if kind == "a" else "lines"].append({**head, **extra, "g": [[rnd(q.exterior.coords)] + [rnd(i.coords) for i in q.interiors] for q in parts] if kind == "a" else [rnd(q.coords) for q in parts]})
            inc(head["k"])
        elif kind == "p":
            # senza altezza nota: solo i cavi aerei che passano sull'acqua (non sci nautico a fune, linee a terra, né ponti generici)
            if rec["k"] == "clearance" and not rec.get("e") and (rec["t"] == "bridge" or re.search(r"(?i)\bski", rec.get("n", "")) or on_land(c["data"], rec["p"])): continue
            P.append(rec); inc(rec["k"])
        elif kind == "r":
            q = near(rec, (rec["k"],), 12)
            if q is None: P.append(rec); inc("nuovo " + rec["k"])
            elif rec["k"] == "rock" and rec.get("i"):
                q["i"] = rec["i"] + [r for r in q.get("i", []) if r[0] not in ("Livello", "Profondità")]
                if rec.get("wl"): q["wl"] = rec["wl"]; inc("livello scoglio")
        else:
            q = near(rec, (rec["k"],), 12)
            if q is not None and rec.get("sec"):
                new = [r[0] for r in rec["i"]]
                q["i"] = rec["i"] + [r for r in q.get("i", []) if r[0] not in new and not r[0].startswith("Settore")]
                q["c"], q["sec"] = rec["c"], rec["sec"]; inc("faro a settori")
            elif q is None and near(rec, ("light", "buoy", "beacon"), 45) is None: P.append(rec); inc("nuovo " + rec["k"])
    if json.dumps(f) == before: continue
    c["version"] = info["version"] = "+".join([v for v in info["version"].split("+") if not re.fullmatch(r"s[0-9a-f]{6}", v)] + [TAG])
    gz = gzip.compress(json.dumps(c, separators=(",", ":"), ensure_ascii=False).encode(), 9, mtime=0)
    open(path, "wb").write(gz); info["bytes"] = len(gz); inc("quadrati aggiornati")
json.dump(manifest, open(man_path, "w"), separators=(",", ":"))
print("oggetti OpenSeaMap:", ", ".join(f"{k} {v}" for k, v in sorted(tot.items())), file=sys.stderr)
