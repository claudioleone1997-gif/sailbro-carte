from sightings import FISH, day_of, group, usable
P = {"decimalLatitude": 38.1234, "decimalLongitude": 12.6543}
def test_date():
    assert day_of({"eventDate": "2021-07-04T10:00:00"}) == (2021, 7, 4)
    assert day_of({"eventDate": "2021-07-01/2021-07-31"}) == (2021, 7, 0)
    assert day_of({"eventDate": "2019-01-01/2021-07-31"}) == (2021, 0, 0)
    assert day_of({"eventDate": "2018"}) == (2018, 0, 0)
    assert day_of({"date_year": 2001, "month": "5"}) == (2001, 5, 0)
    assert day_of({}) == (0, 0, 0)
def test_posizione():
    assert usable(P) == (38.1234, 12.6543)
    assert usable({**P, "coordinateUncertaintyInMeters": 28000}) is None
    assert usable({"decimalLatitude": 38.1, "decimalLongitude": 12.6}) is None
    assert usable({**P, "decimalLatitude": 60}) is None and usable({}) is None
def test_gruppi():
    r = {**P, "eventDate": "2026-07-04"}
    cells, n = group([("Totano", r), ("Totano", dict(r)), ("Totano", {**P, "eventDate": "2010-07-09"}), ("Polpo", {**P, "eventDate": "1970-01-01"})], lambda *_: False, 2026)
    assert n == {"Totano": 2} and cells == [[1906, 506, list(FISH).index("Totano"), 7, 145]]
    assert group([("Totano", r)], lambda *_: True, 2026)[0] == []
def test_specie(): assert len(FISH) == 60
