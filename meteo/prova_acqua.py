"""Prova di acqua.py sui giorni passati: `python3 prova_acqua.py <cartella> <periodo>` con <periodo>_{l3,l4,fc,cur}.nc.

Si finge di non conoscere i giorni dopo e si confronta con i confini che il satellite ha poi visto davvero (solo pixel osservati,
oltre 2 km dalla costa). AUC: 1 = ordina sempre bene, 0,5 = a caso. Dati passati del modello: analisi, quindi un po' ottimisti.
"""
import sys
import numpy as np, xarray as xr
from scipy.ndimage import distance_transform_edt, map_coordinates
from scipy.stats import rankdata
import acqua as A

def main(folder, s):
    L3, L4, F, C = (xr.open_dataset(f"{folder}/{s}_{w}.nc").load() for w in ("l3", "l4", "fc", "cur"))
    la, lo = L3.latitude.values, L3.longitude.values; top = lambda a: a[:, 0] if a.ndim == 4 else a
    f, u, v = top(F.chl.values), top(C.uo.values), top(C.vo.values); c3, c4 = L3.CHL.values, L4.CHL.values; km = distance_transform_edt(np.isfinite(c4[0])) * 1.1
    fa, fo = F.latitude.values, F.longitude.values; on = lambda a: A.regrid(a, fa, fo, la, lo, fill=True)
    memo = {}; once = lambda k, g: memo[k] if k in memo else memo.setdefault(k, g())
    sat = lambda c, n, t: once((n, t), lambda: A.signal(A.gradient(c[t], la, lo, 2), km, "sat")); mod = lambda t: once(("m", t), lambda: A.signal(on(A.gradient(f[t], fa, fo, 1)), km, "mod"))
    flow = lambda t: once(("u", t), lambda: (np.nan_to_num(on(u[t])) * 86.4 / 1.1, np.nan_to_num(on(v[t])) * 86.4 / 1.13))
    Y0, X0 = np.mgrid[:len(la), :len(lo)].astype("f4"); rng = np.random.default_rng(0)
    def moved(a, t, d):
        Y, X = Y0, X0
        for k in range(d, 0, -1): uu, vv = (map_coordinates(q, [Y, X], order=1, mode="nearest") for q in flow(t + k)); Y, X = Y - vv, X - uu
        return map_coordinates(np.nan_to_num(a), [Y, X], order=1, mode="nearest")
    def auc(x, y): r, p = rankdata(x), y.sum(); return (r[y].sum() - p * (p + 1) / 2) / (p * (len(y) - p))
    for d in (1, 2, 3, 5):
        R = []
        for t in range(4, 20 - d, 3):
            y, a, m = sat(c3, "v", t + d), sat(c4, "s", t), mod(t + d); i = np.flatnonzero((km > 2) & np.isfinite(y) & np.isfinite(a) & np.isfinite(m))
            if len(i) < 5000: continue
            i = rng.choice(i, 5000, False); g = lambda q: q.ravel()[i]; true = g(y) > .5
            if true.sum() < 30: continue
            seen = A.seen_share([c3[t - k] for k in range(5)]); final = g(A.combine(a, m, d, seen)); hit = final > .3
            R.append([auc(g(a), true), auc(g(moved(a, t, d)), true), auc(g(m), true), auc(final, true), true.mean(), true[hit].mean() if hit.any() else np.nan, true[g(a) < .05].mean()])
        if R: r = np.nanmean(R, 0); print(f"{s} +{d}g ({len(R)} prove): foto {r[0]:.2f} · con corrente {r[1]:.2f} · modello {r[2]:.2f} · FINALE {r[3]:.2f} | confine vero: in media {100 * r[4]:.0f}%, dove lo diciamo {100 * r[5]:.0f}%, dove diciamo niente {100 * r[6]:.1f}%", flush=True)

if __name__ == "__main__": main(*sys.argv[1:3])
