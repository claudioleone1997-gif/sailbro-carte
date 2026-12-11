#!/usr/bin/env python3
"""Maree per SailBro: costanti armoniche dei mareografi italiani (IOC Sea Level Station Monitoring Facility).

Per ogni stazione: un anno di misure (richieste di 30 giorni), media oraria, analisi armonica (UTide).
Per ogni anno richiesto si salvano ampiezza e fase "effettive" (correzioni nodali già comprese), così
l'app calcola la marea offline con una semplice somma di coseni:
    h(t) = Σ A·cos(ω·(t − epoca) − φ)     t, epoca in ore UTC, ω in gradi/ora, h in metri rispetto al livello medio.
Verifica: un mese tenuto fuori dall'analisi (RMSE tra previsione e misura oraria).
Uso: tides.py <out.json> [--years 2026 2027]
"""
import json, math, sys, time, datetime as dt, urllib.request
import numpy as np
from concurrent.futures import ThreadPoolExecutor
import utide

API = "https://www.ioc-sealevelmonitoring.org/service.php"
# Nomi IOC → nomi italiani; "tara1" doppione di Taranto (TA18).
NAMES = {"Venice": "Venezia", "Porto empedocle": "Porto Empedocle", "Marina Di Campo": "Marina di Campo",
         "S.Benedetto Del Tronto": "San Benedetto del Tronto", "Ginostra (Isola di Stromboli)": "Ginostra (Stromboli)",
         "Lipari Island": "Lipari", "Messina Tremestieri": "Messina Tremestieri"}
SKIP = {"tara1"}
CONST = ["M2", "S2", "N2", "K2", "K1", "O1", "P1", "Q1", "M4", "MS4", "NU2", "L2", "2N2", "MU2", "T2", "J1", "OO1"]

def get(url, tries=4):
    for k in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "sailbro-carte (GitHub Actions)"}), timeout=90) as r:
                return json.load(r)
        except Exception as e:
            time.sleep(3 + 5 * k); err = e
    raise err

def stations():
    d = get(f"{API}?query=stationlist&showall=all")
    return [s for s in d if s.get("country") in ("ITA",) or s.get("Country") in ("Italy", "ITA")]

def series(code, start, end):
    t, v, sensors = [], [], {}
    spans, d0 = [], start
    while d0 < end:
        d1 = min(end, d0 + dt.timedelta(days=30)); spans.append((d0, d1)); d0 = d1
    def chunk(span):
        a, b = span
        try:
            return get(f"{API}?query=data&code={code}&timestart={a:%Y-%m-%d}&timestop={b:%Y-%m-%d}&format=json")
        except Exception as e:
            print("  errore", code, a, e, flush=True); return []
    # Richieste dei mesi in parallelo (poche alla volta, per non pesare sul servizio IOC).
    with ThreadPoolExecutor(3) as ex:
        for rows in ex.map(chunk, spans):
            for r in rows if isinstance(rows, list) else []:
                sensors.setdefault(r.get("sensor"), []).append((r.get("stime"), r.get("slevel")))
    if not sensors: return None, None
    sensor, rows = max(sensors.items(), key=lambda kv: len(kv[1]))
    for st, lv in rows:
        try:
            tt = dt.datetime.strptime(st.strip()[:19], "%Y-%m-%d %H:%M:%S")
            if lv is None: continue
            t.append(tt); v.append(float(lv))
        except Exception:
            pass
    return sensor, (t, v)

def hourly(t, v):
    """Media oraria, scarta salti assurdi (|x − mediana| > 1.5 m)."""
    if not t: return [], []
    v = np.array(v); med = np.median(v); ok = np.abs(v - med) < 1.5
    bins = {}
    for tt, x, g in zip(t, v, ok):
        if not g: continue
        k = tt.replace(minute=0, second=0)
        bins.setdefault(k, []).append(x)
    ks = sorted(bins)
    return ks, [float(np.mean(bins[k])) for k in ks]

