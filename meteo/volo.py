"""Insieme «volo» dei pacchi meteo (FlyBro): campi aeronautici da ICON-2I, stesso formato e stessa griglia di SailBro.

Uso: `python3 volo.py <cartella d'uscita> [ore]` accanto a fonti.py, pacco.py e prepara.py di sailbro-carte/meteo.
Scrive `<uscita>/volo/*.bin` e aggiunge `sets.volo` a `<uscita>/index.json` (se c'è; altrimenti lo crea).

Campi (q = passo dei valori):
  z   zero termico, ft sul livello del mare (modello)
  u8 v8 / u7 v7 / u5 v5   vento a 850 / 700 / 500 hPa (circa 5.000 / 10.000 / 18.000 ft), nodi verso cui soffia (modello)
  t8  temperatura a 850 hPa, °C (modello: serve ai fronti)
  d   dew point a 2 m, °C (calcolato da temperatura e umidità: stima)
  c   ceiling, ft dal suolo (stima dalla copertura bassa e media e dallo spread; 10000 = nessun ceiling sotto 10.000 ft)
  i   ghiaccio 0–3 (stima da temperatura e umidità a 925/850/700/500 hPa); il quota più bassa con ghiaccio, ft
  b   turbolenza 0–3 (stima dallo shear del vento tra i livelli e dalle raffiche al suolo)
"""
import json, os, sys, time
import numpy as np
from prepara import BOX, KN, PART, SHORT, hours
from pacco import pack

MODEL = "italia_meteo_arpae_icon_2i"
STEP = .1
FT = 3.28084
LEVELS = [(925, 2500), (850, 5000), (700, 10000), (500, 18000)]  # hPa, quota tipica in ft
CODE = {925: "9", 850: "8", 700: "7", 500: "5"}  # suffisso dei campi per livello: 2.500 / 5.000 / 10.000 / 18.000 ft
FIELDS = [("z", 50), ("u8", .5), ("v8", .5), ("u7", .5), ("v7", .5), ("u5", .5), ("v5", .5), ("t8", .1), ("d", .1), ("c", 100), ("i", 1), ("il", 100), ("b", 1),
          ("u9", .5), ("v9", .5), ("t9", .1), ("t7", .1), ("t5", .1), *((f"i{c}", 1) for c in "9875"), *((f"b{c}", 1) for c in "9875")]
SRC = "ItaliaMeteo-ARPAE ICON-2I; ceiling, ghiaccio, turbolenza e dew point stimati da FlyBro"


def dew_point(t, rh):
    """Magnus (°C)."""
    rh = np.clip(rh, 1, 100); a, b = 17.62, 243.12
    g = np.log(rh / 100) + a * t / (b + t)
    return b * g / (a - g)


def ceiling(low, mid, t2, td):
    """Base delle nubi dove coprono almeno metà cielo (BKN): basse dallo spread al suolo (circa 400 ft per °C),
    medie al più 8.000 ft; senza: 10.000 (nessun ceiling sotto i 10.000 ft)."""
    base = np.clip((t2 - td) * 400, 200, 6500)
    out = np.where(low >= 50, base, np.where(mid >= 50, np.maximum(base, 8000), 10000))
    return np.where(np.isfinite(low) & np.isfinite(t2), out, np.nan)


def icing(T, RH):
    """Per livello: 0 nulla; 1 leggero (−20…0 °C, UR ≥ 80%); 2 moderato (UR ≥ 90%); 3 forte (−12…−2 °C, UR ≥ 95%)."""
    s = np.where((T <= 0) & (T >= -20) & (RH >= 80), 1, 0)
    s = s + np.where((T <= 0) & (T >= -20) & (RH >= 90), 1, 0)
    s = s + np.where((T <= -2) & (T >= -12) & (RH >= 95), 1, 0)
    return np.where(np.isfinite(T) & np.isfinite(RH), s, np.nan)


def shear_levels(w):
    """Shear (nodi ogni 1.000 ft) negli strati 925-850, 850-700, 700-500 hPa (spessori circa 2.300 / 5.000 / 8.000 ft)."""
    return [np.hypot(w[b][0] - w[a][0], w[b][1] - w[a][1]) / th for a, b, th in ((925, 850, 2.3), (850, 700, 5), (700, 500, 8))]


def shear_class(s):
    return np.where(np.isfinite(s), np.select([s >= 9, s >= 6, s >= 4], [3, 2, 1], 0), np.nan)


def gust_class(gust, mean):
    d = gust - mean
    return np.select([d >= 35, d >= 25, d >= 15], [3, 2, 1], 0)


def turbulence_at(w, gust, mean):
    """Per livello: lo shear più forte nello strato sotto e in quello sopra; a 925 hPa (2.500 ft) contano anche le raffiche al suolo."""
    s = shear_levels(w)
    return {925: np.fmax(shear_class(s[0]), gust_class(gust, mean)), 850: np.fmax(shear_class(s[0]), shear_class(s[1])),
            700: np.fmax(shear_class(s[1]), shear_class(s[2])), 500: shear_class(s[2])}


