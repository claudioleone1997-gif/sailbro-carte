"""python3 test_acqua.py — nessuna rete, dati finti."""
import json, os, tempfile
import numpy as np
import acqua as A
from pacco import unpack

la, lo = np.arange(34.9, 46, .0101), np.arange(5.9, 19.6, .0128)
def sea(jump_lat=38.5):
    c = np.full((len(la), len(lo)), .1, "f4"); c[la > jump_lat] = .4; return c
def at(G, lat, lon): LA, LO, a = G[:3]; return a[:, np.abs(LA - lat).argmin(), np.abs(LO - lon).argmin()]
flat = np.full((len(la), len(lo)), .1, "f4"); none = np.full_like(flat, np.nan)
base = A.assemble((sea(), la, lo), [sea()] * 5, {}, 99, range(100, 106))
# Il confine sta dove la clorofilla salta, non dove è alta; cala coi giorni; mare aperto a sud-ovest della Sardegna
on, high, low = at(base, 38.5, 7.5), at(base, 40.5, 7.0), at(base, 36.5, 12.3)
assert .6 < on[0] and high.max() == 0 and low.max() == 0, (on, high, low)
assert all(a > b for a, b in zip(on, on[1:])), on
# Nuvole: metà del peso. Il modello che non vede niente toglie, non aggiunge mai
cloudy = at(A.assemble((sea(), la, lo), [none] * 5, {}, 99, [100]), 38.5, 7.5)[0]; assert abs(cloudy / on[0] - .5) < .05, cloudy
no = at(A.assemble((sea(), la, lo), [sea()] * 5, {100: (flat, la, lo)}, 99, [100]), 38.5, 7.5)[0]; assert .6 < no / on[0] < .85, no
only = at(A.assemble((flat, la, lo), [flat] * 5, {100: (sea(), la, lo)}, 99, [100]), 38.5, 7.5)[0]; assert only == 0
# Quantità: l'acqua più ricca del normale aiuta, quella torbida no
k = np.full(flat.shape, 60.); r = A.richness(np.where(np.arange(len(lo))[None] < 200, .4, flat).astype("f4"), k); assert r[5, 5] == 1 and r[5, -5] == 0
assert A.richness(np.where(np.arange(len(lo))[None] < 200, 6, flat).astype("f4"), k)[5, 5] == 0
# Foto mancante lì: nessun dato, non zero
gap = sea(); gap[:, lo < 8] = np.nan; assert np.isnan(at(A.assemble((gap, la, lo), [gap] * 5, {}, 99, [100]), 38.5, 7.0)[0])
# A riva zero, da un miglio pieno; foce del Po prudente
e, km, chart = A.coast(base[0], base[1], np.ones((len(base[0]), len(base[1])), bool)); i, j = np.abs(base[0] - 38.03).argmin(), np.abs(base[1] - 12.48).argmin()
row = e[i, :j + 1]; assert row[-1] == 0 and row[j - 5:j + 1].min() == 0 and e[np.abs(base[0] - 37.5).argmin(), np.abs(base[1] - 12.0).argmin()] == 1, row[-8:]
r = A.rivers(base[0], base[1]); p = lambda a, o: r[np.abs(base[0] - a).argmin(), np.abs(base[1] - o).argmin()]; assert p(44.95, 12.6) < .5 and p(38.5, 7.5) == 1
# Fuori dalla carta: niente
y, x = np.argwhere(~chart)[len(np.argwhere(~chart)) // 2]; assert np.isnan(base[2][:, y, x]).all()
# Andata e ritorno su file; quadrati piatti dichiarati
with tempfile.TemporaryDirectory() as d:
    A.write(d, *base, 100, 99, []); ix = json.load(open(f"{d}/index.json")); h, v = unpack(open(f"{d}/37_6.bin", "rb").read())
    assert "37_6" in ix["tiles"] and "35_6" in ix["flat"] and h["nt"] == 6 and h["dt"] == A.DAY and ix["seen"] == 99 * A.DAY
    assert abs(v["c"][0, round((38.505 - h["lat"]) / A.STEP), 150] - on[0]) < .1
print("acqua: tutto bene")
