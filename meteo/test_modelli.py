import numpy as np
import prepara
from fonti import gauss, gauss_row

def test_griglia_gaussiana_ecmwf():
    n = 0
    for y in range(2560):
        a, m = gauss_row(y); assert a == n; n += m
    assert n == 6599680
    dy = 180 / 2560.5  # campo finto: valore = latitudine*100 + longitudine
    v = np.concatenate([(1279.5 - y) * dy * 100 + np.arange(gauss_row(y)[1]) * 360 / gauss_row(y)[1] for y in range(2560)])[None]
    a, la, lo = gauss(v, prepara.BOX)
    assert la[0] < 35 and la[-1] > 47 and np.all(np.diff(la) > 0) and abs(a - (la[:, None] * 100 + lo[None])).max() < .01

def finto(monkeypatch, ore, f):
    from fonti import epoch
    import time
    vt = [time.strftime("%Y-%m-%dT%H:%MZ", time.gmtime(3600 * h)) for h in ore]
    monkeypatch.setattr(prepara, "latest", lambda m: {"valid_times": vt, "reference_time": vt[0]})
    la = lo = np.arange(3.)
    monkeypatch.setattr(prepara, "read", lambda m, d, t, n, b: ({k: np.full((3, 3), v, "f4") for k, v in f(epoch(t) // 3600).items()}, la, lo, 0))
    return np.arange(3.), np.arange(3.)

def test_pioggia_ogni_tre_ore(monkeypatch):
    g = finto(monkeypatch, [0, 1, 2, 5, 8], lambda h: {"precipitation": 3. if h > 2 else 1., "temperature_2m": float(h)})
    d, _ = prepara.hours("m", [], [3600 * h for h in range(9)], grid=g)
    assert np.allclose(d["precipitation"][:, 0, 0], 1) and np.allclose(d["temperature_2m"][:, 0, 0], np.arange(9))  # 3 mm in 3 ore = 1 all'ora

def test_pressione_in_pascal():
    assert prepara.prep({"pressure_msl": np.array([101300.])})["pressure_msl"][0] == 1013 and prepara.prep({"pressure_msl": np.array([1013.])})["pressure_msl"][0] == 1013
