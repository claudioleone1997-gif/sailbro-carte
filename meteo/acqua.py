"""Confini d'acqua dalla clorofilla (Copernicus Marine), per il voto Pesca di SailBro: `python3 acqua.py <cartella d'uscita>`.

Conta soprattutto dove la clorofilla CAMBIA di colpo (campo «c»); quanta ce n'è (campo «q») dà un aiuto piccolo. È l'ordine
d'importanza degli studi del JRC sul tonno rosso nel Mediterraneo (Druon e altri, MEPS 439, 2011). Per ogni giorno, da oggi a fra 5 giorni, un valore 0–1 ogni 0,01°:
- fronte visto dal satellite (1 km, buchi delle nuvole riempiti da Copernicus), confrontato con quanto è normale a quella
  distanza dalla costa (SOGLIE, 60 giorni di luglio, ottobre e dicembre 2026);
- meno peso col passare dei giorni (ETA) e dove negli ultimi giorni c'erano nuvole (visto);
- la previsione del modello fa da controprova: se non vede il confine il valore cala;
- solo dove c'è la carta SailBro: fuori non si calcola e non si pubblica;
- zero entro 0,5 miglia dalla costa, pieno da 1 miglio; prudenza alle foci dei grandi fiumi.
Spostare il fronte con la corrente è stato provato sugli stessi 60 giorni e PEGGIORA il risultato (prova_acqua.py): non si fa.
Credenziali solo dall'ambiente: COPERNICUSMARINE_SERVICE_USERNAME e _PASSWORD. Formato dei quadrati: pacco.py, un passo al giorno.
"""
import datetime as dt, json, os, sys, tempfile, time
import numpy as np
from scipy.ndimage import distance_transform_edt, gaussian_filter, map_coordinates, maximum_filter
from pacco import pack

BOX = (35.0, 6.0, 46.0, 19.5); STEP = .01; DAY = 86400; AHEAD = 6
L4 = "cmems_obs-oc_med_bgc-plankton_nrt_l4-gapfree-multi-1km_P1D"; L3 = "cmems_obs-oc_med_bgc-plankton_nrt_l3-multi-1km_P1D"; FC = "cmems_mod_med_bgc-pft_anfc_4.2km_P1D-m"
SOURCE = "Generated using E.U. Copernicus Marine Service Information; https://doi.org/10.48670/moi-00297, https://doi.org/10.48670/moi-00298, https://doi.org/10.48670/mds-00358"
MAX_AGE = 4  # giorni: con una foto più vecchia non si pubblica
# distanza dalla costa (km) → salto normale e salto netto (log10 della clorofilla per km), satellite e modello
SOGLIE = {"km": (1, 3.5, 7.5, 15, 30, 60),
          "sat": ((.042, .045, .038, .0215, .012, .010), (.067, .070, .070, .049, .025, .022)),
          "mod": ((.0125, .0125, .0125, .0124, .0092, .007), (.024, .024, .024, .0245, .020, .017))}
ETA = (1, .95, .8, .65, .5, .4, .3, .2, .1, 0)  # peso della foto per giorni d'età
SEEN = (1, .8, .6, .45, .3)  # quanto vale un pixel visto N giorni prima della foto
FOCI = {"Po": (44.95, 12.55, 40), "Adige": (45.15, 12.33, 12), "Tevere": (41.74, 12.23, 18), "Arno": (43.68, 10.27, 12), "Volturno": (41.02, 13.92, 10), "Rodano": (43.33, 4.84, 50)}
clamp = lambda a: np.clip(a, 0, 1)

def gradient(chl, lat, lon, sigma):
    """Salto di log10(clorofilla) per km, su una mappa appena lisciata; vale dove il dato c'è."""
    a = np.log10(np.maximum(chl, .01)); ok = np.isfinite(a); w = gaussian_filter(ok.astype("f4"), sigma)
    b = np.where(ok & (w > .5), gaussian_filter(np.where(ok, a, 0).astype("f4"), sigma) / np.maximum(w, 1e-3), np.nan)
    gy, gx = np.gradient(b)
    return np.hypot(gy / (111.2 * abs(lat[1] - lat[0])), gx / (111.3 * np.cos(np.deg2rad(lat))[:, None] * abs(lon[1] - lon[0])))

def signal(g, km, which):
    k = SOGLIE["km"]; lo, hi = np.interp(km, k, SOGLIE[which][0]), np.interp(km, k, SOGLIE[which][1])
    return clamp((g - lo) / (hi - lo))

