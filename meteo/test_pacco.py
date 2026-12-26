import numpy as np
from pacco import pack, unpack
from fonti import sample
def test_andata_e_ritorno():
    r = np.random.default_rng(1); a = r.normal(0, 40, (5, 7, 9)); a[2, 3, 4] = np.nan; a[:, 0] = np.nan
    h, o = unpack(pack([("u", .5, a), ("p", .2, a + 1013)], 37, 12, .1, 1000))
    assert h["nt"] == 5 and h["lat"] == 37
    for n, q, x in (("u", .5, a), ("p", .2, a + 1013)):
        assert (np.isnan(o[n]) == np.isnan(x)).all() and np.nanmax(abs(o[n] - x)) <= q / 2 + 1e-6
def test_campionamento():
    la, lo = np.arange(5.), np.arange(6.); a = la[:, None] * 10 + lo[None]
    s = sample(a, la, lo, np.array([1.5, 4, 4.5]), np.array([2.25, 5]))
    assert np.allclose(s[0], [17.25, 20]) and np.allclose(s[1], [42.25, 45]) and np.isnan(s[2]).all()
    a[2, 2] = np.nan; assert np.isfinite(sample(a, la, lo, np.array([1.5]), np.array([2.25]))).all()
