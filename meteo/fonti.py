"""Lettura dei file .om (Open-Meteo, dati aperti su S3) a blocchi: si scaricano solo i pezzi dell'area che serve."""
import json, threading, time, urllib.request
import numpy as np
from fsspec import AbstractFileSystem
from omfiles import OmFileReader

BASE = "https://openmeteo.s3.amazonaws.com/data_spatial"
BLOCK = 1 << 19

def get(url, headers=None, tries=4):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers or {}), timeout=40) as r:
                return r.read(), r.headers
        except Exception:
            if i == tries - 1: raise
            time.sleep(1.5 * (i + 1))

class Blocks(AbstractFileSystem):
    """File remoto letto a blocchi da 512 KB tenuti in memoria (i lettori .om chiedono centinaia di pezzetti)."""
    protocol = "https"
    cachable = False
    def __init__(self, **k):
        super().__init__(**k); self.b = {}; self.n = {}; self.lock = threading.Lock(); self.down = 0
    def info(self, path, **k): return {"name": path, "size": self.size(path), "type": "file"}
    def size(self, path):
        if path not in self.n:
            _, h = get(path, {"Range": "bytes=0-0"}); self.n[path] = int(h["content-range"].split("/")[1])
        return self.n[path]
    def _block(self, path, i):
        with self.lock:
            if (path, i) not in self.b:
                end = min(self.size(path), (i + 1) * BLOCK) - 1
                self.b[path, i], _ = get(path, {"Range": f"bytes={i * BLOCK}-{end}"}); self.down += len(self.b[path, i])
            return self.b[path, i]
    def cat_file(self, path, start=None, end=None, **k):
        a, z = start or 0, end if end is not None else self.size(path)
        d = b"".join(self._block(path, i) for i in range(a // BLOCK, (z - 1) // BLOCK + 1))
        o = a // BLOCK * BLOCK
        return d[a - o:z - o]

def latest(model):
    d = json.loads(get(f"{BASE}/{model}/latest.json")[0])
    d["bbox"] = tuple(float(x) for x in d["crs_wkt"].split("BBOX[")[1].split("]")[0].split(","))  # sud, ovest, nord, est
    return d

def epoch(s): 
    import calendar
    return calendar.timegm(time.strptime(s.replace("Z", "")[:16], "%Y-%m-%dT%H:%M"))

def path(model, d, t):
    r = d["reference_time"]
    return f"{BASE}/{model}/{r[:10].replace('-', '/')}/{r[11:13]}{r[14:16]}Z/{t.replace(':', '').replace('Z', '')}.om"

def gauss_row(y, n=1280):
    """Griglia gaussiana ridotta O1280 di ECMWF: (primo indice, numero di punti) della riga y da nord."""
    k = y if y < n else 2 * n - 1 - y; before = 2 * y * (y + 9) if y < n else 2 * (2 * n * (n + 9)) // 1 - 2 * (2 * n - y) * (2 * n - y + 9)
    return before, 20 + 4 * k

def gauss(c, box, n=1280):
    """Riporta la griglia gaussiana su righe regolari: interpola ogni riga in longitudine a 0,1°. Restituisce matrice, lat, lon."""
    dy = 180 / (2 * n + .5); lat = lambda y: (n - y - .5) * dy
    y0, y1 = max(0, int(n - .5 - (box[2] + .2) / dy)), min(2 * n - 1, int(n - .5 - (box[0] - .2) / dy) + 1)
    a, z = gauss_row(y0, n)[0], sum(gauss_row(y1, n)); v = np.asarray(c[0:1, a:z], dtype="f4").reshape(-1)
    lo = np.arange(box[1] - .2, box[3] + .25, .1); out = []
    for y in range(y1, y0 - 1, -1):
        s, m = gauss_row(y, n); r = v[s - a:s - a + m]; out.append(np.interp(lo, np.arange(m + 1) * 360 / m, np.append(r, r[0])))
    return np.array(out, "f4"), np.array([lat(y) for y in range(y1, y0 - 1, -1)]), lo

def read(model, d, t, names, box):
    """Campi `names` nell'area box=(sud, ovest, nord, est) con una cella di margine: {nome: matrice}, lat, lon."""
    fs = Blocks(); f = OmFileReader.from_fsspec(fs, path(model, d, t)); S, W, N, E = d["bbox"]; out = {}
    for n in names:
        try: c = f.get_child_by_name(n)
        except ValueError: continue  # alla prima ora della corsa mancano pioggia e raffiche
        if c.shape == (1, 6599680): out[n], la, lo = gauss(c, box); continue
        ny, nx = c.shape[:2]
        dy, dx = (N - S) / (ny - 1), (E - W) / (nx - 1)
        i0, i1 = max(0, int((box[0] - S) / dy) - 1), min(ny, int((box[2] - S) / dy) + 3)
        j0, j1 = max(0, int((box[1] - W) / dx) - 1), min(nx, int((box[3] - W) / dx) + 3)
        out[n] = np.asarray(c[i0:i1, j0:j1], dtype="f4")
        la, lo = S + dy * np.arange(i0, i1), W + dx * np.arange(j0, j1)
    if not out: raise ValueError('nessun campo')
    return out, la, lo, fs.down

def sample(a, la, lo, LA, LO):
    """Valore bilineare sui punti LA×LO; dove manca una delle quattro celle vale la più vicina valida, fuori area NaN."""
    y, x = (LA - la[0]) / (la[1] - la[0]), (LO - lo[0]) / (lo[1] - lo[0])
    ok = ((y >= -.01) & (y <= len(la) - .99))[:, None] & ((x >= -.01) & (x <= len(lo) - .99))[None]
    i, j = np.clip(np.floor(y).astype(int), 0, len(la) - 2), np.clip(np.floor(x).astype(int), 0, len(lo) - 2)
    fy, fx = np.clip(y - i, 0, 1)[:, None], np.clip(x - j, 0, 1)[None]
    num = den = 0
    for di, dj, w in ((0, 0, (1 - fy) * (1 - fx)), (0, 1, (1 - fy) * fx), (1, 0, fy * (1 - fx)), (1, 1, fy * fx)):
        v = a[np.ix_(i + di, j + dj)]; g = np.isfinite(v); num = num + np.where(g, v, 0) * w; den = den + g * w
    with np.errstate(invalid="ignore", divide="ignore"):
        r = np.where(den > .25, num / den, np.nan)
    return np.where(ok, r, np.nan).astype("f4")