def richness(chl, km):
    """0–1: quanto è più ricca del normale di QUEL giorno a quella distanza dalla costa (mediana → 0, 85 per cento → 1), così
    la stagione non conta. Oltre 2 mg/m³ è di solito acqua torbida di foce o di porto: scende, a 5 è zero."""
    a = np.log10(np.maximum(chl, .01)); ok = np.isfinite(a) & np.isfinite(km); K, lo, hi = [], [], []
    for x, z in ((0, 5), (5, 15), (15, 40), (40, 80), (80, 999)):
        v = a[ok & (km > x) & (km <= z)]
        if len(v) > 500: K.append((x + min(z, 160)) / 2); q = np.percentile(v, (50, 85)); lo.append(q[0]); hi.append(max(q[1], q[0] + .1))
    if not K: return np.full(a.shape, np.nan, "f4")
    return clamp((a - np.interp(km, K, lo)) / (np.interp(km, K, hi) - np.interp(km, K, lo))) * clamp((np.log10(5) - a) / (np.log10(5) - np.log10(2)))

def regrid(a, lat, lon, LA, LO, fill=False):
    """Bilineare sulle celle valide; `fill` allunga il modello (4 km) fino a riva."""
    ok = np.isfinite(a)
    if fill and ok.any():
        d, (i, j) = distance_transform_edt(~ok, return_indices=True); a = np.where(d <= 3, a[i, j], np.nan); ok = np.isfinite(a)
    Y, X = np.meshgrid((LA - lat[0]) / (lat[1] - lat[0]), (LO - lon[0]) / (lon[1] - lon[0]), indexing="ij")
    f = lambda q: map_coordinates(q.astype("f4"), [Y, X], order=1, mode="constant", cval=0)
    w = f(ok); return np.where(w > .5, f(np.where(ok, a, 0)) / np.maximum(w, 1e-3), np.nan)

def combine(sat, model, age, seen):
    """Foto per il peso dell'età e delle nuvole; il modello (None = manca) può solo confermare o togliere."""
    p = .2 + .05 * min(age, 6); c = ETA[min(age, len(ETA) - 1)] * (.5 + .5 * seen) * sat
    return c if model is None else c * (1 - p + p * np.where(np.isfinite(model), model, .5) ** .5)

def seen_share(l3, shape_km=3):
    """Quanto è stato visto davvero lì attorno negli ultimi giorni: l3 dal giorno della foto all'indietro."""
    best = np.zeros(l3[0].shape, "f4")
    for a, w in zip(l3, SEEN): best = np.maximum(best, w * np.isfinite(a))
    return clamp(gaussian_filter(best, shape_km) / np.maximum(gaussian_filter(np.isfinite(l3[-1]) * 0 + 1., shape_km), 1e-3))

def coast(LA, LO, sat_sea):
    """Peso vicino a riva (0 entro 0,5 miglia, 1 da un miglio) e distanza in km per le soglie. Dove la carta manca, maschera del satellite."""
    z = np.load(os.path.join(os.path.dirname(os.path.abspath(__file__)), "costa.npz")); far = distance_transform_edt(sat_sea, sampling=(STEP * 111.2, STEP * 84)).astype("f4")
    near = np.where(z["noto"], z["km10"] / 10, far)
    return clamp((near - .926) / .926), np.where(far > 2.5, far, near), z["noto"]

def rivers(LA, LO):
    f = np.ones((len(LA), len(LO)), "f4")
    for la, lo, r in FOCI.values():
        d = np.hypot((LA[:, None] - la) * 111.2, (LO[None] - lo) * 111.3 * np.cos(np.deg2rad(la))); f = np.minimum(f, .4 + .6 * clamp((d - r / 2) / (r / 2)))
    return f

def assemble(l4, l3, fc, seen_day, days):
    """(chl, lat, lon) della foto, lista di foto osservate dal giorno `seen_day` all'indietro, {giorno: (chl, lat, lon)} del modello → (nt, ny, nx)."""
    S, W, N, E = BOX; LA, LO = S + STEP / 2 + STEP * np.arange(round((N - S) / STEP)), W + STEP / 2 + STEP * np.arange(round((E - W) / STEP))
    c, la, lo = l4; on = lambda a, **k: regrid(a, la, lo, LA, LO, **k); sea = on(np.isfinite(c).astype("f4")) > .5; edge, km, chart = coast(LA, LO, sea)
    sat = signal(on(gradient(c, la, lo, 2)), km, "sat"); seen = np.nan_to_num(on(seen_share(l3))); keep = edge * rivers(LA, LO); out = []; rich = richness(np.where(chart, on(c), np.nan), km)
    # Un confine tra due acque povere vale meno: conta la più ricca entro ~5 km.
    near = maximum_filter(np.nan_to_num(rich), 9); sat = sat * (.7 + .3 * near)
    for d in days:
        m = None
        if d in fc: f, fa, fo = fc[d]; m = signal(regrid(gradient(f, fa, fo, 1), fa, fo, LA, LO, fill=True), km, "mod")
        out.append(np.where(chart & sea & np.isfinite(sat), combine(sat, m, d - seen_day, seen) * keep, np.nan))
    q = [np.where(chart & sea & np.isfinite(rich), ETA[min(d - seen_day, len(ETA) - 1)] * (.5 + .5 * seen) * rich * keep, np.nan) for d in days]
    return LA, LO, np.stack(out).astype("f4"), np.stack(q).astype("f4")

