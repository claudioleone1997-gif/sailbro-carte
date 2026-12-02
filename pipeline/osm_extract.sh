#!/usr/bin/env bash
# OpenStreetMap/OpenSeaMap del riquadro (estratti Geofabrik dei Paesi che lo toccano), solo gli oggetti utili alla
# carta, esportati in GeoJSONSeq per osm.py. Uso: osm_extract.sh <uscita> <W> <S> <E> <N>
set -euo pipefail
OUT="$1"; W="$2"; S="$3"; E="$4"; N="$5"
mkdir -p "$OUT" pbf
GF=https://download.geofabrik.de
for p in europe/italy europe/malta europe/croatia europe/slovenia europe/montenegro europe/albania europe/bosnia-herzegovina \
         europe/france/corse europe/france/provence-alpes-cote-d-azur africa/tunisia europe/greece; do
  f="pbf/$(basename $p).osm.pbf"
  # solo i Paesi che toccano l'area richiesta (bbox approssimati)
  case "$p" in
    europe/greece) awk "BEGIN{exit !($E > 19.3 && $S < 40.0)}" || continue ;;
    africa/tunisia) awk "BEGIN{exit !($S < 37.6 && $W < 11.6)}" || continue ;;
    europe/malta) awk "BEGIN{exit !($S < 36.2 && $E > 14.1 && $W < 14.7)}" || continue ;;
    europe/france/*) awk "BEGIN{exit !($N > 41.3 && $W < 10.0)}" || continue ;;
    europe/croatia|europe/slovenia|europe/bosnia-herzegovina) awk "BEGIN{exit !($E > 13.4 && $N > 42.3)}" || continue ;;
    europe/montenegro|europe/albania) awk "BEGIN{exit !($E > 18.4 && $N > 39.6)}" || continue ;;
    europe/italy) awk "BEGIN{exit !($E > 6.6 && $W < 18.6)}" || continue ;;
  esac
  curl -sSfL --retry 3 -o "$f" "$GF/$p-latest.osm.pbf" && echo "ok $p $(du -h $f | cut -f1)"
done
for f in pbf/*.osm.pbf; do osmium extract --overwrite -b "$W,$S,$E,$N" -s smart "$f" -o "${f%.osm.pbf}.box.pbf"; done
osmium merge --overwrite pbf/*.box.pbf -o area.osm.pbf
osmium tags-filter --overwrite area.osm.pbf \
  nwr/natural=coastline,peak,cape,bay,rock,reef,shoal,beach,cliff,islet,strait,saddle,volcano,hill,water,wood,scrub,wetland,bare_rock,sand,heath,grassland,cave_entrance,arch,stack \
  nwr/place nwr/seamark:type nwr/seamark:name \
  nwr/leisure=marina,slipway,nature_reserve,swimming_area,park,golf_course,stadium,pitch \
  nwr/man_made=pier,breakwater,groyne,lighthouse,tower,mast,communications_tower,chimney,water_tower,crane,windmill,beacon,cross \
  w/highway=motorway,trunk,primary,secondary,tertiary,unclassified,residential,living_street,pedestrian,service,track \
  nwr/building w/railway=rail,narrow_gauge,light_rail nwr/aeroway=aerodrome,runway,apron,helipad w/waterway=river,stream,canal w/route=ferry \
  nwr/landuse=residential,harbour,aquaculture,industrial,salt_pond,forest,cemetery,commercial,retail,military,quarry,vineyard,orchard,olive_grove,farmyard,greenhouse_horticulture,railway,port,farmland,meadow,allotments \
  nwr/amenity=place_of_worship,ferry_terminal,fuel,dive_centre nwr/sport=scuba_diving nwr/shop=dive \
  nwr/boundary=protected_area nwr/protect_class nwr/power=cable,generator nwr/telecom nwr/submarine nwr/location=underwater \
  nwr/waterway=fuel nwr/historic=castle,tower,fort,lighthouse,monument,church,archaeological_site,ruins,watchtower,wreck \
  nwr/harbour nwr/mooring nwr/anchorage \
  -o filtered.osm.pbf
osmium export --overwrite filtered.osm.pbf -f geojsonseq -a type,id -x print_record_separator=false -o "$OUT/osm.geojsonseq"
ls -la "$OUT"
