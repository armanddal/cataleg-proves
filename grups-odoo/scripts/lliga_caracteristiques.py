#!/usr/bin/env python3
"""Lliga cada diapositiva de característiques (slides-pagines.yaml) amb la seva pàgina de la tarifa publicada.

Regla (Sergi 30/11): les pàgines de característiques han de ser com a l'original (mida de lletra, fotos amb marc i número en quadret),
i el que s'editi a Google Slides ha de manar. Per tant: mentre la diapositiva diu el mateix que l'original i ningú l'ha tocada, surt la
pàgina original; quan s'edita (la seva empremta canvia), surt la diapositiva.

Només es lliguen les diapositives amb el text equivalent al de l'original (mateixes paraules i mateixos números); les altres es llisten.
Escriu dades/caracteristiques-original.yaml i assets/pagines-originals/caracteristiques.pdf (només les pàgines lligades).
Cal executar-lo al Mac (necessita la tarifa original sencera) i les diapositives baixades a treball/slides/:
    python scripts/lliga_caracteristiques.py [--tarifa ~/dev/tarifa-nova/cataleg_original_web.pdf]
Tornar-lo a executar després d'editar diapositives NO les torna a l'original si el text ha canviat."""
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
    t = pg.get_text('text', clip=fitz.Rect(0, 2.7 * CM, pg.rect.width, pg.rect.height - 1.5 * CM))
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
    for w in list(sa):
        m = next((v for v in sb if difflib.SequenceMatcher(None, w, v).ratio() >= .85 and re.sub(r'\D', '', w) == re.sub(r'\D', '', v)), None)
        if m:
            sa.remove(w); sb.remove(m); continue
        for i, v in enumerate(sb):          # una paraula partida en dues en una de les extraccions
            v2 = next((u for u in sb[i + 1:] + sb[:i] if v + u == w), None)
            if v2:
                sa.remove(w); sb.remove(v); sb.remove(v2); break
    junt = ''.join(sb)
    for w in list(sa):
        if len(w) >= 4 and w in junt:
            sa.remove(w); junt = junt.replace(w, '', 1)
    sb = [junt] if len(junt) > 3 else []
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
    cache = {}
    mapa = yaml.safe_load(open(os.path.join(ROOT, 'slides-pagines.yaml'), encoding='utf8'))
    lligades, no = {}, []
    pagines = {}      # índex original -> índex dins del PDF de sortida
    for grup, claus in mapa.items():
        for clau, sid in claus.items():
            f = os.path.join(ROOT, 'treball', 'slides', f'{sid}.pdf')
            if not os.path.exists(f):
                no.append((grup, clau, sid, 'sense còpia baixada')); continue
            s = fitz.open(f)
            w = paraules(s[0]); n = sum(w.values())
            if n < 20:
                no.append((grup, clau, sid, 'diapositiva sense text comparable')); continue
            for i in grups.get(int(grup), []):
                cache.setdefault(i, paraules(orig[i]))
            cands = grups.get(int(grup), [])
            if not cands:
                no.append((grup, clau, sid, 'grup no trobat a la tarifa')); continue
            i = max(cands, key=lambda j: 2 * sum((w & cache[j]).values()) / (n + sum(cache[j].values()) + 1e-9))
            sa, sb = diferencies(w, cache[i])
            if sa or sb:
                no.append((grup, clau, sid, f'text diferent de la pàg. {i + 1}: només a la diapositiva {sa[:6]}, només a l\'original {[x[:40] for x in sb]}')); continue
            lligades.setdefault(int(grup), {})[str(clau)] = {'pagina': pagines.setdefault(i, len(pagines)), 'tarifa': i + 1, 'empremta': empremta(f)}
    out = fitz.open()
    for i, _ in sorted(pagines.items(), key=lambda x: x[1]):
        out.insert_pdf(orig, from_page=i, to_page=i, links=False, annots=False)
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