def turbulence(w, gust, mean):
    """Shear verticale (nodi ogni 1.000 ft) tra 850-700 e 700-500 hPa: 4 / 6 / 9 → 1 / 2 / 3.
    Al suolo, raffiche oltre il vento medio di 15 / 25 / 35 nodi → 1 / 2 / 3. Vale il più alto."""
    shear = []
    for (a, fa), (b, _) in ((w[850], 5), (w[700], 8)), ((w[700], 8), (w[500], 8)):
        shear.append(np.hypot(b[0] - a[0], b[1] - a[1]) / fa)  # spessore dello strato: 5.000 e 8.000 ft
    s = np.fmax(*shear)
    up = np.select([s >= 9, s >= 6, s >= 4], [3, 2, 1], 0)
    d = gust - mean
    low = np.select([d >= 35, d >= 25, d >= 15], [3, 2, 1], 0)
    return np.where(np.isfinite(s), np.maximum(up, low), np.nan)


def derive(src):
    """Dai campi del modello ai campi dell'insieme (stesse dimensioni: ore × righe × colonne)."""
    out = {"z": src["freezing_level_height"] * FT}
    w = {}
    for p in (925, 850, 700, 500):
        k = np.deg2rad(src[f"wind_direction_{p}hPa"]); s = src[f"wind_speed_{p}hPa"] * KN
        w[p] = (-s * np.sin(k), -s * np.cos(k))
    for p, n in CODE.items():
        out["u" + n], out["v" + n] = w[p]
        out["t" + n] = src[f"temperature_{p}hPa"]
    t2, rh2 = src["temperature_2m"], src["relative_humidity_2m"]
    out["d"] = dew_point(t2, rh2)
    out["c"] = ceiling(src["cloud_cover_low"], src["cloud_cover_mid"], t2, out["d"])
    sev = [icing(src[f"temperature_{p}hPa"], src[f"relative_humidity_{p}hPa"]) for p, _ in LEVELS]
    out["i"] = np.fmax.reduce(sev)
    for (p, _), x in zip(LEVELS, sev):
        out["i" + CODE[p]] = x
    low = np.full(sev[0].shape, np.nan, "f4")
    for (p, ft), s in reversed(list(zip(LEVELS, sev))):
        low = np.where(s >= 1, ft, low)
    out["il"] = low
    out["b"] = turbulence(w, src["g"], np.hypot(src["u"], src["v"]))
    for p, x in turbulence_at(w, src["g"], np.hypot(src["u"], src["v"])).items():
        out["b" + CODE[p]] = x
    return out


NAMES = ["freezing_level_height", "temperature_2m", "relative_humidity_2m", "cloud_cover_low", "cloud_cover_mid", "wind_speed_10m", "wind_direction_10m", "wind_gusts_10m",
         *(f"{v}_{p}hPa" for p in (925, 850, 700, 500) for v in ("wind_speed", "wind_direction")),
         *(f"{v}_{p}hPa" for p, _ in LEVELS for v in ("temperature", "relative_humidity"))]


def build(out, times):
    times = times[:SHORT]; S, W, N, E = BOX
    LA, LO = np.round(np.arange(S, N + STEP / 2, STEP), 4), np.round(np.arange(W, E + STEP / 2, STEP), 4)
    # hours() porta il vento a 10 m in u, v e raffiche g (nodi); i venti in quota restano velocità e direzione.
    raw, run = hours(MODEL, NAMES, times, grid=(LA, LO))
    d = derive(raw)
    fs = [(n, q, d[n].astype("f4")) for n, q in FIELDS]
    os.makedirs(f"{out}/volo", exist_ok=True); size = 0

    def put(f, b):
        nonlocal size
        size += len(b); open(f"{out}/volo/{f}.bin", "wb").write(b)
    main = fs[0][2].reshape(len(times), -1); last = max(i for i in range(len(times)) if np.isfinite(main[i]).any())
    parts = [(i, min(i + PART, len(times))) for i in range(0, last + 1, PART)]

    def split(f, fields, la, lo, st):
        for q, (a, z) in enumerate(parts):
            put(f"{f}_{q}", pack([(n, qu, x[a:z]) for n, qu, x in fields], la, lo, st, times[a]))
    split("tutto", [(n, q, a[:, ::2, ::2]) for n, q, a in fs], S, W, .2)
    m = round(2 / STEP); tiles = []
    for i in range(int((N - S) / 2)):
        for j in range(int((E - W) / 2)):
            t = [(n, q, a[:, i * m:(i + 1) * m + 1, j * m:(j + 1) * m + 1]) for n, q, a in fs]
            if not np.isfinite(t[0][2]).any():
                continue
            la, lo = int(S + 2 * i), int(W + 2 * j); split(f"{la}_{lo}", t, la, lo, STEP); tiles.append(f"{la}_{lo}")
    print(f"volo: {len(tiles)} quadrati, {size / 1e6:.1f} MB", flush=True)
    return {"run": run, "runs": {MODEL: run}, "until": int(times[last]), "step": STEP, "fields": [f[0] for f in fs], "tiles": tiles, "src": SRC, "bytes": size}


def main():
    out = sys.argv[1]; nt = int(sys.argv[2]) if len(sys.argv) > 2 else SHORT
    os.makedirs(out, exist_ok=True); now = int(time.time()); t0 = now // 3600 * 3600 - 3600; times = [t0 + 3600 * i for i in range(nt)]
    p = f"{out}/index.json"
    index = json.load(open(p)) if os.path.exists(p) else {"v": 1, "generated": now, "t0": t0, "dt": 3600, "nt": nt, "part": PART, "box": BOX, "tile": 2, "sets": {}}
    if index["t0"] != t0:  # stessa griglia oraria dell'indice dei pacchi
        times = [index["t0"] + 3600 * i for i in range(nt)]
    index["sets"]["volo"] = build(out, times)
    json.dump(index, open(p, "w"), ensure_ascii=False, separators=(",", ":"))


if __name__ == "__main__":
    main()
