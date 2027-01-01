# Rilievo del fondale per lo strato Pesca di SailBro: ombre e profondità, un'immagine per quadrato della carta. Non per la navigazione.
# Fonti, dalla meno alla più dettagliata: EMODnet DTM 2024 (~115 m, ovunque), EMODnet alta risoluzione e MaGIC della Protezione Civile
# (50/100 m) dove ci sono. Dove EMODnet stesso dichiara un dato povero (indice di qualità) le ombre si attenuano o si spengono:
# pochi scandagli interpolati disegnano colline che non esistono.
# Ogni immagine è in scala di grigi, alta il doppio: sopra le ombre (128 = nessuna), sotto la profondità (logaritmica, 2–4000 m).
# Le righe seguono la proiezione della carta (Mercatore). Uso: rilievo.py <dati> <manifest.json della carta> <uscita>
import glob, hashlib, io, json, math, os, re, sys, time
from multiprocessing import Pool
import numpy as np
from PIL import Image, ImageDraw
from pyproj import Transformer
from scipy import ndimage as nd

K = 960                      # punti per grado di EMODnet
S0, W0, N0, E0 = 34, 6, 46, 20
STEP, BLOCK = 0.5, 2         # gradi: quadrato della carta e riquadro leggero (zoom bassi)
PX, PX_FINE, PX_LO = 768, 1536, 768
REF = 58.0                   # m per punto a cui sono tarate le ombre
BASE = math.sin(math.radians(40))

merc = lambda la: math.log(math.tan(math.pi / 4 + math.radians(la) / 2))
unmerc = lambda y: np.degrees(2 * np.arctan(np.exp(y)) - math.pi / 2)

def quality(p):
    """Quanto fidarsi delle forme piccole, 0–1, dall'indice di qualità EMODnet. Senza indice (GEBCO, misto) = 0."""
    c = p.get("combined")
    if c is None: return 0.0
    return 1.0 if c >= 60 else 0.85 if c >= 45 else 0.4

def shade(D, metres, conf, gain=1.0):
    """Luce da NO (più due luci deboli), su radice della profondità: uno scalino a 30 m conta quanto uno più alto a 1000."""
    h = nd.gaussian_filter(-np.sqrt(np.maximum(D, 0)) * 19, 1.5)
    gy, gx = np.gradient(h); gy = -gy; m = 0.15 * REF / metres * gain; L = 0
    for az, q in ((315, .6), (270, .2), (0, .2)):
        a, e = math.radians(az), math.radians(40)
        L = L + q * (math.sin(e) + math.cos(e) * (-m * gx * math.sin(a) - m * gy * math.cos(a))) / np.sqrt(1 + (m * gx) ** 2 + (m * gy) ** 2)
    return (np.clip(L, 0, 1) - BASE) * conf

def encode(sh, D):
    top = np.clip(128 + 200 * sh, 0, 255)
    low = 1 + 254 * np.clip(np.log(np.maximum(D, 2) / 2) / math.log(2000), 0, 1)
    b = io.BytesIO(); Image.fromarray(np.vstack([top, low]).round().astype("u1")).convert("RGB").save(b, "WEBP", quality=78, method=5)
    return b.getvalue()

