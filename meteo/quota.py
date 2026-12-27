"""Insiemi «quota» dei pacchi meteo (FlyBro): i livelli di pressione veri di ogni modello, per lo slider della quota.

Uso: `python3 quota.py <cartella d'uscita> [modelli]` accanto a fonti.py, pacco.py, prepara.py e terreno.npz di sailbro-carte/meteo.
Scrive `<uscita>/q_<modello>/*.bin` e aggiunge `sets.q_<modello>` a `<uscita>/index.json` (che deve esserci).
Scrive anche `<uscita>/terreno/*.bin` (`sets.terreno`): il terreno medio a 0,05° (circa 5 km, campo o in ft), una sola
«ora» che vale sempre; l'app lo usa per il suolo, più fine della griglia dei modelli (le valli restano valli).

Campi per ogni livello p (hPa) che il modello ha, da 1000 a 500 hPa (circa da 300 a 18.000 ft):
  u{p} v{p}  vento, nodi verso cui soffia      t{p}  temperatura, °C
  h{p}       quota vera del livello, ft sul mare (geopotenziale)      r{p}  umidità relativa, %
Al suolo: us vs vento a 10 m, gs raffiche (nodi), ts temperatura e rs umidità a 2 m, o terreno (ft, media della cella;
manca dove il modello non ha dati). L'app interpola tra il suolo e i livelli alla quota scelta e lo dichiara; ghiaccio,
turbolenza e nubi li stima lei dai valori interpolati.
"""
import json, os, sys, time
import numpy as np
from prepara import BOX, KN, PART, SHORT, hours
from pacco import pack

FT = 3.28084
TOP = 500  # hPa: circa 18.000 ft, la quota più alta dello slider
# insieme: (modello Open-Meteo, passo della griglia in gradi, livelli, vento come velocità e direzione)
MODELS = {
    "icon": ("italia_meteo_arpae_icon_2i", .2, [1000, 925, 850, 700, 500], True),
    "arome": ("meteofrance_arome_france0025", .2, [1000, 950, 925, 900, 850, 800, 750, 700, 600, 500], False),
    "arpege": ("meteofrance_arpege_europe", .2, [1000, 950, 925, 900, 850, 800, 750, 700, 600, 500], False),
    "gfs": ("ncep_gfs025", .25, [1000, 950, 925, 900, 850, 800, 750, 700, 600, 500], False),
    "ecmwf": ("ecmwf_ifs025", .25, [1000, 925, 850, 700, 600, 500], False),
}
NAME = {"icon": "ICON-2I", "arome": "AROME 2,5 km", "arpege": "ARPEGE", "gfs": "GFS", "ecmwf": "ECMWF"}
HERE = os.path.dirname(os.path.abspath(__file__))


def names(levels, polar):
    wind = ("wind_speed", "wind_direction") if polar else ("wind_u_component", "wind_v_component")
    sfc = ["wind_speed_10m", "wind_direction_10m"] if polar else ["wind_u_component_10m", "wind_v_component_10m", "wind_u_component_80m", "wind_v_component_80m"]
    return [*sfc, "wind_gusts_10m", "temperature_2m", "relative_humidity_2m", *(() if polar else ("temperature_80m",)),
            *(f"{v}_{p}hPa" for p in levels for v in (*wind, "temperature", "relative_humidity", "geopotential_height"))]


