# Avvistamenti reali delle 60 specie di SailBro (OBIS e GBIF) per il voto della pesca: un file solo, che non tocca la carta.
#  - un avvistamento = specie, posto (~100 m) e giorno: cinquanta pesci nella stessa cala contano uno;
#  - scartati: posizione vaga (oltre 2,5 km o arrotondata al decimo di grado), prima del 1980, a più di 2 km nell'interno;
#  - peso secondo l'età: 1 fino a 5 anni, 0,7 fino a 10, 0,45 fino a 20, 0,25 oltre;
#  - raggruppati in caselle di 0,02° × 0,025° e per mese (0 = mese non noto).
# Uscita: {"v":1,"data","riquadro":[W,S,E,N],"passo":[lat,lon],"specie":[...],"caselle":[[i,j, specie,mese,peso×100, …], …]}
# Uso: sightings.py <uscita.json> <land.geojson>
import collections, concurrent.futures as cf, datetime, json, re, sys, time, urllib.parse, urllib.request

BOX = (6.4, 35.3, 19.4, 47.2)
STEP = (0.02, 0.025)
MAX_UNC, FIRST_YEAR, PAGES = 2500, 1980, 40  # GBIF: 40 pagine da 300 per nome
FISH = {
    "Cernia": ["Epinephelus marginatus"], "Murena": ["Muraena helena"], "Grongo": ["Conger conger"], "Polpo": ["Octopus vulgaris"],
    "Corvina": ["Sciaena umbra"], "Scorfano": ["Scorpaena scrofa"], "Ricciola": ["Seriola dumerili"], "Barracuda": ["Sphyraena viridensis"],
    "Dentice": ["Dentex dentex"], "Palamita": ["Sarda sarda"], "Tonno": ["Thunnus thynnus"], "Lampuga": ["Coryphaena hippurus"],
    "Pesce spada": ["Xiphias gladius"], "Sarago": ["Diplodus sargus"], "Sarago fasciato": ["Diplodus vulgaris"], "Orata": ["Sparus aurata"],
    "Spigola": ["Dicentrarchus labrax"], "Triglia di scoglio": ["Mullus surmuletus"], "Pagello": ["Pagellus erythrinus"],
    "Mormora": ["Lithognathus mormyrus"], "Tanuta": ["Spondyliosoma cantharus"], "Pagro": ["Pagrus pagrus"], "Seppia": ["Sepia officinalis"],
    "Calamaro": ["Loligo vulgaris"], "Totano": ["Todarodes sagittatus", "Illex coindetii"], "Moscardino": ["Eledone moschata"],
    "Occhiata": ["Oblada melanura"], "Boga": ["Boops boops"], "Salpa": ["Sarpa salpa"], "Sarago pizzuto": ["Diplodus puntazzo"],
    "Sparaglione": ["Diplodus annularis"], "Pagello bastardo": ["Pagellus acarne"], "Pezzogna": ["Pagellus bogaraveo"],
    "Cernia dorata": ["Epinephelus costae"], "Cernia di fondale": ["Polyprion americanus"], "Nasello": ["Merluccius merluccius"],
    "Gallinella": ["Chelidonichthys lucerna"], "Pesce San Pietro": ["Zeus faber"], "Tracina": ["Trachinus draco"], "Perchia": ["Serranus cabrilla"],
    "Tordo": ["Labrus viridis", "Labrus merula", "Labrus mixtus"], "Triglia di fango": ["Mullus barbatus"], "Zerro": ["Spicara smaris"],
    "Pesce balestra": ["Balistes capriscus"], "Rana pescatrice": ["Lophius piscatorius"], "Musdea": ["Phycis blennoides"],
    "Pesce sciabola": ["Lepidopus caudatus"], "Aguglia": ["Belone belone"], "Aguglia imperiale": ["Tetrapturus belone"],
    "Sgombro": ["Scomber scombrus"], "Lanzardo": ["Scomber colias"], "Sugarello": ["Trachurus trachurus"],
    "Alletterato": ["Euthynnus alletteratus"], "Tombarello": ["Auxis rochei"], "Alalunga": ["Thunnus alalunga"], "Leccia": ["Lichia amia"],
    "Leccia stella": ["Trachinotus ovatus"], "Pesce serra": ["Pomatomus saltatrix"],
    "Cefalo": ["Mugil cephalus", "Chelon labrosus", "Chelon auratus", "Chelon ramada", "Chelon saliens"], "Ombrina": ["Umbrina cirrosa"],
}

def day_of(r):
    """(anno, mese, giorno) con 0 dove non si sa; un intervallo vale solo per la parte comune ai due estremi."""
    ev = str(r.get("eventDate") or "")
    ends = [re.match(r"(\d{4})(?:-(\d{2}))?(?:-(\d{2}))?", x.strip()) for x in ev.split("/")[:2]] if ev else []
    if ends and all(ends):
        a, b = [int(x or 0) for x in ends[0].groups()], [int(x or 0) for x in ends[-1].groups()]
        out = []
        for x, y in zip(a, b):
            if x != y: break
            out.append(x)
        y = out[0] if out else max(a[0], b[0])
        return (y, *(out[1:] + [0, 0])[:2])
    n = lambda *k: next((int(float(r[x])) for x in k if str(r.get(x) or "").replace(".", "").isdigit()), 0)
    m = n("month")
    return n("year", "date_year"), m if 1 <= m <= 12 else 0, 0

