#!/usr/bin/env python3
"""Lliga les pàgines de producte i d'accessoris del catàleg amb la seva pàgina de la tarifa publicada i en prepara el «fons».

El fons és la pàgina publicada SENSE capçalera, peu ni taules (el text s'esborra de debò, no només es tapa: cap preu vell queda dins el PDF).
Porta, vectorial, tot el que l'extracció del .pub perd: mida i lloc de les fotos, etiquetes i fletxes, insígnies (VOLT, GAS, GN, temperatura),
caixes amb l'ull, plànols amb mides, avisos. renderitza.py hi posa a sobre les taules generades d'Odoo (preus i dades vius) al lloc exacte de les
publicades. Una pàgina només es lliga si:
  - tots els seus codis són dins les taules de la pàgina publicada, i
  - cap codi de la zona de fotos publicada ha deixat d'existir al catàleg.
I al render només es fa servir mentre els codis i les fotos d'Odoo siguin els mateixos que en lligar-la; si no, surt la pàgina generada i s'avisa.

Les pàgines de producte es lliguen de dues maneres alhora. «preus»: si la taula publicada diu el mateix que Odoo (diferencies()), es conserva sencera, amb
els seus dibuixos (motor, llamp, vapor, Ø, tipus de fred, files separadores), i només s'hi escriuen els preus. «taules»: la taula es genera d'Odoo; és la que
surt quan algú canvia una dada a Odoo després de lligar-la (empremta_dades).

Ús: python3 scripts/fons_original.py --tarifa cataleg_original_web.pdf [--grups 4 5 6]
Escriu dades/fons-original.yaml i assets/pagines-originals/fons-gN.pdf. Fa servir l'última lectura d'Odoo (treball/estat_odoo_gN.json).
"""
import argparse, collections, os, re, sys, types
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import pymupdf, yaml
import renderitza as R, grup_util as U
from lliga_caracteristiques import grups_tarifa

CM = 72 / 2.54
SENSE = {2, 3}      # G2 i G3: pàgines validades pel client, no es toquen
TAULA_ODOO = {1}      # productes sempre amb la taula d'Odoo: el G1 el va revisar així el client
CAP_CM, PEU_CM = 2.0, 28.62      # les taules publicades baixen fins a 28,56 cm; el peu comença a 28,7
CODI = re.compile(r'(?=(?:.*\d){3})[A-Z0-9]{6,10}$')


def centre(w): return pymupdf.Point((w[0] + w[2]) / 2, (w[1] + w[3]) / 2)


def rect_cm(q, marge=0): return pymupdf.Rect(q['x'] * CM - marge, q['y'] * CM - marge, (q['x'] + q['w']) * CM + marge, (q['y'] + q['h']) * CM + marge)


def taules_de(p): return [t for t in p.get('taules') or [] if t['format'] == 'taula_producte']


def linies_h(pg):
    """Vores horitzontals dibuixades de la pàgina: [(y, x0, x1)]."""
    out = []
    for d in pg.get_drawings():
        if not d.get('color') and min(d.get('fill') or (1,)) > .97: continue      # farciments blancs: no es veuen
        for it in d['items']:
            if it[0] == 'l' and abs(it[1].y - it[2].y) < .6: out.append((it[1].y, min(it[1].x, it[2].x), max(it[1].x, it[2].x)))
            elif it[0] == 're': out += [(it[1].y0, it[1].x0, it[1].x1), (it[1].y1, it[1].x0, it[1].x1)]
    return out


