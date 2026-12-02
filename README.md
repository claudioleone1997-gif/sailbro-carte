# SailBro – dati della carta nautica

Dati aperti per la carta nautica dell'app SailBro (uso personale): carta a quadrati, aree marine protette.
Fonti: OpenStreetMap/OpenSeaMap (ODbL), EMODnet, OBIS, GBIF, GeoNames (CC BY), Natural Earth, documenti ufficiali MASE ed enti gestori.

## Come funziona
- `pipeline/`: script della carta a quadrati da mezzo grado (terra, fondali, oggetti, habitat, pesca, assemblaggio).
- `.github/workflows/carta.yml`: costruisce la carta (ogni mese tutto il riquadro, a mano un settore) e la pubblica su
  GitHub Pages (`manifest.json` + `cells/<quadrato>.json.gz`).
- `.github/workflows/documenti.yml`: scarica i documenti ufficiali delle aree marine protette.
