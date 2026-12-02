# Quadrati (da cells.json) dentro un riquadro W S E N: riscrive cells.json con solo quelli (lavoro di un blocco).
import sys, json
from common import cell_bbox
WORK = sys.argv[1]; W, S, E, N = map(float, sys.argv[2:6])
cells = [c for c in json.load(open(f"{WORK}/cells.json")) if W <= cell_bbox(c)[0] < E and S <= cell_bbox(c)[1] < N]
json.dump(cells, open(f"{WORK}/cells.json", "w"))
print(len(cells))
