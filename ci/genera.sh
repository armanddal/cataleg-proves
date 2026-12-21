#!/usr/bin/env bash
# Genera TOT el catàleg des d'Odoo Staging (només lectura) a sortida/web/. Sense estat previ: cada cop es refà de zero.
# Variables obligatòries: ODOO_URL, ODOO_DB, ODOO_USER, ODOO_API_KEY.  Opcionals: CHROME_BIN, PYTHON.
set -euo pipefail
ARREL="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ARREL"
PY="${PYTHON:-python3}"
# Els generadors de grup criden `python3` a seques: que sigui el mateix intèrpret (venv) que aquest
export PATH="$(dirname "$(command -v "$PY")"):$PATH"
T0=$(date +%s)

for v in ODOO_URL ODOO_DB ODOO_USER ODOO_API_KEY; do
  [ -n "${!v:-}" ] || { echo "ERROR: falta la variable $v" >&2; exit 2; }
done
case "$ODOO_URL" in *.dev.odoo.com*) ;; *) echo "ERROR: ODOO_URL ha de ser d'Staging (.dev.odoo.com)" >&2; exit 2;; esac

# Estat net: res de generacions anteriors
rm -rf sortida cataleg-viu/estat cataleg-viu/treball cataleg-viu/web grups-odoo/treball
mkdir -p sortida/web cataleg-viu/treball/grups grups-odoo/treball

export CATALEG_WEB="$ARREL/sortida/web"
echo "== Generant grups i muntant el catàleg (tot, des d'Odoo) =="
"$PY" cataleg-viu/actualitza.py --tot

# NO linealitzar (qpdf --linearize): amb el PDF linealitzat, pdf.js (disableAutoFetch + Range) fa ~240 peticions
# seguides de 256 KB i el visor tarda 20 s a obrir-se amb xarxa normal; sense linealitzar en fa 15 i triga ~2 s
# (mesurat 18/12/2026, mateix PDF, 80 ms de latència). L'original de tarifa.eurast.com tampoc és linealitzat.
# Objectes del PDF en object streams (qpdf --object-streams=generate): MuPDF desa cada pàgina al costat del seu
# contingut i els diccionaris de pàgina queden escampats per 278 dels 297 trossos de 256 KB; pdf.js en llegeix
# molts en obrir-lo i el visor baixava 64 MB (245 peticions, 24 s amb 80 ms de latència). Agrupats: 8 peticions
# i 2,6 s, pàgines idèntiques (mesurat 21/12/2026). Sense linealitzar, com abans.
echo "== Agrupant els objectes del PDF (object streams) =="
qpdf --object-streams=generate sortida/web/cataleg.pdf sortida/web/cataleg.pdf.os || [ $? -eq 3 ]  # 3 = només avisos
mv sortida/web/cataleg.pdf.os sortida/web/cataleg.pdf
echo "== Comprovant el PDF (sense linealitzar) =="
qpdf --check sortida/web/cataleg.pdf | tail -2
pdfinfo sortida/web/cataleg.pdf | grep -E "Pages|Optimized|File size"

echo "== Comprovant el resultat =="
"$PY" ci/comprova.py

touch sortida/web/.nojekyll
echo "== Fet: $(du -sh sortida/web | cut -f1) a sortida/web, cataleg.pdf $(du -h sortida/web/cataleg.pdf | cut -f1), en $(( $(date +%s) - T0 )) s =="