def rect_taula(paraules, rects, codis, linies):
    """Rectangle (pt) d'una taula a la pàgina publicada: la unió dels requadres del .pub que porten els seus codis, retallada a la vora de baix de l'última
    fila (el requadre del .pub és un marc de text, sovint més llarg que la taula, i a sota hi pot haver fotos)."""
    usats, ys = [], []
    for r in rects:
        dins = [w for w in paraules if w[4] in codis and centre(w) in r]
        if dins: usats.append(r); ys += [(centre(w).y, centre(w).x) for w in dins]
    # files d'articles que ja no hi són: el requadre arriba fins a l'última, que també s'ha d'esborrar
    xs = {round(x) for _, x in ys}
    ys += [(centre(w).y, centre(w).x) for w in paraules if CODI.match(w[4]) and any(centre(w) in r for r in usats) and any(abs(centre(w).x - x) < 14 for x in xs)]
    trobats = {w[4] for w in paraules if w[4] in codis and any(centre(w) in r for r in usats)}
    if trobats != codis or not usats: return None, []
    r = pymupdf.Rect(usats[0])
    for x in usats[1:]: r |= x
    puja = [centre(w).y for w in paraules if w[4] == '€' and r.x0 < centre(w).x < r.x1 and r.y0 - 45 < centre(w).y < r.y0]      # el marc comença a mitja capçalera (G11 p72)
    if puja and not any(w[4] == '€' and centre(w) in r for w in paraules): r.y0 = max((y for y, a, b in linies if min(puja) - 40 < y < min(puja) and b - a > 20), default=min(puja) - 14) - 1
    eu = [centre(w).y for w in paraules if w[4] == '€' and centre(w) in r]      # el marc també pot portar etiquetes de fotos amb codis: la taula comença al «€»
    y_, x_ = max(ys); y0_ = min((y for y, _ in ys if not eu or y > min(eu)), default=min(y for y, _ in ys))
    # vora de dalt dibuixada: el marc de text pot començar més amunt que la taula
    dalt = [y for y, _, _ in linies if r.y0 - 4 < y < y0_ - 12 and sum(max(0, min(b, r.x1) - max(a, r.x0)) for y2, a, b in {(round(q[0]), round(q[1]), round(q[2])) for q in linies} if abs(y2 - y) < 1.6) > .7 * r.width]
    if dalt and min(dalt) > r.y0 + 6: r.y0 = min(dalt) - 3
    ys = sorted(set(round(y, 1) for y, _ in ys)); pas = sorted(b - a for a, b in zip(ys, ys[1:]) if b - a > 4)
    sota = [y for y, a, b in linies if y_ + 3 < y < y_ + 34 and a - 1 <= x_ <= b + 1]
    if not sota: sota = [y for y, a, b in linies if y_ + 34 <= y < min(y_ + 90, r.y1 + 2) and a - 1 <= x_ <= b + 1]      # última fila de cel·les unides
    r.y1 = min(sota) + 1 if sota else min(r.y1, y_ + (pas[len(pas) // 2] / 2 if pas else 9) + 1)
    return r, usats


def preus_pagina(paraules, codis, rects, compartit=False):
    """Mode «preus»: lloc del preu imprès de cada codi, {codi: [rect]}, o None si un codi no en té o queda algun preu d'un article que ja no hi és (no es
    podria actualitzar). El preu és el primer número a la dreta del codi que té a sobre, dins la mateixa taula, un «€»."""
    euros = [w for w in paraules if w[4] == '€']; out, usats, tots_n = {}, set(), {}
    num = re.compile(r'(\d{1,3}(\.\d{3})*|\d{4,5})(,\d{1,2})?$')
    for r in rects:
        dins = [w for w in paraules if centre(w) in r and w[1] < PEU_CM * CM]; eu = [e for e in euros if centre(e) in r]
        nums = [w for w in dins if num.match(w[4]) and any(abs(centre(w).x - centre(e).x) < 11 and e[1] < w[1] for e in eu)]
        for n in nums:      # un número sense cap codi a l'esquerra (el requadre d'una referència) no és un preu
            if any(CODI.match(w[4]) and w[2] < n[0] and abs(centre(w).y - centre(n).y) < 6 for w in dins): tots_n[n[:4]] = n[4]
        for w in dins:
            if w[4] not in codis: continue
            dreta = sorted([n for n in nums if n[0] > w[2] and abs(centre(n).y - centre(w).y) < 6], key=lambda n: n[0])
            if dreta and (compartit or dreta[0][:4] not in usats): out.setdefault(w[4], []).append(pymupdf.Rect(dreta[0][:4])); usats.add(dreta[0][:4])
    falten = sorted(codis - set(out)); sobren = [t for k, t in tots_n.items() if k not in usats]
    if falten: return None, f'sense preu imprès: {falten[:6]}'
    return (None, f'preus sense article {sobren[:6]}') if sobren else (out, '')


def valors_diferents(taules, paraules, rects):
    """Valors de les taules d'Odoo que no surten a la fila del seu codi a la pàgina publicada, paraula per paraula (sense els requadres E / F ni els números).
    Les xifres han de ser a la fila; les paraules, a la taula (la publicada parteix textos en files o els posa a la capçalera)."""
    net = lambda x: str(x).upper().replace('×', 'X'); out = []
    codi = lambda p: CODI.match(p) and not re.match(r'\d+(X\d+)+$', p)      # «176X325X40» és una mida
    for t in taules:
        for r in t['files']:
            for suf in ('', '_2', '_3', '_4'):
                c = r['cel_les'].get('codi' + suf); w0 = next((w for w in paraules if w[4] == c and any(abs(centre(n).y - centre(w).y) < 5 and n[0] > w[2] for n in paraules)), None)
                if not c or not w0: continue
                quadre = next((q for q in rects if centre(w0) in q), None)
                # sense els codis («400» és dins de 4005000P) ni la taula del costat; una xifra ha de ser-hi sencera
                mots = [net(w[4]) for w in paraules if abs(centre(w).y - centre(w0).y) < 14 and not codi(net(w[4])) and (not quadre or centre(w) in quadre)]
                codis_f = ' '.join(net(w[4]) for w in paraules if abs(centre(w).y - centre(w0).y) < 14 and codi(net(w[4])))      # columnes que són llistes de codis
                fila = ''.join(mots); hi_es = lambda p: p in codis_f if codi(p) else any(re.search(r'(?<![\d.,])' + re.escape(p) + r'(?![\d]|[.,]\d)', m) for m in mots + [' '.join(mots)]) if re.search(r'\d', p) else p in fila
                tot = ''.join(net(w[4]) for w in paraules if quadre and centre(w) in quadre)
                for k, v in r['cel_les'].items():
                    if k.startswith(('codi', 'preu')) or (k[-2:] in ('_2', '_3', '_4')) != bool(suf) or (suf and not k.endswith(suf)): continue
                    v = v.get('es') if isinstance(v, dict) else v
                    if not isinstance(v, str): continue
                    ps = [p for p in re.sub(r'□ ?\d*', ' ', net(v)).split() if len(p) > 1 or p.isdigit()]
                    if any(not hi_es(p) and (re.search(r'\d', p) or p not in tot) for p in ps): out.append(v)
    return out


def diferencies(taules, paraules, preus):
    """Xifres de les taules d'Odoo que la fila publicada del seu codi (la que porta el preu) no diu: [(codi, columna, valor)]. Una cel·la unida val per a
    totes les seves files: el valor pot ser en una altra fila si entremig no n'hi ha cap altre a la mateixa columna. «Ø 380x605» = 380x380x605."""
    net = lambda x: re.sub(r'\s+', ' ', str(x).upper().replace('×', 'X').replace('’', "'")); out = []
    for t in taules:
        for r in t['files']:
            for suf in ('', '_2', '_3', '_4'):
                c = r['cel_les'].get('codi' + suf)
                if not c or c not in preus: continue
                y0 = centre(preus[c][0]).y
                for k, v in r['cel_les'].items():
                    if k.startswith(('codi', 'preu')) or (k[-2:] in ('_2', '_3', '_4')) != bool(suf) or (suf and not k.endswith(suf)): continue
                    v = v.get('es') if isinstance(v, dict) else v
                    if not isinstance(v, str): continue
                    v_ = re.sub(r'^(\d+)X\1X(\d+)$', r'\1X\2', net(v)) if not any(net(w[4]) == net(v) for w in paraules) else net(v)
                    for p in [p for p in re.sub(r'□ ?\d*', ' ', v_).split() if re.search(r'\d', p)]:
                        for w in (w for w in paraules if p == net(w[4]).lstrip('Ø') or (len(p) > 2 and p in net(w[4]))):
                            y = centre(w).y
                            if abs(y - y0) < 9: break
                            if abs(y - y0) < 75 and not any(x is not w and x[0] < w[2] and x[2] > w[0] and min(y0 - 9, y + 3) < centre(x).y < max(y0 + 9, y - 3) and abs(centre(x).y - y) > 7
                                                            and re.search(r'\d', x[4]) and net(x[4]) != p for x in paraules): break
                        else: out.append((c, k, v)); break
    return out


def pestanyes(pg):
    """Pestanyes que pengen de la capçalera publicada: la de la sèrie («SERIE 5», «BAR23», «FAST») i les de mida («10 GN 1/1»): [(rect, text)]."""
    out = []
    for d in pg.get_drawings():
        r = pymupdf.Rect(d['rect'])
        if not d.get('fill') or min(d['fill']) > .9 or not 2.2 * CM < r.y1 < 2.75 * CM or any((r & q).get_area() > .5 * r.get_area() for q, _ in out): continue
        if (r.x0 < 1 * CM and abs(r.width - 3 * CM) < .15 * CM) or (r.x0 > 3.6 * CM and 1.2 * CM < r.y0 < CAP_CM * CM and r.width > 2 * CM):
            r.y0 = max(0, r.y0); out.append((r, re.sub(r'\s+', ' ', pg.get_text('text', clip=r)).strip()))
    return sorted(out, key=lambda x: x[0].x0)


def neteja(doc, k, taules, alemany, tabs, fons_taula=False, y_peu=PEU_CM):
    """Esborra de la pàgina k la capçalera, el peu i les taules (text de debò, dibuix i un blanc al damunt)."""
    pg = doc[k]
    # logos i icones de la capçalera i del peu publicats
    for im in pg.get_image_info(xrefs=True):
        b = pymupdf.Rect(im['bbox'])
        if im['xref'] and not any(centre(b) in q for q in tabs) and ((b.y1 < CAP_CM * CM + 2 and b.y1 - b.y0 < CAP_CM * CM) or (b.x1 < 3.8 * CM and b.y1 < 2.6 * CM) or b.y0 > y_peu * CM - 3):
            try: pg.delete_image(im['xref'])
            except Exception: pass
    W, H = pg.rect.width, CAP_CM * CM
    cap, x = [], 0      # la franja sencera menys les pestanyes
    for q in tabs:
        cap.append(pymupdf.Rect(x, 0, q.x0 - .5, H)); x = q.x1 + .5
        if q.y0 > 1: cap.append(pymupdf.Rect(q.x0 - .5, 0, x, q.y0 - .5))
    cap.append(pymupdf.Rect(x, 0, W, H))
    zones = cap + [ pymupdf.Rect(0, y_peu * CM, pg.rect.width, pg.rect.height)] + (list(taules) if not fons_taula else [])
    for r in zones: pg.add_redact_annot(r, fill=(1, 1, 1))
    for r in taules if fons_taula else []: pg.add_redact_annot(r, fill=False)      # només el preu: el color de la cel·la es queda
    for r in alemany: pg.add_redact_annot(r, fill=False)
    pg.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE, graphics=pymupdf.PDF_REDACT_LINE_ART_REMOVE_IF_COVERED)


def linies_alemany(pg, zona_fora):
    """El text alemany (marca «D» i el que la segueix a la mateixa línia; «D ZUBEHÖR» de les caixes d'accessoris): alemany només al G1."""
    out = []
    for b in pg.get_text('dict')['blocks']:
        for l in b.get('lines', []):
            j = next((j for j, x in enumerate(l['spans']) if x['text'].strip() == 'D' and 'Gamekeys' in x['font']), None)
            r = pymupdf.Rect(l['bbox'])
            if j is not None: r.x0 = l['spans'][j]['bbox'][0]
            elif re.search(r'ZUBEH', ''.join(x['text'] for x in l['spans'])): r.x0 -= 14
            else: continue
            if not any(r.intersects(z) for z in zona_fora): out.append(pymupdf.Rect(r.x0, r.y0 + 2, r.x1 + 2, r.y1 - 2))
    return out


def corregeix(doc, canvis, etiquetes=False):
    """Codis mal escrits a la tarifa publicada: s'esborren i es tornen a escriure bé, amb la mateixa mida.
    etiquetes: només el de més amunt de la pàgina (l'etiqueta de la foto), no el de la taula."""
    for pg in doc:
        ws = [w for w in pg.get_text('words') if w[4] in canvis]
        if etiquetes: ws = [w for w in ws if w[1] < min(x[1] for x in ws if x[4] == w[4]) + 2]
        if not ws: continue
        for w in ws: pg.add_redact_annot(pymupdf.Rect(w[0], w[1] + 1, w[2], w[3] - 1), fill=False)
        pg.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE, graphics=pymupdf.PDF_REDACT_LINE_ART_NONE)
        for w in ws:
            t = canvis[w[4]]; fs = (w[3] - w[1]) * .78; a = pymupdf.get_text_length(t[:4], 'hebo', fs); b = pymupdf.get_text_length(t[4:], 'helv', fs)
            k = (w[2] - w[0]) / (a + b) if etiquetes else min(1, (w[2] - w[0] + 2) / (a + b)); fs *= k; y = w[3] - (w[3] - w[1]) * .24; x = (w[0] + w[2]) / 2 - (a + b) * k / 2
            pg.insert_text((x, y), t[:4], fontsize=fs, fontname='hebo'); pg.insert_text((x + a * k, y), t[4:], fontsize=fs, fontname='helv')


def posa_valors(viu, valors):
    """Valors que a Odoo són uns altres que a la publicada i que manen (dades/fons-excepcions.yaml «valors»): a la fila de cada codi, la xifra publicada
    s'esborra i s'escriu la d'Odoo. {pàgina: {codi: {publicada: odoo}}}"""
    for n, cc in valors.items():
        pg = viu[n - 1]; ws = pg.get_text('words'); fets = []
        for c, vv in cc.items():
            for a, b in vv.items():
                w = {(w[0], w[1]): w for q in ws if q[4] == str(c) for w in ws if w[4] == str(a) and abs(centre(w).y - centre(q).y) < 6}
                assert len(w) == 1, (n, c, a, len(w))
                w = next(iter(w.values())); fets.append((w, str(b))); pg.add_redact_annot(pymupdf.Rect(w[0], w[1] + 1, w[2], w[3] - 1), fill=False)
        pg.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE, graphics=pymupdf.PDF_REDACT_LINE_ART_NONE)
        for w, t in fets:
            fs = (w[3] - w[1]) * .92; pg.insert_text(((w[0] + w[2] - pymupdf.get_text_length(t, 'helv', fs)) / 2, w[3] - (w[3] - w[1]) * .2), t, fontsize=fs, fontname='helv')


