"""Prepara i pacchi meteo dell'Italia: `python3 prepara.py <cartella d'uscita> [ore] [insiemi]`.

Insiemi: icon (vento ICON-2I ~2 km), arome (vento AROME HD ~1,3 km), aria e mare; ecmwf, arpege e gfs portano vento e aria
insieme, a 0,1°, fino a 6 giorni. Per ognuno un file d'insieme a 0,25° e
quadrati di 2°×2° (vento a 0,025°, altri a 0,1°),
divisi in parti da 27 ore (tante quante ne copre il modello) (`<lat>_<lon>_<parte>.bin`): il telefono scarica solo il giorno che si guarda. index.json dice corsa, ore, fonte e copertura. Ogni insieme è
indipendente: se una fonte non risponde gli altri escono lo stesso, e quello mancante non compare nell'indice.
"""
import json, os, sys, time
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
import numpy as np
from fonti import epoch, latest, read, sample
from pacco import pack

BOX = (35.0, 6.0, 47.0, 20.0)  # sud, ovest, nord, est: quadrati di 2 gradi
KN = 1.943844
PART = 27  # ore per parte
LONG = 145; SHORT = 79  # ore: modelli europei e mondiali; modelli ad alta risoluzione
LAND_ATTR = {"ecmwf": "ECMWF IFS (CC BY 4.0)", "arpege": "Météo-France ARPEGE Europa", "gfs": "NOAA GFS", "icon": "ItaliaMeteo-ARPAE ICON-2I", "arome": "Météo-France AROME HD", "aria": "ItaliaMeteo-ARPAE ICON-2I; visibilità Met Office UK (CC BY-SA 4.0)", "mare": "DWD EWAM, poi Météo-France MFWAM; Mercator Ocean / Copernicus Marine"}

def hours(model, names, times, box=BOX, grid=None, need=.6):
    """Serie oraria dei campi sulla griglia: {nome: (nt, ny, nx)}, corsa. Tra due scadenze lontane al più 6 ore si interpola."""
    d = latest(model); LA, LO = grid; vt = {epoch(t): t for t in d["valid_times"]}
    ks = sorted(k for k in vt if times[0] - 6 * 3600 <= k <= times[-1] + 6 * 3600)
    ks = [k for k in ks if times[0] <= k <= times[-1] or not (times[0] in vt and times[-1] in vt)]
    def one(k):
        try:
            o, la, lo, n = read(model, d, vt[k], names, box)
            return k, {v: sample(a, la, lo, LA, LO) for v, a in prep(o).items()}, n
        except Exception as e:
            print(f"  {model} {vt[k]}: {type(e).__name__} {str(e)[:120]}", flush=True); return k, None, 0
    with ThreadPoolExecutor(12) as ex: got = [r for r in ex.map(one, ks) if r[1]]
    if len(got) < need * len(ks) or not got: raise RuntimeError(f"{model}: {len(got)} ore su {len(ks)}")
    # Pioggia: somma dall'uscita precedente. Dove il modello esce ogni 3 ore si divide, e vale per ognuna delle ore.
    step = {k: max(1, (k - max((x for x in vt if x < k), default=k - 3600)) / 3600) for k in vt}
    for k, f, _ in got:
        if "precipitation" in f: f["precipitation"] = f["precipitation"] / step[k]
    K = np.array([g[0] for g in got]); out = {}; void = np.full((len(LA), len(LO)), np.nan, "f4")
    for v in dict.fromkeys(v for g in got for v in g[1]):
        A = np.stack([g[1].get(v, void) for g in got]); r = np.full((len(times), *A.shape[1:]), np.nan, "f4")
        for i, t in enumerate(times):
            j = int(np.searchsorted(K, t))
            if j < len(K) and K[j] == t: r[i] = A[j]
            elif 0 < j < len(K) and v == "precipitation" and K[j] - t < step[K[j]] * 3600: r[i] = A[j]
            elif 0 < j < len(K) and K[j] - K[j - 1] <= 6 * 3600: w = (t - K[j - 1]) / (K[j] - K[j - 1]); r[i] = A[j - 1] * (1 - w) + A[j] * w
        out[v] = r
    print(f"  {model} corsa {d['reference_time']} · {len(got)} scadenze · {sum(g[2] for g in got) / 1e6:.0f} MB", flush=True)
    return out, d["reference_time"]

