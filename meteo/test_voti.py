from voti import parse, update
R = {"icaoId": "LICT", "lat": 37.9, "lon": 12.5, "obsTime": 7200 + 300, "wdir": 270, "wspd": 10}
def test_metar():
    o = parse([R, {**R, "obsTime": 7200 + 1800}, {**R, "wdir": "VRB", "wspd": 12}, {**R, "wdir": "VRB", "wspd": 2}, {"icaoId": "X"}])
    assert len(o) == 2 and o[0][3] == 7200 and abs(o[0][4] - 10) < 1e-6 and abs(o[0][5]) < 1e-6 and o[1][4] == 0
def test_confronto():
    old = {"forecast": {"LICT": {"icon": {"7200": [10, 0]}, "arome": {"7200": [7, 4]}}, "LMML": {"icon": {"7200": [0, 0]}}, "LIEE": {"icon": {"7200": [1, 1]}, "arome": {}}}, "errors": {"LICT": {"1": {"icon": 3}}}}
    obs = parse([R]) + parse([{**R, "icaoId": s, "wspd": 5} for s in ("LMML", "LIEE")])
    st, fc, err = update(old, obs, 7200 + 5 * 86400 - 10)
    assert err["LICT"] == {"7200": {"icon": 0, "arome": 5}}  # vecchi errori scaduti tolti
    assert err["LMML"]["7200"] == {"icon": 5} and "LIEE" not in err  # manca AROME a quell'ora: non si confronta
