# Scarica da EMODnet (WCS) la griglia dei fondali di un quadrato con il margine (allineato ai pixel da 1/960°).
# Uso: fetch_bathy.py <lavoro> <id quadrato>  → stampa "percorso W S E N" della finestra scaricata.
import sys, os, time, urllib.request
from common import cell_bbox
WORK, CID = sys.argv[1], sys.argv[2]
RES = 1 / 960; M = 32 * RES
W, S, E, N = cell_bbox(CID)
GW, GS, GE, GN = (round(v / RES) * RES for v in (W - M, S - M, E + M, N + M))
os.makedirs(f"{WORK}/tif", exist_ok=True)
out = f"{WORK}/tif/{CID}.tif"
url = ("https://ows.emodnet-bathymetry.eu/wcs?service=WCS&version=1.0.0&request=GetCoverage&coverage=emodnet:mean&crs=EPSG:4326"
       f"&bbox={GW:.7f},{GS:.7f},{GE:.7f},{GN:.7f}&resx={RES:.10f}&resy={RES:.10f}&format=GeoTIFF")
for attempt in range(8):  # EMODnet a volte risponde 502 sotto carico: si riprova con attese crescenti
    try:
        data = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "SailBro-carte"}), timeout=180).read()
        if data[:2] in (b"II", b"MM"):
            open(out, "wb").write(data); print(out, GW, GS, GE, GN); sys.exit(0)
    except Exception as e:
        print("tentativo", attempt + 1, e, file=sys.stderr)
    time.sleep(10 * (attempt + 1))
sys.exit(1)
