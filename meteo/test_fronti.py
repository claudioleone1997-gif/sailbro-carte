import numpy as np
from PIL import Image, ImageDraw
import fronti as F

def test_proiezione_andata_e_ritorno():
    la, lo = np.array([36., 45.]), np.array([7., 19.])
    assert np.allclose(F.unproject(*F.project(la, lo)), [la, lo])

def carta(front, tipo, giu):
    """Fronte finto disegnato come sulla carta: linea, tre triangoli da un lato e una lettera stampata sopra."""
    x, y = F.project(*np.array(front).T); i = Image.new("RGB", (F.SIZE[1], F.SIZE[0]), (200, 200, 200)); d = ImageDraw.Draw(i); c = F.COLORS[tipo]
    d.line(list(zip(x, y)), fill=c, width=8)
    for k in (.2, .5, .8):
        X, Y = x[0] + (x[-1] - x[0]) * k, y[0] + (y[-1] - y[0]) * k; u = np.array([x[-1] - x[0], y[-1] - y[0]]); u /= np.hypot(*u); n = np.array([-u[1], u[0]]) * (45 if giu else -45)
        d.polygon([(X - u[0] * 28, Y - u[1] * 28), (X + u[0] * 28, Y + u[1] * 28), (X + n[0], Y + n[1])], fill=c)
    X, Y = x[0] + (x[-1] - x[0]) * .35, y[0] + (y[-1] - y[0]) * .35; d.rectangle([X - 6, Y - 20, X + 6, Y + 20], fill=(0, 0, 0))
    return np.array(i)

def test_linea_lato_e_posizione():
    for tipo in F.COLORS:
        for giu in (True, False):
            f = F.fronts(carta([(42, 8), (38, 16)], tipo, giu)); assert len(f) == 1 and f[0]["tipo"] == tipo, f
            P = np.array(f[0]["punti"]); x, y = F.project(*P.T); a, b = np.array(F.project(42, 8)), np.array(F.project(38, 16)); v = (b - a) / np.hypot(*(b - a))
            assert np.abs(v[0] * (y - a[1]) - v[1] * (x - a[0])).max() < 4  # meno di 7 km
            capi = {tuple(np.round(P[0])), tuple(np.round(P[-1]))}; assert capi == {(42, 8), (38, 16)}
            avanti = P[0][0] > P[-1][0]; assert f[0]["lato"] == (1 if giu == avanti else -1)

def test_solo_area_della_carta():
    f = F.fronts(carta([(60, 0), (30, 14)], "caldo", True)); P = np.array(f[0]["punti"]); assert P[:, 0].min() > 33.5 and P[:, 0].max() < 49
    assert F.fronts(carta([(33, 10), (31, 16)], "freddo", True)) == []

def test_carta_diversa_non_si_legge():
    assert not F.aligned(np.full((*F.SIZE, 3), 200, "u1")) and not F.aligned(np.zeros((10, 10, 3), "u1"))
