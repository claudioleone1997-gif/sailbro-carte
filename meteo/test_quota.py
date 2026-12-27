"""Test di quota.py (insiemi «quota» di FlyBro): `python3 -m pytest test_quota.py` nella cartella meteo."""
import json, os
import numpy as np
import quota
from pacco import unpack


def test_campi_vento_polare_e_componenti():
    a = np.ones((1, 2, 2), "f4")
    src = {"u": a * 5, "v": a * 0, "g": a * 20, "temperature_2m": a * 10, "relative_humidity_2m": a * 120,
           "wind_speed_850hPa": a * 10, "wind_direction_850hPa": a * 270, "temperature_850hPa": a * 2, "relative_humidity_850hPa": a * 50, "geopotential_height_850hPa": a * 1500}
    d = quota.derive(src, [850], True, np.full((2, 2), 400, "f4"))
    assert round(float(d["u850"][0, 0, 0]), 1) == round(10 * quota.KN, 1) and abs(float(d["v850"][0, 0, 0])) < 1e-4  # da ovest: soffia verso est
    assert round(float(d["h850"][0, 0, 0])) == 4921 and float(d["rs"][0, 0, 0]) == 100 and float(d["o"][0, 0, 0]) == 400
    g = {"u": a * 0, "v": a * 0, "wind_u_component_80m": a, "wind_v_component_80m": a, "temperature_80m": a * 7,
         "wind_u_component_500hPa": a * 3, "wind_v_component_500hPa": a * 4, "temperature_500hPa": a, "relative_humidity_500hPa": a, "geopotential_height_500hPa": a * np.nan}
    d = quota.derive({k: v for k, v in g.items() if k not in ("u", "v")}, [500], False, np.zeros((2, 2), "f4"))
    assert float(d["ts"][0, 0, 0]) == 7 and np.isnan(d["rs"]).all()  # GFS: 80 m, niente umidità al suolo
    assert np.isnan(d["o"]).all()  # senza quota del livello il modello qui non ha dati


def test_terreno_e_insieme_statico(tmp_path):
    t = quota.terrain(np.array([41.8, 42.0, 42.2]), np.array([12.4, 12.6]))
    assert t.shape == (3, 2) and (t >= 0).all()
    info = quota.ground(str(tmp_path), 123)
    assert info["fields"] == ["o"] and info["until"] == 123 and len(info["tiles"]) == 42
    h, d = unpack(open(tmp_path / "terreno" / "41_12_0.bin", "rb").read())
    assert h["step"] == .05 and h["nt"] == 1 and h["dt"] > 10 ** 9  # una sola «ora» che vale sempre
    assert d["o"][0].max() > 3000  # Appennino
