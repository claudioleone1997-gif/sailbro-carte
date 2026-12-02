#!/usr/bin/env bash
# OpenStreetMap/OpenSeaMap del riquadro (estratti Geofabrik dei Paesi che lo toccano), solo gli oggetti utili alla
# carta, esportati in GeoJSONSeq per osm.py. Uso: osm_extract.sh <uscita> <W> <S> <E> <N>
set -euo pipefail
OUT="$1"; W="$2"; S="$3"; E="$4"; N="$5"
mkdir -p "$OUT" pbf
GF=https://download.geofabrik.de
for p in europe/italy/isole europe/italy/sud europe/italy/centro europe/italy/nord-est europe/italy/nord-ovest europe/malta europe/croatia europe/slovenia europe/montenegro europe/albania europe/bosnia-herzegovina \
         europe/france/corse europe/france/provence-alpes-cote-d-azur africa/tunisia europe/greece; do
  f="pbf/$(echo $p | tr '/' '-').osm.pbf"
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
  # già scaricato questo mese (cache di GitHub Actions): non si riscarica
  if [ -s "$f" ] && [ -n "$(find "$f" -mtime -25)" ]; then echo "in cache $p"; continue; fi
  ( for try in 1 2 3; do curl -sSfL --retry 3 --speed-limit 100000 --speed-time 90 -o "$f.tmp" "$GF/$p-latest.osm.pbf" && mv "$f.tmp" "$f" && break; echo "riprovo $p"; done; echo "ok $p $(du -h $f | cut -f1) $(date +%T)" ) &
done
wait  # i download vanno in parallelo (Geofabrik limita la velocità per connessione)
ls -la pbf
mkdir -p box
for f in pbf/*.osm.pbf; do osmium extract --overwrite -b "$W,$S,$E,$N" -s smart "$f" -o "box/$(basename ${f%.osm.pbf}).pbf"; done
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
