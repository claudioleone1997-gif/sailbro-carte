# Elenco dei blocchi da elaborare in parallelo (matrice di GitHub Actions), in JSON.
# «tutto»: 16 blocchi con i bordi su multipli di 0,5° (ogni quadrato in un solo blocco); altrimenti l'area indicata.
import sys, json
a = sys.argv[1] if len(sys.argv) > 1 else "tutto"
if a != "tutto":
    print(json.dumps([{"name": a, "area": a, "parts": 4}])); sys.exit()
LON = [0.0, 9.5, 13.0, 16.5, 30.0]  # bordi esterni larghi: nessun quadrato del riquadro resta fuori
LAT = [30.0, 38.5, 41.5, 44.5, 50.0]
# Blocchi troppo pesanti per la memoria di un server GitHub (Sardegna occidentale: oltre 500.000 oggetti OSM) si
# dividono in due metà nord/sud, con il bordo su un multiplo di 0,5°, e girano con 2 processi invece di 4 (le coste
# della Gallura richiedono circa 4 GB per processo).
SPLIT = {"b10": 40.0}
out = []
for i in range(4):
    for j in range(4):
        name = f"b{i}{j}"
        if name in SPLIT:
            m = SPLIT[name]
            out.append({"name": f"{name}s", "area": f"{LON[j]},{LAT[i]},{LON[j+1]},{m}", "parts": 2})
            out.append({"name": f"{name}n", "area": f"{LON[j]},{m},{LON[j+1]},{LAT[i+1]}", "parts": 2})
        else:
            out.append({"name": name, "area": f"{LON[j]},{LAT[i]},{LON[j+1]},{LAT[i+1]}", "parts": 4})
print(json.dumps(out))
