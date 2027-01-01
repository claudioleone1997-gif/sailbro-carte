"""Distanza dalla costa per il confine di clorofilla (acqua.py). Una volta sola: `python3 costa.py <cartella quadrati .gz> costa.npz`.

Dalle terre della carta SailBro (OpenStreetMap), a 280 m: `km10` = distanza in decimi di km (al massimo 25) al centro di
celle di 0,01°. `noto` = celle dove la carta c'è; altrove acqua.py usa la maschera del satellite (1 km).
"""
import glob, gzip, json, sys
import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import distance_transform_edt

S, W, N, E, STEP, K = 35.0, 6.0, 46.0, 19.5, .01, 4

def main(src, out):
    ny, nx = round((N - S) / STEP), round((E - W) / STEP); f = STEP / K
    im = Image.new("L", (nx * K, ny * K)); d = ImageDraw.Draw(im); known = np.zeros((ny, nx), bool)
    px = lambda p: ((p[1] - W) / f, (p[0] - S) / f)
    for path in sorted(glob.glob(f"{src}/*.gz")):
        a, o = (int(v) for v in path.split("/")[-1].split(".")[0].split("_")); a, o = a / 100, o / 100
        i, j = round((a - S) / STEP), round((o - W) / STEP); known[max(0, i):max(0, i + 50), max(0, j):max(0, j + 50)] = True
        for poly in json.load(gzip.open(path))["data"]["land"][-1]:
            for k, ring in enumerate(poly):
                if len(ring) > 2: d.polygon([px(p) for p in ring], fill=0 if k else 255)
    km = distance_transform_edt(np.asarray(im) == 0, sampling=(f * 111.2, f * 111.3 * np.cos(np.deg2rad(41))))
    at = km[K // 2::K, K // 2::K]
    np.savez_compressed(out, km10=np.minimum(25, np.round(at * 10)).astype("u1"), noto=known); print(ny, nx, known.mean())

if __name__ == "__main__": main(*sys.argv[1:3])
