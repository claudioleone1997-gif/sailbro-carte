"""Quale modello del vento sbaglia meno, zona per zona: `python3 voti.py <pacchi> <voti precedenti o -> `.

A ogni corsa si tiene da parte il vento previsto da ogni modello sulle stazioni (aeroporti, quasi tutti sulla costa); alle
corse dopo lo si confronta col vento misurato (METAR). Solo previsioni fatte PRIMA della misura. Memoria: 5 giorni.
Risultato voti.json: per stazione numero di confronti ed errore medio del vettore vento in nodi per modello. Se le misure
non arrivano, restano i voti di prima; l'app usa un voto solo con almeno 12 confronti per modello.
"""
import json, os, sys, time, urllib.request
import numpy as np
from pacco import unpack

MODELS = ("icon", "arome", "ecmwf", "arpege", "gfs"); KEEP = 5 * 86400
IDS = ("LIMJ LIMG LIMP LIPY LIPE LIPR LIPK LIPC LIPZ LIPQ LIPH LIRQ LIRP LIRJ LIRS LIRF LIRE LIRN LIRI LIRH LIBD LIBR LIBP LIBC LIBN LIBG LIBV LIBA "
       "LICA LICR LICT LICJ LICC LICZ LICG LICD LICB LIEO LIEE LIEA LFKJ LFKB LFKC LFKF LFMN LFTH LMML LDPL LDRI LDZD LDSP LDDU LJPZ LFMD").split()

def tile(d, m, part, la, lo, cache={}):
    k = f"{int((la - 35) // 2 * 2 + 35)}_{int((lo - 6) // 2 * 2 + 6)}_{part}"
    if (m, k) not in cache:
        p = f"{d}/{m}/{k}.bin"; cache[m, k] = unpack(open(p, "rb").read()) if os.path.exists(p) else None
    return cache[m, k]

def forecast(d, st, now):
    """{stazione: {modello: {ora: [u, v]}}} per le 24 ore che vengono."""
    out = {}
    for s, (la, lo) in st.items():
        for m in MODELS:
            t = tile(d, m, 0, la, lo)
            if not t: continue
            h, o = t; i, j = round((la - h["lat"]) / h["step"]), round((lo - h["lon"]) / h["step"])
            for n in range(h["nt"]):
                e = h["t0"] + n * h["dt"]; u, v = o["u"][n, i, j], o["v"][n, i, j]
                if e > now and np.isfinite(u) and np.isfinite(v): out.setdefault(s, {}).setdefault(m, {})[str(e)] = [round(float(u), 1), round(float(v), 1)]
    return out

def observations(hours=8):
    r = urllib.request.Request("https://aviationweather.gov/api/data/metar?format=json&hours=%d&ids=%s" % (hours, ",".join(IDS)), headers={"User-Agent": "carta-meteo"})
    return parse(json.loads(urllib.request.urlopen(r, timeout=40).read()))

def parse(rows):
    """METAR → [stazione, lat, lon, ora intera, u, v]; direzione variabile accettata solo con vento debole (vettore nullo)."""
    out = []
    for r in rows:
        try:
            t, k, d = int(r["obsTime"]), float(r["wspd"]), r.get("wdir"); e = round(t / 3600) * 3600
            if abs(t - e) > 900: continue
            if d == "VRB" or d is None:
                if k > 4: continue
                u = v = 0.
            else: a = np.deg2rad(float(d)); u, v = -k * np.sin(a), -k * np.cos(a)
            out.append((r["icaoId"], float(r["lat"]), float(r["lon"]), e, float(u), float(v)))
        except (KeyError, TypeError, ValueError): pass
    return out

def update(old, obs, now):
    """Confronta le misure con le previsioni tenute da parte; ogni ora di ogni stazione si conta una volta sola."""
    st, fc, err = old.get("stations", {}), old.get("forecast", {}), old.get("errors", {})
    for s, la, lo, e, u, v in obs:
        st[s] = [round(la, 3), round(lo, 3)]
        got = {m: p[str(e)] for m, p in fc.get(s, {}).items() if str(e) in p}
        if len(got) < len(MODELS): # confronto alla pari: solo ore in cui ci sono tutti quelli che coprono la zona
            if set(got) != set(fc.get(s, {})) or not got: continue
        err.setdefault(s, {})[str(e)] = {m: round(float(np.hypot(p[0] - u, p[1] - v)), 1) for m, p in got.items()}
    err = {s: x for s, h in err.items() if (x := {e: v for e, v in h.items() if now - int(e) < KEEP})}
    return st, fc, err

def main():
    d, prev = sys.argv[1], sys.argv[2]; now = int(time.time()); old = {}
    try: old = json.load(open(prev))
    except Exception: pass
    try: obs = observations()
    except Exception as e: print("misure non disponibili:", type(e).__name__, str(e)[:120]); obs = []
    st, fc, err = update(old, obs, now)
    new = forecast(d, st, now)
    for s in new:  # l'ora già prevista si aggiorna con la corsa più recente, finché è nel futuro
        for m in new[s]: fc.setdefault(s, {}).setdefault(m, {}).update(new[s][m])
    fc = {s: {m: {e: v for e, v in p.items() if int(e) > now - 12 * 3600} for m, p in q.items()} for s, q in fc.items()}
    score = {}
    for s, h in err.items():
        c = {m: [x[m] for x in h.values() if m in x] for m in MODELS}
        score[s] = {"lat": st[s][0], "lon": st[s][1], **{m: [len(x), round(sum(x) / len(x), 1)] for m, x in c.items() if x}}
    json.dump({"stations": st, "forecast": fc, "errors": err}, open(f"{d}/storia.json", "w"), separators=(",", ":"))
    json.dump({"v": 1, "generated": now, "days": 5, "stations": score}, open(f"{d}/voti.json", "w"), separators=(",", ":"))
    print(f"voti: {len(obs)} misure, {len(score)} stazioni con confronti")
if __name__ == "__main__": main()
