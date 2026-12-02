# Elenco dei blocchi da elaborare in parallelo (matrice di GitHub Actions), in JSON.
# «tutto»: 16 blocchi con i bordi su multipli di 0,5° (ogni quadrato in un solo blocco); altrimenti l'area indicata.
import sys, json
a = sys.argv[1] if len(sys.argv) > 1 else "tutto"
if a != "tutto":
    print(json.dumps([{"name": a, "area": a}])); sys.exit()
LON = [6.4, 9.5, 13.0, 16.5, 19.4]
LAT = [35.3, 38.5, 41.5, 44.5, 47.2]
out = []
for i in range(4):
    for j in range(4):
        out.append({"name": f"b{i}{j}", "area": f"{LON[j]},{LAT[i]},{LON[j+1]},{LAT[i+1]}"})
print(json.dumps(out))
