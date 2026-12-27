"""Griglia del terreno per l'insieme «quota» (FlyBro): quota media in ft di ogni cella da 0,05° sull'area dei pacchi.

Uso, una volta sola: `python3 terreno.py terreno.npz` (servono numpy e Pillow). Legge le tessere «terrarium» aperte di
AWS Terrain Tiles (zoom 7, circa 1 km) e salva `ft` (righe da sud a nord, colonne da ovest a est), `lat`, `lon`, `step`.
Il mare vale 0.
"""
import io, math, sys, urllib.request
import numpy as np
from PIL import Image

BOX = (35.0, 6.0, 47.0, 20.0)
STEP, Z = .05, 7
URL = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"


def tile_xy(lat, lon):
    n = 2 ** Z; r = math.radians(lat)
    return (lon + 180) / 360 * n, (1 - math.asinh(math.tan(r)) / math.pi) / 2 * n


def main():
    S, W, N, E = BOX
    x0, y0 = (int(v) for v in tile_xy(N, W)); x1, y1 = (int(v) for v in tile_xy(S, E))
    cols, rows = x1 - x0 + 1, y1 - y0 + 1
    big = np.zeros((rows * 256, cols * 256), "f4")
    for j in range(rows):
        for i in range(cols):
            raw = urllib.request.urlopen(URL.format(z=Z, x=x0 + i, y=y0 + j), timeout=60).read()
            a = np.asarray(Image.open(io.BytesIO(raw)).convert("RGB"), "f4")
            big[j * 256:(j + 1) * 256, i * 256:(i + 1) * 256] = a[..., 0] * 256 + a[..., 1] + a[..., 2] / 256 - 32768
    big = np.maximum(big, 0) * 3.28084
    # Pixel → lat/lon (Mercatore), poi media per cella.
    n = 2 ** Z
    px_lon = (x0 + (np.arange(cols * 256) + .5) / 256) / n * 360 - 180
    px_lat = np.degrees(np.arctan(np.sinh(np.pi * (1 - 2 * (y0 + (np.arange(rows * 256) + .5) / 256) / n))))
    lat = np.round(np.arange(S, N + STEP / 2, STEP), 4); lon = np.round(np.arange(W, E + STEP / 2, STEP), 4)
    out = np.zeros((len(lat), len(lon)), "f4")
    iy = np.clip(np.round((px_lat - S) / STEP).astype(int), -1, len(lat)); ix = np.clip(np.round((px_lon - W) / STEP).astype(int), -1, len(lon))
    for a in range(len(lat)):
        rsel = iy == a
        if not rsel.any(): continue
        block = big[rsel]
        for b in range(len(lon)):
            csel = ix == b
            if csel.any(): out[a, b] = block[:, csel].mean()
    np.savez_compressed(sys.argv[1], ft=np.round(out).astype("i2"), lat=lat, lon=lon, step=STEP)
    print("terreno", out.shape, "max", int(out.max()), "ft")


if __name__ == "__main__":
    main()
