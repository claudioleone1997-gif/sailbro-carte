# Scarica da OpenStreetMap/OpenSeaMap (Overpass) gli oggetti nautici usati da seamarks.py e li salva in seamarks.json:
# segnalamenti e pericoli (per aggiungere quelli che mancano), schemi di separazione del traffico, piattaforme, imbarco piloti, altezze libere di ponti e cavi aerei, livello degli
# scogli, fari a settori. Se il server non risponde o i dati sono troppo pochi resta la copia già presente nel repository.
import json, os, re, sys, time, urllib.parse, urllib.request
from common import BOX

HERE = os.path.dirname(os.path.abspath(__file__)); DST = os.path.join(HERE, "seamarks.json")
W, S, E, N = BOX; B = f"{S},{W},{N},{E}"
# Richieste piccole: una grande viene rifiutata dai server pubblici.
SETS = ["^(separation_lane|separation_zone|separation_boundary|separation_line|separation_crossing|separation_roundabout|precautionary_area|inshore_traffic_zone|two-way_route|platform|pilot_boarding|cable_overhead|bridge)$",
        "^rock$", "^(wreck|obstruction)$", "^(light_|landmark)", "^(buoy_|beacon_)"]
HOSTS = ["https://maps.mail.ru/osm/tools/overpass/api/interpreter", "https://overpass-api.de/api/interpreter", "https://overpass.private.coffee/api/interpreter", "https://overpass.kumi.systems/api/interpreter"]
KEEP = ("seamark:", "name", "maxheight", "operator", "man_made", "depth", "wreck:")
def ask(q):
    for turn in range(3):
        for host in HOSTS:
            try:
                req = urllib.request.Request(host, data=urllib.parse.urlencode({"data": q}).encode(), headers={"User-Agent": "nautical-chart-pipeline/1"})
                d = json.load(urllib.request.urlopen(req, timeout=80))
                if d.get("remark") or not d.get("elements"): raise ValueError("risposta incompleta: " + str(d.get("remark"))[:80])
                return d["elements"]
            except Exception as e: print(host, type(e).__name__, str(e)[:100], file=sys.stderr)
        time.sleep(10)
    return []
r = lambda v: round(v, 5)
def slim(e):
    t = {k: v for k, v in (e.get("tags") or {}).items() if k.startswith(KEEP)}
    if e["type"] == "node": g = [[r(e["lat"]), r(e["lon"])]]
    elif e["type"] == "way": g = [[r(p["lat"]), r(p["lon"])] for p in e.get("geometry", []) if p]
    else: g = [[r(p["lat"]), r(p["lon"])] for m in e.get("members", []) if m.get("role") in ("outer", "") for p in m.get("geometry") or [] if p]
    return {"id": f'{e["type"][0]}{e["id"]}', "t": t, "g": g} if g else None
old = json.load(open(DST)) if os.path.exists(DST) else []
only = sys.argv[1:]  # indici dei gruppi da rifare (vuoto: tutti)
out = []
for k, rx in enumerate(SETS):
    had = [x for x in old if re.search(rx, x["t"].get("seamark:type", ""))]
    new = [y for y in map(slim, ask(f'[out:json][timeout:70];nwr({B})["seamark:type"~"{rx}"];out geom qt;')) if y] if not only or str(k) in only else []
    ok = len(new) >= max(1, 0.8 * len(had))  # vuota o molto più corta di prima: resta la copia salvata del gruppo
    out += new if ok else had
    print(rx[:30], "nuovi" if ok else "copia salvata", len(new if ok else had), file=sys.stderr)
out = sorted({x["id"]: x for x in out}.values(), key=lambda x: x["id"])
with open(DST, "w") as f: f.write("[\n" + ",\n".join(json.dumps(x, ensure_ascii=False, separators=(",", ":"), sort_keys=True) for x in out) + "\n]\n")
print("oggetti", len(out), file=sys.stderr)
