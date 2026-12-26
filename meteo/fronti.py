"""Fronti al suolo dall'analisi del DWD (dati aperti): legge la carta a colori, ne ricava le linee e le riporta in gradi.
Blu = freddo, rosso = caldo, viola = occluso. È un'analisi (situazione osservata), non una previsione: esce ogni 6 ore.
La carta è stereografica polare; prima di leggere si controlla che il reticolo cada dove deve: se non torna, niente fronti."""
import io, json, re, sys, time, urllib.parse, urllib.request
import numpy as np
from PIL import Image
from scipy import ndimage as nd
URL = "https://opendata.dwd.de/weather/charts/analysis/"
SIZE, CX, CY, K, LON0 = (3114, 4389), 2791.35, -617.16, 6613.29, 10  # carta «dwdna»: dimensioni e taratura sul reticolo
COLORS = {"freddo": (0, 0, 255), "caldo": (255, 0, 0), "occluso": (238, 130, 238)}
BOX = (34.5, 5, 48, 21)  # sud, ovest, nord, est: solo l'area della carta dell'app, con poco margine

def project(lat, lon):
    r = K * np.tan(np.radians(45 - np.asarray(lat) / 2)); t = np.radians(np.asarray(lon) - LON0)
    return CX + r * np.sin(t), CY + r * np.cos(t)
def unproject(x, y):
    dx, dy = np.asarray(x) - CX, np.asarray(y) - CY
    return 90 - 2 * np.degrees(np.arctan(np.hypot(dx, dy) / K)), LON0 + np.degrees(np.arctan2(dx, dy))

def aligned(rgb):
    """Il reticolo stampato (linee scure sottili ogni 10°) cade dove dice la taratura?"""
    if rgb.shape[:2] != SIZE: return False
    g = rgb.min(2).astype("f4"); dark = np.clip(nd.uniform_filter(g, 9) - g, 0, 60)
    la, lo = np.arange(30, 75, .05), np.arange(-60, 80, .05)
    P = [project(np.full(lo.shape, a), lo) for a in range(30, 80, 10)] + [project(la, np.full(la.shape, b)) for b in range(-60, 80, 10)]
    x, y = np.concatenate([p[0] for p in P]), np.concatenate([p[1] for p in P]); ok = (x > 12) & (y > 12) & (x < SIZE[1] - 12) & (y < SIZE[0] - 12); x, y = x[ok], y[ok]
    v = lambda dx, dy: nd.map_coordinates(dark, [y + dy, x + dx], order=1).mean()
    return v(0, 0) > 20 and v(0, 0) > 3 * max(v(7, 0), v(-7, 0), v(0, 7), v(0, -7))

