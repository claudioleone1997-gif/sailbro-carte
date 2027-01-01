# SailBro – dati della carta nautica

Dati aperti per la carta nautica dell'app SailBro (uso personale): carta a quadrati, aree marine protette.
Fonti: OpenStreetMap/OpenSeaMap (ODbL), EMODnet, OBIS, GBIF, GeoNames (CC BY), Natural Earth, documenti ufficiali MASE ed enti gestori.

## Come funziona
- `pipeline/`: script della carta a quadrati da mezzo grado (terra, fondali, oggetti, habitat, pesca, assemblaggio).
- `.github/workflows/carta.yml`: costruisce la carta (ogni mese tutto il riquadro, a mano un settore) e la pubblica su
  GitHub Pages (`manifest.json` + `cells/<quadrato>.json.gz`).
- `.github/workflows/documenti.yml`: scarica i documenti ufficiali delle aree marine protette.

## Confini d'acqua (ramo `acqua`)

Ogni giorno `meteo/acqua.py` ricava dalla clorofilla di Copernicus Marine i confini tra acque diverse, per il voto Pesca di SailBro.
Generated using E.U. Copernicus Marine Service Information; https://doi.org/10.48670/moi-00297, https://doi.org/10.48670/moi-00298, https://doi.org/10.48670/mds-00358