def main():
    R.SENSE_FONS = True      # les pàgines tal com les dona Odoo
    ap = argparse.ArgumentParser(); ap.add_argument('--tarifa', required=True); ap.add_argument('--grups', type=int, nargs='*', default=[g for g in range(1, 17) if g not in SENSE])
    a = ap.parse_args()
    viu = pymupdf.open(a.tarifa); gr = {g: list(v) for g, v in grups_tarifa(viu).items()}
    f_cfg = os.path.join(ROOT, 'dades', 'fons-original.yaml')
    cfg = (yaml.safe_load(open(f_cfg, encoding='utf8')) or {}) if os.path.exists(f_cfg) else {}
    f_exc = os.path.join(ROOT, 'dades', 'fons-excepcions.yaml')
    exc = (yaml.safe_load(open(f_exc, encoding='utf8')) or {}) if os.path.exists(f_exc) else {}
    for g, font in (exc.get('altres_pagines') or {}).items():      # pàgines d'una edició més nova del grup: passen davant de la publicada
        with pymupdf.open(os.path.join(ROOT, 'assets', 'pagines-originals', font)) as d_:
            n0 = len(viu); viu.insert_pdf(d_, links=False, annots=False); gr[g] = list(range(n0, len(viu))) + gr[g]
    corregeix(viu, {str(k): str(v) for k, v in (exc.get('canvis') or {}).items()})
    for n, cc in (exc.get('etiquetes') or {}).items(): corregeix([viu[n - 1]], {str(k): str(v) for k, v in cc.items()}, True)
    for n, rr in (exc.get('esborra') or {}).items():
        for q in rr: viu[n - 1].add_redact_annot(pymupdf.Rect([v * CM for v in q]), fill=(1, 1, 1))
        viu[n - 1].apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_PIXELS, graphics=pymupdf.PDF_REDACT_LINE_ART_REMOVE_IF_COVERED)
    posa_valors(viu, exc.get('valors') or {})
    dades = {}
    for g in range(1, 17):
        dades[g] = R.prepara(types.SimpleNamespace(grup=g, estat=None, cache_estat=True, data=None, preu=[], sense=[], pagines='odoo'))[0]
    tots = {c for d in dades.values() for p in d['pagines'] for t in taules_de(p) for c in R.codis_taula(t)}
    for g in a.grups:
        if g in SENSE: continue
        par = {i: viu[i].get_text('words') for i in gr[g]}; mots = {i: {w[4] for w in ws} for i, ws in par.items()}
        orig = {}      # pàgina publicada -> requadres del .pub de totes les seves taules
        for p in U.carrega_dades(g)['pagines']:
            cod = {c for t in taules_de(p) for c in R.codis_taula(t)}
            if not cod: continue
            i = max(par, key=lambda j: (len(cod & mots[j]), '€' in mots[j]))
            if len(cod & mots[i]) >= .5 * len(cod): orig.setdefault(i, []).extend(rect_cm(t['pos'], 3) for t in taules_de(p) if (t.get('pos') or {}).get('h'))
        pags = [p for p in dades[g]['pagines'] if p['tipus'] in ('producte', 'accessoris') and taules_de(p)]
        grups_p = []      # pàgines generades seguides que a la tarifa són una sola pàgina: es tornen a ajuntar
        for p in pags:
            cod = {c for t in taules_de(p) for c in R.codis_taula(t)}
            i = max(par, key=lambda j: (len(cod & mots[j]), '€' in mots[j]))      # una pàgina de text també pot citar els codis: la bona té preus
            if not cod - {str(c) for c in (exc.get('files_noves') or {}).get(i + 1) or []} <= mots[i]: i = None
            if grups_p and i is not None and grups_p[-1][0] == i: grups_p[-1][1].append(p)
            else: grups_p.append((i, [p]))
        doc = pymupdf.open(); ent = []; no = []
        for i, ps in grups_p:
            nom = f'g{g} {"+".join(str(p["n"]) for p in ps)} ({R.titol_curt(ps[0])})'
            if i is None: no.append(f'{nom}: cap pàgina publicada amb tots els codis'); continue
            if (i + 1) in (exc.get('fora') or {}): no.append(f'{nom}: pàg. {i + 1}, {exc["fora"][i + 1]}'); continue
            taules = [t for p in ps for t in taules_de(p)]; codis = {c for t in taules for c in R.codis_taula(t)}
            noves = {str(c) for c in (exc.get('files_noves') or {}).get(i + 1) or []} & codis; codis -= noves      # files afegides a una taula publicada
            rects = orig.get(i) or []; lin = linies_h(viu[i]); res = []; usats = []; motiu = ''
            for t in taules:
                r, u = rect_taula(par[i], rects, set(R.codis_taula(t)) - noves, lin)
                if r is not None and noves & set(R.codis_taula(t)):      # la taula creix cap amunt, una fila publicada per cada article nou
                    ys = sorted(centre(w).y for w in par[i] if w[4] in codis and centre(w) in r)
                    r.y0 -= len(noves & set(R.codis_taula(t))) * (ys[-1] - ys[0]) / (len(ys) - 1)
                if r is not None and i + 1 in (exc.get('sostre') or {}): r.y0 = exc['sostre'][i + 1] * CM
                if r is None: motiu = 'taula que no trobo dins els requadres'; break
                j = next((j for j, (q, _) in enumerate(res) if (q & r).get_area() > .5 * min(q.get_area(), r.get_area()) and not (q & r).is_empty), None)
                if j is not None and abs(res[j][0].x0 - r.x0) < 4 and abs(res[j][0].x1 - r.x1) < 4 and [c['clau'] for c in t['columnes']] == [c['clau'] for c in res[j][1][0]['columnes']]:
                    res[j] = (res[j][0] | r, res[j][1] + [t])      # dues famílies d'Odoo que a la tarifa són una sola taula
                else: res.append((r, [t]))
                usats += u
            if not motiu and any(not any(r == u for u in usats) for r in rects): motiu = 'taules publicades que ja no hi són'
            if not motiu and any(x.intersects(y) and (x & y).width > 9 and (x & y).height > 9 for k, (x, _) in enumerate(res) for y, _ in res[k + 1:]): motiu = 'taules sobreposades'
            altres = {str(c) for c in (exc.get('sense_marcar') or {}).get(i + 1) or []}      # articles que la pàgina porta i que a Odoo es venen però no estan marcats per al catàleg
            cod_p = codis | altres; rects_p = [viu[i].rect] if altres else rects or [viu[i].rect]
            preus = None
            if not motiu and (all(p['tipus'] == 'accessoris' for p in ps) or i + 1 in (exc.get('taula_publicada') or [])):
                # accessoris: la taula publicada porta símbols i números a cada fila que Odoo no té; si diu exactament el mateix que Odoo, es conserva
                # sencera i només s'hi escriuen els preus
                dif = valors_diferents(taules, par[i], rects)
                if not dif:
                    preus, m2 = preus_pagina(par[i], cod_p, rects_p, i + 1 in (exc.get('preu_compartit') or []))
                    if preus is None: print(f'    g{g} {ps[0]["n"]}: pàg. {i + 1}, taula d\'Odoo ({m2})')
                else: print(f'    g{g} {ps[0]["n"]}: pàg. {i + 1}, taula d\'Odoo (valors que la publicada no porta: {dif[:4]})')
            doble = None      # preus sobre la taula publicada, i la d'Odoo per quan canviï alguna dada
            if not motiu and preus is None and g not in TAULA_ODOO and not noves and i + 1 not in (exc.get('taula_odoo') or []) and all(p['tipus'] == 'producte' for p in ps):
                doble, m2 = preus_pagina(par[i], cod_p, rects_p, i + 1 in (exc.get('preu_compartit') or []))
                if doble is None: doble, m2 = preus_pagina(par[i], cod_p, rects_p, True)
                if doble is None: doble, m2 = preus_pagina(par[i], cod_p, [viu[i].rect])
                dif = [x for x in diferencies(taules, par[i], doble or {}) if x[1].rstrip('_234') not in ((exc.get('igual') or {}).get(i + 1) or [])]
                if doble is None or dif: print(f'    g{g} {ps[0]["n"]}: pàg. {i + 1}, taula d\'Odoo ({m2 or dif[:6]})'); doble = None
            if motiu:       # pàgina amb taules que no es poden refer al mateix lloc: tota la publicada, amb els preus esborrats i escrits de nou des d'Odoo
                preus, m2 = preus_pagina(par[i], cod_p, rects_p, i + 1 in (exc.get('preu_compartit') or []))
                if preus is None: preus, m2 = preus_pagina(par[i], cod_p, [viu[i].rect], i + 1 in (exc.get('preu_compartit') or []))
                if preus is None: no.append(f'{nom}: pàg. {i + 1}, {motiu}; {m2}'); continue
                # aquí surt la taula publicada sencera: si Odoo diu una altra cosa s'ha de veure (i corregir a «valors»)
                dif = valors_diferents(taules, par[i], rects)
                if dif: print(f'    ATENCIÓ g{g} {ps[0]["n"]}: pàg. {i + 1}, es conserva la taula publicada ({motiu}) i Odoo diu: {dif[:8]}')
            assert not altres or altres <= set(preus or doble or {}), (i + 1, 'sense_marcar només val si la pàgina va en mode preus')
            de_preus = lambda pp: [r + (-1, 0, 1, 0) for rr in pp.values() for r in rr]
            zones_t = [pymupdf.Rect(r.x0 + 1, r.y0 + 1, r.x1 - 1, r.y1) for r, _ in res] if not preus else de_preus(preus)
            usats = zones_t if not preus else [pymupdf.Rect(0, 0, 0, 0)]
            zona = {w[4] for w in par[i] if CAP_CM * CM < w[1] < PEU_CM * CM and not any(centre(w) in r for r in usats)}
            morts = sorted(c for c in zona if CODI.match(c) and c not in tots and c not in (exc.get('admesos') or []) and c not in altres)
            if morts: no.append(f'{nom}: pàg. {i + 1}, codis a les fotos que no són al catàleg {morts}'); continue
            tabs = pestanyes(viu[i])
            doc.insert_pdf(viu, from_page=i, to_page=i, links=False, annots=False)
            e = {'clau': R.clau_fons(taules), 'pagina': len(doc) - 1, 'tarifa': i + 1, 'fotos': R.empremta_fotos(ps), '_z': zones_t, '_x': [q for q, _ in tabs]}
            if tabs: e['pestanyes'] = [{'rect': [round(v / CM, 3) for v in q], 'text': t} for q, t in tabs]
            if preus or doble:
                e['dades'] = R.empremta_dades(taules)
                e['preus'] = {c: [[round(v / CM, 3) for v in (r.x0, r.y0, r.x1, r.y1)] for r in rr] for c, rr in sorted((preus or doble).items())}
            if altres: e['altres'] = sorted(altres)
            if doble:
                e['_z'] = de_preus(doble); doc.insert_pdf(viu, from_page=i, to_page=i, links=False, annots=False); e['pagina_taules'] = len(doc) - 1; e['_zt'] = zones_t
            if not preus:
                y_de = {}
                for w in par[i]:
                    if w[4] in codis and any(centre(w) in z for z in zones_t): y_de.setdefault(w[4], round(w[1], 1))
                e['taules'] = [{'codis': [R.clau_fons([t]) for t in ts], 'rect': [round(v / CM, 3) for v in (r.x0 + 3, r.y0 + 3, r.x1 - 3, r.y1)],
                                **({'ordre': sorted({c for t in ts for c in R.codis_taula(t)}, key=lambda c: y_de.get(c, 0))} if len(ts) > 1 else {})} for r, ts in res]
            ent.append(e)
        for e in ent:
            z = e.pop('_z'); zt = e.pop('_zt', None); tabs = e.pop('_x'); neteja(doc, e['pagina'], z, linies_alemany(doc[e['pagina']], z) if g != 1 else [], tabs, 'preus' in e)
            if zt: neteja(doc, e['pagina_taules'], zt, linies_alemany(doc[e['pagina_taules']], zt) if g != 1 else [], tabs)
        # condicions de venda: el mateix text a tots els grups; la pàgina publicada en porta la composició (garantia en tres columnes)
        cv = next((p for p in dades[g]['pagines'] if p['tipus'] == 'condicions_venda'), None); alem = cv and any((x.get('textos') or {}).get('de') for x in cv['seccions'])
        i = (exc.get('condicions') or {}).get(g, 0) - 1 if g in (exc.get('condicions') or {}) else next((i for i in gr[g] if 'MANO DE OBRA' in viu[i].get_text() and 'JURIDICTION' in viu[i].get_text()), None)
        if cv and i is not None and not alem:
            doc.insert_pdf(viu, from_page=i, to_page=i, links=False, annots=False); neteja(doc, len(doc) - 1, [], [], [], y_peu=28.62)
            ent.append({'clau': 'condicions', 'pagina': len(doc) - 1, 'tarifa': i + 1, 'fotos': '', 'dades': R.empremta_condicions(cv)})
        elif cv: no.append(f'g{g} {cv["n"]} condicions de venda: ' + ('porta alemany' if alem else 'sense pàgina publicada'))
        if ent:
            doc.set_metadata({}); doc.save(os.path.join(ROOT, 'assets', 'pagines-originals', f'fons-g{g}.pdf'), garbage=4, deflate=True)
        cfg[g] = ent
        print(f'G{g}: {sum(len(ps) for _, ps in grups_p)} pàgines generades, {len(ent)} amb fons ({sum("preus" in e for e in ent)} en mode preus), {len(no)} sense')
        for x in no: print('   ', x)
    with open(f_cfg, 'w', encoding='utf8') as fh:
        fh.write('# Generat per scripts/fons_original.py. Fons (fotos, etiquetes, insígnies, plànols) de la tarifa publicada sota les taules d\'Odoo.\n'
                 '# grup -> [{clau: empremta dels codis, pagina de fons-gN.pdf, tarifa: pàgina publicada, fotos: empremta, taules: [{codis, rect [x0,y0,x1,y1] cm}]}]\n')
        yaml.safe_dump({k: cfg[k] for k in sorted(cfg)}, fh, allow_unicode=True, sort_keys=False, default_flow_style=None, width=200)


if __name__ == '__main__': main()
