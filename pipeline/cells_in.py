# Quadrati (da cells.json) dentro un riquadro W S E N: riscrive cells.json con solo quelli (lavoro di un blocco).
import sys, json
from common import cell_bbox
WORK = sys.argv[1]; W, S, E, N = map(float, sys.argv[2:6])
# Sovrapposizione stretta: un settore prende tutti i quadrati che tocca; i blocchi di «tutto» hanno i bordi sui
# confini dei quadrati, quindi ogni quadrato finisce in un solo blocco.
ov = lambda b: b[0] < E and b[2] > W and b[1] < N and b[3] > S
cells = [c for c in json.load(open(f"{WORK}/cells.json")) if ov(cell_bbox(c))]
json.dump(cells, open(f"{WORK}/cells.json", "w"))
print(len(cells))
