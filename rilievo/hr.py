# Legge le griglie EMODnet ad alta risoluzione (.emo.zip) e le riduce a punti ogni ~35 m. Entrano solo quelle che nella loro scheda dichiarano
# la licenza Creative Commons Attribuzione 4.0. Uso: hr.py <cartella degli zip> <uscita>
import glob, io, os, re, sys, zipfile
from concurrent.futures import ProcessPoolExecutor
import numpy as np
import pandas as pd

CELL = 1 / 3072  # gradi
def licence(z):
    for n in z.namelist():
        if n.endswith(".zip"):
            y = zipfile.ZipFile(io.BytesIO(z.read(n)))
            for m in y.namelist():
                if m.endswith("metadata.xml"):
                    c = re.search(r'(?s)<gmd:accessConstraints>.*?codeListValue="([^"]*)"', y.read(m).decode("utf8", "ignore"))
                    return c[1] if c else ""
    return ""
def one(job):
    f, out = job; name = os.path.basename(f)[:-8]; z = zipfile.ZipFile(f); lic = licence(z)
    if "Attribution 4.0" not in lic or re.search(r"(?i)non.?commercial|no.?deriv", lic): return name, "scartata: " + (lic or "licenza non dichiarata")
    acc = {}
    with z.open(next(n for n in z.namelist() if n.endswith(".emo"))) as h:
        for d in pd.read_csv(h, sep=";", header=None, usecols=[0, 1, 4], dtype="f8", chunksize=2_000_000, na_values=[""]):
            d = d.dropna().to_numpy(); d = d[(d[:, 2] > .5) & (d[:, 0] > 6) & (d[:, 0] < 20) & (d[:, 1] > 34) & (d[:, 1] < 46)]
            if not len(d): continue
            step = acc.setdefault("step", float(np.median(np.diff(np.unique(np.round(d[:50000, 0], 7))[:400]))))
            k = (np.floor(d[:, 1] / CELL).astype("i8") << 32) | np.floor(d[:, 0] / CELL).astype("i8"); u, inv = np.unique(k, return_inverse=True)
            acc.setdefault("p", []).append(np.column_stack([u.astype("f8")] + [np.bincount(inv, w) for w in (d[:, 1], d[:, 0], d[:, 2], np.ones(len(d)))]))
    if "p" not in acc: return name, "fuori zona"
    a = np.concatenate(acc["p"]); u, inv = np.unique(a[:, 0], return_inverse=True); la, lo, dep, n = (np.bincount(inv, a[:, i]) for i in (1, 2, 3, 4))
    metres = max(acc["step"], CELL) * 111320 * .78
    np.savez_compressed(f"{out}/{name}.npz", la=(la / n).astype("f4"), lo=(lo / n).astype("f4"), d=(dep / n).astype("f4"), passo=metres)
    return name, f"{len(u)} punti, passo {metres:.0f} m"
if __name__ == "__main__":
    os.makedirs(sys.argv[2], exist_ok=True)
    with ProcessPoolExecutor(3) as p:
        for r in p.map(one, [(f, sys.argv[2]) for f in sorted(glob.glob(sys.argv[1] + "/*.emo.zip"))]): print(*r, flush=True)
