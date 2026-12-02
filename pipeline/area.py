# Riquadro da elaborare: un settore, «tutto» o l'area di prova. Stampa "W S E N".
import sys
from common import BOX, SECTORS
a = sys.argv[1] if len(sys.argv) > 1 else "tutto"
if a == "tutto": b = BOX
elif a == "prova-egadi": b = (11.9, 37.85, 12.85, 38.25)
elif "," in a: b = tuple(map(float, a.split(",")))  # blocco "W,S,E,N" (lavoro in parallelo)
else: b = next(x for k, _, x in SECTORS if k == a)
print(*b)