def prep(o):
    """Direzioni in componenti (si interpolano senza salti a nord), vento in nodi verso cui soffia."""
    r = {}
    for n, a in o.items():
        if n in ("wind_speed_10m", "wave_period", "swell_wave_period") : 
            if n != "wind_speed_10m": r[n] = a
        elif n == "wind_direction_10m":
            k, s = np.deg2rad(a), o["wind_speed_10m"] * KN; r["u"], r["v"] = -s * np.sin(k), -s * np.cos(k)
        elif n == "wind_u_component_10m": r["u"] = a * KN
        elif n == "wind_v_component_10m": r["v"] = a * KN
        elif n == "wind_gusts_10m": r["g"] = a * KN
        elif n in ("wave_direction", "swell_wave_direction"):
            p = "s" if n[0] == "s" else "w"; r[p + "x"], r[p + "y"] = np.sin(np.deg2rad(a)), np.cos(np.deg2rad(a))
        elif n == "pressure_msl": r[n] = a / 100 if np.nanmax(a) > 2000 else a  # ECMWF la dà in pascal
        elif n in ("ocean_u_current", "ocean_v_current"): r["c" + n[6]] = a * KN
        else: r[n] = a
    return r

WIND = [("u", .5), ("v", .5), ("g", 1)]
AIR = [("p", .2), ("r", .1), ("n", 2), ("e", 50), ("f", 1), ("t", .2), ("k", .5)]
NAME = {"pressure_msl": "p", "precipitation": "r", "cloud_cover": "n", "cape": "e", "temperature_2m": "t", "visibility": "k"}
UV = ["wind_u_component_10m", "wind_v_component_10m"]
WAVES = ["wave_height", "wave_period", "wave_direction", "swell_wave_height", "swell_wave_period", "swell_wave_direction"]
WNAME = {"wave_height": "h", "wave_period": "wp", "swell_wave_height": "s", "swell_wave_period": "sp"}
SETS = {
    "icon": (.025, WIND, [("italia_meteo_arpae_icon_2i", ["wind_speed_10m", "wind_direction_10m", "wind_gusts_10m"], {})]),
    "arome": (.025, WIND, [("meteofrance_arome_france_hd", ["wind_u_component_10m", "wind_v_component_10m", "wind_gusts_10m"], {})]),
    "ecmwf": (.1, WIND + AIR, [("ecmwf_ifs", UV + ["wind_gusts_10m", *NAME], NAME)]),
    "arpege": (.1, WIND + AIR, [("meteofrance_arpege_europe", UV + ["wind_gusts_10m", *(n for n in NAME if n != "visibility")], NAME)]),
    "gfs": (.1, WIND + AIR, [("ncep_gfs013", UV + ["precipitation", "cloud_cover", "temperature_2m"], NAME), ("ncep_gfs025", ["wind_gusts_10m", "pressure_msl", "cape", "visibility"], NAME)]),
    "aria": (.1, AIR, [
        ("italia_meteo_arpae_icon_2i", ["pressure_msl", "precipitation", "cloud_cover", "cape", "lightning_potential", "temperature_2m"],
         {"pressure_msl": "p", "precipitation": "r", "cloud_cover": "n", "cape": "e", "lightning_potential": "f", "temperature_2m": "t"}),
        ("ukmo_global_deterministic_10km", ["visibility"], {"visibility": "k"})]),
    "mare": (.1, [("h", .05), ("wp", .2), ("wx", .05), ("wy", .05), ("s", .05), ("sp", .2), ("sx", .05), ("sy", .05), ("cu", .05), ("cv", .05), ("a", .1)], [
        ("dwd_ewam", WAVES, WNAME), ("meteofrance_wave", WAVES, WNAME),  # il secondo solo dopo l'ultima ora del primo
        ("meteofrance_currents", ["ocean_u_current", "ocean_v_current"], {}), ("meteofrance_sea_surface_temperature", ["sea_surface_temperature"], {"sea_surface_temperature": "a"})]),
}
NEED = {"ecmwf": {"u", "v"}, "arpege": {"u", "v"}, "gfs": {"u", "v"}, "icon": {"u", "v"}, "arome": {"u", "v"}, "aria": {"r", "p"}, "mare": {"h"}}

