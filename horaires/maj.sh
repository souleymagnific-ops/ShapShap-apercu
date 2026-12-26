#!/bin/bash
# maj.sh <models/france du site> : va chercher les horaires officiels du jour, les greffe sur le réseau de l'appli, relit la livraison, et la range. Si la relecture échoue, rien ne change.
# La version, c'est l'heure de la livraison (AAMMJJHH) : une livraison ne change plus une fois en ligne, deux passages le même jour font deux dossiers.
# Lancé par GitHub (.github/workflows/horaires.yml du site) ou à la main. NEUF=<dossier déjà réduit> et NAT=<gtfs nationaux décompressés> : sans rien télécharger.
set -euo pipefail
ICI=$(cd "$(dirname "$0")" && pwd); F=$(cd "$1" && pwd); V=${VERSION:-$(TZ=Europe/Paris date +%y%m%d%H)}; T=$(mktemp -d); cd "$T"
va() { curl -sS -L --fail --retry 5 --retry-delay 20 --max-time 600 -A 'ShapShap (donnees ouvertes)' -o "$2" "$1"; }
if [ -z "${NEUF:-}" ]; then va https://eu.ftp.opendatasoft.com/stif/GTFS/IDFM-gtfs.zip idfm.zip; python3 "$ICI/reseau-idf.py" idfm.zip neuf; rm -rf idfm.zip gtfs; NEUF=$T/neuf; fi
if [ -z "${NAT:-}" ]; then
  NAT=$T/nat; mkdir -p nat/sncf nat/eurostar nat/trenitalia nat/renfe
  va https://eu.ftp.opendatasoft.com/sncf/plandata/Export_OpenData_SNCF_GTFS_NewTripId.zip sncf.zip; unzip -q sncf.zip -d nat/sncf
  # ces trois-là ne doivent pas empêcher le reste d'arriver
  va https://integration-storage.dm.eurostar.com/gtfs-prod/gtfs_static_commercial_v2.zip e.zip && unzip -q e.zip -d nat/eurostar || echo 'Eurostar absent'
  va https://thello.axelor.com/public/gtfs/gtfs.zip t.zip && unzip -q t.zip -d nat/trenitalia || echo 'Trenitalia absent'
  va https://ssl.renfe.com/gtransit/Fichero_AV_INT/Renfe_AVE_Int.zip r.zip && unzip -q r.zip -d nat/renfe || echo 'Renfe absent'
fi
python3 "$ICI/greffe.py" "$F/idf" "$NEUF" "$T/idf" "$V"
python3 "$ICI/greffe-nat.py" "$F/nat" "$NAT" "$T/fr" "$F/idf/horaires.json" "$(TZ=Europe/Paris date +%F)" 62
python3 "$ICI/controle.py" "$F/idf" "$F/nat" "$T/idf" "$T/fr"
for d in idf:idf fr:nat; do mkdir -p "$F/${d#*:}/h"; rm -rf "$F/${d#*:}/h/$V"; mv "$T/${d%%:*}" "$F/${d#*:}/h/$V"; done
python3 - "$F" "$V" <<'P'
import sys, json, gzip, pathlib
F, V = pathlib.Path(sys.argv[1]), sys.argv[2]; z = lambda f: json.loads(gzip.decompress(f.read_bytes())); a, b = z(F / f'idf/h/{V}/reseau.json.gz'), z(F / f'nat/h/{V}/nat.json.gz')
(F / 'idf/horaires.json').write_text(json.dumps({'idf': V, 'nat': V, 'jusqu': [a['au'], b['au']]}))
P
# on garde la livraison d'avant : une appli ouverte s'en sert peut-être encore
for d in idf nat; do ls -d "$F/$d/h/"*/ | sort | head -n -2 | xargs -r rm -rf; done
cat "$F/idf/horaires.json"; echo; du -sh "$F"/idf/h/* "$F"/nat/h/*; rm -rf "$T"