def terrain(LA, LO):
    """Terreno medio (ft) sulle celle della griglia: media delle celle da 0,05° che cadono in ognuna."""
    d = np.load(os.path.join(HERE, "terreno.npz")); f, la, lo = d["ft"].astype("f4"), d["lat"], d["lon"]
    step = float(LA[1] - LA[0]); k = max(1, round(step / float(d["step"])))
    out = np.zeros((len(LA), len(LO)), "f4")
    for a, y in enumerate(LA):
        i = int(round((y - la[0]) / d["step"])); r = f[max(0, i - k // 2):i + k // 2 + 1]
        for b, x in enumerate(LO):
            j = int(round((x - lo[0]) / d["step"])); out[a, b] = r[:, max(0, j - k // 2):j + k // 2 + 1].mean()
    return out


def derive(src, levels, polar, ground):
    """Dai campi del modello ai campi dell'insieme (ore × righe × colonne)."""
    out = {}
    def uv(speed, direction):
        k = np.deg2rad(direction); s = speed * KN
        return -s * np.sin(k), -s * np.cos(k)
    for p in levels:
        if polar: out[f"u{p}"], out[f"v{p}"] = uv(src[f"wind_speed_{p}hPa"], src[f"wind_direction_{p}hPa"])
        else: out[f"u{p}"], out[f"v{p}"] = src[f"wind_u_component_{p}hPa"] * KN, src[f"wind_v_component_{p}hPa"] * KN
        out[f"t{p}"] = src[f"temperature_{p}hPa"]
        out[f"r{p}"] = np.clip(src[f"relative_humidity_{p}hPa"], 0, 100)
        out[f"h{p}"] = src[f"geopotential_height_{p}hPa"] * FT
    # hours() porta già il vento a 10 m in u, v e le raffiche in g (nodi); GFS a 0,25° ha il vento a 80 m e non a 10 m.
    if "u" not in src: src = {**src, "u": src["wind_u_component_80m"] * KN, "v": src["wind_v_component_80m"] * KN}
    out["us"], out["vs"], out["gs"] = src["u"], src["v"], src.get("g", np.full_like(src["u"], np.nan))
    void = np.full_like(src["u"], np.nan)  # GFS a 0,25°: temperatura a 80 m, niente umidità al suolo
    out["ts"] = src["temperature_2m"] if "temperature_2m" in src else src.get("temperature_80m", void)
    out["rs"] = np.clip(src["relative_humidity_2m"], 0, 100) if "relative_humidity_2m" in src else void
    have = np.isfinite(out[f"h{levels[0]}"]) & np.isfinite(out[f"u{levels[0]}"])
    out["o"] = np.where(have, ground[None], np.nan)
    return out


def fields(levels):
    return [("o", 10), ("us", .5), ("vs", .5), ("gs", 1), ("ts", .1), ("rs", 1),
            *((f"{k}{p}", q) for p in levels for k, q in (("u", .5), ("v", .5), ("t", .1), ("h", 10), ("r", 1)))]


def build(out, times, key):
    model, step, levels, polar = MODELS[key]
    times = times[:SHORT]; S, W, N, E = BOX
    LA, LO = np.round(np.arange(S, N + step / 2, step), 4), np.round(np.arange(W, E + step / 2, step), 4)
    raw, run = hours(model, names(levels, polar), times, grid=(LA, LO))
    d = derive(raw, levels, polar, terrain(LA, LO))
    fs = [(n, q, d[n].astype("f4")) for n, q in fields(levels)]
    name = f"q_{key}"; os.makedirs(f"{out}/{name}", exist_ok=True); size = 0

    def put(f, b):
        nonlocal size
        size += len(b); open(f"{out}/{name}/{f}.bin", "wb").write(b)
    main = fs[0][2].reshape(len(times), -1); ok = [i for i in range(len(times)) if np.isfinite(main[i]).any()]
    if not ok: raise RuntimeError(f"{key}: nessun dato")
    last = max(ok); parts = [(i, min(i + PART, len(times))) for i in range(0, last + 1, PART)]

    def split(f, fl, la, lo, st):
        for q, (a, z) in enumerate(parts):
            put(f"{f}_{q}", pack([(n, qu, x[a:z]) for n, qu, x in fl], la, lo, st, times[a]))
    split("tutto", [(n, q, a[:, ::2, ::2]) for n, q, a in fs], S, W, round(step * 2, 4))
    m = round(2 / step); tiles = []
    for i in range(int((N - S) / 2)):
        for j in range(int((E - W) / 2)):
            t = [(n, q, a[:, i * m:(i + 1) * m + 1, j * m:(j + 1) * m + 1]) for n, q, a in fs]
            if not np.isfinite(t[0][2]).any():
                continue
            la, lo = int(S + 2 * i), int(W + 2 * j); split(f"{la}_{lo}", t, la, lo, step); tiles.append(f"{la}_{lo}")
    print(f"{name}: {len(levels)} livelli, {len(tiles)} quadrati, {size / 1e6:.1f} MB", flush=True)
    return {"run": run, "runs": {model: run}, "until": int(times[last]), "step": step, "fields": [f[0] for f in fs], "tiles": tiles,
            "src": f"{NAME[key]}, livelli di pressione da 1000 a {TOP} hPa; terreno AWS Terrain Tiles", "bytes": size}


def ground(out, until):
    """Insieme statico del terreno: quadrati da 2° a 0,05° e l'insieme d'Italia a 0,1°."""
    d = np.load(os.path.join(HERE, "terreno.npz")); f = d["ft"].astype("f4")[None]; S, W, N, E = BOX; st = float(d["step"])
    os.makedirs(f"{out}/terreno", exist_ok=True); size = 0; tiles = []; FOREVER = 2_000_000_000
    def put(n, b):
        nonlocal size
        size += len(b); open(f"{out}/terreno/{n}_0.bin", "wb").write(b)
    put("tutto", pack([("o", 10, f[:, ::2, ::2])], S, W, st * 2, 0, FOREVER))
    m = round(2 / st)
    for i in range(int((N - S) / 2)):
        for j in range(int((E - W) / 2)):
            la, lo = int(S + 2 * i), int(W + 2 * j); put(f"{la}_{lo}", pack([("o", 10, f[:, i * m:(i + 1) * m + 1, j * m:(j + 1) * m + 1])], la, lo, st, 0, FOREVER)); tiles.append(f"{la}_{lo}")
    return {"run": "", "runs": {}, "until": int(until), "step": st, "fields": ["o"], "tiles": tiles, "src": "AWS Terrain Tiles (media a 0,05°)", "bytes": size}


def main():
    out = sys.argv[1]; keys = sys.argv[2].split(",") if len(sys.argv) > 2 else list(MODELS)
    p = f"{out}/index.json"; index = json.load(open(p))
    times = [index["t0"] + index["dt"] * i for i in range(index["nt"])]
    bad = 0
    for k in keys:
        t = time.time()
        try: index["sets"][f"q_{k}"] = build(out, times, k)
        except Exception as e: bad += 1; print(f"q_{k}: {type(e).__name__} {str(e)[:200]}", flush=True)
        print(f"  {time.time() - t:.0f} s", flush=True)
    index["sets"]["terreno"] = ground(out, max([times[0], *(s["until"] for k, s in index["sets"].items() if k.startswith("q_"))]))
    json.dump(index, open(p, "w"), ensure_ascii=False, separators=(",", ":"))
    if bad == len(keys): sys.exit(1)


if __name__ == "__main__":
    main()
