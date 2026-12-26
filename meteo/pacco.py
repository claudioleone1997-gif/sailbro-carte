"""Formato dei pacchi meteo SailBro/FlyBro (versione 1).

gzip( uint32 LE = lunghezza intestazione | intestazione JSON | valori ).
Intestazione: {"v":1,"lat":sud,"lon":ovest,"step":gradi,"ny","nx","t0":epoca s,"dt":3600,"nt","f":[{"n":nome,"q":passo}]}.
Per ogni campo nt*ny*nx interi a 16 bit (valore = intero*q; 32767 = manca), righe da sud a nord, colonne da ovest a est:
differenza (modulo 65536) con l'ora prima; per la prima ora con la colonna a sinistra. Prima tutti i byte bassi, poi gli alti.
"""
import gzip, json, struct
import numpy as np

MISS = 32767

def pack(fields, lat, lon, step, t0, dt=3600):
    head, body = [], []
    for n, q, a in fields:
        nt, ny, nx = a.shape
        v = np.where(np.isfinite(a), np.clip(np.round(np.nan_to_num(a) / q), -32000, 32000), MISS).astype("i4")
        d = v.copy(); d[1:] = v[1:] - v[:-1]; d[0, :, 1:] = v[0, :, 1:] - v[0, :, :-1]
        u = (d & 0xFFFF).astype("<u2").reshape(-1)
        body += [(u & 255).astype("u1").tobytes(), (u >> 8).astype("u1").tobytes()]; head.append({"n": n, "q": q})
    h = json.dumps({"v": 1, "lat": lat, "lon": lon, "step": step, "ny": ny, "nx": nx, "t0": int(t0), "dt": dt, "nt": nt, "f": head}, separators=(",", ":")).encode()
    return gzip.compress(struct.pack("<I", len(h)) + h + b"".join(body), 6, mtime=0)

def unpack(raw):
    b = gzip.decompress(raw); n = struct.unpack("<I", b[:4])[0]; h = json.loads(b[4:4 + n]); o = 4 + n
    s = (h["nt"], h["ny"], h["nx"]); m = s[0] * s[1] * s[2]; out = {}
    for f in h["f"]:
        lo, hi = np.frombuffer(b, "u1", m, o), np.frombuffer(b, "u1", m, o + m); o += 2 * m
        d = (lo.astype("i4") | hi.astype("i4") << 8).reshape(s).copy()
        d[0] = np.cumsum(d[0], axis=1); d = np.cumsum(d, axis=0) & 0xFFFF; d = np.where(d > 32767, d - 65536, d)
        out[f["n"]] = np.where(d == MISS, np.nan, d * f["q"])
    return h, out