def write(out, LA, LO, A, Q, day0, seen_day, model):
    """Quadrati di 2 gradi col bordo in comune; quelli senza alcun confine non si scrivono: nell'indice restano come «piatti»."""
    os.makedirs(out, exist_ok=True); m = round(2 / STEP); tiles, flat, size = [], [], 0
    for i in range(0, len(LA) - 1, m):
        for j in range(0, len(LO) - 1, m):
            a = A[:, i:i + m + 1, j:j + m + 1]; name = f"{round(LA[i] - STEP / 2)}_{round(LO[j] - STEP / 2)}"
            if not np.isfinite(a).any(): continue
            q = Q[:, i:i + m + 1, j:j + m + 1]
            if max(np.nanmax(a), np.nanmax(np.nan_to_num(q))) < .05: flat.append(name); continue
            b = pack([("c", .05, a), ("q", .2, q)], round(float(LA[i]), 4), round(float(LO[j]), 4), STEP, day0 * DAY, DAY); open(f"{out}/{name}.bin", "wb").write(b); size += len(b); tiles.append(name)
    json.dump({"v": 1, "generated": int(time.time()), "seen": seen_day * DAY, "t0": day0 * DAY, "nt": len(A), "model": model, "box": BOX, "tile": 2, "tiles": tiles, "flat": flat, "src": SOURCE, "bytes": size}, open(f"{out}/index.json", "w"), separators=(",", ":"))
    return size, len(tiles)

def download(folder, today):
    import copernicusmarine as cm, xarray as xr
    iso = lambda d: (dt.date(1970, 1, 1) + dt.timedelta(days=d)).isoformat()
    def get(ds, name, a, z, **k):
        for n in range(3):
            try:
                cm.subset(dataset_id=ds, variables=["CHL" if name != "fc" else "chl"], output_filename=f"{name}.nc", output_directory=folder, overwrite=True, disable_progress_bar=True, start_datetime=iso(a), end_datetime=iso(z),
                          minimum_latitude=BOX[0] - .1, maximum_latitude=BOX[2], minimum_longitude=BOX[1] - .1, maximum_longitude=BOX[3] + .1, **k)
                break
            except Exception as e:
                print(f"  {name}: {type(e).__name__} {str(e)[:160]}", flush=True)
                if n == 2: raise
                time.sleep(15 * (n + 1))
        return xr.open_dataset(f"{folder}/{name}.nc")
    days = lambda d: [int(v) for v in d.time.values.astype("datetime64[D]").astype(int)]
    l3 = get(L3, "l3", today - 9, today); d3 = days(l3); ok = [d for d in d3 if np.isfinite(l3.CHL.values[d3.index(d)]).mean() > .002]
    l4 = get(L4, "l4", today - 9, today); d4 = days(l4); seen = max(d for d in d4 if np.isfinite(l4.CHL.values[d4.index(d)]).mean() > .3)
    grid = lambda ds: (ds.latitude.values, ds.longitude.values); void = np.full(l3.CHL.shape[1:], np.nan, "f4")
    try:
        f = get(FC, "fc", today, today + AHEAD - 1, minimum_depth=0, maximum_depth=2); v = f.chl.values; v = v[:, 0] if v.ndim == 4 else v; fc = {d: (v[i], *grid(f)) for i, d in enumerate(days(f))}
    except Exception as e: print(f"previsione non disponibile: {str(e)[:160]}"); fc = {}
    return (l4.CHL.values[d4.index(seen)], *grid(l4)), [l3.CHL.values[d3.index(seen - k)] if seen - k in ok else void for k in range(len(SEEN))], fc, seen

def main():
    today = int(time.time() // DAY)
    with tempfile.TemporaryDirectory() as tmp: l4, l3, fc, seen = download(tmp, today)
    if today - seen > MAX_AGE: sys.exit(f"ultima foto di {today - seen} giorni fa: non pubblico")
    LA, LO, A, Q = assemble(l4, l3, fc, seen, range(today, today + AHEAD)); size, n = write(sys.argv[1], LA, LO, A, Q, today, seen, sorted(d * DAY for d in fc))
    print(f"foto di {today - seen} giorni fa · {n} quadrati, {size / 1e6:.2f} MB · mare col confine oggi: {100 * np.nanmean(A[0] > .3):.1f}%")
if __name__ == "__main__": main()
