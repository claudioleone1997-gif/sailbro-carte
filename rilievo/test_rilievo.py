import io, numpy as np
from PIL import Image
import rilievo as r

assert r.quality({"combined": None}) == 0 and r.quality({"combined": 30.7}) < .5 and r.quality({"combined": 61.5}) == 1
D = np.full((200, 200), 100.); flat = r.shade(D, 58, np.ones(D.shape)); assert abs(flat).max() < 1e-6, "fondo piatto: nessuna ombra"
y, x = np.mgrid[:200, :200]; hill = 100 - 60 * np.exp(-((x - 100) ** 2 + (y - 100) ** 2) / 400); s = r.shade(hill, 58, np.ones(D.shape))
assert s[85, 85] > .05 and s[115, 115] < -.05, "luce da nord-ovest"
assert abs(r.shade(hill, 58, np.zeros(D.shape))).max() == 0, "dato povero: nessuna ombra"
a, b = r.shade(hill, 58, 1)[100, 110], r.shade(np.kron(hill, np.ones((2, 2))), 29, 1)[200, 220]; assert abs(a - b) < .06, "stessa ombra a ogni risoluzione"
i = np.array(Image.open(io.BytesIO(r.encode(s, hill))).convert("L")); assert i.shape == (400, 200) and abs(int(i[5, 5]) - 128) < 4
t = lambda d: 1 + 254 * np.log(d / 2) / np.log(2000); assert abs(i[205, 5] - t(100)) < 4 and abs(i[300, 100] - t(40)) < 6
la, lo, m, rows, *_ = r.window(38, 12, .5, 768, 0); assert abs(la[0] - 38.5) < .001 and abs(la[-1] - 38) < .001 and len(la) == rows and 55 < m < 60
print("ok")
