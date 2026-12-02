# Pipeline della carta nautica SailBro a quadrati: definizioni comuni (riquadro, quadrati da mezzo grado, settori).
import json, math, re

# Riquadro della carta (come FlyBro/SailBro): oltre non si disegna.
BOX = (6.4, 35.3, 19.4, 47.2)  # W, S, E, N
STEP = 0.5

def cell_id(s, w):
    """Quadrato con angolo sud-ovest (s, w): es. (38.0, 12.0) → "3800_1200"."""
    return f"{round(s * 100):04d}_{round(w * 100):04d}"

def cell_bbox(cid):
    s, w = (int(x) / 100 for x in cid.split("_"))
    W, S, E, N = BOX
    return (max(w, W), max(s, S), min(w + STEP, E), min(s + STEP, N))

def all_cells():
    W, S, E, N = BOX
    out = []
    s = math.floor(S / STEP) * STEP
    while s < N:
        w = math.floor(W / STEP) * STEP
        while w < E:
            out.append(cell_id(s, w))
            w += STEP
        s += STEP
    return out

def cells_for_bounds(minx, miny, maxx, maxy):
    out = []
    s = math.floor(miny / STEP) * STEP
    while s <= maxy:
        w = math.floor(minx / STEP) * STEP
        while w <= maxx:
            cid = cell_id(s, w)
            b = cell_bbox(cid)
            if b[0] < b[2] and b[1] < b[3]: out.append(cid)
            w += STEP
        s += STEP
    return out

def cell_of(lat, lon):
    return cell_id(math.floor(lat / STEP) * STEP, math.floor(lon / STEP) * STEP)

# Settori scaricabili (costa e mare fino a ~50 miglia). «Tutta la carta» = tutti i quadrati con mare.
SECTORS = [
    ("sicilia", "Sicilia e isole minori", (11.0, 35.3, 16.0, 39.3)),
    ("malta", "Malta", (13.8, 35.3, 15.2, 36.4)),
    ("sardegna", "Sardegna", (7.3, 38.2, 10.6, 41.6)),
    ("corsica", "Corsica", (7.8, 41.2, 10.2, 43.3)),
    ("liguria", "Liguria e Costa Azzurra", (6.4, 43.0, 10.2, 44.6)),
    ("toscana", "Toscana e Arcipelago", (9.4, 41.9, 11.9, 44.2)),
    ("lazio", "Lazio e Isole Ponziane", (10.9, 40.6, 13.9, 42.6)),
    ("campania", "Campania", (12.9, 39.6, 15.9, 41.3)),
    ("calabria", "Calabria e Stretto", (14.8, 37.5, 17.6, 40.4)),
    ("puglia", "Puglia", (15.4, 39.6, 19.4, 42.3)),
    ("adriatico-centrale", "Adriatico centrale", (12.8, 41.6, 16.6, 44.3)),
    ("alto-adriatico", "Alto Adriatico e Istria", (12.0, 43.8, 15.2, 46.0)),
    ("croazia", "Croazia (Dalmazia)", (13.4, 42.0, 19.4, 45.5)),
    ("montenegro-albania", "Montenegro e Albania", (18.2, 40.9, 19.4, 42.7)),
    ("tunisia", "Tunisia nord", (8.6, 35.3, 11.6, 37.6)),
]

def sectors_of(cid):
    W, S, E, N = cell_bbox(cid)
    return [k for k, _, (w, s, e, n) in SECTORS if W < e and E > w and S < n and N > s]

r5 = lambda v: round(v, 5)

def dump(obj, path):
    with open(path, "w") as f: json.dump(obj, f, separators=(",", ":"), ensure_ascii=False)