def usable(r):
    """(lat, lon) se la posizione è buona, altrimenti None."""
    try: la, lo = float(r["decimalLatitude"]), float(r["decimalLongitude"])
    except (KeyError, TypeError, ValueError): return None
    if not (BOX[1] <= la <= BOX[3] and BOX[0] <= lo <= BOX[2]): return None
    try:
        if float(r.get("coordinateUncertaintyInMeters") or 0) > MAX_UNC: return None
    except (TypeError, ValueError): pass
    if abs(la * 10 - round(la * 10)) < 1e-6 and abs(lo * 10 - round(lo * 10)) < 1e-6: return None
    if str(r.get("occurrenceStatus") or "").lower() == "absent" or r.get("basisOfRecord") in ("FOSSIL_SPECIMEN", "FossilSpecimen"): return None
    return la, lo

def weight(year, now): age = now - year; return 1 if age <= 5 else 0.7 if age <= 10 else 0.45 if age <= 20 else 0.25

def group(records, on_land, now):
    """records: (specie, record) → (caselle, conteggio per specie)."""
    names = list(FISH); seen = set(); cells = collections.defaultdict(lambda: collections.Counter()); count = collections.Counter()
    for fish, r in records:
        p = usable(r)
        if not p: continue
        y, m, d = day_of(r)
        if y < FIRST_YEAR or y > now: continue
        key = (fish, round(p[0], 3), round(p[1], 3), y, m, d)
        if key in seen or on_land(*p): continue
        seen.add(key); count[fish] += 1
        cells[(int(p[0] // STEP[0]), int(p[1] // STEP[1]))][(names.index(fish), m)] += weight(y, now)
    return [[i, j, *[x for (f, m), w in sorted(c.items()) for x in (f, m, round(w * 100))]] for (i, j), c in sorted(cells.items())], count

def get(url):
    for k in range(5):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "SailBro-carte"}), timeout=120) as r: return json.load(r)
        except Exception as e:
            err = e; time.sleep(4 * (k + 1))
    raise RuntimeError(f"{url[:140]}: {err}")

W, S, E, N = BOX
WKT = f"POLYGON(({W} {S},{E} {S},{E} {N},{W} {N},{W} {S}))"
def fetch(job):
    fish, name = job; out = []; notes = []
    q = urllib.parse.urlencode
    d = get("https://api.obis.org/v3/occurrence?" + q({"scientificname": name, "geometry": WKT, "size": 10000, "startdate": f"{FIRST_YEAR}-01-01",
        "fields": "decimalLatitude,decimalLongitude,coordinateUncertaintyInMeters,eventDate,date_year,month,occurrenceStatus,basisOfRecord"}))
    out += d.get("results") or []; notes.append(f"OBIS {len(out)}/{d.get('total')}")
    key = get("https://api.gbif.org/v1/species/match?" + q({"name": name, "strict": "true"}))
    k = key.get("acceptedUsageKey") or key.get("usageKey")
    if not k: raise RuntimeError(f"GBIF non conosce {name}: {key}")
    got = 0
    for page in range(PAGES):
        d = get("https://api.gbif.org/v1/occurrence/search?" + q({"taxonKey": k, "geometry": WKT, "limit": 300, "offset": page * 300, "hasCoordinate": "true",
            "hasGeospatialIssue": "false", "occurrenceStatus": "PRESENT", "year": f"{FIRST_YEAR},{datetime.date.today().year}"}))
        rows = d.get("results") or []; got += len(rows)
        out += [{x: r.get(x) for x in ("decimalLatitude", "decimalLongitude", "coordinateUncertaintyInMeters", "eventDate", "year", "month", "basisOfRecord")} for r in rows]
        if d.get("endOfRecords") or not rows: break
    notes.append(f"GBIF {got}/{d.get('count')}")
    return fish, name, out, notes

def main(out, land):
    from shapely.geometry import Point, box, shape
    from shapely.ops import unary_union
    from shapely.prepared import prep
    frame = box(W - 1, S - 1, E + 1, N + 1)
    inland = prep(unary_union([shape(f["geometry"]).buffer(0).intersection(frame) for f in json.load(open(land))["features"]]).buffer(-0.02))
    records = []
    with cf.ThreadPoolExecutor(4) as ex:
        for fish, name, rows, notes in ex.map(fetch, [(f, n) for f, l in FISH.items() for n in l]):
            print(f"{fish:20} {name:26} {' · '.join(notes)}", flush=True); records += [(fish, r) for r in rows]
    today = datetime.date.today()
    cells, count = group(records, lambda la, lo: inland.contains(Point(lo, la)), today.year)
    print("tenuti", sum(count.values()), "caselle", len(cells)); [print(f"  {f:20} {count[f]}") for f in FISH]
    if sum(count.values()) < 5000: sys.exit("troppo pochi avvistamenti: file non aggiornato")
    json.dump({"v": 1, "data": today.isoformat(), "riquadro": BOX, "passo": STEP, "specie": list(FISH), "caselle": cells}, open(out, "w"), separators=(",", ":"), ensure_ascii=False)

if __name__ == "__main__": main(*sys.argv[1:3])