def build(name, out, times):
    step, fields, src = SETS[name]; S, W, N, E = BOX; times = times[:LONG if name in ("mare", "ecmwf", "arpege", "gfs") else SHORT]
    LA, LO = np.round(np.arange(S, N + step / 2, step), 4), np.round(np.arange(W, E + step / 2, step), 4)
    data, runs, then = {}, {}, None
    for model, names, ren in src:
        try: d, run = hours(model, names, times, grid=(LA, LO))
        except Exception as e: print(f"  {name}: {model} non disponibile: {str(e)[:160]}", flush=True); continue
        for k, a in d.items():
            q = ren.get(k, k); a = a / 1000 if q == "k" else a
            if q in data:  # fonte di continuazione: non tocca le ore della prima
                ok = np.isfinite(data[q]).reshape(len(times), -1).any(1); end = int(np.flatnonzero(ok)[-1]) + 1 if ok.any() else 0
                data[q][end:] = a[end:]
                if q == fields[0][0] and end < len(times): then = int(times[end])
            else: data[q] = a
        runs[model] = run
    if not NEED[name] <= data.keys(): raise RuntimeError(f"{name}: mancano i campi principali")
    fs = [(n, q, data[n]) for n, q in fields if n in data]; os.makedirs(f"{out}/{name}", exist_ok=True); size = 0
    def put(f, b):
        nonlocal size
        size += len(b); open(f"{out}/{name}/{f}.bin", "wb").write(b)
    k = round(.25 / step) if step < .25 and round(.25 / step) * step == .25 else None
    if k: ov = [(n, q, a[:, ::k, ::k]) for n, q, a in fs]
    else:  # 0,1° non divide 0,25°: insieme a 0,2°
        ov = [(n, q, a[:, ::2, ::2]) for n, q, a in fs]
    main = fs[0][2].reshape(len(times), -1); last = max(i for i in range(len(times)) if np.isfinite(main[i]).any())
    parts = [(i, min(i + PART, len(times))) for i in range(0, last + 1, PART)]
    def split(f, fields, la, lo, st):
        for q, (a, z) in enumerate(parts): put(f"{f}_{q}", pack([(n, qu, x[a:z]) for n, qu, x in fields], la, lo, st, times[a]))
    split("tutto", ov, S, W, .25 if k else .2)
    m = round(2 / step); tiles = []
    for i in range(int((N - S) / 2)):
        for j in range(int((E - W) / 2)):
            t = [(n, q, a[:, i * m:(i + 1) * m + 1, j * m:(j + 1) * m + 1]) for n, q, a in fs]
            if not np.isfinite(t[0][2]).any(): continue
            la, lo = int(S + 2 * i), int(W + 2 * j); split(f"{la}_{lo}", t, la, lo, step); tiles.append(f"{la}_{lo}")
    print(f"{name}: {len(tiles)} quadrati, {size / 1e6:.1f} MB", flush=True)
    return {"run": runs[src[0][0]], "runs": runs, "until": int(times[last]), "step": step, "fields": [f[0] for f in fs], "tiles": tiles, "src": LAND_ATTR[name], "bytes": size, **({"then": then} if then else {})}

def main():
    out = sys.argv[1]; nt = int(sys.argv[2]) if len(sys.argv) > 2 else LONG; only = sys.argv[3].split(",") if len(sys.argv) > 3 else list(SETS)
    os.makedirs(out, exist_ok=True); now = int(time.time()); t0 = now // 3600 * 3600 - 3600; times = [t0 + 3600 * i for i in range(nt)]; sets = {}
    with ProcessPoolExecutor(4) as ex:
        jobs = {n: ex.submit(build, n, out, times) for n in only}
        for n, j in jobs.items():
            try: sets[n] = j.result()
            except Exception as e: print(f"{n}: saltato ({str(e)[:200]})", flush=True)
    if not ({"icon", "arome"} & sets.keys()) and not os.environ.get("SOLO_PROVA"): sys.exit("nessun vento: non pubblico")
    json.dump({"v": 1, "generated": now, "t0": t0, "dt": 3600, "nt": nt, "part": PART, "box": BOX, "tile": 2, "sets": sets}, open(f"{out}/index.json", "w"), ensure_ascii=False, separators=(",", ":"))
if __name__ == "__main__": main()