disk = lambda r: np.hypot(*np.mgrid[-r:r + 1, -r:r + 1]) <= r + .3
def trace(px):
    """Asse di un tratto sottile: distanza lungo il tratto a partire da un capo, poi media dei punti a pari distanza."""
    S = {tuple(p): i for i, p in enumerate(px)}; near = [(a, b) for a in (-1, 0, 1) for b in (-1, 0, 1) if a or b]
    def walk(s):
        d = np.full(len(px), -1); d[s] = 0; q = [s]
        for i in q:
            for a, b in near:
                j = S.get((px[i][0] + a, px[i][1] + b))
                if j is not None and d[j] < 0: d[j] = d[i] + 1; q.append(j)
        return d, q[-1]
    d, _ = walk(walk(0)[1]); n = max(1, round((d.max() + 1) / 6)); b = np.minimum(d * n // (d.max() + 1), n - 1)
    return np.array([px[b == k].mean(0)[::-1] for k in range(n) if (b == k).any()])

def lines(rgb, color):
    """Linee di un colore: [punti x,y; lato dei simboli (+1 destra del verso di percorrenza sulla carta, -1 sinistra)]."""
    m = (np.abs(rgb.astype(int) - color).sum(2) < 110); m = nd.binary_closing(np.pad(m, 8), disk(3))[8:-8, 8:-8]
    core = nd.binary_opening(m, disk(6)); thick = nd.binary_dilation(core, disk(8)); sl, ns = nd.label(thick, np.ones((3, 3)))
    pl, _ = nd.label(m & ~thick, np.ones((3, 3))); pieces = []
    for i, sl_ in enumerate(nd.find_objects(pl), 1):
        px = np.argwhere(pl[sl_] == i) + [sl_[0].start, sl_[1].start]
        if len(px) >= 60: pieces.append(trace(px))
    pieces = [p for p in pieces if len(p) >= 2]
    ends = [(i, e) for i in range(len(pieces)) for e in (0, 1)]
    at = lambda e: pieces[e[0]][0 if e[1] == 0 else -1]
    def out(e):  # direzione d'uscita dal capo
        p = pieces[e[0]]; p = p if e[1] else p[::-1]; v = p[-1] - p[max(0, len(p) - 4)]; return v / (np.hypot(*v) or 1)
    syms = []
    for k in range(1, ns + 1):
        ys, xs = np.nonzero((sl == k) & m)
        if len(xs) < 150: continue
        S = np.c_[xs, ys]; syms.append((S, S.mean(0), [e for e in ends if np.hypot(*(S - at(e)).T).min() < 7]))
    link, used = {}, set()
    def join(cand, dist):
        best = []
        for a in cand:
            for b in cand:
                if a >= b or a[0] == b[0]: continue
                v = at(b) - at(a); d = np.hypot(*v); u = v / (d or 1); al = min(out(a) @ u, -(out(b) @ u)) if d > 4 else 1
                if d < dist and al > .5: best.append((d - 60 * al, a, b))
        for _, a, b in sorted(best):
            if a not in used and b not in used: link[a] = b; link[b] = a; used.update((a, b))
    for S, _, near in syms: join(near, 150)
    join([e for e in ends if e not in used], 40)  # piccole interruzioni (lettere stampate sopra)
    done, res = set(), []
    def extend(e):  # simbolo in cima alla linea: la linea arriva fino in fondo alla sua base
        for S, _, near in syms:
            if e in near and e not in used:
                u = out(e); q = (S - at(e)) @ u; w = np.abs((S - at(e)) @ [-u[1], u[0]]); q = q[w < 5]
                if len(q) and q.max() > 6: return [at(e) + u * q.max()]
        return []
    for s in sorted(ends, key=lambda e: e in link):
        if s[0] in done: continue
        pts, e = extend(s), s
        while True:
            p = pieces[e[0]]; done.add(e[0]); pts += list(p if e[1] == 0 else p[::-1]); o = (e[0], 1 - e[1])
            if o not in link or link[o][0] in done: pts += extend(o); break
            e = link[o]
        P = np.array(pts); L = np.r_[0, np.cumsum(np.hypot(*np.diff(P, axis=0).T))]
        if L[-1] < 60: continue
        t = np.arange(0, L[-1], 12); P = np.c_[np.interp(t, L, P[:, 0]), np.interp(t, L, P[:, 1])]; side = 0
        for S, c, _ in syms:
            d = np.hypot(*(P - c).T); i = int(d.argmin())
            if d[i] < 45:
                v = P[min(i + 2, len(P) - 1)] - P[max(i - 2, 0)]; w = c - P[i]; side += np.sign(v[0] * w[1] - v[1] * w[0])
        res.append((P, 1 if side >= 0 else -1))
    return res

def simplify(P, eps):
    if len(P) < 3: return P
    a, b = P[0], P[-1]; v = b - a; n = np.hypot(*v); d = np.abs(v[0] * (P[:, 1] - a[1]) - v[1] * (P[:, 0] - a[0])) / n if n else np.hypot(*(P - a).T)
    i = int(d.argmax()); return np.array([a, b]) if d[i] <= eps else np.r_[simplify(P[:i + 1], eps)[:-1], simplify(P[i:], eps)]

def window():
    """Ritaglio della carta che contiene la zona utile, con margine (si legge solo quello)."""
    g = np.linspace(0, 1, 60); S, W, N, E = BOX; la = np.r_[S + (N - S) * g, S + (N - S) * g, 0 * g + S, 0 * g + N]; lo = np.r_[0 * g + W, 0 * g + E, W + (E - W) * g, W + (E - W) * g]
    x, y = project(la, lo); return max(0, int(x.min()) - 200), max(0, int(y.min()) - 200), min(SIZE[1], int(x.max()) + 200), min(SIZE[0], int(y.max()) + 200)
def clip(P):
    """Solo i tratti dentro l'area, con un punto oltre il bordo perché la linea non si fermi a vista."""
    S, W, N, E = BOX; o = [S <= a <= N and W <= b <= E for a, b in P]; keep = [o[i] or (i and o[i - 1]) or (i + 1 < len(o) and o[i + 1]) for i in range(len(o))]
    out, cur = [], []
    for p, k in zip(P, keep):
        if k: cur.append(p)
        elif cur: out.append(cur); cur = []
    return [c for c in out + [cur] if len(c) > 1]
def fronts(rgb):
    out = []; x0, y0, x1, y1 = window(); rgb = rgb[y0:y1, x0:x1]
    for kind, c in COLORS.items():
        for P, side in lines(rgb, c):
            la, lo = unproject(*(P + [x0, y0]).T)
            for q in clip(list(zip(la, lo))):
                x, y = project(*np.array(q).T); la, lo = unproject(*simplify(np.c_[x, y], 1.2).T)
                out.append({"tipo": kind, "lato": side, "punti": [[round(float(a), 2), round(float(b), 2)] for a, b in zip(la, lo)]})
    return out

get = lambda u: urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "meteo-pacchi"}), timeout=60).read()
def latest():
    """Ultima carta colorata e sua ora di validità."""
    names = re.findall(r'href="(Z__C_EDZW_\d{14}_tka01[^"]*dwdna_O_[^"]*_(\d{12})_WV12\.png)"', get(URL).decode())
    if not names: raise ValueError("nessuna carta DWD")
    n, t = max(names, key=lambda x: (x[1], x[0])); import calendar
    return get(urllib.parse.urljoin(URL, n)), calendar.timegm(time.strptime(t, "%Y%m%d%H%M"))
def decode(png):
    i = Image.open(io.BytesIO(png)).convert("RGBA"); b = Image.new("RGBA", i.size, "white"); b.alpha_composite(i); return np.array(b.convert("RGB"))

if __name__ == "__main__":
    png, valid = latest(); rgb = decode(png)
    if not aligned(rgb): sys.exit("fronti: la carta DWD non è più quella attesa, non la leggo")
    f = fronts(rgb); json.dump({"v": 1, "valida": valid, "fonte": "Deutscher Wetterdienst", "fronti": f}, open(f"{sys.argv[1]}/fronti.json", "w"), separators=(",", ":"))
    print("fronti:", len(f), time.strftime("%d/%m %H:%M UTC", time.gmtime(valid)))
