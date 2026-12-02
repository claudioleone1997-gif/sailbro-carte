#!/usr/bin/env bash
# Dati aperti per la carta (oltre a OpenStreetMap): EMODnet (habitat, geologia, attività umane) a blocchi di 2°,
# avvistamenti di specie OBIS/GBIF, nomi GeoNames. Uso: fetch_data.sh <uscita> <W> <S> <E> <N>
set -uo pipefail
OUT="$1"; W="$2"; S="$3"; E="$4"; N="$5"
mkdir -p "$OUT/emodnet" "$OUT/species" "$OUT/geonames"
get() { curl -sS -m 180 --retry 3 --retry-delay 5 -A "SailBro-carte" -o "$1" "$2"; }
# WFS a pagine da 1000 oggetti, un file per blocco.
wfs() { # base layer bbox(lat,lon,lat,lon) nomefile
  local f="$OUT/emodnet/$4.json" i=0 n
  rm -f "$f".part*
  while [ $i -lt 30000 ]; do
    get "$f.part$i" "$1?service=WFS&version=2.0.0&request=GetFeature&typeNames=$2&outputFormat=application/json&count=1000&startIndex=$i&bbox=$3,urn:ogc:def:crs:EPSG::4326" || break
    n=$(jq '.features | length' "$f.part$i" 2>/dev/null || echo 0)
    [ "$n" -lt 1000 ] && break
    i=$((i + 1000))
  done
  jq -s '{type: "FeatureCollection", features: (map(.features // []) | add)}' "$f".part* > "$f" 2>/dev/null || true
  rm -f "$f".part*
  gzip -9 -f "$f" 2>/dev/null || true
}
H=https://ows.emodnet-humanactivities.eu/wfs
B=https://ows.emodnet-seabedhabitats.eu/geoserver/emodnet_view/wfs
G=https://drive.emodnet-geology.eu/geoserver/gtk/wfs
for la in $(seq $(python3 -c "import math;print(int(math.floor($S/2)*2))") 2 $(python3 -c "import math;print(int(math.floor($N/2)*2))")); do
  for lo in $(seq $(python3 -c "import math;print(int(math.floor($W/2)*2))") 2 $(python3 -c "import math;print(int(math.floor($E/2)*2))")); do
    bb="$la,$lo,$((la + 2)),$((lo + 2))"; tag="${la}_${lo}"
    for L in emodnet:marineprotectedareas emodnet:munitionspoly emodnet:sigcables emodnet:cicacables emodnet:bathingwaters emodnet:wwshipwrecks emodnet:heritageshipwrecks; do wfs $H $L "$bb" "$L-$tag"; done
    for L in seagrass_eov_poly_2025 coralligenous_hab_poly_2025 coralligenous_platforms_poly_2025; do wfs $B "emodnet_view:$L" "$bb" "emodnet_view:$L-$tag"; done
    for L in gtk:seabed_substrate_250k gtk:seabed_substrate_100k; do wfs $G $L "$bb" "$L-$tag"; done
    echo "blocco $tag: $(ls "$OUT/emodnet" | wc -l) file"
  done
done
# Avvistamenti di specie nell'area (OBIS fino a 10000, GBIF a pagine da 300 fino a 3000).
WKT="POLYGON(($W%20$S,$E%20$S,$E%20$N,$W%20$N,$W%20$S))"
for SP in "Epinephelus marginatus" "Dentex dentex" "Seriola dumerili" "Diplodus sargus" "Diplodus vulgaris" "Sparus aurata" "Dicentrarchus labrax" \
          "Thunnus thynnus" "Xiphias gladius" "Octopus vulgaris" "Sepia officinalis" "Loligo vulgaris" "Pagrus pagrus" "Pagellus erythrinus" "Sciaena umbra" \
          "Mullus surmuletus" "Scorpaena scrofa" "Coryphaena hippurus" "Sarda sarda" "Lithognathus mormyrus" "Conger conger" "Muraena helena" "Sphyraena viridensis" "Spondyliosoma cantharus"; do
  f=$(echo "$SP" | tr ' ' '_'); q=$(echo "$SP" | sed 's/ /%20/g')
  get "$OUT/species/obis-$f.json" "https://api.obis.org/v3/occurrence?scientificname=$q&geometry=$WKT&size=10000" && gzip -9 -f "$OUT/species/obis-$f.json"
  for off in 0 300 600 900 1200 1500 1800 2100 2400 2700; do
    get "$OUT/species/gbif-$f-$off.json" "https://api.gbif.org/v1/occurrence/search?scientificName=$q&geometry=$WKT&limit=300&offset=$off&hasCoordinate=true" || break
    n=$(jq '.results | length' "$OUT/species/gbif-$f-$off.json" 2>/dev/null || echo 0)
    gzip -9 -f "$OUT/species/gbif-$f-$off.json"
    [ "$n" -lt 300 ] && break
  done
done
# Nomi geografici GeoNames dei Paesi nel riquadro (CC BY).
for C in IT FR MT HR SI ME AL TN BA GR; do
  if get "$OUT/geonames/$C.zip" "https://download.geonames.org/export/dump/$C.zip" && unzip -o -q "$OUT/geonames/$C.zip" "$C.txt" -d "$OUT/geonames"; then
    awk -F'\t' -v s="$S" -v n="$N" -v w="$W" -v e="$E" '$5 >= s && $5 <= n && $6 >= w && $6 <= e && ($7 == "U" || $7 == "H" || $7 == "T" || $7 == "L")' "$OUT/geonames/$C.txt" > "$OUT/geonames/$C.tsv"
    rm -f "$OUT/geonames/$C.txt" "$OUT/geonames/$C.zip"
  fi
done
du -sh "$OUT"/*
