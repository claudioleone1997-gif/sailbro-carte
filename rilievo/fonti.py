# Scarica le fonti del rilievo: griglia e indice di qualità EMODnet 2024 a riquadri di due gradi, griglie EMODnet ad alta risoluzione, fogli MaGIC.
# Si riprende da dove era rimasto. Uso: fonti.py <manifest.json della carta> <dati>
import json, os, subprocess, sys, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
OWS, UA = "https://ows.emodnet-bathymetry.eu", {"User-Agent": "SailBro-carte"}
def get(url, path, least=1000):
    if os.path.exists(path) and os.path.getsize(path) >= least: return
    for k in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=900) as r, open(path + ".t", "wb") as f:
                while b := r.read(1 << 20): f.write(b)
            if os.path.getsize(path + ".t") >= least: os.replace(path + ".t", path); return
        except Exception as e: print("tentativo", k + 1, os.path.basename(path), e, file=sys.stderr)
    raise SystemExit("non scaricato: " + url)
def main(manifest, out):
    cells = [(int(c[:4]) / 100, int(c[5:]) / 100) for c in json.load(open(manifest))["cells"]]; blocks = sorted({(int(s // 2 * 2), int(w // 2 * 2)) for s, w in cells if 34 <= s < 46 and 6 <= w < 20}); jobs = []
    for d in ("base", "q", "hrz"): os.makedirs(f"{out}/{d}", exist_ok=True)
    for a, o in blocks:
        jobs.append((f"{OWS}/wcs?service=WCS&version=2.0.1&request=GetCoverage&format=image/tiff&CoverageId=emodnet__mean&subset=Lat({a},{a+2})&subset=Long({o},{o+2})", f"{out}/base/{a}_{o}.tif", 1_000_000))
        jobs.append((f"{OWS}/wfs?service=WFS&version=2.0.0&request=GetFeature&typeNames=emodnet:quality_index&outputFormat=application/json&srsName=EPSG:4326&bbox={a},{o},{a+2},{o+2},urn:ogc:def:crs:EPSG::4326", f"{out}/q/{a}_{o}.json", 1000))
    get(f"{OWS}/wfs?service=WFS&version=2.0.0&request=GetFeature&typeNames=emodnet:hr_bathymetry_area&outputFormat=application/json&srsName=EPSG:4326", f"{out}/hr.json")
    for f in json.load(open(f"{out}/hr.json"))["features"]:
        g = f["geometry"]; p = [x for q in ([g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]) for x in q[0]]; x0, x1, y0, y1 = min(x for x, _ in p), max(x for x, _ in p), min(y for _, y in p), max(y for _, y in p)
        if any(x0 < w + .5 and x1 > w and y0 < s + .5 and y1 > s for s, w in cells):
            u = f["properties"]["download_url"]; jobs.append((urllib.parse.quote(u, safe=":/"), f"{out}/hrz/{os.path.basename(u).replace(' ', '_')}", 1000))
    with ThreadPoolExecutor(4) as t: list(t.map(lambda j: get(*j), sorted(set(jobs))))
    if not os.path.exists(f"{out}/magic/MaGIC-1"):
        subprocess.run(["git", "clone", "-q", "--depth", "1", "--filter=blob:none", "--no-checkout", "https://github.com/pcm-dpc/MaGIC", f"{out}/magic"], check=True)
        subprocess.run(["git", "sparse-checkout", "set", "--no-cone", "/MaGIC-1/fogli/dati/*/grid/*.xyz"], cwd=f"{out}/magic", check=True); subprocess.run(["git", "checkout", "-q"], cwd=f"{out}/magic", check=True)
if __name__ == "__main__": main(*sys.argv[1:3])