def effective(coef, year, lat):
    """Ampiezze/fasi effettive per l'anno: ricostruisce con UTide e rifà i minimi quadrati alle stesse frequenze."""
    t0 = dt.datetime(year, 1, 1); n = (dt.datetime(year + 1, 1, 1) - t0).days * 24
    tt = [t0 + dt.timedelta(hours=i) for i in range(n)]
    rec = utide.reconstruct(np.array(tt), coef, verbose=False)
    h = rec.h - coef["mean"]
    hours = np.arange(n, dtype=float)
    names = list(coef["name"]); freqs = [float(f) * 360.0 for f in coef["aux"]["frq"]]   # cicli/ora → gradi/ora
    cols = []
    for w in freqs:
        cols += [np.cos(np.radians(w * hours)), np.sin(np.radians(w * hours))]
    X = np.array(cols).T
    b, *_ = np.linalg.lstsq(X, h, rcond=None)
    out = []
    for i, (nm, w) in enumerate(zip(names, freqs)):
        c, s = b[2 * i], b[2 * i + 1]
        A = math.hypot(c, s); phi = math.degrees(math.atan2(s, c)) % 360
        if A >= 0.002: out.append([nm, round(w, 7), round(A, 4), round(phi, 2)])
    return {"epoch": f"{year}-01-01T00:00:00Z", "c": out}

def main():
    out_path = sys.argv[1]
    years = [int(x) for x in sys.argv[sys.argv.index("--years") + 1:]] if "--years" in sys.argv else [dt.date.today().year, dt.date.today().year + 1]
    end = dt.datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    start = end - dt.timedelta(days=395)
    res, report = [], []
    def one(s):
        code = s.get("Code"); name = s.get("Location"); lat, lon = s.get("Lat"), s.get("Lon")
        name = NAMES.get(name, name)
        if lat is None or lon is None or code in SKIP: return None, None
        sensor, data = series(code, start, end)
        if not data: return None, f"{code}\t{name}\tnessun dato"
        ht, hv = hourly(*data)
        if len(ht) < 24 * 120: return None, f"{code}\t{name}\tpochi dati ({len(ht)} ore)"
        # Mese di verifica: gli ultimi 30 giorni restano fuori dall'analisi.
        cut = ht[-1] - dt.timedelta(days=30)
        fit_t = [x for x in ht if x < cut]; fit_v = [y for x, y in zip(ht, hv) if x < cut]
        chk_t = [x for x in ht if x >= cut]; chk_v = [y for x, y in zip(ht, hv) if x >= cut]
        coef = utide.solve(np.array(fit_t), np.array(fit_v), lat=lat, constit=CONST, method="ols", conf_int="none", verbose=False, trend=False, nodal=True)
        pred = utide.reconstruct(np.array(chk_t), coef, verbose=False).h
        resid = np.array(chk_v) - pred
        resid = resid - np.median(resid)
        # Scarto robusto: i picchi isolati del sensore (oltre 5 MAD) non contano come errore della marea.
        mad = float(np.median(np.abs(resid))) or 0.01
        keep = np.abs(resid) <= 5 * 1.4826 * mad
        rmse = float(np.sqrt(np.mean(resid[keep] ** 2)))
        if rmse > 0.25: return None, f"{code}\t{name}\tscartata: scarto di verifica {rmse*100:.0f} cm"
        amp = float(np.sum([a for a in coef["A"]]))
        rec = {"code": code, "name": name, "lat": round(lat, 4), "lon": round(lon, 4), "sensor": sensor, "mean": round(float(coef["mean"]), 4),
               "hours": len(ht), "rmse": round(rmse, 3), "years": {str(y): effective(coef, y, lat) for y in years}}
        line = f"{code}\t{name}\t{len(ht)} ore\tsomma ampiezze {amp:.2f} m\tRMSE mese di verifica {rmse*100:.1f} cm (meteo compreso)"
        print(line, flush=True)
        return rec, line
    st = stations(); print(len(st), "stazioni", flush=True)
    with ThreadPoolExecutor(3) as ex:
        for rec, line in ex.map(one, st):
            if rec: res.append(rec)
            if line: report.append(line)
    json.dump({"source": "IOC Sea Level Station Monitoring Facility (VLIZ/UNESCO-IOC); dati ISPRA RMN e altri", "built": dt.date.today().isoformat(), "stations": res},
              open(out_path, "w"), separators=(",", ":"))
    print("\n".join(report)); print(len(res), "stazioni →", out_path)

if __name__ == "__main__":
    main()
