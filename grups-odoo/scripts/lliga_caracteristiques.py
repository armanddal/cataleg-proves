#!/usr/bin/env python3
"""Lliga cada diapositiva de característiques (slides-pagines.yaml) amb la seva pàgina de la tarifa publicada.

Regla (Sergi 30/11): les pàgines de característiques han de ser com a l'original (mida de lletra, fotos amb marc i número en quadret),
i el que s'editi a Google Slides ha de manar. Per tant: mentre la diapositiva diu el mateix que l'original i ningú l'ha tocada, surt la
pàgina original; quan s'edita (la seva empremta canvia), surt la diapositiva.

Només es lliguen les diapositives amb el text equivalent al de l'original (mateixes paraules i mateixos números); les altres es llisten.
Escriu dades/caracteristiques-original.yaml i assets/pagines-originals/caracteristiques.pdf (només les pàgines lligades).
Cal executar-lo al Mac (necessita la tarifa original sencera) i les diapositives baixades a treball/slides/:
    python scripts/lliga_caracteristiques.py [--tarifa ~/dev/tarifa-nova/cataleg_original_web.pdf]
DESPRÉS D'EXECUTAR-LO cal tornar a passar «scripts/pegat_650x350_g2.py <caracteristiques.pdf> <sortida>» (la mida de la graella del G2, que es perd en regenerar).
Tornar-lo a executar després d'editar diapositives NO les torna a l'original si el text ha canviat.
dades/caracteristiques-forcades.yaml: diapositives amb un error de contingut que es lliguen igualment a la pàgina de la tarifa indicada
(mentre ningú no corregeixi la diapositiva: si se n'edita, l'empremta canvia i surt la diapositiva)."""
import argparse, collections, difflib, hashlib, json, os, re, sys, unicodedata
import fitz
import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
from caracteristiques import empremta

CM = 72 / 2.54


def paraules(pg):
    """Paraules del cos (sense capçalera ni peu), comparables entre l'export de Slides i la tarifa: les lligadures («ti», «tt», «fi»...)
    s'extreuen malament a totes dues, així que es treuen les lletres t, i, f, l i els dígits enganxats dins d'una paraula."""
    # el peu («Grupo N - AAAA/MM» i el número) es treu per contingut: a la tarifa l'última línia de text arriba a tocar del peu
    # i un retall fix de 1,5 cm la deixava fora (G4 p4-5, 1/12)
    baix = pg.rect.height - 1.5 * CM
    peu = [w for w in pg.get_text('words', clip=fitz.Rect(0, pg.rect.height - 3 * CM, pg.rect.width, pg.rect.height)) if w[4] == 'Grupo']
    if peu: baix = min(w[1] for w in peu) - 1
    t = pg.get_text('text', clip=fitz.Rect(0, 2.7 * CM, pg.rect.width, baix))
    t = re.sub(r'-[ \t]*\n', '', t)
    t = unicodedata.normalize('NFKD', t).lower().replace('&', '')
    t = ''.join(c for c in t if not unicodedata.combining(c))
    out = []
    for w in t.split():
        w = ''.join(c for c in w if c.isascii() and c.isalnum() and c not in 'tifl')
        w = re.sub(r'(?<=[a-z])\d(?=[a-z])', '', w)
        if len(w) >= 2:
            out.append(w)
    return collections.Counter(out)


def diferencies(a, b):
    """(paraules de la diapositiva que no són a l'original, paraules de l'original que no són a la diapositiva), tolerant petites
    diferències d'extracció (paraula partida o amb una lligadura mal llegida)."""
    sa, sb = list((a - b).elements()), list((b - a).elements())
    # a la tarifa les lligadures («tt», «ti») sovint s'extreuen com a xifres enganxades a la paraula («ac2», «6me», «s2un22ror2»):
    # en una paraula de l'original amb 2 lletres o més, les xifres són brossa i es treuen (a la diapositiva, no: allà una xifra és dada)
    brossa = lambda v: re.sub(r'\d', '', v) if sum(c.isalpha() for c in v) >= 2 and any(c.isdigit() for c in v) else v
    junk = [brossa(v) for v in sb if brossa(v) != v]
    sb = [brossa(v) for v in sb]
    for w in list(sa):
        if w in sb:
            sa.remove(w); sb.remove(w); continue
        # una lligadura també surt com una lletra de més (g, d, v o h): «ed»/«ved», «boom»/«bovom»
        m = next((v for v in sb if (difflib.SequenceMatcher(None, w, v).ratio() >= .85 and re.sub(r'\D', '', w) == re.sub(r'\D', '', v))
                  or (len(v) == len(w) + 1 and len(w) >= 2 and any(v[:k] + v[k + 1:] == w and v[k] in 'gdvh' for k in range(len(v))))), None)
        if m:
            sa.remove(w); sb.remove(m); continue
        for i, v in enumerate(sb):          # una paraula partida en dues en una de les extraccions
            v2 = next((u for u in sb[i + 1:] + sb[:i] if v + u == w), None)
            if v2:
                sa.remove(w); sb.remove(v); sb.remove(v2); break
    junt = ''.join(v for v in sb if not (v.isdigit() and int(v) <= 30))     # els números d'etiqueta (a sota) no compten
    junt_brossa = ''.join(v for v in junk if v in sb)       # paraules curtes: només dins d'una paraula de l'original amb lligadures
    for w in sorted(sa, key=len, reverse=True):
        if len(w) >= 4 and w in junt:
            sa.remove(w); junt = junt.replace(w, '', 1); junt_brossa = junt_brossa.replace(w, '', 1)
        elif len(w) >= 2 and not w.isdigit() and w in junt_brossa:
            sa.remove(w); junt = junt.replace(w, '', 1); junt_brossa = junt_brossa.replace(w, '', 1)
    sb = [junt] if len(junt) > (6 if not sa else 3) else []      # restes curtes només a l'original: trossos de paraules partides per lligadures
    # els números solts de 1 a 30 són les etiquetes de les fotos (a l'original van enganxats a una paraula o són dibuix)
    etiqueta = lambda w: w.isdigit() and int(w) <= 30
    sa = [w for w in sa if not etiqueta(w)]
    sb = [w for w in sb if not etiqueta(w)]
    lletres = lambda ws: sorted(c for w in ws for c in w if c.isalpha())
    if sa and lletres(sa) == lletres(sb):       # les mateixes lletres, només enganxades d'una altra manera
        return [], []
    return sa, sb


