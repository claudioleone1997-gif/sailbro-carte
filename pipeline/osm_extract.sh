#!/usr/bin/env bash
# OpenStreetMap/OpenSeaMap del riquadro (estratti Geofabrik dei Paesi che lo toccano), solo gli oggetti utili alla
# carta, esportati in GeoJSONSeq per osm.py. Uso: osm_extract.sh <uscita> <W> <S> <E> <N>
set -euo pipefail
OUT="$1"; W="$2"; S="$3"; E="$4"; N="$5"
mkdir -p "$OUT" pbf
GF=https://download.geofabrik.de
FR=http://download.openstreetmap.fr/extracts
# Riserva su openstreetmap.fr (solo Italia e Francia): se Geofabrik non risponde si scaricano le singole regioni.
fr_regions() {
  case "$1" in
    europe/italy/isole) echo "europe/italy/sicilia europe/italy/sardegna" ;;
    europe/italy/sud) echo "europe/italy/abruzzo europe/italy/molise europe/italy/campania europe/italy/puglia europe/italy/basilicata europe/italy/calabria" ;;
    europe/italy/centro) echo "europe/italy/toscana europe/italy/umbria europe/italy/marche europe/italy/lazio" ;;
    europe/italy/nord-est) echo "europe/italy/veneto europe/italy/friuli_venezia_giulia europe/italy/emilia_romagna europe/italy/trentino_alto_adige" ;;
    europe/italy/nord-ovest) echo "europe/italy/liguria europe/italy/piemonte europe/italy/lombardia europe/italy/valle_aosta" ;;
    europe/france/corse) echo "europe/france/corse" ;;
    europe/france/provence-alpes-cote-d-azur) echo "europe/france/provence_alpes_cote_d_azur" ;;
  esac
}
# Un file, con tentativi distanziati (30 s, 60 s, 120 s, 240 s): mai raffiche di richieste sui server delle fonti.
fetch() { # url destinazione
  for wait in ${FETCH_WAITS:-30 60 120 240} 0; do
    curl -sSfL --speed-limit 100000 --speed-time 90 -o "$2.tmp" "$1" && mv "$2.tmp" "$2" && return 0
    rm -f "$2.tmp"; [ "$wait" -gt 0 ] && { echo "riprovo tra ${wait}s: $1"; sleep "$wait"; }
  done
  return 1
}
get_region() { # percorso Geofabrik
  local p="$1" f="pbf/$(echo $1 | tr '/' '-').osm.pbf"
  if fetch "$GF/$p-latest.osm.pbf" "$f"; then echo "ok $p $(du -h $f | cut -f1)"; return 0; fi
  local alt; alt=$(fr_regions "$p")
  [ -z "$alt" ] && { echo "MANCANTE $p (Geofabrik non risponde, nessuna riserva)"; return 1; }
  echo "Geofabrik non risponde per $p: uso openstreetmap.fr"
  for r in $alt; do
    local g="pbf/fr-$(echo $r | tr '/' '-').osm.pbf"
    [ -s "$g" ] && [ -n "$(find "$g" -mtime -25)" ] && continue
    fetch "$FR/$r-latest.osm.pbf" "$g" || { echo "MANCANTE $r"; return 1; }
    echo "ok (riserva) $r $(du -h $g | cut -f1)"
  done
}
NEEDED=()
for p in europe/italy/isole europe/italy/sud europe/italy/centro europe/italy/nord-est europe/italy/nord-ovest europe/malta europe/croatia europe/slovenia europe/montenegro europe/albania europe/bosnia-herzegovina \
         europe/france/corse europe/france/provence-alpes-cote-d-azur africa/tunisia europe/greece; do
  # solo i Paesi che toccano l'area richiesta (bbox approssimati)
  case "$p" in
    europe/greece) awk "BEGIN{exit !($E > 19.3 && $S < 40.0)}" || continue ;;
    africa/tunisia) awk "BEGIN{exit !($S < 37.6 && $W < 11.6)}" || continue ;;
    europe/malta) awk "BEGIN{exit !($S < 36.2 && $E > 14.1 && $W < 14.7)}" || continue ;;
    europe/france/*) awk "BEGIN{exit !($N > 41.3 && $W < 10.0)}" || continue ;;
    europe/croatia|europe/slovenia|europe/bosnia-herzegovina) awk "BEGIN{exit !($E > 13.4 && $N > 42.3)}" || continue ;;
    europe/montenegro|europe/albania) awk "BEGIN{exit !($E > 18.4 && $N > 39.6)}" || continue ;;
    europe/italy/isole) awk "BEGIN{exit !($W < 15.8 && $E > 8.0 && $S < 41.4 && $N > 35.4)}" || continue ;;
    europe/italy/sud) awk "BEGIN{exit !($W < 18.6 && $E > 13.0 && $S < 42.9 && $N > 37.8)}" || continue ;;
    europe/italy/centro) awk "BEGIN{exit !($W < 14.0 && $E > 9.6 && $S < 44.5 && $N > 41.1)}" || continue ;;
    europe/italy/nord-est) awk "BEGIN{exit !($W < 13.95 && $E > 9.1 && $S < 47.1 && $N > 43.7)}" || continue ;;
    europe/italy/nord-ovest) awk "BEGIN{exit !($W < 10.7 && $E > 6.6 && $S < 46.7 && $N > 43.7)}" || continue ;;
  esac
  NEEDED+=("$p")
done
# Già scaricati questo mese (cache di GitHub Actions), da Geofabrik o con la riserva completa: non si riscaricano.
have() {
  local f="pbf/$(echo $1 | tr '/' '-').osm.pbf"
  [ -s "$f" ] && [ -n "$(find "$f" -mtime -25)" ] && return 0
  local alt; alt=$(fr_regions "$1"); [ -z "$alt" ] && return 1
  for r in $alt; do local g="pbf/fr-$(echo $r | tr '/' '-').osm.pbf"; { [ -s "$g" ] && [ -n "$(find "$g" -mtime -25)" ]; } || return 1; done
}
TODO=()
for p in "${NEEDED[@]}"; do if have "$p"; then echo "in cache $p"; else TODO+=("$p"); fi; done
# Al massimo 3 download insieme.
printf '%s\n' "${TODO[@]}" | grep . | xargs -r -P 3 -I{} bash -c "$(declare -f fetch fr_regions get_region); GF=$GF FR=$FR FETCH_WAITS=\"${FETCH_WAITS:-30 60 120 240}\" get_region {}" || true
# Controllo finale: senza tutti gli estratti la carta sarebbe incompleta, quindi ci si ferma.
missing=0
for p in "${NEEDED[@]}"; do have "$p" || { echo "ERRORE: estratto mancante $p"; missing=1; }; done
[ "$missing" = 0 ] || exit 1
# Con la riserva usata, il file Geofabrik vecchio della stessa zona non serve: si usa solo il più recente.
for p in "${NEEDED[@]}"; do
  f="pbf/$(echo $p | tr '/' '-').osm.pbf"; alt=$(fr_regions "$p")
  if [ -n "$alt" ] && [ -s "pbf/fr-$(echo ${alt%% *} | tr '/' '-').osm.pbf" ] && [ -s "$f" ] && [ -z "$(find "$f" -mtime -25)" ]; then rm -f "$f"; fi
done
ls -la pbf
mkdir -p box
for p in "${NEEDED[@]}"; do
  f="pbf/$(echo $p | tr '/' '-').osm.pbf"
  if [ -s "$f" ] && [ -n "$(find "$f" -mtime -25)" ]; then files="$f"; else files=$(for r in $(fr_regions "$p"); do echo "pbf/fr-$(echo $r | tr '/' '-').osm.pbf"; done); fi
  for x in $files; do osmium extract --overwrite -b "$W,$S,$E,$N" -s smart "$x" -o "box/$(basename ${x%.osm.pbf}).pbf"; done
done
osmium merge --overwrite box/*.pbf -o area.osm.pbf && rm -rf box
echo "estrazione $(date +%T)"
# 1) Mare e segnalamenti, isole, coste, aree protette: in tutto il riquadro.
osmium tags-filter --overwrite area.osm.pbf \
  nwr/natural=coastline,cape,bay,rock,reef,shoal,beach,cliff,islet,strait,cave_entrance,arch,stack \
  nwr/place=island,islet nwr/seamark:type nwr/seamark:name \
  nwr/leisure=marina,slipway,nature_reserve,swimming_area nwr/man_made=pier,breakwater,groyne,lighthouse,beacon \
  w/route=ferry nwr/landuse=harbour,aquaculture,salt_pond nwr/amenity=ferry_terminal,fuel,dive_centre nwr/sport=scuba_diving nwr/shop=dive \
  nwr/boundary=protected_area nwr/protect_class nwr/power=cable nwr/submarine nwr/location=underwater nwr/waterway=fuel \
  nwr/harbour nwr/mooring nwr/anchorage nwr/historic=wreck \
  -o sea.osm.pbf
# 2) Terra nella fascia costiera (~15 km): centri, cime, punti cospicui, strade, uso del suolo.
if [ -f band15.geojson ]; then osmium extract --overwrite -p band15.geojson -s smart area.osm.pbf -o land15.osm.pbf; else cp area.osm.pbf land15.osm.pbf; fi
osmium tags-filter --overwrite land15.osm.pbf \
  nwr/natural=peak,hill,volcano,saddle,water,wood,scrub,wetland,bare_rock,sand,heath,grassland nwr/place \
  nwr/leisure=park,golf_course,stadium,pitch nwr/man_made=tower,mast,communications_tower,chimney,water_tower,crane,windmill,cross \
  w/highway=motorway,trunk,primary,secondary,tertiary,unclassified,residential,living_street,pedestrian,service,track \
  w/railway=rail,narrow_gauge,light_rail nwr/aeroway=aerodrome,runway,apron,helipad w/waterway=river,stream,canal \
  nwr/landuse=residential,industrial,forest,cemetery,commercial,retail,military,quarry,vineyard,orchard,olive_grove,farmyard,greenhouse_horticulture,railway,port,farmland,meadow,allotments \
  nwr/amenity=place_of_worship nwr/telecom nwr/power=generator \
  nwr/historic=castle,tower,fort,lighthouse,monument,church,archaeological_site,ruins,watchtower nwr/building=church,cathedral,chapel,tower \
  -o land.osm.pbf
# 3) Edifici solo vicino alla costa (~2,5 km).
if [ -f band2.geojson ]; then osmium extract --overwrite -p band2.geojson -s smart area.osm.pbf -o land2.osm.pbf; else cp area.osm.pbf land2.osm.pbf; fi
osmium tags-filter --overwrite land2.osm.pbf nwr/building -o buildings.osm.pbf
osmium merge --overwrite sea.osm.pbf land.osm.pbf buildings.osm.pbf -o filtered.osm.pbf
rm -f land15.osm.pbf land2.osm.pbf sea.osm.pbf land.osm.pbf buildings.osm.pbf
osmium export --overwrite filtered.osm.pbf -f geojsonseq -a type,id -x print_record_separator=false -o "$OUT/osm.geojsonseq"
ls -la "$OUT"