def load_base(src):
    D = np.zeros(((N0 - S0) * K, (E0 - W0) * K), "f4"); Q = np.zeros(((N0 - S0) * K // 2, (E0 - W0) * K // 2), "f4")
    for f in glob.glob(f"{src}/base/*.tif"):
        a, o = map(int, re.findall(r"(\d+)_(\d+)\.tif", f)[0]); i, j = (N0 - a - 2) * K, (o - W0) * K
        z = np.array(Image.open(f), "f4"); z[~np.isfinite(z) | (abs(z) > 20000)] = 0
        D[i:i + 2 * K, j:j + 2 * K] = -z
        n = K; m = np.zeros((n, n), "f4")
        for ft in json.load(open(f"{src}/q/{a}_{o}.json"))["features"]:
            if ft["properties"]["release"] != "2024": continue
            g = ft["geometry"]; im = Image.new("1", (n, n)); d = ImageDraw.Draw(im)
            for p in [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]:
                for k, r in enumerate(p): d.polygon([((x - o) * n / 2, (a + 2 - y) * n / 2) for x, y in r], fill=0 if k else 1)
            m[np.array(im)] = quality(ft["properties"])
        Q[i // 2:i // 2 + n, j // 2:j // 2 + n] = m
    # Terra: profondità del mare più vicino, così la riva non sembra un muro; il passaggio tra dato buono e povero è sfumato.
    near = nd.distance_transform_edt(D <= 0, return_distances=False, return_indices=True); land = D <= 0
    D[land] = np.minimum(D[tuple(near[:, land])], 12); D = np.maximum(D, 0.5)
    return D, nd.gaussian_filter(Q, 3), land

def read_xyz(f):
    rows = []
    for l in open(f, errors="ignore"):
        try: rows.append([float(v) for v in re.split(r"[,\s;]+", l.strip().strip(","))[:3]])
        except ValueError: pass
    a = np.array([r for r in rows if len(r) == 3])
    return a[np.isfinite(a).all(1) & (abs(a[:, 2]) < 5000) & (abs(a[:, 2]) > 0.5)]

def load_magic(src, D):
    """Fogli MaGIC in lat/lon. La zona UTM non è scritta: vale quella in cui le profondità combaciano con EMODnet; se nessuna, il foglio si scarta."""
    out = []
    for f in sorted(glob.glob(f"{src}/magic/MaGIC-1/fogli/dati/*/grid/*.xyz")):
        a, r = read_xyz(f), 50 if "50" in os.path.basename(f).split("-", 1)[-1] else 100
        if len(a) < 100 or "200" in os.path.basename(f): continue
        depth = np.abs(a[:, 2]); best = (1e9, None)
        for z in (None,) if a[:, 0].max() < 400 else (32, 33, 34):
            lo, la = (a[:, 0], a[:, 1]) if z is None else Transformer.from_crs(32600 + z, 4326, always_xy=True).transform(a[:, 0], a[:, 1])
            i, j = ((N0 - la) * K).astype(int), ((lo - W0) * K).astype(int); ok = (i >= 0) & (j >= 0) & (i < D.shape[0]) & (j < D.shape[1])
            if ok.mean() < .9: continue
            e = float(np.median(np.abs(D[i[ok], j[ok]] - depth[ok]) / (5 + .1 * depth[ok])))
            if e < best[0]: best = (e, (la, lo))
        if best[1] is None or best[0] > 1: print("scartato", os.path.basename(f), round(best[0], 2), flush=True); continue
        out.append((r, best[1][0], best[1][1], depth, os.path.basename(f)))
    return sorted(out, key=lambda x: -x[0])

def load_hr(src):
    """Griglie EMODnet ad alta risoluzione già lette da hr.py: [lat], [lon], profondità, passo in metri."""
    return sorted([(float(z["passo"]), z["la"], z["lo"], z["d"], os.path.basename(f)) for f in glob.glob(f"{src}/hr/*.npz") for z in [np.load(f)]], key=lambda x: -x[0])

def window(s, w, size, px, pad):
    """Griglia d'uscita (righe in Mercatore) con margine: latitudini, longitudini, metri per punto."""
    dx = size / px; y0, y1 = merc(s), merc(s + size); rows = round((y1 - y0) / math.radians(dx)); dy = (y1 - y0) / rows
    la = unmerc(y1 - (np.arange(-pad, rows + pad) + .5) * dy); lo = w + (np.arange(-pad, px + pad) + .5) * dx
    return la, lo, 111320 * math.cos(math.radians(s + size / 2)) * dx, rows, y1, dy, dx

def sample(A, k, la, lo, order=1):
    i, j = np.meshgrid((N0 - la) * k - .5, (lo - W0) * k - .5, indexing="ij")
    return nd.map_coordinates(A, [i, j], order=order, mode="nearest")

def make(s, w, size, px, points, gain=1.0):
    pad = 24; la, lo, metres, rows, y1, dy, dx = window(s, w, size, px, pad)
    k = max(1.0, metres / 116)
    D = sample(G["D"] if k < 1.5 else G["Dlo"], K if k < 1.5 else K // 4, la, lo); conf = np.clip(sample(G["Q"], K // 2, la, lo), 0, 1)
    for step, pla, plo, d, _ in points:
        m = (pla > la[-1]) & (pla < la[0]) & (plo > lo[0]) & (plo < lo[-1])
        if m.sum() < 30: continue
        yy = (y1 - np.log(np.tan(np.pi / 4 + np.radians(pla[m]) / 2))) / dy + pad; xx = (plo[m] - w) / dx + pad
        i, j = yy.astype(int).clip(0, len(la) - 1), xx.astype(int).clip(0, len(lo) - 1); S, N = np.zeros(D.shape), np.zeros(D.shape)
        np.add.at(S, (i, j), d[m]); np.add.at(N, (i, j), 1)
        sg = max(.7, .62 * step / metres); n = nd.gaussian_filter(N, sg); v = nd.gaussian_filter(S, sg) / np.maximum(n, 1e-9); hit = n > .35 * min(1.0, (metres / step) ** 2)
        hit = nd.binary_erosion(hit, iterations=2, border_value=1) & (np.abs(v - D) < 30 + .35 * D)   # un foglio che non c'entra non passa
        t = np.clip(nd.distance_transform_edt(np.pad(hit, 1, constant_values=True))[1:-1, 1:-1] / 10, 0, 1)
        D = np.where(hit, D * (1 - t) + v * t, D); conf = np.maximum(conf, np.where(hit, t, 0))
    sh = shade(D, metres, conf, gain); c = slice(pad, -pad)
    return encode(sh[c, c], D[c, c])

def work(job):
    kind, s, w = job
    if kind == "lo": return f"lo/{s}_{w}", make(s, w, BLOCK, PX_LO, [], 1.9)
    near = [p for p in G["P"] if p[1].max() > s and p[1].min() < s + STEP and p[2].max() > w and p[2].min() < w + STEP]
    inside = sum(int(((p[1] > s) & (p[1] < s + STEP) & (p[2] > w) & (p[2] < w + STEP)).sum()) * p[0] ** 2 for p in near if p[0] <= 60)
    fine = inside > .06 * (STEP * 111320) ** 2 * math.cos(math.radians(s))
    return f"c/{round(s * 100):04d}_{round(w * 100):04d}", make(s, w, STEP, PX_FINE if fine else PX, near)

G = {}
def main(src, manifest, out, only=None):
    t0 = time.time(); D, Q, land = load_base(src); G.update(D=D, Q=Q, Dlo=nd.uniform_filter(D, 4)[2::4, 2::4])
    G["P"] = load_magic(src, D) + load_hr(src); print("fonti pronte", len(G["P"]), round(time.time() - t0), "s", flush=True)
    cells = [(int(c[:4]) / 100, int(c[5:]) / 100) for c in json.load(open(manifest))["cells"]]; jobs = []
    for s, w in cells:
        i, j, n = round((N0 - s - STEP) * K), round((w - W0) * K), round(STEP * K)
        if s >= S0 and w >= W0 and s < N0 and w < E0 and not land[i:i + n, j:j + n].all(): jobs.append(("c", s, w))
    jobs += sorted({("lo", int(s // BLOCK * BLOCK), int(w // BLOCK * BLOCK)) for _, s, w in jobs})
    if only: jobs = [x for x in jobs if f"{x[0]}/{x[1]}_{x[2]}" in only]
    index = {"v": 1, "generated": int(time.time()), "cells": {}, "lo": {}}
    with Pool(int(os.environ.get("PROCESSI", "4"))) as pool:
        for name, data in pool.imap_unordered(work, jobs, chunksize=2):
            os.makedirs(os.path.dirname(f"{out}/{name}"), exist_ok=True); open(f"{out}/{name}.webp", "wb").write(data)
            index["cells" if name[0] == "c" else "lo"][name.split("/")[1]] = [hashlib.sha1(data).hexdigest()[:8], len(data)]
    json.dump(index, open(f"{out}/index.json", "w"), separators=(",", ":"), sort_keys=True)
    for k in ("cells", "lo"): print(k, len(index[k]), round(sum(v[1] for v in index[k].values()) / 1e6, 1), "MB")
    print(round(time.time() - t0), "s")

if __name__ == "__main__": main(*sys.argv[1:4], only=set(sys.argv[4:]) or None)