def grups_tarifa(doc):
    """{grup: [índexs de pàgina]} a partir del peu «Grupo N - AAAA/MM»."""
    out = collections.defaultdict(list)
    for i, pg in enumerate(doc):
        m = re.search(r'Grupo\s+(\d+)\s*-', pg.get_text())
        if m:
            out[int(m.group(1))].append(i)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--tarifa', default=os.path.expanduser('~/dev/tarifa-nova/cataleg_original_web.pdf'))
    a = ap.parse_args()
    orig = fitz.open(a.tarifa)
    grups = grups_tarifa(orig)
    fonts = {}        # altres documents d'origen (clau «font» de caracteristiques-forcades.yaml), p. ex. l'edició nova del G11 (Sergi 26/11: mana)
    cache = {}
    mapa = yaml.safe_load(open(os.path.join(ROOT, 'slides-pagines.yaml'), encoding='utf8'))
    f_forc = os.path.join(ROOT, 'dades', 'caracteristiques-forcades.yaml')
    forcades = (yaml.safe_load(open(f_forc, encoding='utf8')) or {}) if os.path.exists(f_forc) else {}
    lligades, no = {}, []
    pagines = {}      # índex original -> índex dins del PDF de sortida
    for grup, claus in mapa.items():
        for clau, sid in claus.items():
            f = os.path.join(ROOT, 'treball', 'slides', f'{sid}.pdf')
            if not os.path.exists(f):
                no.append((grup, clau, sid, 'sense còpia baixada')); continue
            s = fitz.open(f)
            w = paraules(s[0]); n = sum(w.values())
            if n < 20 and not forcades.get(int(grup), {}).get(str(clau)):
                no.append((grup, clau, sid, 'diapositiva sense text comparable')); continue
            for i in grups.get(int(grup), []):
                cache.setdefault(i, paraules(orig[i]))
            cands = grups.get(int(grup), [])
            if not cands:
                no.append((grup, clau, sid, 'grup no trobat a la tarifa')); continue
            i = max(cands, key=lambda j: 2 * sum((w & cache[j]).values()) / (n + sum(cache[j].values()) + 1e-9))
            sa, sb = diferencies(w, cache[i])
            forc = forcades.get(int(grup), {}).get(str(clau))
            if forc and forc.get('font'):
                font, i = forc['font'], forc['tarifa'] - 1
                if font not in fonts: fonts[font] = fitz.open(os.path.join(ROOT, 'treball', font))
                print(f'FORÇADA {grup} {clau} -> {font} pàg. {i + 1}')
                lligades.setdefault(int(grup), {})[str(clau)] = {'pagina': pagines.setdefault((font, i), len(pagines)), 'tarifa': i + 1, 'edicio': 'nova', 'empremta': empremta(f)}
                continue
            if forc:        # la diapositiva té un error de contingut (p. ex. castellà a la columna E): surt l'original, que és el bo
                i, sa, sb = forc['tarifa'] - 1, [], []
                print(f'FORÇADA {grup} {clau} -> pàg. {forc["tarifa"]}: {forc.get("motiu", "")}')
            if sa or sb:
                no.append((grup, clau, sid, f'text diferent de la pàg. {i + 1}: només a la diapositiva {sa[:6]}, només a l\'original {[x[:40] for x in sb]}')); continue
            lligades.setdefault(int(grup), {})[str(clau)] = {'pagina': pagines.setdefault(i, len(pagines)), 'tarifa': i + 1, 'empremta': empremta(f)}
    out = fitz.open()
    for i, _ in sorted(pagines.items(), key=lambda x: x[1]):
        doc, i = (fonts[i[0]], i[1]) if isinstance(i, tuple) else (orig, i)
        out.insert_pdf(doc, from_page=i, to_page=i, links=False, annots=False)
    out.save(os.path.join(ROOT, 'assets', 'pagines-originals', 'caracteristiques.pdf'), garbage=4, deflate=True)
    with open(os.path.join(ROOT, 'dades', 'caracteristiques-original.yaml'), 'w', encoding='utf8') as fo:
        fo.write('# Generat per scripts/lliga_caracteristiques.py. Diapositives que surten com la pàgina de la tarifa original mentre no s\'editin.\n')
        fo.write('# grup -> clau de slides-pagines.yaml -> pàgina (0 = 1a de caracteristiques.pdf), pàgina de la tarifa i empremta de la diapositiva.\n')
        yaml.safe_dump(lligades, fo, sort_keys=True, allow_unicode=True)
    print(f'lligades {sum(len(v) for v in lligades.values())}, sense lligar {len(no)}, pàgines {len(pagines)}')
    for g, v in sorted(lligades.items()):
        print(f'  G{g}: {len(v)} lligades de {len(mapa[g])}')
    for x in no:
        print('NO', *x)


if __name__ == '__main__':
    main()
