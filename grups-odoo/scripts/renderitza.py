#!/usr/bin/env python3
"""Renderitzador dels grups del catàleg (qualsevol G01..G16): dades/gN.yaml (disseny i pàgines genèriques) + Odoo Staging (taules, ordre, preus) -> HTML + PDF.

Ús:
  python3 scripts/renderitza.py --grup 3                 # taules, ordre i preus d'Odoo Staging en viu (només lectura) -> sortida/g3.pdf
  python3 scripts/renderitza.py --grup 3 --cache-estat   # l'última lectura d'Odoo (treball/estat_odoo_g3.json), sense xarxa
  python3 scripts/renderitza.py --grup 3 --estat f.json  # un estat d'Odoo simulat (JSON), p. ex. el pla (carrega_grup.py --simula-estat)
  python3 scripts/renderitza.py --grup 3 --preu 30020311=1900   # simula un canvi de preu, en memòria (MAI s'escriu a Odoo)
  python3 scripts/renderitza.py --grup 3 --capcalera icona --llegenda fixa   # estil antic (només icones; simbologia fixa de g3.yaml)
  python3 scripts/renderitza.py --grup 3 --idioma en     # noms de columna a les capçaleres en anglès (es|en|fr)
  python3 scripts/renderitza.py --grup 3 --data 2026/10  # força la data d'edició (defecte: mes de l'última modificació de les dades del grup a Odoo)
"""
import argparse, copy, hashlib, html, json, os, re, shutil, subprocess, sys, tempfile, types
from urllib.parse import unquote
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import yaml
import grup_util as U
from caracteristiques import empremta
import ampliacio_text
import neteja_text_ocult

def _chrome():
    if os.environ.get('CHROME_BIN'):
        return os.environ['CHROME_BIN']
    mac = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
    if os.path.exists(mac):
        return mac
    for n in ('google-chrome', 'google-chrome-stable', 'chromium', 'chromium-browser'):
        if shutil.which(n):
            return shutil.which(n)
    return mac


CHROME = _chrome()


def CHROME_ARGS():
    return [CHROME, '--headless=new', '--disable-gpu'] + (['--no-sandbox', '--disable-dev-shm-usage'] if os.environ.get('CHROME_NO_SANDBOX') else []) + ['--allow-file-access-from-files']
E = html.escape
SENSE_FONS = False       # --sense-fons: cap pàgina no porta de fons la publicada
SENSE_SLIDES = False     # --sense-slides: no es posa cap diapositiva (pàgina objectiu generada pel codi)
BASE = '../'     # prefix relatiu cap a l'arrel (on és assets/); es recalcula a renderitza()
# Opcions de disseny (CLI): capçalera 'text' (nom + icona opcional; per defecte) | 'icona' (mode antic: només icona);
# idioma del nom a la capçalera (es|en|fr); llegenda 'auto' (generada de les columnes del grup) | 'fixa' (la de gN.yaml)
OPC = {'capcalera': 'text', 'idioma': 'es', 'llegenda': 'original',
       'caixes_ull': False,        # retoc 1 (Sergi 16/11): les caixes amb l'ull + foto sota la foto del producte NO es pinten (--caixes-ull les torna)
       'icones_etiqueta_foto': False,   # retoc 2: les 3 fotos petites al costat dels codis de l'etiqueta NO es pinten (--icones-etiqueta-foto les torna)
       'capcalera_simbol': True}   # retoc 4: capçalera de taula = només el símbol quan la columna en té (--capcalera-nom torna el nom)
_STD = {}


# ----------------------------------------------------------------------------- preus
def num(s):
    if s is None: return None
    s = str(s).strip()
    if re.fullmatch(r'\d{1,3}(\.\d{3})+', s): return float(s.replace('.', ''))
    try: return float(s.replace(',', '.'))
    except ValueError: return None


def fmt_preu(v):
    if v is None: return '-'
    if abs(v - round(v)) < 0.005:
        return f'{int(round(v)):,}'.replace(',', '.')
    return f'{v:,.2f}'.replace(',', 'X').replace('.', ',').replace('X', '.')


# ----------------------------------------------------------------------------- utilitats HTML
ICONA_BG = None      # color de fons de les icones de capçalera del grup (només grups amb colors propis: lila/blau); les icones dels .pub porten el taronja de cocció


def recolora_icona(src):
    """Les icones de columna (assets/gN/icona-*.jpg) són lletra blanca sobre el taronja de cocció #bf5130; als grups lila/blau la tarifa original les porta
    sobre el color del grup. Es fa una còpia PNG amb el fons canviat (barreja blanc <-> fons conservada via el canal verd, així les vores suaus queden bé)."""
    if not ICONA_BG or not re.search(r'(^|/)icona-[^/]*\.(jpg|png)$', src or ''): return src
    try:
        from PIL import Image
        orig = os.path.join(ROOT, src)
        dest_rel = os.path.join('treball', 'img-icones', hashlib.md5(f'{src}:{os.path.getmtime(orig)}:{ICONA_BG}:v2'.encode()).hexdigest() + '.png')
        dest = os.path.join(ROOT, dest_rel)
        if os.path.exists(dest): return dest_rel
        im = Image.open(orig)
        if im.mode != 'RGB': return src
        r, g, b = im.split()
        antic = (191, 81, 48); nou = tuple(int(ICONA_BG[i:i + 2], 16) for i in (1, 3, 5))
        # el fons ha de ser el taronja de cocció (si la icona és d'un altre color, es deixa com està)
        fons = max(im.getcolors(maxcolors=1 << 24), key=lambda x: x[0])[1]
        if max(abs(a - c) for a, c in zip(fons, antic)) > 6:
            # icona blanca sobre el color d'un altre grup (G11 «UC*» sobre lila, G12 reixa sobre taronja clar): dos colors i prou
            mostra = im.resize((60, 60)).getdata(); d = 255 - min(fons); k = fons.index(min(fons))
            if d < 60 or max(fons) - min(fons) < 40: return src
            def barreja(q):
                t = (255 - q[k]) / d
                return all(abs(q[j] - (255 - (255 - fons[j]) * t)) < 45 for j in range(3))
            if sum(map(barreja, mostra)) < .97 * len(mostra): return src
            out = im.getchannel(k).point(lambda v: max(0, min(255, round((v - fons[k]) * 255 / d))))      # 0 = fons, 255 = blanc
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            Image.merge('RGB', [out.point(lambda v, c=c: round(c + (255 - c) * v / 255)) for c in nou]).save(dest, 'PNG', optimize=True)
            return dest_rel
        lut = lambda k: [max(0, min(255, round(nou[k] + (255 - nou[k]) * max(0.0, min(1.0, (v - antic[1]) / (255 - antic[1])))))) for v in range(256)]
        out = Image.merge('RGB', [g.point(lut(0)), g.point(lut(1)), g.point(lut(2))])
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        out.save(dest, 'PNG', optimize=True)
        return dest_rel
    except Exception:
        return src


def img(src, cls='', alt=''):
    if src: src = recolora_icona(src)
    if src and src.endswith('.bin') and os.path.exists(os.path.join(ROOT, src[:-4] + '.png')):
        src = src[:-4] + '.png'          # icones TIFF extretes del .pub: el navegador no les mostra; se'n fa servir la còpia PNG
    if 'hic' in cls.split() and _logo_negre(src): cls += ' negre'
    if src: src = redueix(src)
    return f'<img class="{cls}" src="{BASE}{E(src)}" alt="{E(alt)}">' if src else ''


def retalla(src):
    """Foto de producte sense els marges blancs (les d'Odoo en porten molts i el producte quedava petit i lluny de l'etiqueta):
    en fa una còpia retallada a treball/img-retallades/ i en torna el camí relatiu. Si no cal o no es pot, torna l'original."""
    try:
        from PIL import Image, ImageChops
        orig = os.path.join(ROOT, src)
        dest_rel = os.path.join('treball', 'img-retallades', hashlib.md5(f'{src}:{os.path.getmtime(orig)}:v2'.encode()).hexdigest() + '.jpg')
        dest = os.path.join(ROOT, dest_rel)
        if os.path.exists(dest): return dest_rel
        im = Image.open(orig)
        rgba = im.convert('RGBA')
        fons = Image.new('RGBA', rgba.size, (255, 255, 255, 255))
        pla = Image.alpha_composite(fons, rgba).convert('RGB')
        dif = ImageChops.difference(pla, Image.new('RGB', pla.size, (255, 255, 255))).convert('L').point(lambda v: 255 if v > 14 else 0)
        bb = dif.getbbox()
        if not bb: return redueix(src)
        w, h = pla.size
        pad = int(max(bb[2] - bb[0], bb[3] - bb[1]) * .02) + 1
        bb = (max(0, bb[0] - pad), max(0, bb[1] - pad), min(w, bb[2] + pad), min(h, bb[3] + pad))
        if (bb[2] - bb[0]) * (bb[3] - bb[1]) > .92 * w * h: return redueix(src)
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        talla = pla.crop(bb)
        talla.thumbnail((MAX_PX, MAX_PX))
        talla.save(dest, 'JPEG', quality=84, optimize=True)
        return dest_rel
    except Exception:
        return src


_RECORTS = None


def _dhash(im):
    from PIL import Image
    im = im.convert('RGBA')
    g = Image.alpha_composite(Image.new('RGBA', im.size, (255, 255, 255, 255)), im).convert('L').resize((17, 16))
    px = list(g.getdata()); bits = 0
    for r in range(16):
        for c in range(16): bits = (bits << 1) | (px[r * 17 + c] > px[r * 17 + c + 1])
    return f'{bits:064x}'


_ORIG = None
_ORIGEN_RETALL = {}      # còpia retallada (camí relatiu) -> (asset original, rect en fraccions o None): ho fa servir retalla_fotos_slide()


def recorts_original(clau):
    """Entrada de dades/recorts-original.yaml per a (grup, pàgina, referència) o None. Aquest fitxer el genera scripts/recorts_original.py llegint el PDF de la tarifa
    ORIGINAL: el retall exacte de cada foto de cada pàgina d'informació (sense template matching sobre el render)."""
    global _ORIG
    if _ORIG is None:
        f = os.path.join(ROOT, 'dades', 'recorts-original.yaml')
        try: _ORIG = (yaml.safe_load(open(f, encoding='utf8')) or {}) if os.path.exists(f) else {}
        except Exception: _ORIG = {}
    return _ORIG.get('g%s:p%s:%s' % clau) if clau else None


def recorta_original(src, clau):
    """Foto d'una pàgina d'informació tal com surt a la tarifa original (retall exacte per grup + pàgina + número de referència). Torna el camí relatiu
    d'una còpia retallada, o None si no n'hi ha entrada o l'asset no és la mateixa foto (distància dHash > 18: foto canviada a Odoo -> es deixa tal qual)."""
    e = recorts_original(clau)
    if not e: return None
    try:
        from PIL import Image
        orig = os.path.join(ROOT, src); im = Image.open(orig)
        if e.get('bitmap'):
            if not os.path.exists(os.path.join(ROOT, e['bitmap'])): return None
            _ORIGEN_RETALL[e['bitmap']] = (src, None); return e['bitmap']
        if bin(int(_dhash(im), 16) ^ int(e['dh'], 16)).count('1') > 18: return None
        sha = hashlib.sha1(open(orig, 'rb').read()).hexdigest()
        dest_rel = os.path.join('treball', 'img-recortades', 'o-' + sha[:12] + '-' + hashlib.md5(repr(e['rect']).encode()).hexdigest()[:8] + '.jpg')
        dest = os.path.join(ROOT, dest_rel)
        _ORIGEN_RETALL[dest_rel] = (src, tuple(e['rect']))
        if os.path.exists(dest): return dest_rel
        im = im.convert('RGB'); w, h = im.size; x0, y0, x1, y1 = e['rect']
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        im.crop((round(x0 * w), round(y0 * h), round(x1 * w), round(y1 * h))).save(dest, 'JPEG', quality=90, optimize=True)
        return dest_rel
    except Exception:
        return None


def recorta_pub(src, portada=False, clau=None):
    """Foto d'una pàgina d'informació tal com la retalla la tarifa publicada (marc + zoom del .pub): dades/recorts-fotos.yaml, clau = sha1 de
    l'asset (portada=True: només els recorts de portada; el troba scripts/recorts_pub.py comparant amb el PDF publicat). Torna una còpia retallada a treball/img-recortades/ o l'original si no n'hi ha."""
    global _RECORTS
    if clau and not portada:
        r = recorta_original(src, clau)         # 1r: retall exacte llegit del PDF original (grup, pàgina, referència)
        if r: return r
    try:
        if _RECORTS is None:
            f = os.path.join(ROOT, 'dades', 'recorts-fotos.yaml')
            _RECORTS = (yaml.safe_load(open(f, encoding='utf8')) or {}) if os.path.exists(f) else {}
        if not _RECORTS or not src: return src
        orig = os.path.join(ROOT, src)
        sha = hashlib.sha1(open(orig, 'rb').read()).hexdigest()
        r = _RECORTS.get(sha)
        from PIL import Image
        im = Image.open(orig)
        if not r:        # Odoo desa les fotos reescalades: es busca per aspecte + dHash (mateixa foto, qualsevol resolució)
            dh = _dhash(im); ar = im.width / im.height
            millor = 19
            for v in _RECORTS.values():
                if v.get('dh') and ('portada' in v['font']) == portada and abs(ar / v['ar'] - 1) < .012:     # la mateixa foto pot sortir a la portada i a una pàgina d'informació amb recorts diferents
                    dist = bin(int(dh, 16) ^ int(v['dh'], 16)).count('1')
                    if dist < millor: millor, r = dist, v
            if not r: return src
        alfa = im.mode in ('RGBA', 'LA') or 'transparency' in im.info          # portades: PNG amb transparència, es conserva
        dest_rel = os.path.join('treball', 'img-recortades', sha + '-' + hashlib.md5(repr(r['rect']).encode()).hexdigest()[:8] + ('.png' if alfa else '.jpg'))
        dest = os.path.join(ROOT, dest_rel)
        _ORIGEN_RETALL[dest_rel] = (src, tuple(r['rect']))
        if os.path.exists(dest): return dest_rel
        if alfa: im = im.convert('RGBA')
        else: im = im.convert('RGB')
        w, h = im.size; x0, y0, x1, y1 = r['rect']
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        talla = im.crop((round(x0 * w), round(y0 * h), round(x1 * w), round(y1 * h)))
        if alfa: talla.save(dest, 'PNG', optimize=True)
        else: talla.save(dest, 'JPEG', quality=88, optimize=True)
        return dest_rel
    except Exception:
        return src


MAX_PX = 1500        # costat llarg màxim d'una foto al PDF (~225 ppp a 17 cm): més resolució només engreixa el PDF


def redueix(src):
    """Còpia reduïda (MAX_PX, JPEG 84) d'una foto gran; si ja és petita o no es pot, torna l'original. Les amb transparència es queden com estan."""
    try:
        from PIL import Image
        orig = os.path.join(ROOT, src)
        if not src.lower().endswith(('.jpg', '.jpeg', '.png')) or os.path.getsize(orig) < 150_000: return src
        dest_rel = os.path.join('treball', 'img-reduides', hashlib.md5(f'{src}:{os.path.getmtime(orig)}:v1'.encode()).hexdigest() + '.jpg')
        dest = os.path.join(ROOT, dest_rel)
        if os.path.exists(dest): return dest_rel
        im = Image.open(orig)
        if im.mode in ('RGBA', 'LA') or 'transparency' in im.info: return src
        im = im.convert('RGB')
        if max(im.size) <= MAX_PX and os.path.getsize(orig) < 400_000: return src
        im.thumbnail((MAX_PX, MAX_PX))
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        im.save(dest, 'JPEG', quality=84, optimize=True)
        return dest_rel
    except Exception:
        return src


def lang_lines(d, cls='ml'):
    """{'es':..,'en':..,'fr':..} -> línies amb quadret E/F/D (l'ES va sol, sense lletra)."""
    out = []
    for l in ('es', 'en', 'fr', 'de'):
        if l in d and d[l]:
            t = E(U.repara_faltes_es(str(d[l]))) if l == 'es' else E(str(d[l]))
            if l == 'es': out.append(f'<div class="l-es">{t}</div>')
            else: out.append(f'<div class="l-x"><span class="lt">{l[0].upper()}</span>{t}</div>')
    return f'<div class="{cls}">' + ''.join(out) + '</div>'


def codi_html(codi, trossos=None, destacats=None):
    if trossos:
        return ''.join(f'<b>{E(t)}</b>' if i in (destacats or []) else E(t) for i, t in enumerate(trossos))
    if len(codi) == 8: return f'<b>{E(codi[:4])}</b>{E(codi[4:])}'      # els codis de 5 xifres (96108) surten sense destacar
    return E(codi)


def colors_grup(base, grup):
    """Colors de la plantilla (comuns, els vermells dels grups de cocció) + els del grup segons dades/colors-grup.yaml: fred = blau, neutres/rentat/campanes = lila (mesurats al PDF original)."""
    try:
        f = os.path.join(ROOT, 'dades', 'colors-grup.yaml')
        extra = ((yaml.safe_load(open(f, encoding='utf8')) or {}).get('grups') or {}).get(int(grup)) if os.path.exists(f) else None
    except Exception:
        extra = None
    return dict(base, **extra) if extra else dict(base)


class Ctx:
    def __init__(self, dades, preus):
        self.d = dades; self.preus = preus
        self.pagines = dades['pagines']
        self.num_de = {}
        for i, p in enumerate(self.pagines): self.num_de.setdefault(p['n'], i + 1)   # n original -> número de pàgina renderitzat
        self.avisos = []
        self.data = dades['grup']['data_edicio']
        self.grup = dades['grup']['numero']
        self.colors = colors_grup(dades['plantilla']['colors'], dades['grup']['numero'])
        global ICONA_BG
        ICONA_BG = (colors_grup({}, dades['grup']['numero']) or {}).get('taronja_icones')

    def pag(self, n): return self.num_de.get(n, n)

    def enllac_pags(self, ns): return '/'.join(dict.fromkeys('%02d' % self.num_de[n] for n in ns if n in self.num_de))   # una pàgina que ja no hi és (grup sense productes marcats) no s'enllaça


# ----------------------------------------------------------------------------- segell de data de la portada
# Xifres dibuixades a mà (barres amb cantonades arrodonides, cel·la 91 x 61) per imitar la lletra molt ampla i gruixuda del segell de la tarifa original
# (tipus Eurostile Black Extended; no n'hi ha cap d'instal·lada). Mesurat sobre el segell 2026/03 de les portades originals (0, 2, 3, 6 i 9);
# l'1, 4, 5, 7 i 8 són dibuixats amb les mateixes proporcions. (x, y, w, h) per barra; 'o' = forat de la xifra (evenodd).
_XIFRES = {
    '0': dict(r=[(0, 0, 91, 61, 14)], o=[(31, 17, 29, 27, 3)]),
    '1': dict(r=[(40, 0, 29, 61, 6), (10, 0, 44, 19, 6)]),
    '2': dict(r=[(0, 0, 91, 17, 7), (62, 0, 29, 29, 5), (0, 22, 91, 16, 4), (0, 22, 29, 39, 5), (0, 45, 91, 16, 7)]),
    '3': dict(r=[(0, 0, 91, 17, 7), (62, 0, 29, 61, 7), (26, 22, 65, 17, 3), (0, 44, 91, 17, 7)]),
    '4': dict(r=[(56, 0, 35, 61, 7), (0, 0, 31, 45, 7), (0, 28, 91, 17, 5)]),
    '5': dict(r=[(0, 0, 91, 16, 7), (0, 0, 29, 39, 5), (0, 23, 91, 16, 4), (62, 23, 29, 38, 5), (0, 45, 91, 16, 7)]),
    '6': dict(r=[(0, 0, 91, 16, 7), (0, 0, 29, 61, 7), (0, 23, 91, 16, 4), (62, 23, 29, 38, 5), (0, 45, 91, 16, 7)]),
    '7': dict(r=[(0, 0, 91, 17, 7), (62, 0, 29, 61, 7)]),
    '8': dict(r=[(0, 0, 91, 61, 14)], o=[(29, 14, 33, 10, 2), (29, 37, 33, 10, 2)]),
    '9': dict(r=[(0, 45, 91, 16, 7), (62, 0, 29, 61, 7), (0, 22, 91, 16, 4), (0, 0, 29, 38, 5), (0, 0, 91, 16, 7)]),
}


def _rect_path(x, y, w, h, r):
    return (f'M{x + r} {y}H{x + w - r}A{r} {r} 0 0 1 {x + w} {y + r}V{y + h - r}A{r} {r} 0 0 1 {x + w - r} {y + h}'
            f'H{x + r}A{r} {r} 0 0 1 {x} {y + h - r}V{y + r}A{r} {r} 0 0 1 {x + r} {y}Z')


def segell_svg(any_, mes, pos):
    """Segell de la data d'edició (cercle vermell + «2026» / «03») com a SVG vectorial, amb les proporcions mesurades al de la tarifa original (D = 457)."""
    def linia(txt, cy):
        w = 91 * len(txt) + 10 * (len(txt) - 1); x0 = (457 - w) / 2; y0 = cy - 30.5; out = ''
        for k, ch in enumerate(txt):
            g = _XIFRES.get(ch)
            if not g: continue
            ox = x0 + k * 101
            d = ''.join(_rect_path(ox + x, y0 + y, w_, h_, rr) for x, y, w_, h_, rr in g['r'])
            if g.get('o'):      # xifra amb forats (0, 8): un sol traçat evenodd
                d += ''.join(_rect_path(ox + x, y0 + y, w_, h_, rr) for x, y, w_, h_, rr in g['o'])
                out += f'<path d="{d}" fill-rule="evenodd"/>'
            else: out += f'<path d="{d}"/>'
        return out
    return (f'<svg class="segell" viewBox="0 0 457 457" style="left:{pos["x"]}cm;top:{pos["y"]}cm;width:{pos["w"]}cm;height:{pos["h"]}cm" fill="#ff0000">'
            f'<circle cx="228.5" cy="228.5" r="220" fill="none" stroke="#ff0000" stroke-width="17"/>'
            f'{linia(re.sub(r"[^0-9]", "", any_)[:4], 215.5)}{linia(re.sub(r"[^0-9]", "", mes).zfill(2)[:2], 317)}</svg>')


# ----------------------------------------------------------------------------- peu i capçalera
def peu(ctx, p, num_pag):
    if p['tipus'] in ('portada_grup', 'contraportada'): return ''
    logo = ctx.d['plantilla']['peu']['logo']
    enll = ''
    pe = p.get('peu_enllac')
    if not pe and p['tipus'] == 'index_grup': pe = next((q['peu_enllac'] for q in ctx.pagines if q['tipus'] == 'index_grup' and q.get('peu_enllac')), None)
    cp = U.corr('peu_pagines', ctx.grup) or {}
    k = sum(q.get('id') == p.get('id') for q in ctx.pagines[:num_pag])      # «id:k»: només la k-èsima part d'una pàgina partida
    pgs = ctx.enllac_pags(cp.get(f'{p.get("id")}:{k}') or cp.get(p.get('id')) or pe['pagines']) if pe else ''
    if pe and 'SIMBOLOG' in str(U.trio_titol(pe['text']).get('es')).upper():      # la pàgina de símbols, allà on hagi quedat
        pgs = next(('%02d' % i for i, q in enumerate(ctx.pagines, 1) if q['tipus'] == 'simbologia'), pgs)
    if pgs:
        t = U.trio_titol(pe['text'])
        ull = next((i for i in pe.get('icones', []) if 'icona-ull' in i), 'assets/peu-icona-ull.png')
        q = pe.get('pos') or {}
        est = f' style="left:{q["x"]}cm;width:{q["w"]}cm"' if q.get('w') else ''
        petit = ' style="font-size:6pt"' if len(pgs) > 9 else ''   # amb tres o quatre pàgines el títol no hi cap
        enll = (f'<div class="peu-enllac"{est}><span class="ull">{img(ull)}</span>'
                f'<div><span class="pg">G{ctx.grup} P.{pgs}</span> <span class="nm"{petit}>{E(t.get("es", ""))}</span>'
                f'<div class="idi"><span class="lt">E</span>{E(t.get("en", ""))} <span class="lt">F</span>{E(t.get("fr", ""))}</div></div></div>')
    return (f'<div class="peu"><span class="data">Grupo {ctx.grup} - {E(ctx.data)}</span>{img(logo, "logo")}'
            f'<span class="num">{num_pag}</span>{enll}</div>')


_LOGO_NEGRE = {}


def _logo_negre(src):
    """Logo de sèrie extret del .pub en negre sobre transparent (SERIE MASTER): a la tarifa surt en blanc sobre la franja (Sergi 30/11)."""
    if not src: return False
    if src not in _LOGO_NEGRE:
        from PIL import Image
        _LOGO_NEGRE[src] = False
        f = os.path.join(ROOT, src)
        if os.path.exists(f):
            im = Image.open(f)
            if 'A' in im.getbands() or 'transparency' in im.info:
                im = im.convert('RGBA'); im.thumbnail((200, 200))
                px = list(im.getdata()); opacs = [sum(q[:3]) / 3 for q in px if q[3] > 200]
                _LOGO_NEGRE[src] = bool(opacs) and len(opacs) < .95 * len(px) and sum(opacs) / len(opacs) < 60
    return _LOGO_NEGRE[src]


def capcalera(ctx, p):
    c = p.get('capcalera', {})
    chip = ''
    if c.get('serie'):
        cls = ' '.join(x for x in ('blanc' if _logo_negre(c.get('logo_serie')) else '', 'marc' if re.search(r'logo-serie-\d', str(c.get('logo_serie'))) else '') if x)
        chip = f'<div class="chip">{img(c.get("logo_serie"), cls)}<div>{E(c["serie"])}</div></div>'
    tit = titol_net(U.trio_titol(c.get('titol', {}))) if c.get('titol') else {}
    if c.get('titol') and not c['titol'].get('en') and tit['en'] == tit['es']: tit.pop('en')       # sense traducció (no es repeteix l'ES)
    if c.get('titol') and not c['titol'].get('fr') and tit['fr'] == tit['es']: tit.pop('fr')
    h = '<div class="cap">' + chip + '<div class="cap-tit">'
    if tit.get('es'): h += f'<div class="t-es">{E(U.repara_faltes_es(tit["es"]))}</div>'
    de = titol_de(tit) if tit.get('es') or tit.get('en') else None
    if AMB_DE and not tit.get('es') and tit.get('en') and not de: ctx.avisos.append(f'capçalera sense DE (només E/F): EN «{tit["en"]}»')
    if tit.get('es'):      # comprovació (Sergi 30/11: EN+FR+DE a tots els títols; el mínim és EN+FR i mai se'n perd un en silenci)
        falten = [x for x, v in (('EN', tit.get('en')), ('FR', tit.get('fr')), ('DE', de or not AMB_DE)) if not v]
        if falten: ctx.avisos.append(f'capçalera sense {"/".join(falten)}: «{tit["es"]}»' + (f' | EN «{tit["en"]}»' if tit.get('en') else ''))
    if de and tit.get('en') and tit.get('fr'):
        tit['de'] = de
        h = h.replace('<div class="cap-tit">', '<div class="cap-tit amb-de">')
        n_es = len(tit['es'])
        if n_es > 50:     # Sergi 20/11 (G1 p37): un títol ES de dues línies empeny la línia D fora de la franja; en una línia, com a l'original
            h = h.replace('<div class="t-es">', f'<div class="t-es" style="font-size:{max(10.5, 14 * 46 / n_es):.1f}pt;white-space:nowrap">', 1)
    for l in ('en', 'fr', 'de'):
        if tit.get(l): h += f'<div class="t-x"><span class="lt lt-w">{l[0].upper()}</span>{E(tit[l])}</div>'
    h += '</div></div>'
    return h


_TITOLS_DE = None
AMB_DE = True     # Sergi 21/12: l'alemany només al G1. Es fixa a main() segons el grup; G2-G16 no en porten enlloc.


def sense_de(x):
    """Còpia de les dades sense les claus d'idioma «de»."""
    if isinstance(x, dict): return {k: sense_de(v) for k, v in x.items() if k != 'de'}
    if isinstance(x, list): return [sense_de(v) for v in x]
    return x


def titol_de(tit):
    """Línia «D» (alemany) del títol de capçalera: Odoo només té ES/EN/FR; es pren de la tarifa publicada (dades/titols-de.yaml, scripts/titols_de.py),
    buscant pel títol ES (o l'EN). Sense coincidència no es posa res (com a l'original, on molts grups no duien DE)."""
    global _TITOLS_DE
    if not AMB_DE: return None
    if _TITOLS_DE is None:
        f = os.path.join(ROOT, 'dades', 'titols-de.yaml')
        _TITOLS_DE = (yaml.safe_load(open(f, encoding='utf8')) or {}) if os.path.exists(f) else {}
    import unicodedata
    def clau(t): return re.sub(r'[^\w ]', '', unicodedata.normalize('NFC', re.sub(r'\s+', ' ', t or '')).strip().upper()).strip()
    for l in ('es', 'en'):
        k = clau(tit.get(l))
        if k in _TITOLS_DE: return _TITOLS_DE[k]
    return None


# ----------------------------------------------------------------------------- títol de pàgina que ve com a text del cos
# Al .pub, moltes pàgines d'informació porten el títol en un requadre damunt la franja (no al camp de títol): la pàgina generada i les
# diapositives que se'n van fer el pintaven com a text de cos (negre o del color de la franja, trepitjant el requadre de sèrie).
# Regla: tot text dins la franja és el títol de la capçalera i el pinta el generador (blanc, E/F/D, dins la franja, a la dreta de la sèrie).
FRANJA_PT = 56.7                      # alçada de la franja de capçalera (2 cm)
XIP_X = 101                           # punts: vora dreta del requadre de sèrie (0,5-3,5 cm)
_MARCADOR = r'(?<!\S)[EF](?=\s)'      # lletra d'idioma solta (al .pub, un requadret)
_BROSSA = r'[□•①-⑳]'      # □, vinyetes i ①②: són els requadrets d'idioma mal convertits


def _alfanum(t):
    import unicodedata
    return ''.join(c for c in unicodedata.normalize('NFKD', t.lower()) if c.isalnum())


def _net_titol(t):
    return re.sub(r'\s+', ' ', re.sub(_MARCADOR, ' ', re.sub(_BROSSA, ' ', t))).strip()


def _es_titol(t):
    ll = [c for c in re.sub(r'\b(?:mm|cm|x|mod|cod)\b', '', t) if c.isalpha()]
    return bool(ll) and sum(c.islower() for c in ll) < .2 * len(ll)


def _idioma_titol(t, defecte):
    w = set(re.findall(r'[a-zàâçéèêëîïôûùüœñáíóú]+', t.lower()))
    punts = {l: len(w & set(v.split())) for l, v in (('es', 'y con para del los las'), ('en', 'and with for the of'), ('fr', 'et pour avec des du les à sur aux'))}
    l = max(punts, key=punts.get)
    return l if punts[l] else defecte


def _segments(cos_html):
    # trossos del cos d'Odoo (paràgrafs, □, E/F) amb la marca d'idioma que els precedeix
    segs = []
    for bloc in re.split(r'</(?:p|h\d|li)>|<br\s*/?>', cos_html or ''):
        bloc = html.unescape(re.sub(r'<[^>]+>', '', bloc))
        marca = None
        for tros in re.split(r'(□|' + _MARCADOR + r')', bloc):
            if tros in ('E', 'F', '□'): marca = {'E': 'en', 'F': 'fr'}.get(tros); continue
            if _alfanum(tros): segs.append((_net_titol(tros), marca))
    return segs


def parteix_text_franja(text):
    """«CONDUCTOS Y ... / E DUCTING ... / F CONDUITS ...» -> {'es','en','fr'}. Les lletres E/F/D (o □, el requadret d'idioma mal convertit: el 1r
    és l'EN i el 2n l'FR) soltes marquen l'idioma; una «/» just abans d'una marca és separador, la resta de «/» són del títol (DROP-IN / PANTALLAS)."""
    parts = re.split(r'\s*/?\s*(?<!\S)([EFD□])(?=\s)\s*', re.sub(r'\s+', ' ', text or '').strip())
    tit, pendents = {}, ['en', 'fr']
    if parts[0].strip(' /'): tit['es'] = parts[0].strip(' /')
    for marca, tros in zip(parts[1::2], parts[2::2]):
        tros = tros.strip(' /')
        l = {'E': 'en', 'F': 'fr', 'D': 'de'}.get(marca) or (pendents[0] if pendents else None)
        if not tros or not l: continue
        if l in pendents: pendents.remove(l)
        tit[l] = (tit[l] + ' ' + tros) if l in tit else tros
    return tit


def titol_text_franja(p):
    """Pàgina sense títol de capçalera a Odoo però amb el títol del .pub com a text dins la franja (textos_pagina, a dalt i ample): aquest text
    és el títol (G10 p27, p30, p31: «CAPÇALERA BUIDA», 18/12). No es toca si la pàgina ja en porta (capcalera.titol, o un requadre de text dins la
    franja que pinta pagina_info)."""
    cap = p.get('capcalera') or {}
    if cap.get('titol') or p['tipus'] in ('portada_grup', 'contraportada', 'index'): return p
    if any(c['pos']['y'] < 1 and c['pos']['y'] + c['pos']['h'] <= 2.2 for c in p.get('columnes') or [] if c.get('pos')): return p
    txt = [q['text'] for q in p.get('textos_pagina') or [] if q['pos']['y'] < 1.0 and q['pos']['w'] > 10 and _alfanum(q.get('text') or '')]
    tit = parteix_text_franja(' '.join(txt)) if txt else {}
    return dict(p, capcalera=dict(cap, titol=tit)) if tit else p


def titol_del_cos(cos_html):
    # Títol trilingüe amb què comença el cos d'Odoo (tres línies en majúscules: ES, EN, FR), o {} si no comença així.
    s = _segments(cos_html)[:3]
    if len(s) < 3 or not all(_es_titol(t) for t, _ in s): return {}
    altres = [m or _idioma_titol(t, l) for (t, m), l in zip(s[1:], ('en', 'fr'))]
    if 'es' in altres or not any(m or _idioma_titol(t, '') for t, m in s[1:]): return {}
    return {l: t for l, (t, _) in zip(('es', 'en', 'fr'), s)}


def parteix_titol(text, cos_html=''):
    # text de la franja -> ({es, en, fr}, resta). Els talls entre idiomes surten del cos d'Odoo (paràgrafs, □, E/F); si el text
    # no hi coincideix (diapositiva editada) va tot al primer idioma detectat. «resta» = text de cos que s'ha colat a la franja.
    net = _net_titol(text)
    cap = _alfanum(net)
    segs, pos = _segments(cos_html), 0
    presos = []
    for s, marca in segs:
        a = _alfanum(s)
        if not (cap.startswith(a, pos) and _es_titol(s)): break
        presos.append((pos, pos + len(a), marca)); pos += len(a)

    def talla(a, b):      # tros de «net» entre els caràcters alfanumèrics a i b
        n, ini, fi = 0, None, len(net)
        for i, c in enumerate(net):
            k = len(_alfanum(c))
            if k and n >= a and ini is None: ini = i
            if k and n >= b: fi = i; break
            n += k
        return '' if ini is None else net[ini:fi].strip(' /-')
    parts = [(talla(a, b), marca) for a, b, marca in presos]
    resta = talla(pos, 10 ** 6) if pos < len(cap) else ''
    # el que sobra en majúscules és continuació del títol, tret que sigui un altre bloc del cos (un encapçalament: és cos)
    altre_bloc = presos and any(cap.startswith(_alfanum(s), pos) for s, _ in segs[len(presos) + 1:] if len(_alfanum(s)) > 8)
    if resta and _es_titol(resta) and not altre_bloc: parts.append((resta, None)); resta = ''
    if not parts:
        if not _es_titol(net): return {}, net
        parts = [(net, None)]
    tit = {}
    for i, (t, marca) in enumerate(parts):
        l = marca or (('es', 'en', 'fr')[i] if len(parts) == 3 else _idioma_titol(t, ('es', 'en', 'fr')[min(i, 2)]))
        tit[l] = (tit[l] + ' ' + t) if l in tit else t
    return tit, resta


def titol_franja(ctx, tit, xip, n, sense_es=False):
    # HTML del títol dins la franja. La mida de lletra s'ajusta (AJUST_TITOL_JS) fins que hi cap.
    if not tit: return ''
    tit = dict(tit)
    if tit.get('es'): tit['es'] = U.repara_faltes_es(tit['es'])
    if tit.get('fr'):      # la D va a la mateixa pàgina que la F (com a la resta del catàleg)
        de = titol_de({'es': tit.get('es'), 'en': tit.get('en') or tit['fr']})
        if de: tit['de'] = de
        elif AMB_DE: ctx.avisos.append(f'p{n}: capçalera sense alemany: «{tit.get("es") or tit.get("en") or tit["fr"]}»')
    if sense_es: tit.pop('es', None)      # pàgina que només porta E i F (la dreta d'una doble pàgina)
    h = ''
    if tit.get('es'): h += f'<div class="ce-es{" amb" if len(tit) > 1 else ""}">{E(tit["es"])}</div>'
    for l in ('en', 'fr', 'de'):
        if tit.get(l): h += f'<div class="{"ce-x" if tit.get("es") else "ce-g"}"><span class="lt lt-w">{l[0].upper()}</span>{E(tit[l])}</div>'
    esq = 3.9 if xip else 1.0
    return f'<div class="cap-ext" style="left:{esq}cm;width:{20.5 - esq}cm"><div>{h}</div></div>'


AJUST_TITOL_JS = ('<script>document.querySelectorAll(".cap-ext").forEach(function(c){var d=c.firstElementChild,k=1;'
                  'while((d.offsetHeight>c.clientHeight-5||d.scrollWidth>d.clientWidth+1)&&k>.4){k-=.02;d.style.fontSize=k+"em";}});</script>')


def _lum(c):
    r, g, b = (v / 255 / 12.92 if v <= 10 else ((v / 255 + .055) / 1.055) ** 2.4 for v in c)
    return .2126 * r + .7152 * g + .0722 * b


def _contrast(a, b):
    x, y = sorted((_lum(a), _lum(b)), reverse=True)
    return (x + .05) / (y + .05)


def _franja_pdf(pg):
    # (és fosca la franja?, línies horitzontals que comencen dins la franja o s'hi encadenen, funció color de fons d'un requadre)
    import collections
    import fitz
    pm = pg.get_pixmap(matrix=fitz.Matrix(2, 2), clip=fitz.Rect(0, 0, pg.rect.width, 110), colorspace=fitz.csRGB, alpha=False)
    fosca = _lum(pm.pixel(pm.width - 8, 10)) < .3 and _lum(pm.pixel(pm.width - 8, 100)) < .3
    linies = []
    for b in pg.get_text('dict')['blocks']:
        for l in b.get('lines', []):
            if abs(l['dir'][1]) > .1 or l['bbox'][1] > 100: continue      # lletres girades (franja lateral de sèrie) no
            linies += [s for s in l['spans'] if s['text'].strip()]

    def fons(r):
        c = collections.Counter(pm.pixel(x, y) for x in range(max(0, int(r[0] * 2)), min(pm.width, int(r[2] * 2) + 1))
                                for y in range(max(0, int(r[1] * 2)), min(pm.height, int(r[3] * 2) + 1)))
        return c.most_common(1)[0][0] if c else (255, 255, 255)
    return fosca, linies, fons


def _color(s): return (s['color'] >> 16 & 255, s['color'] >> 8 & 255, s['color'] & 255)


def _files_franja(spans):
    # files de text de la capçalera (sense el requadre de sèrie): les que comencen dins la franja i les que hi van encadenades
    files = []
    # a l'esquerra del requadre de sèrie només hi ha el text blanc del requadre; si és fosc, és continuació del títol (línies curtes
    # com «DE VERRE», vinyetes), tret de les lletres E/F soltes que obren el cos just sota la franja
    def es_titol(s):
        return s['bbox'][2] > XIP_X or (_lum(_color(s)) < .5 and (s['bbox'][1] < FRANJA_PT - 3 or sum(c.isalpha() for c in s['text']) >= 2))
    for s in sorted((s for s in spans if es_titol(s)), key=lambda s: (s['bbox'][1], s['bbox'][0])):
        y0, y1 = s['bbox'][1], s['bbox'][3]
        if files and abs(y0 - files[-1]['y0']) < 4: files[-1]['spans'].append(s); files[-1]['y1'] = max(files[-1]['y1'], y1)
        elif y0 < FRANJA_PT - 3 or (files and y0 - files[-1]['y1'] <= 4): files.append({'y0': y0, 'y1': y1, 'spans': [s]})
        else: break
    for f in files: f['spans'].sort(key=lambda s: s['bbox'][0])
    return files


def refes_capcalera(ctx, q, src, num, dst, n_pag, cos_val):
    # Pàgina d'un PDF extern (diapositiva) amb text de capçalera que no és blanc: es treu del PDF i es torna a pintar com a títol.
    # Franja sense cap text: s'hi posa el títol amb què comença el cos d'Odoo, si n'hi ha i el registre és d'una sola doble pàgina
    # (cos_val): en un registre llarg (botellers, G11) les pàgines següents són d'altres temes.
    # Torna el HTML que va al damunt (i escriu «dst»), o None si la capçalera ja està bé.
    import fitz
    d = fitz.open(src); n = int(num) - 1; pg = d[n]
    fosca, spans, fons = _franja_pdf(pg)
    files = _files_franja(spans) if fosca else []
    franja = fons((pg.rect.width - 20, 2, pg.rect.width - 2, 50)) if fosca else None
    xip = bool((q.get('capcalera') or {}).get('serie'))
    if fosca and not files and q['tipus'] not in ('portada_grup', 'contraportada', 'index'):
        tit = titol_del_cos(q.get('_cos')) if cos_val else {}
        if not tit and (q.get('capcalera') or {}).get('titol'):      # el títol de capçalera de la pàgina (Odoo o text de la franja del .pub, 18/12)
            tit = {l: v for l, v in U.trio_titol(q['capcalera']['titol']).items() if v}
            if tit.get('es') and not q['capcalera']['titol'].get('en') and tit.get('en') == tit['es']: tit.pop('en')
            if tit.get('es') and not q['capcalera']['titol'].get('fr') and tit.get('fr') == tit['es']: tit.pop('fr')
        if tit:
            d.save(dst, garbage=3, deflate=True); d.close()
            idiomes = {c['idioma'] for c in q.get('columnes', [])}
            # només es treu l'ES si queda l'E o l'F: amb l'idioma d'una columna mal posat, la franja sortia buida (G11, 22/12)
            return titol_franja(ctx, tit, xip, n_pag, sense_es=bool(idiomes) and 'es' not in idiomes and bool(tit.get('en') or tit.get('fr')))
    if not any(_contrast(_color(s), franja) < 4.5 for f in files for s in f['spans'] if re.search(r'\w', s['text'])):
        d.close(); return None
    treure = [s for f in files for s in f['spans']]
    text = ' '.join(''.join(s['text'] for s in f['spans']).strip() for f in files)
    tit, resta = parteix_titol(text, q.get('_cos'))
    # el requadre de sèrie (text blanc) pot solapar-se amb el títol: s'esborra per una tira fina de cada tros que no el toqui
    queden = [fitz.Rect(s['bbox']) for s in spans if s not in treure]
    for s in treure:
        r = fitz.Rect(s['bbox'])
        for fr in (.5, .85, .15, .95, .05):
            y = r.y0 + r.height * fr
            tira = fitz.Rect(r.x0 + .3, y - .2, r.x1 - .3, y + .2)
            if not any(tira.intersects(k) for k in queden): break
        else: ctx.avisos.append(f'capçalera: no es pot treure «{s["text"][:30]}» sense tocar el requadre de sèrie')
        pg.add_redact_annot(tira, fill=False)
    pg.apply_redactions(images=fitz.PDF_REDACT_IMAGE_NONE, graphics=fitz.PDF_REDACT_LINE_ART_NONE)
    over = titol_franja(ctx, tit, xip, n_pag)
    if not resta:
        d.save(dst, garbage=3, deflate=True, incremental=False); d.close()
        return over
    # text de cos colat a la franja: passa sota la franja i el cos de la diapositiva baixa (comprimit) per fer-li lloc
    cos_y = min([s['bbox'][1] for s in spans if s not in treure and s['bbox'][1] > FRANJA_PT]
                + [i['bbox'][1] for i in pg.get_image_info() if i['bbox'][1] > FRANJA_PT] or [FRANJA_PT + 14]) - 3
    mida = max(s['size'] for s in treure)
    m = re.match(r'((?:[^a-z\s]+\s+)+)(?=\S*[a-z])', resta)
    cap_, cos_ = (m.group(1).strip(), resta[m.end():]) if m else ('', resta)
    amp = pg.rect.width - 50
    nl = int(len(cos_) * mida * .5 // amp) + 1
    alt = 8 + (nl + bool(cap_)) * mida * 1.45 + 4
    out = fitz.open(); W, H = pg.rect.width, pg.rect.height
    d.save(dst + '.net', garbage=3, deflate=True); d.close()
    net = fitz.open(dst + '.net')
    fi = fi_contingut(net[n], False)
    p2 = out.new_page(width=W, height=H)
    p2.show_pdf_page(fitz.Rect(0, 0, W, FRANJA_PT), net, n, clip=fitz.Rect(0, 0, W, FRANJA_PT))
    p2.show_pdf_page(fitz.Rect(0, FRANJA_PT + alt, W, min(PEU_LIM, fi + FRANJA_PT + alt - cos_y)), net, n,
                     clip=fitz.Rect(0, cos_y, W, fi), keep_proportion=False)
    out.save(dst, garbage=3, deflate=True); out.close(); net.close(); os.remove(dst + '.net')
    over += (f'<div style="position:absolute;left:25pt;top:{FRANJA_PT + 8}pt;width:{amp}pt;font:{mida}pt/1.4 Arial,sans-serif;color:#000;text-align:justify">'
             + (f'<div style="font-weight:bold;color:var(--titol,var(--vermell-titols))">{E(cap_)}</div>' if cap_ else '')
             + f'<div>• {E(cos_)}</div></div>')
    return over


def comprova_capcaleres(ctx, pdf):
    # Comprovació del PDF acabat: tot text de la franja de capçalera ha de contrastar (>= 4,5), quedar dins la franja i no trepitjar
    # el requadre de sèrie; una franja de pàgina interior sense cap títol també s'avisa.
    import fitz
    doc = fitz.open(pdf)
    for i, pg in enumerate(doc):
        fosca, spans, fons = _franja_pdf(pg)
        if not fosca or i >= len(ctx.pagines): continue
        q = ctx.pagines[i]
        if q['tipus'] in ('portada_grup', 'contraportada', 'index'): continue
        xip = bool((q.get('capcalera') or {}).get('serie'))
        files = _files_franja(spans)
        if not files: ctx.avisos.append(f'p{i + 1}: CAPÇALERA BUIDA'); continue
        franja = fons((pg.rect.width - 20, 2, pg.rect.width - 2, 50))
        mals = {}
        for s in (s for f in files for s in f['spans']):
            if not re.search(r'\w', s['text']) or s['size'] < 4: continue
            r = s['bbox']
            if _contrast(_color(s), fons(r)) < 4.5 and _contrast(_color(s), franja) < 4.5: mals.setdefault('CONTRAST', s['text'])
            if r[3] > FRANJA_PT + 2.5 or r[2] > pg.rect.width + 1: mals.setdefault('FORA DE LA FRANJA', s['text'])
            if xip and r[0] < XIP_X - 3: mals.setdefault('TREPITJA LA SÈRIE', s['text'])
        ctx.avisos += [f'p{i + 1}: CAPÇALERA {k}: «{v.strip()[:60]}»' for k, v in mals.items()]
    doc.close()


# ----------------------------------------------------------------------------- taules
def lang_inline(d, cls='ml-i'):
    """ES + [E] EN + [F] FR en línia (com les taules d'accessoris del .pub)."""
    h = ''
    for l in ('es', 'en', 'fr', 'de'):
        if l in d and d[l]:
            h += (f'<span class="l-es">{E(U.repara_faltes_es(str(d[l])))}</span> ' if l == 'es' else f'<span class="lt">{l[0].upper()}</span>{E(str(d[l]))} ')
    return f'<div class="{cls}">{h.strip()}</div>'


TIC_CREU = True     # retoc 3: els «ü»/«û» (caràcters de Wingdings que arriben d'Odoo) es pinten com a tic negre (Sergi 20/11) / creu vermella; False = es veu el caràcter cru


def amb_alemany(tx):
    """Text curt de taula d'accessoris amb ES i EN/FR: s'hi afegeix la D si és a dades/titols-de.yaml (Sergi 30/11)."""
    if (tx.get('en') or tx.get('fr')) and not tx.get('de') and titol_de(tx): return {**tx, 'de': titol_de(tx)}
    return tx


def cella_valor(v, inline=False):
    if TIC_CREU and isinstance(v, str) and v.strip() in ('ü', 'û'):
        return '<span class="tic">&#10003;</span>' if v.strip() == 'ü' else '<span class="creu">&#10007;</span>'
    if isinstance(v, dict): return lang_inline(amb_alemany(v), 'ml-cell') if inline else lang_lines(v, 'ml-cell')
    if isinstance(v, str) and '□' in v:      # «□ 1 550 ó 600»: el número del requadre que hi ha al costat de la foto, no part de la mida (G13 p65-68)
        m = re.fullmatch(r'\s*□ ?(\d)\s+(.+)|(.+?)\s*□ ?(\d)\s*', v)
        if m: return f'<span class="lt num">{m.group(1) or m.group(4)}</span>{E((m.group(2) or m.group(3)).strip())}'
    return E(str(v)) if v is not None else ''


def nom_capcalera(c):
    """Nom de la columna en l'idioma triat (cau a l'ES), sense els sufixos tècnics «(2)», «(texto)»."""
    nm = c.get('nom_capcalera') or {}
    return U.nom_net(nm.get(OPC['idioma']) or nm.get('es') or '')


def icona_std(ctx, c):
    if c.get('icona_fixa'): return c['icona_fixa']
    if 'est' not in _STD: _STD['est'] = U.carrega_estandard()
    return U.icona_estandard(_STD['est'], ctx.grup, c['columna'])


_ICO_PAG = None
_BUIDA = {}


def _icona_buida(asset):
    """Icona del .pub que va quedar com un quadre llis (p. ex. «icona-wok.jpg»): no serveix de símbol."""
    if asset not in _BUIDA:
        try:
            from PIL import Image, ImageStat
            im = Image.open(os.path.join(ROOT, asset)).convert('RGBA')
            c = Image.alpha_composite(Image.new('RGBA', im.size, (191, 81, 48, 255)), im).convert('L')
            _BUIDA[asset] = ImageStat.Stat(c).stddev[0] < 3
        except Exception:
            _BUIDA[asset] = True
    return _BUIDA[asset]


def icona_pagina(ctx, c):
    """Símbol d'una columna per a la pàgina que s'està pintant (dades/icones-columna-pagina.yaml), o None."""
    global _ICO_PAG
    if _ICO_PAG is None:
        f = os.path.join(ROOT, 'dades', 'icones-columna-pagina.yaml')
        _ICO_PAG = (yaml.safe_load(open(f, encoding='utf8')) or {}) if os.path.exists(f) else {}
    return (_ICO_PAG.get(ctx.grup) or {}).get(f'p{getattr(ctx, "pag_actual", None)}:{c.get("columna")}')


def th_text(ctx, c, nom=None):
    """Capçalera «text primer»: nom sempre; icona estàndard petita damunt, només si la columna en té."""
    ic = icona_std(ctx, c)
    nom = nom if nom is not None else nom_capcalera(c)
    ov = icona_pagina(ctx, c)
    if ov and OPC['capcalera_simbol']: return f'<th class="hc sol" title="{E(nom)}">' + img(ov, 'hic') + '</th>'
    if not ic and OPC['capcalera_simbol'] and c.get('icones_capcalera') and not any(_icona_buida(i['asset']) for i in c['icones_capcalera']):
        # sense icona estàndard: el símbol de la tarifa original (.pub) en lloc de la paraula (Sergi 20/11); si l'extracció el va deixar buit, la paraula
        return f'<th class="hc sol" title="{E(nom)}">' + ''.join(img(i['asset'], 'hic') for i in c['icones_capcalera']) + '</th>'
    if ic and OPC['capcalera_simbol']:       # només el símbol (el significat és a la pàgina de simbologia); sense símbol, es manté el nom
        return f'<th class="hc sol" title="{E(nom)}">' + img(ic, 'hci') + '</th>'
    return ('<th class="hc">' + (img(ic, 'hci') if ic else '') + f'<div class="hcn" lang="{OPC["idioma"]}">{E(nom)}</div></th>')


_ASPECTE = {}


def amplada_icones(ctx, c, inline):
    """Amplada (cm, amb marge) que ocupen els símbols de la capçalera d'una columna, a la mida que els dona estil.css (.hic / .hci sol).
    Una columna no es fa mai més estreta (G12 p82: la porta quedava tapada per la reixa de la columna del costat, 1/12)."""
    def asp(a):
        if a not in _ASPECTE:
            try:
                from PIL import Image
                p = os.path.join(ROOT, a)
                if a.endswith('.bin') and os.path.exists(p[:-4] + '.png'): p = p[:-4] + '.png'
                w, h = Image.open(p).size; _ASPECTE[a] = w / h
            except Exception:
                _ASPECTE[a] = 1
        return _ASPECTE[a]
    if OPC['capcalera'] != 'text' or not c.get('columna') or not OPC['capcalera_simbol']: return 0
    ov = icona_pagina(ctx, c)
    if ov: return asp(ov) * (.6 if inline else .9) + .15
    ic = icona_std(ctx, c)
    if not ic and c.get('icones_capcalera') and not any(_icona_buida(i['asset']) for i in c['icones_capcalera']):
        return sum(asp(i['asset']) * (.6 if inline else .9) for i in c['icones_capcalera']) + .15
    if ic: return min(asp(ic) * (.5 if inline else .75), 1.1 if inline else 1.6) + .15
    return 0


def _suf_bloc(c):
    """Sufix de les claus de cel·la d'una columna segons el seu bloc: '' (bloc 1), '_2', '_3'..."""
    b = c.get('bloc') or 1
    return '' if b == 1 else f'_{b}'


def compacta_blocs(t):
    """Taula de 3 blocs o més (G14 prestatgeries de duralumini, una fila per mida i un bloc per nombre d'estants): les columnes dels blocs 2.. que
    repeteixen a totes les files el valor del bloc 1 (la mida, els muntants) no es dibuixen, com a la tarifa original; el codi, el preu i el que
    canvia entre blocs sí. Les taules de 2 blocs no canvien."""
    cols = t['columnes']
    if max([c.get('bloc') or 1 for c in cols] or [1]) < 3 or not t['files']: return t
    fora = set()
    for c in cols:
        if (c.get('bloc') or 1) == 1 or c.get('base', c['clau']) in ('codi', 'preu'): continue
        if all((f['cel_les'].get(c['clau']) or '') in ('', f['cel_les'].get(c.get('base', c['clau'])) or '') for f in t['files']): fora.add(c['clau'])
    return dict(t, columnes=[c for c in cols if c['clau'] not in fora]) if fora else t


def compacta_doble(ctx, t):
    """Taula doble (dos blocs de columnes iguals, un per a cada variant) on el bloc 2 repeteix fil per fil els valors i el preu del bloc 1
    (G12 p68-70: vitrines amb ventilació estàtica o dinàmica): com a l'original, una sola taula amb dues columnes de codi."""
    cols = t['columnes']
    b2 = [c for c in cols if c.get('bloc') == 2]
    if not b2 or not t['files']: return t
    for f in t['files']:
        cel = f['cel_les']
        if not cel.get('codi') or not cel.get('codi_2'): return t
        if ctx.preus.get(cel['codi']) != ctx.preus.get(cel['codi_2']): return t
        for c in b2:
            if c.get('base', c['clau']) in ('codi', 'preu'): continue
            if (cel.get(c['clau']) or '') != (cel.get(c.get('base', c['clau'])) or ''): return t
    nou = []
    for c in cols:
        if c.get('bloc') == 2: continue
        nou.append(c)
        if c.get('base', c['clau']) == 'codi':
            nou += [d for d in b2 if d.get('base', d['clau']) == 'codi']
    return dict(t, columnes=nou)


def _enganxa(a, b):
    if isinstance(a, dict) or isinstance(b, dict):
        da, db = (x if isinstance(x, dict) else {'es': x or '', 'en': x or '', 'fr': x or ''} for x in (a, b))
        return {l: f"{da.get(l) or da.get('es') or ''} {db.get(l) or db.get('es') or ''}".strip() for l in ('es', 'en', 'fr')}
    return f'{a or ""} {b or ""}'.strip()


def refa_cel_les(t):
    """Cel·les que Odoo té partides o enganxades respecte de la tarifa publicada (22/12):
    - una columna acabada en guió o barra («10/10 -») i la resta a la columna del costat («1,5»): una sola cel·la «10/10 - 1,5» (G10 p17-21, G15 p75 i p80);
    - «1 Ø 400» (nombre de plaques i diàmetre): dues cel·les sota la mateixa capçalera (G1 p42-43)."""
    cols, files = list(t['columnes']), t['files']
    es = lambda v: (v.get('es') if isinstance(v, dict) else v) or ''
    canvi = False
    i = 0
    while i < len(cols):
        c = cols[i]; k = c['clau']; base = c.get('base', k)
        vs = [es(f['cel_les'].get(k)).strip() for f in files]
        plens = [v for v in vs if v]
        d = cols[i + 1] if i + 1 < len(cols) else None
        if base in ('codi', 'preu') or not plens: i += 1; continue
        if d and (d.get('bloc') or 1) == (c.get('bloc') or 1) and d.get('base', d['clau']) not in ('codi', 'preu'):
            oberts = [len(v) > 1 and v[-1] in '-/' for v in vs]
            restes = [bool(es(f['cel_les'].get(d['clau'])).strip()) for f in files]
            if sum(oberts) >= .4 * len(plens) and oberts == restes:      # la segona columna només té valor on la primera queda oberta
                files = [dict(f, cel_les={**f['cel_les'], k: _enganxa(f['cel_les'].get(k), f['cel_les'].get(d['clau']))}) for f in files]
                cols[i:i + 2] = [dict(c, ample_cm=c['ample_cm'] + d['ample_cm'], unida=d)]; canvi = True
                i += 1; continue
        ms = [re.fullmatch(r'(\d+) (Ø ?\d+)', v) for v in vs]
        if all(ms):
            k2 = k + '__d'
            files = [dict(f, cel_les={**f['cel_les'], k: m.group(1), k2: m.group(2)}) for f, m in zip(files, ms)]
            cols[i:i + 1] = [dict(c, ample_cm=c['ample_cm'] * .4, tapa=2), dict(c, clau=k2, base=k2, ample_cm=c['ample_cm'] * .6, tapada=True)]; canvi = True
            i += 1
        i += 1
    return dict(t, columnes=cols, files=files) if canvi else t


def taula_html(ctx, t, inline=False, ample_cm=19.3):
    t = refa_cel_les(compacta_blocs(compacta_doble(ctx, t)))
    cols = t['columnes']
    tot = sum(c['ample_cm'] for c in cols) or 1
    # Sergi 27/11: una columna on un valor curt no hi cap («4 Kw 230/1V») s'eixampla amb l'espai que sobra a les altres, com a l'original
    W = ample_cm; amp = [c['ample_cm'] / tot * W for c in cols]
    cal = []
    for c in cols:
        cl = c['clau']; vs = [f['cel_les'].get(cl) for f in t['files']]
        cal.append(max([len(v) * .19 + .3 for v in vs if isinstance(v, str) and 0 < len(v) <= 18] or [0]))
        if c.get('base', cl) == 'codi':      # el codi mai no pot quedar tallat per la línia de la columna (Sergi 30/11)
            cal[-1] = max([sum(.28 if ch in 'MW' else .2 for ch in str(f['cel_les'].get('codi' + _suf_bloc(c)) or '')) + .35 for f in t['files']] or [0])      # M i W són molt més amples
    falta = sum(max(0, n - a) for n, a in zip(cal, amp))
    sobra = [max(0, a - max(n, 1.3)) if n <= a else 0 for n, a in zip(cal, amp)]
    if falta > 0 and sum(sobra) > 0:
        k = min(1, sum(sobra) and falta / sum(sobra))
        amp = [(n if n > a else a - s_ * k) if n > a else a - s_ * k for n, a, s_ in zip(cal, amp, sobra)]
        tf = sum(amp); amp = [a * W / tf for a in amp]
    for i, c in enumerate(cols):
        if c.get('base', c['clau']) == 'codi' and amp[i] < cal[i]:      # l'amplada que falta al codi surt de la columna més ampla
            j = max((j for j in range(len(cols)) if cols[j].get('base', cols[j]['clau']) != 'codi'), key=lambda j: amp[j])
            amp[j] -= cal[i] - amp[i]; amp[i] = cal[i]
    # Regla (1/12, G12 p68-70 i p82): si els valors curts, els codis i els preus no hi caben tots a la lletra de la taula (moltes columnes),
    # la lletra de tota la taula es redueix (mínim 65 %) i cada columna fa l'ample que necessita: res no surt de la seva cel·la.
    for i, c in enumerate(cols):
        if c.get('base', c['clau']) == 'preu':
            kc = 'codi' + _suf_bloc(c)
            cal[i] = max([len(fmt_preu(ctx.preus.get(f['cel_les'][kc]))) * .2 + .3 for f in t['files'] if f['cel_les'].get(kc)] or [0])
    req = [n if n > 0 else min(a, .8) for n, a in zip(cal, amp)]
    # una columna amb símbol a la capçalera no es fa mai més estreta que el símbol (G12 p82: la porta quedava tapada per la reixa, 1/12)
    ic_w = [amplada_icones(ctx, c, inline) if c.get('base', c['clau']) not in ('codi', 'preu') and not c.get('tapa') and not c.get('tapada') else 0 for c in cols]
    req = [max(r, w) for r, w in zip(req, ic_w)]
    esc = 1.0
    if any(a < n - .02 for n, a in zip(cal, amp)) and sum(req) > W:
        esc = max(.65, W / sum(req))
        amp = [r * esc for r in req]
        sob = W - sum(amp)
        if sob > 0:      # el que sobra, a les columnes sense valors curts (icones, textos llargs)
            lliures = [i for i, n in enumerate(cal) if n <= 0] or list(range(len(cols)))
            for i in lliures: amp[i] += sob / len(lliures)
    falta = sum(max(0, w - a) for a, w in zip(amp, ic_w))
    if falta > .01:      # el que falta als símbols surt de les columnes amb més marge sobre el que necessiten
        marge = [max(0, a - max(cal[i] * esc, ic_w[i], .5)) for i, a in enumerate(amp)]
        if sum(marge) > 0:
            k = min(1, falta / sum(marge))
            amp = [max(a, w) if w > a else a - m * k for a, w, m in zip(amp, ic_w, marge)]
            amp = [a * W / sum(amp) for a in amp]
    for c, a in zip(cols, amp): c['_amp'] = a
    est_t = f' style="--esc:{esc:.3f}"' if esc < 1 else ''
    h = f'<table class="tau{" hct" if OPC["capcalera"] == "text" else ""}{" cmp" if t.get("compacta") else ""}"{est_t}><colgroup>' + ''.join(f'<col style="width:{a / W * 100:.2f}%">' for a in amp) + '</colgroup>'
    h += '<thead>'
    if t.get('banner'):
        h += f'<tr><th class="ban" colspan="{len(cols)}">{lang_lines(t["banner"], "ml-tit")}</th></tr>'
    if t.get('titol') and not (inline and ample_cm < 4.0):     # targeta de menys de 4 cm (G13 p21, 2/12): el títol hi fa 4-8 línies i l'original no el porta (és el títol de la pàgina)
        tt = t['titol']
        falten = [x for x, v in (('FR', tt.get('fr') or not tt.get('en')), ('DE', not AMB_DE or not tt.get('en') or titol_de(tt))) if not v]
        if inline and falten: ctx.avisos.append(f'títol de taula sense {"/".join(falten)}: «{tt.get("es")}» | EN «{tt.get("en")}»')
        if inline and tt.get('en'):
            h += (f'<tr><th class="tit" colspan="{len(cols)}"><div class="ml-tit"><div class="l-es">{E(U.repara_faltes_es(tt["es"]))}</div>'
                  f'<div class="l-x"><span class="lt">E</span>{E(tt["en"])} <span class="lt">F</span>{E(tt.get("fr", ""))}'
                  + (f' <span class="lt">D</span>{E(titol_de(tt))}' if titol_de(tt) else '') + '</div></div></th></tr>')
        else: h += f'<tr><th class="tit" colspan="{len(cols)}">{lang_lines(tt, "ml-tit")}</th></tr>'
    h += '<tr class="hdr">'
    # dues columnes de la mateixa taula amb el mateix nom visible («Fuegos gas» x2: dues zones de fogons): se les numera al visible (Odoo no canvia)
    noms_vis = [nom_capcalera(c) if c.get('columna') and c.get('nom_capcalera') else None for c in cols]
    kv = [(c.get('bloc') or 1, x.lower()) if x else None for c, x in zip(cols, noms_vis)]      # dins del mateix bloc (les taules dobles repeteixen columnes)
    rep = {k: kv.count(k) for k in kv if k}
    cont = {}
    for i, x in enumerate(noms_vis):
        if x and rep[kv[i]] > 1:
            cont[kv[i]] = cont.get(kv[i], 0) + 1
            noms_vis[i] = f'{x} {cont[kv[i]]}'
    for c, nv in zip(cols, noms_vis):
        base = c.get('base', c['clau'])
        if c.get('tapada'): continue
        if c.get('tapa'): h += th_text(ctx, c, nv).replace('<th', f'<th colspan="{c["tapa"]}"', 1); continue
        if c.get('unida') and OPC['capcalera'] == 'text' and c.get('columna') and c['unida'].get('columna'):
            dins = [re.sub(r'^<th[^>]*>|</th>$', '', th_text(ctx, x)) for x in (c, c['unida'])]
            if nom_capcalera(c).lower() == nom_capcalera(c['unida']).lower(): dins = dins[:1]
            h += '<th class="hc sol unida">' + ''.join(dins) + '</th>'; continue
        if base == 'preu': h += '<th class="eur">€</th>'
        elif OPC['capcalera'] == 'text' and c.get('columna') and base != 'codi' and c.get('nom_capcalera'):
            th, tx = th_text(ctx, c, nv), c.get('text_capcalera') or {}
            if inline and '<img' not in th and (tx.get('en') or tx.get('fr')):      # capçalera només de text a les taules d'accessoris: amb E i F com a l'original
                # columna estreta: en 3 línies o més feia la capçalera més alta que la de la taula del costat (G9 p44, G8 p52) -> lletra petita
                mini = ' mini' if sum(len(tx.get(l) or '') + 2 for l in ('es', 'en', 'fr')) * .115 / max(c.get('_amp', 9) - .16, .3) > 1.5 else ''
                th = '<th>' + lang_inline(amb_alemany(tx), 'ml-h' + mini) + '</th>'
            h += th
        elif c.get('icones_capcalera'):
            h += '<th>' + ''.join(img(i['asset'], 'hic') for i in c['icones_capcalera']) + '</th>'
        else:
            tx = c.get('text_capcalera') or {}
            h += '<th>' + ((lang_inline(amb_alemany(tx), 'ml-h') if inline else lang_lines(tx, 'ml-h')) if isinstance(tx, dict) and tx else '') + '</th>'
    h += '</tr></thead><tbody>'
    for f in t['files']:
        h += '<tr>'; vist = set()
        for c in cols:
            cl = c['clau']; base = c.get('base', cl); suf = _suf_bloc(c)
            b_ = c.get('bloc') or 1
            if (f.get('sub') or {}).get(b_):      # subtítol dins la taula (cubetes gastronorm per mida o per tipus)
                if b_ not in vist:
                    vist.add(b_); sb = f['sub'][b_]
                    h += (f'<td class="subt" colspan="{sum((x.get("bloc") or 1) == b_ for x in cols)}">'
                          + (lang_inline(amb_alemany(sb), 'ml-cell') if isinstance(sb, dict) else E(sb)) + '</td>')
                continue
            cod = f['cel_les'].get('codi' + suf) or ''
            v = f['cel_les'].get(cl)
            if base == 'codi':
                h += f'<td class="cod">{codi_html(cod) if cod else ""}</td>'
            elif base == 'preu':
                if not cod: h += '<td class="preu"></td>'; continue
                pv = ctx.preus.get(cod)
                if pv is None: ctx.avisos.append(f'{cod}: sense preu a Odoo')
                h += f'<td class="preu" data-codi="{E(cod)}">{fmt_preu(pv)}</td>'
            elif base == 'energia' and v:
                iv = ctx.d['plantilla'].get('icones_valor_energia', {})
                h += '<td class="ico">' + ''.join(img(iv[x], 'cel-ico') for x in str(v).split('+') if x in iv) + '</td>'
            else:
                nw = ' class="nw"' if isinstance(v, str) and 0 < len(v) <= 18 else ''      # valors curts («2 x 3,6», «4,4 Kw 230/1V»): en una línia, com a l'original
                st = ''
                hi = c.get('_amp', c['ample_cm'] / tot * 19.3)
                if nw:      # Sergi 27/11: «4 Kw 230/1V» sortia de la cel·la i «4,4 Kw 230/1V» es partia: si no hi cap, lletra més petita
                    cal_ = (len(v) * .19 + .25) * esc
                    if cal_ > hi: st = f' style="font-size:{max(6.5, 10 * esc * hi / cal_):.1f}pt"'
                elif isinstance(v, str) and len(v) > 18 and '\n' not in v:
                    # valor llarg que es parteix («250/1500 2500/11000», G16 p7): en dues línies o més ha de cabre a l'alçada de la fila
                    n_l = -(-(len(v) * .19 * esc) // max(hi - .16, .3))
                    if n_l >= 2: st = f' style="font-size:{max(6.5, min(9, 18 / n_l)) * esc:.1f}pt;line-height:1.05"'
                h += f'<td{nw}{st}>{cella_valor(v, inline)}</td>'
        h += '</tr>'
    return h + '</tbody></table>'


# ----------------------------------------------------------------------------- tipus de pàgina
_TITOL_POS = None


def _titol_pos():
    global _TITOL_POS
    if _TITOL_POS is None:
        f = os.path.join(ROOT, 'dades', 'portada-titol.yaml')
        _TITOL_POS = (yaml.safe_load(open(f, encoding='utf8')) or {}) if os.path.exists(f) else {}
    return _TITOL_POS


_LINIES = None


def _linies_portada():
    global _LINIES
    if _LINIES is None:
        f = os.path.join(ROOT, 'dades', 'portada-linies.yaml')
        _LINIES = (yaml.safe_load(open(f, encoding='utf8')) or {}) if os.path.exists(f) else {}
    return _LINIES


FLETXA_SVG = ('<svg class="fl-svg" viewBox="0 0 12 12" width="1.25cm" height="1.25cm"><path d="M1.6 1.6L10.4 10.4M1.6 1.6H6M1.6 1.6V6M10.4 10.4H6M10.4 10.4V6" '
              'stroke="#000" stroke-width="1.05" stroke-linecap="round" stroke-linejoin="round" fill="none"/></svg>')


def pagina_portada(ctx, p, n):
    g = p['grup']
    h = '<div class="page portada">'
    h += '<svg class="franges-svg" viewBox="0 0 21 29.7" width="21cm" height="29.7cm"><defs><linearGradient id="gd"><stop offset="0" stop-color="#ffbd00"/><stop offset=".5" stop-color="#ff0800"/><stop offset="1" stop-color="#ffbd00"/></linearGradient></defs>'
    lin = _linies_portada().get(g['numero'])
    davant = ''
    if lin:        # segments reals mesurats a la tarifa publicada (dades/portada-linies.yaml): direcció, gruix i si van per sobre de les fotos
        for l_ in lin:
            gid = f'gl{len(davant) + len(h) % 997}{int(l_["x1"] * 100)}{int(l_["y1"] * 100)}'
            ln = (f'<defs><linearGradient id="{gid}" gradientUnits="userSpaceOnUse" x1="{l_["x1"]}" y1="{l_["y1"]}" x2="{l_["x2"]}" y2="{l_["y2"]}"><stop offset="0" stop-color="#ffbd00"/><stop offset=".5" stop-color="#ff0800"/><stop offset="1" stop-color="#ffbd00"/></linearGradient></defs>'
                  f'<line x1="{l_["x1"]}" y1="{l_["y1"]}" x2="{l_["x2"]}" y2="{l_["y2"]}" stroke="url(#{gid})" stroke-width="{l_["w"]}"/>')
            if l_.get('davant'): davant += ln
            else: h += ln
    else:
        for d in p.get('decoracio', []):
            if d['forma'] == 'degradat':
                q = d['pos']
                h += f'<line x1="{q["x"]}" y1="{q["y"] + q["h"]}" x2="{q["x"] + q["w"]}" y2="{q["y"]}" stroke="url(#gd)" stroke-width=".22" gradientUnits="userSpaceOnUse"/>'
    h += '</svg>'
    for im in p['imatges']:
        if im['asset'].lower().endswith('.emf'): continue     # quadre de número (.emf) de G10/G15: el navegador no el mostra (icona trencada)
        pos = im['pos']; rol = im.get('rol')
        if rol == 'segell_data':
            a, b = ctx.data.split('/')
            h += segell_svg(a, b, pos)
            continue
        h += f'<img class="abs {rol}" style="left:{pos["x"]}cm;top:{pos["y"]}cm;width:{pos["w"]}cm;height:{pos["h"]}cm" src="{BASE}{redueix(recorta_pub(im["asset"], True))}">'
    if davant:
        h += ('<svg class="franges-svg" viewBox="0 0 21 29.7" width="21cm" height="29.7cm" style="z-index:2"><defs><linearGradient id="gd2"><stop offset="0" stop-color="#ffbd00"/><stop offset=".5" stop-color="#ff0800"/><stop offset="1" stop-color="#ffbd00"/></linearGradient></defs>' + davant + '</svg>')
    h += f'<div class="grup-et">{E(g["etiqueta"]["es"])}<span class="grup-num">{g["numero"]}</span></div>'
    series = g.get('serie', [])
    if g['numero'] in (10, 15): series = []        # G10, G15: la portada publicada no du sèrie (el .pub n'arrossega una «700» d'un altre grup)
    nom = g.get('nom', '')
    for s_ in reversed(series): nom = re.sub(r'\s*' + re.escape(s_) + r'\s*$', '', nom).strip()
    ss = f'<span class="fl">{FLETXA_SVG}</span>'.join(f'<span class="ser">{s_}</span>' for s_ in series)
    if len(series) == 1: ss = f'<span class="fl">{FLETXA_SVG}</span>' + ss        # G3-G5: la fletxa va entre el nom i la sèrie
    llarg = len(nom) + sum(len(s_) + 3 for s_ in series)
    mida = f' style="font-size:{max(16, min(33, 33 * 34 / llarg)):.1f}pt"' if llarg > 34 else ''      # noms llargs (G6: «EQUIPOS GRAN PRODUCCIÓN / ...»): redueix la lletra perquè càpiga
    nom_h = E(nom)
    pt = _titol_pos().get(g['numero'])
    if pt:        # posició i llargada del títol a la tarifa publicada (dades/portada-titol.yaml); el JS (AJUST_JS) n'ajusta la mida
        base = 33
        if llarg > 34 and ' / ' in nom and g['numero'] == 6: nom_h = E(nom).replace(' / ', '<br>')        # nom llarg (G6): a la tarifa publicada va en dues línies (ES / EN)
        else: base = max(16, min(33, 33 * 34 / llarg)) if llarg > 34 else 33
        mida = (f' style="left:{(pt["x0"] + pt["x1"]) / 2:.2f}cm;top:{(pt["y0"] + pt["y1"]) / 2:.2f}cm;right:auto;bottom:auto;'
                f'font-size:{base:.1f}pt;transform:translate(-50%,-50%) rotate(180deg)" data-len="{pt["y1"] - pt["y0"]:.2f}" data-mida="{base:.1f}"')
    h += f'<div class="grup-nom"{mida}>{nom_h} {ss}</div>'
    tc = dict(p['titol_catalog'])
    if len(tc) == 1:        # G3-G5, G7, G8, G11, G14, G15: les 4 línies (ES, E, F, D) arriben en un sol text: «CATÁLOGO / TARIFA E CATALOG / PRICE LIST F ...» (o separades per □)
        pt_ = re.split(r'\s+(?:□|E|F|D)\s+(?=[A-ZÁÉÍÓÚ])', tc['es'])
        if len(pt_) == 4: tc = dict(zip(('es', 'en', 'fr', 'de'), [x.strip() for x in pt_]))
    h += '<div class="cat-tit"><div class="e0">' + E(tc['es']) + '</div>' + ''.join(f'<div><span class="lt lt-o">{l[0].upper()}</span>{E(tc[l])}</div>' for l in ('en', 'fr', 'de') if l in tc and (l != 'de' or AMB_DE)) + '</div>'
    return h + '</div>'


def franja_dos_logos(bl, toks):
    """Franja amb dos logos de sèrie (G2: SERIE MASTER 450 · SERIE 5 550 SNACK): logos girats a la posició del .pub i textos entre mig,
    de baix a dalt, amb la llargada fixada (no depèn de la lletra del sistema). bl: logos ordenats per y (bl[0] el de dalt)."""
    dalt, baix = bl[0], bl[1]
    h = ''
    for l in (dalt, baix):
        q = l['pos']; w, hh = q['h'], q['w']                  # girat 90°: l'ample de la imatge és l'alt del requadre
        cx, cy = 2.0, q['y'] + q['h'] / 2
        marc = '' if _logo_negre(l['asset']) else ';border:.07cm solid #fff;padding:.06cm'      # SERIE 5 porta marc blanc a l'original
        h += (f'<img class="abs{" blanc" if _logo_negre(l["asset"]) else ""}" style="left:{cx - w / 2:.3f}cm;top:{cy - hh / 2:.3f}cm;width:{w}cm;height:{hh}cm;'
              f'box-sizing:border-box;object-fit:contain;transform:rotate(-90deg){marc}" src="{BASE}{redueix(l["asset"])}">')
    svg = '<svg style="position:absolute;left:0;top:0" width="4cm" height="29.7cm" viewBox="0 0 4 29.7">'
    for text, y1, y0 in ((f'{toks[1]} {toks[2]}', dalt['pos']['y'] - .45, .85), (toks[0], baix['pos']['y'] - .2, dalt['pos']['y'] + dalt['pos']['h'] + .15)):
        svg += (f'<text transform="translate(2.95 {y1:.2f}) rotate(-90)" textLength="{y1 - y0:.2f}" lengthAdjust="spacingAndGlyphs" fill="#fff" '
                f'style="font-family:\'Avenir Next Condensed\',\'Roboto Condensed\',\'Liberation Sans Narrow\',\'Arial Narrow\',sans-serif;font-weight:bold;font-size:2.65px">{E(text)}</text>')
    return h + svg + '</svg>'


# Text vertical de l'índex de cada grup tal com és al catàleg publicat (Sergi 21/12: el mateix format gran a tots els grups).
# (mida en pt, [(text, x esquerra, y de dalt, y de baix) en cm de la pàgina]). G1 i G2 ja surten com l'original.
FRANJA_ORIGINAL = {
    3: (55, [('SERIE MASTER 600 SNACK', .73, 1.0, 27.3)]),
    4: (55, [('SERIE MASTER 700', .73, 4.7, 23.6)]),
    5: (55, [('SERIE MASTER 900', .73, 4.7, 23.6)]),
    6: (49.9, [('EQUIPOS GRAN PRODUCCIÓN', .18, .8, 27.5), ('HIGH-PRODUCTION EQUIPMENT', 1.75, 0, 28.3)]),
    7: (40.1, [('EQUIPOS CALIENTES', .4, 6.9, 22.1), ('HOT EQUIPMENT / ÉQUIPEMENT CHAUD', 1.96, .6, 28.7)]),
    8: (48, [('HORNOS / OVENS / FOURS', .89, 2.9, 25.4)]),
    9: (48, [('ASADORES Y BARBACOAS', -.03, 2.6, 25.7), ('ROASTERS AND BARBECUES', 1.81, 1.6, 26.7)]),
    10: (37, [('CAMPANAS', .41, 10.6, 18.4), ('EXTRACTOR HOODS / HOTTES ASPIRANTES', 1.87, .3, 29.0)]),
    11: (32.4, [('FRÍO INDUSTRIAL / INDUSTRIAL COLD', .63, 3.9, 25.5), ('ABATIDORES DE TEMPERATURA / BLAST CHILLERS', 1.86, 0, 29.4)]),
    12: (44.2, [('EXPOSITORES Y VITRINAS', .13, 4.3, 25.0), ('DISPLAYS AND SHOWCASES', 1.83, 3.4, 25.9)]),
    13: (72, [('LAVADO / WASHING', .34, 1.5, 26.8)]),
    14: (37, [('ELEMENTOS NEUTROS', .41, 6.9, 22.1), ('NEUTRAL ELEMENTS / ELEMENTS NEUTRES', 1.87, .2, 29.1)]),
    15: (63.6, [('DROP-IN / BUFFETS', -.39, 3.1, 25.4), ('SELF-SERVICE', 1.45, 6.1, 23.0)]),
    16: (35, [('MAQUINARIA AUXILIAR', .58, 7.3, 21.7), ('AUXILIARY MACHINERY', 1.96, 4.2, 25.0)]),
}


def franja_original(grup, abatidors=True):
    mida, linies = FRANJA_ORIGINAL[grup]
    if grup == 11 and not abatidors: linies = [(linies[0][0], 1.3) + linies[0][2:]]      # cap abatidor al catàleg: la franja no n'anuncia
    cm = mida * 2.54 / 72
    svg = '<svg style="position:absolute;left:0;top:0;overflow:visible" width="4cm" height="29.7cm" viewBox="0 0 4 29.7">'
    for text, x, y0, y1 in linies:
        y0 = max(y0 + .28 * cm, .15)       # l'espai final del text original queda a dalt
        svg += (f'<text transform="translate({x + .905 * cm:.2f} {y1:.2f}) rotate(-90)" textLength="{y1 - y0:.2f}" lengthAdjust="spacingAndGlyphs" fill="#fff" '
                f'style="font-family:\'Liberation Sans\',Arial,sans-serif;font-weight:bold;font-size:{cm:.3f}px">{E(text)}</text>')
    return svg + '</svg>'


def pagina_index(ctx, p, n):
    bl = sorted(p.get('banda_logos', []), key=lambda l: l['pos']['y'])
    if bl: dreta = bl[0]['pos']['x'] > 10
    else: dreta = bool(p.get('targetes')) and min(t['pos']['x'] for t in p['targetes']) < 4     # G3-G5: la franja és a l'altra banda de les targetes
    if ctx.grup == 11: dreta = False      # a l'original la franja del G11 és a l'esquerra
    lateral = p.get('banda_lateral', '')
    linies, de_nom = None, False
    if not lateral.strip() and not bl:
        de_nom = True      # G1, G6-G16: l'extracció no porta el text lateral; hi va el nom sencer del grup, com a l'original (Sergi 20/11: «MÁQUINAS - MACHINES BAR», no «MÁQUINAS»)
        lateral = re.sub(r'\s+', ' ', ctx.d['grup'].get('nom', '')).strip()
        if len(lateral) > 26:               # nom llarg (G6 «EQUIPOS GRAN PRODUCCIÓN / HIGH-PRODUCTION EQUIPMENT»): dues línies, ES i EN, com a l'original
            m = re.split(r'\s+/\s+|\s+-\s+', lateral, maxsplit=1)
            if len(m) == 2: linies = m
    toks = lateral.split()
    h = '<div class="page index">'
    h += f'<div class="franja {"dreta" if dreta else "esq"}">'
    if len(bl) == 2 and len(toks) == 3:
        h += franja_dos_logos(bl, toks)
    elif ctx.grup in FRANJA_ORIGINAL:
        h += franja_original(ctx.grup, any('ABATIDOR' in str(U.trio_titol((q.get('capcalera') or {}).get('titol') or {}).get('es')).upper() for q in ctx.pagines if q['tipus'] == 'producte'))
    elif linies:
        llarg = max(len(x) for x in linies)
        h += f'<div class="vt" style="font-size:{max(18, min(34, 50 * 18 / llarg)):.1f}pt;line-height:1.1">' + '<br>'.join(E(x) for x in linies) + '</div>'
    else:
        mida = f' style="font-size:{max(22, min(52, 52 * 23 / len(lateral))):.1f}pt"' if de_nom else (
            f' style="font-size:{max(22, min(50, 50 * 13 / len(lateral))):.1f}pt"' if len(lateral) > 13 else '')
        h += f'<div class="vt"{mida}>{E(lateral)}</div>' + ''.join(img(l['asset'], 'bl') for l in bl)
    h += '</div>'
    # Sergi 20/11 (G11): targetes que envaeixen la franja (les automàtiques ocupen tota l'amplada) -> es comprimeixen en horitzontal dins l'espai lliure
    xs = [t['pos'] for t in p['targetes']] + [f['pos'] for t in p['targetes'] for f in t['fotos']]
    lliure = (0.6, 16.6) if dreta else (4.4, 20.4)
    x0 = min(q['x'] for q in xs) if xs else 0; x1 = max(q['x'] + q['w'] for q in xs) if xs else 0
    esc = None
    if xs and (x0 < lliure[0] - .05 or x1 > lliure[1] + .05):
        s = min(1.0, (lliure[1] - lliure[0]) / (x1 - x0))
        esc = lambda q: dict(q, x=round(lliure[0] + (q['x'] - x0) * s, 3), w=round(q['w'] * s, 3))
    for t in p['targetes']:
        if esc: t = dict(t, pos=esc(t['pos']), fotos=[dict(f, pos=esc(f['pos'])) for f in t['fotos']])
        pos = t['pos']
        pg = ctx.enllac_pags(t['enllac_pagines'])
        et = t.get('etiqueta', {}).get('es')
        pre = re.sub(r'\s*G\d+ PAG.*$', '', et).strip() if et else ''
        h += f'<div class="card-bar" style="left:{pos["x"]}cm;top:{min(pos["y"], 27.45) if ctx.grup == 4 else pos["y"]}cm;width:{pos["w"]}cm"><span class="pre">{E(pre)}</span><span>G{ctx.grup} PAG. {pg}</span></div>'
        if t['fotos']:      # filet vertical granat sota la barra, al costat de la franja, com a l'original (Sergi 30/11); les barres sense fotos (accessoris) no en porten
            ys = sorted(u['pos']['y'] for u in p['targetes'])
            seg = [y for y in ys if y > pos['y'] + .1]
            ant = [y for y in ys if y < pos['y'] - .1]
            pas = (seg[0] - pos['y']) if seg else (pos['y'] - ant[-1]) if ant else 7.0
            alt = min(5.3, .76 * pas, 28.2 - pos['y'])
            x = pos['x'] + pos['w'] - .13 if dreta else pos['x']
            h += f'<div class="card-vora" style="left:{x:.3f}cm;top:{pos["y"]}cm;height:{alt:.2f}cm"></div>'
        for f in t['fotos']:
            fp = f['pos']
            aj = ';object-fit:contain' if f.get('ajust') == 'contain' else ''   # fotos d'Odoo (targetes automàtiques)
            a = f['asset']
            # requadre del .pub molt més estret (o baix) que la foto: el .pub en mostrava només el producte; sense els marges blancs no queda petita
            if fp.get('w') and fp.get('h') and abs(_aspecte(a) / (fp['w'] / fp['h']) - 1) > .25: a = retalla(a)
            elif f.get('ajust') == 'contain': a = retalla(a)      # Sergi 20/11 (G11): sense marges blancs, cap miniatura no queda minúscula al costat de les altres
            h += f'<img class="abs" style="left:{fp["x"]}cm;top:{fp["y"]}cm;width:{fp["w"]}cm;height:{fp["h"]}cm{aj}" src="{BASE}{redueix(a)}">'
    return h + peu(ctx, p, n) + '</div>'


_MAJ = 'A-ZÁÉÍÓÚÀÈÒÇÑÜ'
_TITOL = re.compile(r'(?<![\w])([' + _MAJ + r']{3,}(?: [' + _MAJ + r']{1,}){0,4})(?= [' + _MAJ + r'][a-záéíóúàèòçñü])')


def estructura_text(text):
    """Un paràgraf pla del .pub («CONSTRUCCIÓN En acero... □ PLANCHAS A GAS Con grifos...») es torna a estructurar com l'original:
    títols de secció en vermell, una vinyeta per frase i els □ (que eren els números de referència a les fotos) com a 1, 2, 3...
    Retorna [('h', títol) | ('li', text amb §n§ per a les referències)] o None si no sembla un paràgraf d'aquest tipus."""
    t = re.sub(r'\s+', ' ', text).strip()
    tit = list(_TITOL.finditer(t))
    if len(t) < 250 or not tit: return None
    k = [0]

    def ref(m): k[0] += 1; return f' §{k[0]}§ '
    t = re.sub(r'\s*\u25a1\s*', ref, t); tit = list(_TITOL.finditer(t))
    out = []; pos = 0
    for m in tit + [None]:
        cos = t[pos:m.start()] if m else t[pos:]
        for fr in re.split(r'(?<=[.!?§])\s+(?=[' + _MAJ + r'])', cos.strip()):
            fr = fr.strip()
            if fr: out.append(('li', fr))
        if m: out.append(('h', m.group(1))); pos = m.end()
    return out


def _amb_refs(x):
    return re.sub(r'\s*§(\d+)§', lambda m: f' <i class="ref">{m.group(1)}</i>', E(x)).strip()


def parag_html(ps):
    out = []; lst = False
    for q in ps:
        est = estructura_text(q['text']) if q['role'] != 'titol' else None
        if est:
            for tipus, x in est:
                if tipus == 'h':
                    if lst: out.append('</ul>'); lst = False
                    out.append(f'<h3>{E(x)}</h3>')
                else:
                    if not lst: out.append('<ul>'); lst = True
                    out.append(f'<li>{_amb_refs(x)}</li>')
            continue
        q = dict(q, text=re.sub(r' {2,}', ' ', q['text'].replace('\u25a1', '')).strip())      # □ = número de referència del .pub sense glifo (les refs ja van a q['refs'])
        refs = ''.join(f'<i class="ref">{r}</i>' for r in q.get('refs', []))
        if q['role'] == 'titol':
            if lst: out.append('</ul>'); lst = False
            out.append(f'<h3>{E(q["text"])}</h3>')
        else:
            if not lst: out.append('<ul>'); lst = True
            out.append(f'<li>{E(q["text"])} {refs}</li>')
    if lst: out.append('</ul>')
    return ''.join(out)


def _aspecte(src):
    try:
        from PIL import Image
        w, h = Image.open(os.path.join(ROOT, src)).size
        return w / h
    except Exception:
        return 1.0


def blocs_html(blocs, grup=None, pag=None):
    """Pàgina d'informació en mode «blocs» (dades d'Odoo: pagines_odoo.blocs_de): files de fotos amb la seva referència i blocs imatge + text per idioma."""
    W_, GAP = 18.6, 0.5                                          # ample útil (cm) i separació entre fotos
    files = [b for b in blocs if b['k'] == 'fotos']
    for b in files:
        for i_, f in enumerate(b['fotos'], 1): f.update(asset=recorta_pub(f['asset'], clau=(grup, pag, f['referencia'] if f.get('referencia') is not None else i_) if pag is not None else None))      # retall de la tarifa original (si en té)
    asps = [[_aspecte(f['asset']) for f in b['fotos']] for b in files]
    alt = min([6.2] + [(W_ - GAP * 2) / max(sum(a), 3 * 0.9) for a in asps])         # totes les files de fotos tenen la mateixa alçada (la que faci caber la més ampla)
    h = '<div class="bl-cos">'
    for b in blocs:
        if b['k'] == 'fotos':
            fs = b['fotos']; asp = asps[files.index(b)]
            h += f'<div class="bl-fila" style="height:{alt:.2f}cm">'
            for f, a in zip(fs, asp):
                ref = f'<i class="bl-n">{f["referencia"]}</i>' if f.get('referencia') else ''
                h += f'<div class="bl-foto" style="width:{alt * a:.2f}cm"><img src="{BASE}{redueix(f["asset"])}">{ref}</div>'
            h += '</div>'
        elif b['k'] == 'text':           # text de la pàgina del Doc (paràgrafs normals): títols en negreta + vinyetes, sota els blocs
            h += '<div class="bl-text">'
            for l in b['linies']:
                h += (f'<p class="bl-vin">{E(l["t"])}</p>' if l['vinyeta'] else f'<p class="{"bl-tit" if l["neg"] else "bl-par"}">{E(l["t"])}</p>')
            h += '</div>'
        else:
            num = f'<i class="bl-n">{E(b["num"])}</i>' if b.get('num') else ''
            h += f'<div class="bl-bloc">{num}<div class="bl-img"><img src="{BASE}{redueix(b["asset"])}"></div><div class="bl-cols">'
            for c in b['cols']:
                marc = f'<span class="lt">{c["idioma"][0].upper()}</span>' if c['idioma'] != 'es' else ''
                tag = 'ol' if c['numerat'] else 'ul'
                h += (f'<div class="bl-col"><h4>{marc}{E(c["titol"])}</h4><{tag} class="bl-{"num" if c["numerat"] else "vin"}">'
                      + ''.join(f'<li>{E(x)}</li>' for x in c['items']) + f'</{tag}></div>')
            h += '</div></div>'
    return h + '</div>'


def pagina_info(ctx, p, n):
    if p.get('blocs'):
        return '<div class="page info blocs">' + capcalera(ctx, p) + blocs_html(p['blocs'], ctx.grup, p['n']) + peu(ctx, p, n) + '</div>'
    h = '<div class="page info">' + capcalera(ctx, p)
    dalt = [c for c in p['columnes'] if c['pos']['y'] < 1 and c['pos']['y'] + c['pos']['h'] <= 2.2]      # requadre dins la franja = títol
    if dalt:
        tit, resta = parteix_titol(' '.join(q['text'] for c in dalt for q in c['paragrafs']), p.get('_cos'))
        h += titol_franja(ctx, tit, bool((p.get('capcalera') or {}).get('serie')), n)
    cols = [c for c in p['columnes'] if c not in dalt]
    if dalt and resta:      # text de cos que venia dins el requadre del títol: passa a dalt de la primera columna
        if cols: cols[0] = {**cols[0], 'paragrafs': [{'role': 'text', 'text': resta}] + cols[0]['paragrafs']}
        else: ctx.avisos.append(f'p{n}: text de cos dins la capçalera: «{resta[:60]}»')
    for c in cols:
        pos = c['pos']
        mida = None
        for q in c['paragrafs']:
            if q['role'] == 'text' and q.get('estil', {}).get('mida'): mida = q['estil']['mida']; break
        marc = f'<div class="col-lang"><span class="lt">{c["idioma"][0].upper()}</span></div>' if c['idioma'] != 'es' else ''
        h += (f'<div class="info-col" style="left:{pos["x"]}cm;top:{pos["y"]}cm;width:{pos["w"]}cm;font-size:{(mida or 10.5) * 0.93:.1f}pt">'
              f'{marc}{parag_html(c["paragrafs"])}</div>')
    for i_, f in enumerate(p.get('fotos', []), 1):
        pos = f['pos']
        h += f'<div class="abs foto-ref" style="left:{pos["x"]}cm;top:{pos["y"]}cm;width:{pos["w"]}cm;height:{pos["h"]}cm"><img src="{BASE}{redueix(recorta_pub(f["asset"], clau=(ctx.grup, p["n"], f["referencia"] if f.get("referencia") is not None else i_)))}">'
        if f.get('referencia'): h += f'<i class="ref big">{f["referencia"]}</i>'
        h += '</div>'
    for i in p.get('insignies', []):
        pos = i['pos']
        h += f'<img class="abs" style="left:{pos["x"]}cm;top:{pos["y"]}cm;width:{pos["w"]}cm" src="{BASE}{redueix(i["asset"])}">'
    return h + peu(ctx, p, n) + '</div>'


def etiqueta_foto(f):
    """Etiqueta d'una foto: un o diversos codis (variants gas/elèctrica, potències...), cada un amb les seves icones i text."""
    codis = f.get('codis') or [{'codi': f['codi']}]
    h = ''.join(img(i['asset'], 'et-ico-f') for i in f.get('icones_foto', []) or []) if OPC['icones_etiqueta_foto'] else ''
    h = f'<span class="et-fotoic">{h}</span>' if h else ''
    if len(codis) > 10:      # foto compartida per moltes files (prestatgeries): primer i últim codi; la resta són a la taula
        codis = [codis[0], codis[-1]]; mes = '<i class="mes">…</i>'
    else: mes = ''
    for k, c in enumerate(codis):
        if k == 1 and mes: h += mes
        ic = ''.join(img(a, 'et-ico') for a in c.get('icones_etiqueta', []) or [])
        tx = f'<em>{E(c["text_etiqueta"])}</em>' if c.get('text_etiqueta') else ''
        h += f'<span class="cx"><span class="cl"><i class="fletxa"><svg viewBox="0 0 10 14" width=".26cm" height=".36cm"><path d="M5 0L10 5.2H6.9V14H3.1V5.2H0Z" fill="#cc0000"/></svg></i><span class="c">{codi_html(c["codi"])}</span>{ic}</span>{tx}</span>'
    return f'<div class="et">{h}</div>'


def es_titol_pagina(q):
    """Text gran sota la capçalera («HASTA FIN DE EXISTENCIAS»): títol de la pàgina, no llegenda."""
    return 1.0 <= q['pos']['y'] < 4.0 and q['pos']['w'] > 8 and len(U.net(q.get('text'))) > 6 and not re.search(r'\d', q['text'])


def titols_pagina_html(p):
    # un text amb els tres idiomes (G10 p24, agent extintor) és una nota: ES / E / F en lletra de nota, no un títol gegant
    return ''.join(nota_idiomes_html(q['text'], 'nota-sola') if len(parteix_idiomes(q['text'])) > 2 else f'<div class="titol-pag">{E(q["text"].strip())}</div>'
                   for q in (p.get('textos_pagina') or []) if es_titol_pagina(q))


def _es_avis(t):
    """Text gran sense números ni idiomes («HASTA FIN DE EXISTENCIAS»): és un avís de la pàgina, no material ni nota."""
    return t.upper() == t and len(t) > 6 and not re.search(r'\d', t) and not re.search(r'\s[EFD]\s', t) and ' / ' not in t


def _es_nota(t):
    """Nota multillengua («CON TEMPORIZADOR E WITH TIMER F ... D ...», «MANDOS ... / E CONTROLS ... »): caixa a part, mai dins el requadre de material."""
    return len(t) > 16 and not _es_avis(t)


def parteix_idiomes(t):
    """«ES E en F fr D de» (o amb « / ») -> [('', es), ('E', en), ('F', fr), ('D', de)]."""
    parts = re.split(r'\s*/?\s+([EFD])\s+(?=[A-ZÁÉÍÓÚÀÈÒÇÑÜ])', ' ' + t.strip())
    out = [('', parts[0].strip(' /'))]
    for k in range(1, len(parts) - 1, 2): out.append((parts[k], parts[k + 1].strip(' /')))
    return [x for x in out if x[1]]


def nota_idiomes_html(t, cls):
    ll = [x for x in parteix_idiomes(t) if AMB_DE or x[0] != 'D']
    return (f'<div class="{cls}">' + ''.join((f'<div class="ni-es">{E(x)}</div>' if not l else f'<div class="ni-x"><span class="lt">{l}</span>{E(x)}</div>') for l, x in ll) + '</div>')


def series_g1(tx):
    """G1: textos de la llegenda -> [(y, material, 'SERIE n', nota)] ordenats per y. Material = text curt («Cr.D 12 mm») de la sèrie més propera;
    nota = text multillengua llarg a menys de 2 cm d'una sèrie (G1 p.36-37: «CON TEMPORIZADOR...», al costat de la sèrie com a l'original).
    Els avisos («HASTA FIN DE EXISTENCIAS») i les notes lluny de tota sèrie no hi entren (notes_soltes_g1). Llista buida si no hi ha cap «SERIE n»."""
    els = [(q['pos']['y'], re.sub(r'\s+', ' ', q['text']).strip()) for q in tx]
    sers = [[y, '', t, ''] for y, t in els if re.fullmatch(r'SERIE \d', t, re.I)]
    if not sers: return []
    for y, t in els:
        if re.fullmatch(r'SERIE \d', t, re.I) or _es_avis(t): continue
        s_ = min(sers, key=lambda e: abs(e[0] - y))
        if _es_nota(t):
            if abs(s_[0] - y) < 2 and not s_[3]: s_[3] = t
            continue
        if s_[1]: return []                 # dos materials per a la mateixa sèrie: no és aquest cas
        s_[1] = t
    return sorted(sers)


def notes_soltes_g1(p):
    """Notes i avisos d'una pàgina G1 que no van amb cap sèrie: (html, alçada en cm). G1 p.28 «MANDOS EN EL FRONTAL...» (a baix, sobre la taula,
    com a l'original, i no a dalt tapant les fotos i la sèrie); G1 p.15 «HASTA FIN DE EXISTENCIAS» a baix."""
    tx = llegenda_tx(p)
    ss = series_g1(tx)
    if not ss: return '', 0
    usades = {s_[3] for s_ in ss}
    h, alt = '', 0
    for q in tx:
        t = re.sub(r'\s+', ' ', q['text']).strip()
        if _es_avis(t): h += f'<div class="titol-pag avis">{E(t)}</div>'; alt += 1.0
        elif _es_nota(t) and t not in usades: h += nota_idiomes_html(t, 'nota-sola'); alt += .45 * len(parteix_idiomes(t)) + .3
    return h, alt


def banner_ser(mat, ser, cls, nota=''):
    return (f'<div class="{cls}">' + (f'<span class="mat">{E(mat)}</span>' if mat else '<span class="mat buit"></span>') + f'<span class="ser">{E(ser.upper())}</span>'
            + (nota_idiomes_html(nota, 'ser-nota') if nota else '') + '</div>')


def ser_g1(tx):
    """G1: la tarifa publicada posa «Fe 15 mm  SERIE 5» (material en caixa granat + sèrie en lletra gruixuda) sota la barra del títol, no sobre la taula.
    Regla fixa (Sergi 20/11): el material i la sèrie van SEMPRE a dalt. Aquí només la primera sèrie de la pàgina; les altres (series_extra_g1) surten al mig, davant la seva foto."""
    ss = series_g1(tx)
    return banner_ser(ss[0][1], ss[0][2], 'ser-top', ss[0][3]) if ss else ''


def llegenda_tx(p):
    solt = lambda t: re.fullmatch(r'\s*(?=\S*\d)[0-9A-Z]{6,10}\s*', t or '')      # un codi d'article sol (resta de la maqueta, G6 p36 «321276E55») no és llegenda
    return sorted([q for q in (p.get('textos_pagina') or []) if not (q['pos']['y'] < 1.0 and q['pos']['w'] > 10) and not es_titol_pagina(q) and len(U.net(q.get('text'))) > 6 and not solt(q['text'])],
                  key=lambda q: q['pos']['y'])


def series_extra_g1(p):
    """Sèries 2a, 3a... d'una pàgina G1: [(y de la sèrie a la tarifa, html del banner)]."""
    return [(y, banner_ser(m, t, 'ser-mig', nt)) for y, m, t, nt in series_g1(llegenda_tx(p))[1:]]


def llegenda_html(p):
    """Llegenda del quadre de comandes electrònic (textos_pagina + imatge «sense classificar»): ES / E / F amb els números en cercle."""
    # G11+: el títol de la pàgina i les etiquetes soltes («700») també són a textos_pagina; no són llegenda
    tx = llegenda_tx(p)
    if not tx: return ''
    cos = tx[-1]['text']
    titol = tx[0]['text'] if len(tx) > 1 else ''
    grups = []
    parts = re.split(r'(?:(?<=\s)|^)([1-9])\s+(?=\S)', cos)
    k = 1
    while k < len(parts) - 1:
        n, text = int(parts[k]), parts[k + 1].strip(); k += 2
        if n == 1 or not grups: grups.append([])
        grups[-1].append((n, text))
    if ser_g1(tx): return ser_g1(tx)
    if not grups:                       # llegenda sense números («D calor directe / I calor indirecte»): una línia per text, amb la seva icona
        icones = []
        for f in p.get('fotos', []):
            for ic in f.get('icones_foto', []) or []:
                if ic['asset'] not in icones and not _icona_buida(ic['asset']): icones.append(ic['asset'])
        files = ''.join(f'<div class="ll-s">{img(icones[i], "et-ico") if i < len(icones) else ""}{E(q["text"].replace(" / ", " · "))}</div>' for i, q in enumerate(tx))
        return f'<div class="llegenda simple"><div class="ll-body">{files}</div></div>'
    imatge = ''.join(img(s['imatge'], 'll-img') for s in (p.get('sense_classificar') or []) if s.get('imatge'))
    cols = ''
    for idx, g_ in enumerate(grups):
        marca = '' if idx == 0 else f'<span class="lt">{"EF"[idx - 1]}</span>'
        cols += '<div class="ll-col">' + marca + ''.join(f'<div><i class="ref">{n}</i> {E(t)}</div>' for n, t in g_) + '</div>'
    return f'<div class="llegenda">{imatge}<div class="ll-body"><div class="ll-t">{E(titol)}</div><div class="ll-cols">{cols}</div></div></div>'


def nota_linies(t):
    """Text d'una nota (taules sense codis: «ACCESORIOS...», «CHE 883 x 603») -> llista de {'es','en','fr'} (un bloc per línia)."""
    plans = [x for bl in (t.get('text_taula') or []) for x in bl]
    txt = ' '.join(' '.join(str(v) for v in d.values()) for d in plans) if plans else ''
    if not txt: return []
    if ' * ' in txt:                                            # «ACCESORIOS E ACCESSORIES F ACCESSOIRES * Cestos... E * Baskets... F * Paniers...»
        cap, resta = txt.split(' * ', 1)
        parts = [x.strip() for x in re.split(r'\s+[EF]\s+', resta)]
        tr = {'es': '* ' + parts[0], 'en': parts[1] if len(parts) > 1 else '', 'fr': parts[2] if len(parts) > 2 else ''}
        return [U.trio_titol({'es': cap}), tr]
    if plans and plans[0].get('en'): return [U.trio_titol(plans[0])]
    return [U.trio_titol({'es': txt})] if re.search(r'\s[EF]\s', txt) else [{'es': txt}]


def icona_forn(p):
    """Icona de mides interiors del forn de la pàgina. A vegades l'extracció del .pub l'ha deixada entre les insígnies (G6 p8, 1/12):
    es reconeix pel significat o pel fitxer, sigui on sigui."""
    return next((i for i in (p.get('icones_soltes') or []) + (p.get('insignies') or [])
                 if i.get('significat') == 'mesures_interiors_forn' or 'mesures-interiors-forn' in (i.get('asset') or '')), None)


def te_mides_forn(p):
    return any(t['format'] == 'nota' and mides_forn_html(t, p) for t in p.get('taules', []))


def mides_forn_html(t, p):
    """Requadre de mides interiors del forn com a l'original (dibuix + «660 x 400 x 315») amb rètol en 4 idiomes (Sergi 30/11)."""
    ic = icona_forn(p)
    if not ic: return ''
    mides = ' '.join(x for l in nota_linies(t) for x in [l.get('es') or ''] if x).strip()
    if not re.search(r'\d+ ?x ?\d+', mides): return ''
    return (f'<div class="mides-forn">{img(ic["asset"])}<div class="mf-txt"><b>{E(mides)}</b><div class="mf-es">Medidas interior horno</div>'
            '<div><span class="lt">E</span>Inside oven measures</div><div><span class="lt">F</span>Mesures à l\'intérieur du four</div>'
            + ('<div><span class="lt">D</span>Innenmaße des Backofens</div>' if AMB_DE else '') + '</div></div>')


def nota_html(t, p=None):
    forn = mides_forn_html(t, p) if p else ''
    if forn: return forn
    col = t['columnes'][0]
    avis = any(re.search(r'(?i)no inclu', str(l.get('es') or '')) for l in nota_linies(t))     # «Cestos no incluidos»: es conserva (Àlex 21/12, G3 p21)
    if not OPC['caixes_ull'] and col.get('icones_capcalera') and not avis: return ''      # caixa amb l'ull + foto (enllaç a accessoris d'un altre grup): fora
    ample = ' wide' if t.get('pos', {}).get('w', 0) > 10 else ''
    ics = ''.join(img(i['asset']) for i in col.get('icones_capcalera', []))
    text = ''.join(lang_lines(l, 'ml-n') for l in nota_linies(t))
    if not ics and not re.sub(r'<[^>]*>|\s|&nbsp;', '', text): return ''      # caixa buida (resta de la caixa de l'original): no es dibuixa (G11 p62, G14, G16, 1/12)
    return f'<div class="nota-caixa{ample}">{ics}<div>' + text + '</div></div>'


_HASH = {}


def hash_imatge(src):
    """Contingut de la imatge (no el nom): a Odoo cada variant té la seva còpia de la mateixa foto."""
    if src not in _HASH:
        try: _HASH[src] = hashlib.md5(open(os.path.join(ROOT, src), 'rb').read()).hexdigest()
        except OSError: _HASH[src] = src
    return _HASH[src]


def agrupa_fotos(fotos):
    """Les fotos idèntiques d'una pàgina (60 prestatgeries amb la mateixa foto) es mostren un sol cop, amb tots els codis a l'etiqueta."""
    grups = {}
    for f in fotos:
        k = hash_imatge(f['asset'])
        if k not in grups: grups[k] = dict(f, codis=list(f.get('codis') or ([{'codi': f['codi']}] if f.get('codi') else [])))
        else: grups[k]['codis'] += [c for c in (f.get('codis') or [{'codi': f.get('codi')}]) if c.get('codi')]
    out = list(grups.values())
    for g in out:
        if g['codis']: g['codi'] = g['codis'][0]['codi']
    return out


def columnes_fotos(n, ratios=None, per_series=False, alt_cm=None):
    """Quadrícula per REGLA (Sergi 30/11): mateix nombre de fotos i mateixa forma de producte = mateix format.
    1-3 fotos de productes apaïsats: apilades en una columna. 3 fotos de productes drets (més alts que amples): 2+1.
    Productes molt alts (armaris, vitrines): de costat fins a 3, només si així es veuen clarament més grans (si no, omplint l'alçada). Pàgines amb dues sèries separades per banda: 2 columnes (una sèrie per fila).
    4: 2x2; 5-6: 2 columnes; 7-9: 3; 10-16: 4; més: 5."""
    if n <= 1: return 1
    if n <= 3:
        med = sorted(ratios)[len(ratios) // 2] if ratios else 1.3
        if med < .75:
            def area(c):        # cm2 de la foto típica amb c columnes (0,9 cm d'etiqueta per fila)
                files = -(-n // c)
                w, h = (16.6 - .3 * (c - 1)) / c, ((alt_cm or 17) - .2 * (files - 1)) / files - .9
                return min(w, h * med) * min(w / med, h)
            altres = 2 if n == 3 else 1
            return n if area(n) > 1.15 * area(altres) else altres
        return 2 if n == 3 and (med < .95 or per_series) else 1
    return 2 if n <= 6 else 3 if n <= 9 else 4 if n <= 16 else 5


def ample_producte(p, f):
    """(amplada real en mm, «fons x alt») del producte d'una foto, de la columna de mides («800x550x850») de la seva fila; None si no se sap."""
    codis = [c.get('codi') for c in (f.get('codis') or [{'codi': f.get('codi')}])]
    for codi in codis:
        for t in p.get('taules', []):
            for r in t.get('files') or []:
                cel = r.get('cel_les') or {}
                if codi and cel.get('codi') == codi:
                    for v in cel.values():
                        m = isinstance(v, str) and re.fullmatch(r'\s*(\d{3,4})\s*[xX×]\s*(\d{2,4})\s*[xX×]\s*(\d{2,4})\s*', v)
                        if m: return int(m.group(1)), f'{m.group(2)}x{m.group(3)}'
    return None


def ratio_foto(asset):
    try:
        from PIL import Image
        w, h = Image.open(os.path.join(ROOT, retalla(asset))).size
        return w / h
    except Exception:
        return 1.3


# Partició de les taules massa llargues (G14: prestatgeries amb 60-108 files). La pàgina té alçada fixa i el que no hi cap es perdia
# sense avís; ara les files que sobren van a pàgines de continuació amb la mateixa capçalera de pàgina i de taula.
ALT_UTIL_CM, FILA_CM, CAP_TAULA_CM, FOTOS_MIN_CM, LLEGENDA_CM = 25.6, .87, 2.4, 5.5, 2.5
FILA_COMPACTA_CM = .46      # taules «compacta» (estil.css .tau.cmp): files de 0,46 cm (G14 prestatgeries de duralumini, 36 files per pàgina com a l'original)


def fila_cm(t): return FILA_COMPACTA_CM if t.get('compacta') else FILA_CM


def parteix_pagina(p, k=0):
    taules = [t for t in p.get('taules', []) if t['format'] == 'taula_producte']
    altres = [t for t in p.get('taules', []) if t['format'] != 'taula_producte']
    f = .82 ** k          # k > 0: la mesura real al Chrome ha dit que no hi cabia; es parteix més
    alt_util = ALT_UTIL_CM * f
    # només reserven alçada les notes que es dibuixen: les caixes de l'ull (enllaç a altres grups, retirades) i les buides no ocupen res (G14 p19-p27: 6 cm perduts per pàgina, 18/12)
    visibles = [t for t in altres if nota_html(t, p)]
    lim = (ALT_UTIL_CM - (FOTOS_MIN_CM if p.get('fotos') else 0) - (LLEGENDA_CM if llegenda_html(p) and not llegenda_html(p).startswith('<div class="ser-top"') else 0) - 2.0 * len(visibles)) * f
    if sum(CAP_TAULA_CM + fila_cm(t) * len(t['files']) for t in taules) <= lim: return [p]
    pags, resta = [[]], lim
    for t in taules:
        i = 0
        while i < len(t['files']):
            cap = int((resta - CAP_TAULA_CM) // fila_cm(t))
            if cap < 3:
                pags.append([]); resta = alt_util; continue
            tros = t['files'][i:i + cap]
            pags[-1].append(dict(t, files=tros)); i += len(tros)
            resta -= CAP_TAULA_CM + fila_cm(t) * len(tros)
    primera = dict(p, taules=altres + pags[0])
    cont = [dict(p, taules=tt, fotos=[], insignies=[], textos_pagina=[], sense_classificar=[], continuacio=True) for tt in pags[1:] if tt]
    return [primera] + cont


def pagina_producte(ctx, p, n):
    ctx.pag_actual = p.get('n')
    ctx.conveccio = ctx.grup == 4 and 'convecci' in str(((p.get('capcalera') or {}).get('titol') or {}).get('es') or '').lower()
    if ctx.conveccio:       # la columna del forn porta el símbol amb ventilador, no el del forn estàtic (Àlex 22/12, p10 i p16)
        ico = [{'asset': 'assets/g4/icona-forn-conveccio.jpg'}]
        p = dict(p, taules=[dict(t, columnes=[dict(c, icones_capcalera=ico, icona_fixa=ico[0]['asset']) if str(c.get('clau') or c.get('columna') or '').startswith('forn_estatic') else c
                                              for c in t.get('columnes') or []]) for t in p.get('taules', [])])
    h = '<div class="page producte' + (' cont' if p.get('continuacio') else '') + (' conveccio' if ctx.conveccio else '') + '">' + capcalera(ctx, p)
    ordre_codis = [r['cel_les'].get('codi') for t in p.get('taules', []) if t['format'] == 'taula_producte' for r in t['files'] if r['cel_les'].get('codi')]
    if not p.get('continuacio'):
        h += titols_pagina_html(p)
        h += '<div class="cos">'
        ins = [i for i in p.get('insignies') or [] if not (i is icona_forn(p) and te_mides_forn(p))]     # la icona ja va al requadre de mides
        fora = U.corr('insignies_fora', ctx.grup, p.get('id')) or []      # fletxes i restes de la maqueta que no són cap insígnia; ni els quadres buits (G16 p10-17)
        ins = [i for i in ins if i['asset'] not in fora and not _icona_buida(i['asset'])]
        if ins:
            h += '<div class="insig">' + ''.join(img(i['asset']) for i in ins) + '</div>'

        def idx(f):
            ii = [ordre_codis.index(c['codi']) for c in (f.get('codis') or [{'codi': f.get('codi')}]) if c['codi'] in ordre_codis]
            return min(ii) if ii else 99
        fotos = agrupa_fotos(sorted(p.get('fotos', []), key=idx))
        files_tau = sum(CAP_TAULA_CM + fila_cm(t) * len(t['files']) for t in p.get('taules', []) if t['format'] == 'taula_producte')
        notes_h, notes_alt = notes_soltes_g1(p)
        alt_fotos = ALT_UTIL_CM - files_tau - .8 * len(series_extra_g1(p)) - (LLEGENDA_CM if llegenda_html(p) and not llegenda_html(p).startswith('<div class="ser-top"') else 0) - notes_alt - .6
        nc = columnes_fotos(len(fotos), [ratio_foto(f['asset']) for f in fotos], bool(series_extra_g1(p)), alt_fotos)
        extra = series_extra_g1(p)
        files_g, col = [], 0
        # G3 (Àlex 21/12): dues fotos que a la tarifa van en diagonal (una dalt a la dreta, l'altra baix a l'esquerra) surten igual, no apilades ni gegants
        po = [f.get('pos') or {} for f in fotos]
        diag = ctx.grup == 3 and len(fotos) == 2 and not extra and all('x' in q and 'y' in q for q in po) and abs(po[0]['x'] - po[1]['x']) > 3 and abs(po[0]['y'] - po[1]['y']) > 5
        if diag: nc = 5
        if ctx.grup == 4 and len(fotos) == 3 and all('y' in q for q in po) and max(q['y'] for q in po) - min(q['y'] for q in po) > 5: nc = 2
        h += f'<div class="fotos n{len(fotos)} c{2 if diag else nc}" style="grid-template-columns:repeat({nc},1fr)">'
        for k, f in enumerate(fotos):
            while extra and ((f.get('pos') or {}).get('y', 99) >= extra[0][0] - 1.5):      # G1: banner de la 2a sèrie, a tot l'ample, davant la seva foto
                h += extra.pop(0)[1]
                files_g.append('auto'); col = 0
            # l'última foto d'una fila incompleta s'estira fins al final de la fila (centrada), com abans amb 3, 5, 7...
            sobra = 0 if diag else len(fotos) % nc
            est = f' style="grid-column:span {nc - sobra + 1}"' if sobra and k == len(fotos) - 1 else ''
            if diag:
                o = fotos[1 - k]['pos']
                est = f' style="grid-row:{1 if f["pos"]["y"] < o["y"] else 2};grid-column:{3 if f["pos"]["x"] > o["x"] else 1} / span 3"'
            am = ample_producte(p, f)
            if am: est += f' data-ample="{am[0]}" data-fons="{am[1]}"'
            h += f'<figure{est}>{img(retalla(f["asset"]))}{etiqueta_foto(f) if f.get("codi") else ""}</figure>'
            if col == 0: files_g.append('minmax(0,1fr)')
            col = (col + 1) % nc
        if 'auto' in files_g:
            h = h.replace(f'<div class="fotos n{len(fotos)} c{nc}" style="', f'<div class="fotos n{len(fotos)} c{nc}" style="grid-template-rows:{" ".join(files_g)};')
        h += '</div></div>'
        amb_foto = {c['codi'] for f in p.get('fotos', []) for c in (f.get('codis') or [{'codi': f.get('codi')}])}
        sense_foto = sorted(set(ordre_codis) - amb_foto)
        if sense_foto: ctx.avisos.append(f'p{p["n"]}: codis sense foto (només a la taula): {", ".join(sense_foto)}')
        for t in p.get('taules', []):
            if t['format'] == 'nota': h += nota_html(t, p)
        h += llegenda_html(p) + notes_h
    for t in p.get('taules', []):
        if t['format'] == 'taula_producte': h += '<div class="tau-box">' + taula_html(ctx, t) + '</div>'
    return h + peu(ctx, p, n) + '</div>'


def parteix_accessoris(p, k=0):
    """Pàgines d'accessoris amb massa taules (G10 p.32: 14 taules, se superposaven): es reparteixen en pàgines que hi càpiguen."""
    taules = list(enumerate([t for t in p['taules'] if t['format'] == 'taula_producte'], 1))     # mateixa numeració que taula_ordre de les fotos
    altres = [t for t in p['taules'] if t['format'] != 'taula_producte']
    if len(taules) <= 1 or files_pub(p) or (not k and files_pub(p, True)): return [p]

    def alt(kt, t):
        doble = 2 if any(c.get('bloc') == 2 for c in t['columnes']) else 1      # taula doble: ocupa les dues columnes
        return doble * (2.4 + .62 * len(t['files']) + (3.0 if any(f.get('taula_ordre') == kt for f in p.get('fotos', [])) else 0))
    cap = 2 * 23.5 * .82 ** k          # dues columnes de ~24 cm útils; k > 0: la mesura real ha dit que no hi cabia
    if sum(alt(k, t) for k, t in taules) <= cap: return [p]
    grups, acum = [[]], 0
    for kt, t in taules:
        if grups[-1] and acum + alt(kt, t) > cap * .9: grups.append([]); acum = 0
        grups[-1].append((kt, t)); acum += alt(kt, t)
    out = []
    for i, g in enumerate(grups):
        ks = {kt for kt, _ in g}; renum = {kt: j for j, (kt, _) in enumerate(g, 1)}
        out.append(dict(p, taules=(altres if not i else []) + [t for _, t in g], fotos=[dict(f, taula_ordre=renum[f['taula_ordre']]) for f in p.get('fotos', []) if f.get('taula_ordre') in ks],
                        **({'continuacio': True} if i else {})))
    return out


def files_pub(p, compacte=False):
    """Disposició d'accessoris de la tarifa original, de les posicions del .pub: [[(k, taula, fotos)] per fila, d'esquerra a dreta].
    None si alguna taula no té posició (afegida a Odoo), si dues se sobreposen o si no hi cap en una pàgina -> quadrícula automàtica.
    compacte: files de taula baixes i lletra petita, com a la tarifa (G16 p856-857: 9 taules de cubetes en 2 pàgines, no en 5; 1/12)."""
    taules = [t for t in p['taules'] if t['format'] == 'taula_producte']
    if not taules or not all((t.get('pos') or {}).get('w') for t in taules): return None
    files = []
    for k, t in sorted(enumerate(taules, 1), key=lambda x: (x[1]['pos']['y'], x[1]['pos']['x'])):
        fots = sorted((f for f in p.get('fotos', []) if f.get('taula_ordre') == k), key=lambda f: (f.get('pos') or {}).get('x', 0))
        if files and abs(files[-1][0][1]['pos']['y'] - t['pos']['y']) < 1.5: files[-1].append((k, t, fots))
        else: files.append([(k, t, fots)])
    total = 0
    for fila in files:
        fila.sort(key=lambda x: x[1]['pos']['x'])
        if any(a[1]['pos']['x'] + a[1]['pos']['w'] > b[1]['pos']['x'] + .1 for a, b in zip(fila, fila[1:])): return None
        total += max((1.9 + .47 * len(t['files']) if compacte else 2.2 + .85 * len(t['files'])) + (2.0 if fots else 0) for _, t, fots in fila)
    return files if total <= 25.5 else None


def pagina_accessoris(ctx, p, n):
    ctx.pag_actual = p.get('n')
    h = '<div class="page accessoris">' + capcalera(ctx, p)
    taules = [t for t in p['taules'] if t['format'] == 'taula_producte']
    disposicio, compacte = files_pub(p), False
    if os.environ.get('DEBUG_ACC'):
        print('ACC', p.get('n'), 'taules', len(taules), 'pos', [bool((t.get('pos') or {}).get('w')) for t in taules], 'estret', p.get('estret'), 'cont', p.get('continuacio'), 'fp', bool(disposicio), 'fpc', bool(files_pub(p, True)), file=sys.stderr)
    if not disposicio and not p.get('estret') and not p.get('continuacio'):
        disposicio = files_pub(p, True); compacte = bool(disposicio)
    if disposicio:
        # una sola fila (p. ex. una part d'una pàgina de la tarifa que Odoo dona en registres separats): a dalt, com a l'original, no
        # centrada amb un gran blanc a sobre (G16 p41-44, 1/12)
        cls = 'acc-pub' + (' estret' if p.get('estret') else '') + (' una' if len(disposicio) == 1 else '') + (' compacte' if compacte else '')
        h += f'<div class="{cls}">'
        alt_fotos = lambda fots: max((f.get('pos') or {}).get('h', 3) for f in fots) + .15 if fots else 0
        marc = ' marc' if p.get('marc') else ''

        def targeta(k, t, fots, sostre, dreta):
            q = t['pos']
            # les taules d'una fila comencen a la mateixa alçada (com a l'original), encara que tinguin més o menys files o fotos
            c = f'<div class="acc-card{marc}" style="width:{q["w"]}cm;margin-left:{q["x"] - dreta:.3f}cm;padding-top:calc({sostre - alt_fotos(fots):.2f}cm * var(--f,1))">'
            if fots:
                alt = max((f.get('pos') or {}).get('h', 3) for f in fots)
                c += f'<div class="acc-fotos" style="height:calc({alt}cm * var(--f,1))">'
                for f in fots:
                    fp = f.get('pos') or {}
                    src = redueix(retalla(f['asset']))
                    c += f'<img style="width:{fp.get("w", 4)}cm;height:{fp.get("h", 3)}cm" src="{BASE}{E(src)}">'
                c += '</div>'
            return c + taula_html(ctx, t, True, q['w']) + '</div>'

        def x_de(it): return it[2] if it[0] == 'pila' else it[1]['pos']['x']

        def fila_html(items, x0, sostre=None):
            # items: targetes (k, taula, fotos) i piles ('pila', [fila, fila], x0, x1) d'esquerra a dreta
            if sostre is None:
                sostre = max([alt_fotos(it[2]) for it in items if it[0] != 'pila'] + [alt_fotos(c[2]) for it in items if it[0] == 'pila' for c in it[1][0]])
            f, dreta = '<div class="acc-fila">', x0
            for it in items:
                if it[0] == 'pila':
                    _, subs, a, b = it
                    f += (f'<div class="acc-pila" style="width:{b - a:.3f}cm;margin-left:{a - dreta:.3f}cm">'
                          + fila_html(subs[0], a, sostre) + ''.join(fila_html(s, a) for s in subs[1:]) + '</div>')
                    dreta = b
                else:
                    f += targeta(*it, sostre, dreta); dreta = it[1]['pos']['x'] + it[1]['pos']['w']
            return f + '</div>'

        # Una taula llarga que a l'original baixa pel costat de la fila següent (G10 p30: la tolva, amb el deflector i la cinta a sota de les
        # altres, a l'esquerra; 18/12): la fila següent no va sota la taula llarga sinó en una pila amb les curtes de la seva fila.
        est = lambda t, fots: (1.9 + .47 * len(t['files']) if compacte else 2.2 + .85 * len(t['files'])) + alt_fotos(fots)
        blocs, i = [], 0
        while i < len(disposicio):
            fila, seg = list(disposicio[i]), disposicio[i + 1] if i + 1 < len(disposicio) else None
            if seg:
                y_seg = min(t['pos']['y'] for _, t, _ in seg)
                llargues = [x for x in fila if x[1]['pos']['y'] + min(est(x[1], x[2]), x[1]['pos'].get('h') or 99) > y_seg + 1]
                curtes = [x for x in fila if x not in llargues]
                if llargues and curtes:
                    a = min(x[1]['pos']['x'] for x in curtes); b = max(x[1]['pos']['x'] + x[1]['pos']['w'] for x in curtes)
                    if (not any(a < x[1]['pos']['x'] < b - .1 for x in llargues)
                            and all(s[1]['pos']['x'] >= a - .1 and s[1]['pos']['x'] + s[1]['pos']['w'] <= b + .1 for s in seg)):
                        if os.environ.get('DEBUG_ACC'): print('PILA', p.get('n'), [x[1]['titol'].get('es') for x in llargues], file=sys.stderr)
                        blocs.append(sorted(llargues + [('pila', [curtes, list(seg)], a, b)], key=x_de)); i += 2; continue
            blocs.append(fila); i += 1
        for items in blocs: h += fila_html(items, 0)
        h += '</div>'
        return h + peu(ctx, p, n) + '</div>'
    cols = 1 if len(taules) <= 1 else 2
    h += f'<div class="acc-grid c{cols}">'
    for k, t in enumerate(taules, 1):
        fots = [f for f in p.get('fotos', []) if f.get('taula_ordre') == k]
        ample = ' full' if any(c.get('bloc') == 2 for c in t['columnes']) else ''
        amp_t = 19.0 if ample else 13.0 if cols == 1 else 9.2
        h += f'<div class="acc-card{ample}"><div class="acc-fotos">' + ''.join(img(retalla(f['asset'])) for f in fots) + '</div>' + taula_html(ctx, t, True, amp_t) + '</div>'
    h += '</div>'
    return h + peu(ctx, p, n) + '</div>'


def columnes_llegenda(ctx):
    """Entrades de la llegenda: les columnes que usa el grup (de les taules ja compostes des d'Odoo), en l'ordre del catàleg de columnes,
    sense repetir noms (fogons/fogons_2/fogons_3 -> «Fuegos gas»). [{codi, noms{es,en,fr}, unitat, icona|None}]"""
    est = U.carrega_estandard()
    cat = ctx.d.get('cataleg_columnes', {})
    usades = {c['columna'] for pg in ctx.pagines for t in pg.get('taules', []) for c in t.get('columnes', []) if c.get('columna')}
    fora = set(est.get('fora_llegenda', []))
    out = []; vistos = {}
    for codi, col in cat.items():
        if codi not in usades or codi in fora: continue
        noms = {l: U.nom_net(col['noms'].get(l) or col['noms'].get('es')) for l in ('es', 'en', 'fr')}
        base = est.get('alies', {}).get(codi) or re.sub(r'_\d+$', '', codi)
        unitat = col.get('unitat') or est.get('unitats', {}).get(codi) or est.get('unitats', {}).get(base) or ''
        ic = U.icona_estandard(est, ctx.grup, codi)
        k = noms['es'].lower()
        if k in vistos:                       # variant del mateix concepte: només completa la icona/unitat si la primera no en tenia
            e = vistos[k]; e['icona'] = e['icona'] or ic; e['unitat'] = e['unitat'] or unitat
            continue
        vistos[k] = e = {'codi': codi, 'noms': noms, 'unitat': unitat, 'icona': ic}
        out.append(e)
    return out


def entrada_llegenda(tile, noms, unitat='', cls=''):
    if max(len(v or '') for v in noms.values()) > 28: cls += ' llarg'       # noms molt llargs: lletra una mica més petita
    t = f'<div class="le-tile">{tile}</div>' if tile else '<div class="le-tile sense"><i></i></div>'
    u = f'<div class="le-un">{E(unitat)}</div>' if unitat else ''
    return f'<div class="le {cls}">{t}<div class="le-t">{lang_lines(noms, "ml-s")}{u}</div></div>'


def pagina_simbologia_auto(ctx, p, n):
    """Llegenda generada: columnes usades pel grup (icona estàndard si en té + nom ES/EN/FR + unitat) + els símbols fixos que no són
    columnes (Largo/Fondo/Alto, gas/elèctric, preu, equivalències), tal com surten de gN.yaml."""
    est = U.carrega_estandard()
    fixos = set(est.get('simbols_fixos', []))
    ent = [entrada_llegenda(img(c['icona']) if c['icona'] else '', c['noms'], c['unitat']) for c in columnes_llegenda(ctx)]
    for s_ in p['simbols']:
        tx = U.trio_titol(s_['text'])
        if s_.get('icona_ref') == 'simbol_euro':
            ent.append(entrada_llegenda('<div class="euro">€</div>', tx))
        elif s_.get('icona') and (s_.get('_odoo') or any(b == f or b.startswith(f + '-e-') for f in fixos for b in [os.path.splitext(os.path.basename(s_['icona']))[0]])):   # `_odoo`: símbols fixos de la pàgina d'Odoo   # G5: «simbol-largo-e-length-f-large»
            ent.append(entrada_llegenda(img(s_['icona']), tx))
    eq = p.get('equivalencies', [])
    if len(eq) == 1: eq = [x for x in re.split(r'\s+(?=1 (?:Kw|Kcal|HP))', eq[0]) if x]
    if eq: ent.append('<div class="le"><div class="equiv-l">' + ''.join(f'<div>{E(x)}</div>' for x in eq) + '</div></div>')
    files = -(-len(ent) // 3)
    pas = min(3.15, 24.6 / max(files, 1)); tile = min(2.0, pas - 0.5)
    h = '<div class="page simbologia auto">' + capcalera(ctx, p)
    h += f'<div class="abs llegenda-auto" style="left:.5cm;top:3.0cm;width:19cm;grid-auto-rows:minmax({pas:.2f}cm,auto);--tile:{tile:.2f}cm">' + ''.join(ent) + '</div>'
    return h + peu(ctx, p, n) + '</div>'


def pagina_simbologia(ctx, p, n):
    """Cada símbol és al seu lloc del .pub (el text és a x, la icona 2 cm a l'esquerra)."""
    if OPC['llegenda'] in ('auto', 'original') and ctx.d.get('cataleg_columnes'): return pagina_simbologia_auto(ctx, p, n)
    h = '<div class="page simbologia">' + capcalera(ctx, p)
    for s in p['simbols']:
        q = s['pos']
        if s.get('icona_ref') == 'simbol_euro':
            e = p['simbol_euro']['pos']
            h += f'<div class="abs euro-ic" style="left:{e["x"]}cm;top:{e["y"]}cm;width:{e["w"]}cm;height:{e["h"]}cm">€</div>'
        elif s.get('icona'):
            h += f'<img class="abs" style="left:{q["x"] - 2.0}cm;top:{q["y"]}cm;width:2cm;height:2cm" src="{BASE}{E(s["icona"])}">'
        tx = U.trio_titol(s['text'])
        h += f'<div class="abs sim-t" style="left:{q["x"]}cm;top:{q["y"]}cm;width:{q["w"] - 0.2}cm;height:{q["h"]}cm">{lang_lines(tx, "ml-s")}</div>'
    eq = p.get('equivalencies', [])
    if len(eq) == 1: eq = [x for x in re.split(r'\s+(?=1 (?:Kw|Kcal|HP))', eq[0]) if x]
    if eq and p.get('equivalencies_pos'):
        e = p['equivalencies_pos']
        h += f'<div class="abs equiv" style="left:{e["x"]}cm;top:{e["y"]}cm;width:{e["w"]}cm;height:{e["h"]}cm">' + ''.join(f'<div>{E(x)}</div>' for x in eq) + '</div>'
    return h + peu(ctx, p, n) + '</div>'


def pagina_condicions(ctx, p, n):
    h = '<div class="page condicions">' + capcalera(ctx, p) + '<div class="cond">'
    pas = 'es'
    # Alex 18/12 (G2): la barra va a plom de les columnes de sota (E a la primera, F a la segona) i la D només hi surt si alguna secció
    # porta text alemany; llavors hi ha una tercera columna.
    llengues = ['en', 'fr'] + (['de'] if any((s.get('textos') or {}).get('de') for s in p['seccions']) else [])
    tri = ' tri' if len(llengues) == 3 else ''
    for s in p['seccions']:
        if 'barra_idiomes' in s:
            b = dict(s['barra_idiomes'])
            if tri: b['de'] = b.get('de') or titol_de(b)
            h += f'<div class="barra-id{tri}">' + ''.join(f'<span class="bic"><span class="lt lt-w">{l[0].upper()}</span>{E(b.get(l, ""))}</span>' for l in llengues) + '</div>'
            pas = 'bi'; continue
        tx = s['textos']
        if pas == 'es':
            h += f'<div class="cs">{img(s.get("icona"), "csi")}<div>' + ''.join(f'<div class="{"cst" if q["role"] == "titol" else "csp"}">{E(q["text"])}</div>' for q in tx.get('es', [])) + '</div></div>'
        else:
            def col(l):
                return ''.join(f'<div class="{"cst" if q["role"] == "titol" else "csp"}">' + (f'<span class="lt">{l[0].upper()}</span>' if k == 0 and q['role'] == 'titol' else '') + f'{E(q["text"])}</div>' for k, q in enumerate(tx.get(l, [])))
            h += f'<div class="cs bi{tri}">{img(s.get("icona"), "csi")}' + ''.join(f'<div>{col(l)}</div>' for l in llengues) + '</div>'
    h += '</div>'
    return h + peu(ctx, p, n) + '</div>'


def pagina_contraportada(ctx, p, n):
    t = p['capcalera_text']
    parts = re.split(r'\s+(?:□|E|F|D)\s+(?=[A-Z])', t['es'])
    if len(parts) == 4: t = dict(zip(('es', 'en', 'fr', 'de'), [x.strip() for x in parts]))      # les quatre llengües en un sol text
    if not AMB_DE: t = {k: v for k, v in t.items() if k != 'de'}
    h = '<div class="page contra">' + img(p['imatges'][0]['asset'], 'full')
    h += '<div class="contra-bar">' + E(t['es']) + ''.join(f' <span class="lt">{l[0].upper()}</span> {E(t[l])}' for l in ('en', 'fr', 'de') if l in t) + '</div></div>'
    return h


def pagina_imatge(ctx, p, n):
    """Pàgina que l'extractor només ha pogut guardar com una imatge a pàgina completa."""
    return '<div class="page contra">' + img(p['imatge_pagina']['asset'], 'full') + '</div>'


def pagina_original(ctx, p, n):
    """Pàgina de la tarifa publicada afegida sencera (dades/pagines-afegides.yaml): aquí només el lloc; posa_pagines_slides() hi posa el PDF."""
    return '<div class="page">' + peu(ctx, p, n) + '</div>'


def afegeix_originals(pagines, grup, preus_odoo, avisos):
    """Insereix les pàgines de dades/pagines-afegides.yaml al seu lloc. Una pàgina amb preus només surt si tots són els d'Odoo ara mateix."""
    f = os.path.join(ROOT, 'dades', 'pagines-afegides.yaml')
    if not os.path.exists(f): return pagines
    cfg = yaml.safe_load(open(f, encoding='utf8')) or {}
    out = list(pagines)
    for k, e in enumerate((cfg.get(grup) or []) + (cfg.get('totes') or [])):
        n_ = e.get('n', 90000 + k); oid = None
        src = os.path.join(ROOT, 'assets', 'pagines-originals', e['font'])
        if e.get('si_falta_contraportada') and out and out[-1]['tipus'] in ('contraportada', 'pagina_imatge'): continue
        if not os.path.exists(src): avisos.append(f'pàgina afegida «{e["titol"]}»: falta {src}; no surt'); continue
        mal = [f'{c} ({v} imprès, {preus_odoo.get(c, "no hi és")} a Odoo)' for c, v in (e.get('preus') or {}).items() if abs((preus_odoo.get(c) or 0) - v) > .004]
        if mal: avisos.append(f'pàgina afegida «{e["titol"]}»: no surt, preus que ja no són els d\'Odoo: {", ".join(mal)}'); continue
        if e.get('substitueix'):      # pàgina de fotos de detall: la publicada al lloc de la generada, mentre a Odoo no canviï
            i = next((j for j, q in enumerate(out) if q.get('id') == e['substitueix']), None)
            if i is None or empremta_info(out[i]) != e['empremta']: avisos.append(f'pàgina «{e["titol"]}»: a Odoo ha canviat des que es va lligar amb la tarifa; surt la generada'); continue
            q = out.pop(i); oid = q.get('_odoo_id'); n_ = q['n']       # conserva el número d'Odoo: els «Pàg.» del peu i de l'índex hi apunten
        elif e['despres_de'] == 'final': i = len(out)
        elif e['despres_de'].startswith('id:'):
            i = next((j + 1 for j, q in enumerate(out) if q.get('id') == e['despres_de'][3:]), None)
            if i is None: avisos.append(f'pàgina afegida «{e["titol"]}»: no hi ha la pàgina {e["despres_de"]}; no surt'); continue
        elif e['despres_de'].startswith('codi:'):       # darrere l'última pàgina que té aquest codi en una taula
            i = max((j + 1 for j, q in enumerate(out) if e['despres_de'][5:] in (q.get('_preus') or {}) or any(r['cel_les'].get('codi') == e['despres_de'][5:] for t in q.get('taules') or [] for r in t.get('files') or [])), default=None)
            if i is None: avisos.append(f'pàgina afegida «{e["titol"]}»: cap pàgina amb el {e["despres_de"]}; no surt'); continue
        else:
            t_ = U.net(e['despres_de']).upper()
            i = next((j + 1 for j, q in enumerate(out) if U.net(((q.get('capcalera') or {}).get('titol') or {}).get('es') or '').upper().startswith(t_)), None)
            if i is None: avisos.append(f'pàgina afegida «{e["titol"]}»: cap pàgina amb el títol «{e["despres_de"]}»; no surt'); continue
        out.insert(i, {'n': n_, 'id': f'original-{e["font"]}', 'tipus': 'contraportada' if e.get('sense_peu') else 'pagina_original', '_original': src,
                       'capcalera': {'titol': {'es': e['titol']}}, 'capcalera_text': {'es': ''}, 'imatges': [{'asset': None}], '_preus_lloc': e.get('preus_lloc'), '_substitueix_odoo_id': oid})
    return out


def amaga_sense_producte(pagines, font, grup, marcats, avisos):
    """Treu les pàgines de característiques de famílies que no tenen cap article al catàleg. Regla: a la tarifa d'origen (gN.yaml) hi ha pàgines de
    producte que hi envien (requadre «Pàg.» del peu) i cap article d'aquelles pàgines no està marcat a Odoo. Quan se'n marca un, la pàgina torna sola.
    Una pàgina on no envia cap producte (construcció general, fotos, simbologia, condicions, accessoris) no s'amaga mai.
    Torna (pàgines, claus de diapositiva de les amagades); abans fixa la clau de cada pàgina, perquè amagar-ne una no desplaci les altres."""
    for p, c in zip(pagines, clau_pagines_slides(types.SimpleNamespace(pagines=pagines))): p['_clau'] = c
    corr = U.corr('peu_pagines', grup) or {}
    def envia(p): return {n for k, v in corr.items() if k.split(':')[0] == p.get('id') for n in v} or set((p.get('peu_enllac') or {}).get('pagines') or [])
    def codis(p): return ({r_['cel_les'].get('codi') for t in p.get('taules') or [] for r_ in t.get('files') or []} | set(p.get('_preus') or {})) - {None}
    fonts = {}
    for p in font:
        if p['tipus'] in ('producte', 'accessoris'):
            for n in envia(p): fonts.setdefault(n, set()).update(codis(p) & marcats)
    enviades = {n for p in pagines if p['tipus'] in ('producte', 'accessoris') for n in envia(p)}
    out, amagades = [], []
    for i, p in enumerate(pagines, 1):
        if p['tipus'] == 'informacio_general' and p['n'] in fonts and p['n'] not in enviades:
            if not fonts[p['n']]: amagades.append((i, p)); continue
            for q in pagines:      # l'article surt a la taula d'una altra família: el peu d'aquella pàgina també hi ha d'enviar
                if codis(q) & fonts[p['n']] and q.get('peu_enllac'): q['peu_enllac'] = dict(q['peu_enllac'], pagines=q['peu_enllac']['pagines'] + [p['n']])
        out.append(p)
    if amagades: avisos.append(f'{len(amagades)} pàgines de característiques amagades (cap article marcat al catàleg): ' + ', '.join(f'{i} ({p["id"]})' for i, p in amagades))
    return out, [p['_clau'] for _, p in amagades]


def barra_accessoris(pagines, font):
    """Barra «ACCESORIOS» de l'índex quan els accessoris són pàgines de la tarifa afegides senceres (G11): l'índex automàtic no les veu."""
    acc = [p['n'] for p in pagines if p.get('_original') and U.net(p['capcalera']['titol']['es']).upper().startswith('ACCES')]
    idx = [p for p in pagines if p['tipus'] == 'index_grup']
    barra = next((t for p in font if p['tipus'] == 'index_grup' for t in p['targetes'] if 'ACCES' in str((t.get('etiqueta') or {}).get('es')).upper()), None)
    if not acc or not idx or not barra or any(t.get('etiqueta') for p in idx for t in p['targetes']): return
    tg = idx[-1]['targetes']
    tg.append(dict(copy.deepcopy(barra), enllac_pagines=list(dict.fromkeys([acc[0], acc[-1]])), pos=dict(barra['pos'], x=tg[-1]['pos']['x'], w=tg[-1]['pos']['w'], y=round(tg[-1]['pos']['y'] + 7.24, 3)), fotos=[]))


# ----------------------------------------------------------------------------- fons de la tarifa publicada (scripts/fons_original.py)
def codis_taula(t):
    return [c for r in t.get('files') or [] for k, c in r['cel_les'].items() if k.startswith('codi') and isinstance(c, str) and c]


def clau_fons(taules):
    """Empremta d'un conjunt de taules: els seus codis, en qualsevol ordre. Un article afegit o tret la canvia."""
    return hashlib.md5('|'.join(sorted({c for t in taules for c in codis_taula(t)})).encode()).hexdigest()[:16]


def empremta_fotos(pagines):
    """Empremta de les fotos d'Odoo d'unes pàgines: si se'n canvia una, el fons publicat ja no val."""
    return hashlib.md5('|'.join(sorted({hash_imatge(f['asset']) for p in pagines for f in p.get('fotos') or [] if f.get('asset')})).encode()).hexdigest()[:16]


def empremta_dades(taules):
    """Empremta de tot el que diuen unes taules (menys el preu): la fa servir el mode «preus», on la taula és la publicada."""
    return hashlib.md5(json.dumps([[r['cel_les'] for r in t.get('files') or []] for t in taules], sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()[:16]


def empremta_condicions(p):
    return hashlib.md5(json.dumps(p.get('seccions'), sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()[:16]


def empremta_info(p):
    return hashlib.md5(json.dumps([p.get('capcalera'), p.get('columnes'), [(f.get('asset'), f.get('numero')) for f in p.get('fotos') or []]], sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()[:16]


def titol_curt(p): return str(((p.get('capcalera') or {}).get('titol') or {}).get('es') or '')[:50]


def titol_net(t):
    """Títol de capçalera d'Odoo sense les restes de l'extracció: el títol de la pàgina del costat enganxat al davant (G9, asadores elèctrics) i, fora del
    G1, l'alemany enganxat al francès."""
    t = dict(t)
    for l, r in (('es', r'^ASADORES DE POLLOS A GAS (?=ASADORES DE POLLOS EL)'), ('en', r'^GAS CHICKEN ROASTERS (?=ELECTRIC)'), ('fr', r'^RÔTISSOIRES À POULETS À GAZ (?=RÔTISSOIRES)')):
        if isinstance(t.get(l), str): t[l] = re.sub(r, '', t[l])
    if not AMB_DE:
        for l in ('es', 'fr'):
            if isinstance(t.get(l), str): t[l] = re.sub(r'\s+D\s+(?=.*(?:[ÄÖÜß]| UND )).*$', '', t[l])
    return t


def aplica_fons(pagines, grup, avisos, preus):
    """Pàgines de producte i d'accessoris que porten de fons la seva pàgina publicada (dades/fons-original.yaml). Diverses pàgines seguides que a la
    tarifa són una sola pàgina es tornen a ajuntar. Si els codis o les fotos d'Odoo ja no són els mateixos, surt la pàgina generada."""
    f = os.path.join(ROOT, 'dades', 'fons-original.yaml'); src = os.path.join(ROOT, 'assets', 'pagines-originals', f'fons-g{grup}.pdf')
    if SENSE_FONS or not os.path.exists(f) or not os.path.exists(src): return pagines
    per_clau = {e['clau']: e for e in (yaml.safe_load(open(f, encoding='utf8')) or {}).get(grup) or []}
    out, i = [], 0
    while i < len(pagines):
        feta = False
        if pagines[i]['tipus'] == 'condicions_venda' and (per_clau.get('condicions') or {}).get('dades') == empremta_condicions(pagines[i]):
            out.append(dict(pagines[i], taules=[], fotos=[], _fons=per_clau['condicions']['pagina'], _n_ajuntades=[pagines[i]['n']])); i += 1; continue
        for m in (1, 2, 3, 4):
            tram = pagines[i:i + m]
            if len(tram) < m or any(p['tipus'] not in ('producte', 'accessoris') for p in tram): break
            taules = [t for p in tram for t in p['taules'] if t['format'] == 'taula_producte']
            e = per_clau.get(clau_fons(taules))
            if not e or not taules: continue
            if e['fotos'] != empremta_fotos(tram):
                avisos.append(f'p{tram[0]["n"]} «{titol_curt(tram[0])}»: les fotos d\'Odoo han canviat des que es va lligar amb la tarifa; surt la pàgina generada'); break
            base = dict(tram[0], fotos=[], _fons=e['pagina'], _pestanyes=e.get('pestanyes'), _n_ajuntades=[p['n'] for p in tram])
            motiu = ''
            if 'preus' in e:
                cel = {}      # un sol preu imprès per a diversos codis (un per color): han de continuar valent el mateix
                for c, rr in e['preus'].items():
                    for r in rr: cel.setdefault(tuple(r), set()).add(preus.get(c))
                if e['dades'] != empremta_dades(taules): motiu = 'les dades de la taula han canviat a Odoo des que es va lligar amb la tarifa'
                elif any(preus.get(c) is None for c in e.get('altres') or []): motiu = 'un article de la pàgina sense marcar per al catàleg ja no és a Odoo'
                elif any(len(v) > 1 for v in cel.values()): motiu = 'codis amb un sol preu imprès tenen ara preus diferents a Odoo'
                if motiu: avisos.append(f'p{tram[0]["n"]} «{titol_curt(tram[0])}»: {motiu}; surt la {"taula" if "taules" in e else "pàgina"} generada')
                if motiu and 'taules' not in e: break
            if 'preus' in e and not motiu: out.append(dict(base, taules=[], _preus=e['preus']))
            else:
                base['_fons'] = e.get('pagina_taules', e['pagina'])
                per_t = {clau_fons([t]): t for t in taules}
                if any(k not in per_t for x in e['taules'] for k in x['codis']): break
                noves = []
                for x in e['taules']:
                    ts = [per_t[k] for k in x['codis']]
                    if len(ts) > 1:       # famílies d'Odoo que a la tarifa són una sola taula, amb les files en l'ordre de la tarifa
                        pos = {c: j for j, c in enumerate(x['ordre'])}
                        ts = [dict(ts[0], files=sorted((r for t in ts for r in t['files']), key=lambda r: pos.get(r['cel_les'].get('codi'), 999)))]
                    noves.append(dict(ts[0], _rect=x['rect']))
                out.append(dict(base, taules=noves))
            i += m; feta = True; break
        if not feta: out.append(pagines[i]); i += 1
    return out


def preu_fons(codi, preu, r):
    """Un preu escrit al lloc exacte (cm) del preu esborrat d'una pàgina publicada (Liberation al 92 % fa la mateixa amplada que la Calibri de l'original)."""
    x0, y0, x1, y1 = r
    return f'<div class="fons-preu" data-codi="{E(codi)}" style="left:{(x0 + x1) / 2 - 1:.3f}cm;top:{y0}cm;height:{y1 - y0:.3f}cm;line-height:{y1 - y0:.3f}cm;font-size:{(y1 - y0) * .92:.3f}cm">{fmt_preu(preu)}</div>'


def pagina_fons(ctx, p, n):
    """Capçalera, peu i taules d'Odoo; la resta (fotos, etiquetes, insígnies, plànols) és el fons publicat, que hi posa posa_fons()."""
    ctx.pag_actual = p.get('n')
    ctx.conveccio = ctx.grup == 4 and 'convecci' in titol_curt(p).lower()
    if ctx.conveccio:
        ico = [{'asset': 'assets/g4/icona-forn-conveccio.jpg'}]
        p = dict(p, taules=[dict(t, columnes=[dict(c, icones_capcalera=ico, icona_fixa=ico[0]['asset']) if str(c.get('clau') or c.get('columna') or '').startswith('forn_estatic') else c
                                              for c in t.get('columnes') or []]) for t in p['taules']])
    p = dict(p, capcalera=dict(p.get('capcalera') or {}, serie=None))      # la sèrie, només si la publicada la porta (a la seva pestanya)
    if p.get('_pestanyes'):      # la sèrie i la mida surten a les pestanyes publicades: ni es dibuixen ni es repeteixen al títol
        c = dict(p['capcalera']); t = titol_net(U.trio_titol(c.get('titol') or {}))
        for x in p['_pestanyes']:
            if len(x['text']) > 5 and x['rect'][0] > 3: t = {l: re.sub(r'[\s-]*' + re.escape(x['text']).replace('\\ ', r'\s*') + r'(?=\s|$)', '', v).strip() for l, v in t.items()}
        p = dict(p, capcalera=dict(c, titol=t))
    h = f'<div class="page {p["tipus"]} fons{" conveccio" if ctx.conveccio else ""}{" pest" if any(x["rect"][0] > 3 for x in p.get("_pestanyes") or []) else ""}">' + capcalera(ctx, p)
    for t in p['taules']:
        x0, y0, x1, y1 = t['_rect']
        if re.fullmatch(r'[\d.,\s]+', str((t.get('titol') or {}).get('es') or '')): t = dict(t, titol=None)      # «550» (el fons de la primera meitat) o «1.415» (errata): no és el títol de tota la taula
        h += (f'<div class="fons-t" style="left:{x0}cm;top:{y0}cm;width:{x1 - x0:.3f}cm;height:{y1 - y0:.3f}cm">'
              + taula_html(ctx, t, p['tipus'] == 'accessoris', x1 - x0) + '</div>')
    for (x0, y0, x1, y1), c in {tuple(r): c for c, rr in (p.get('_preus') or {}).items() for r in rr}.items():      # un preu compartit s'escriu un sol cop
        pv = ctx.preus.get(c)
        if pv is None: ctx.avisos.append(f'{c}: sense preu a Odoo')
        h += preu_fons(c, pv, (x0, y0, x1, y1))
    return h + peu(ctx, p, n) + '</div>'


def posa_fons(ctx, pdf):
    """Posa sota cada pàgina amb «_fons» la seva pàgina de fons-gN.pdf (vectorial)."""
    pags = [(i, p['_fons']) for i, p in enumerate(ctx.pagines) if p.get('_fons') is not None]
    if not pags: return
    import pymupdf
    doc = pymupdf.open(pdf); src = pymupdf.open(os.path.join(ROOT, 'assets', 'pagines-originals', f'fons-g{ctx.grup}.pdf'))
    for i, k in pags:
        doc[i].show_pdf_page(doc[i].rect, src, k, overlay=False)
        for x in ctx.pagines[i].get('_pestanyes') or []:      # requadres de la sèrie i de la mida publicats, per damunt de la capçalera
            r = pymupdf.Rect([v * 72 / 2.54 for v in x['rect']]); doc[i].show_pdf_page(r, src, k, clip=r, overlay=True)
    tmp = pdf + '.fons.pdf'; doc.save(tmp, garbage=3, deflate=True); doc.close(); src.close(); os.replace(tmp, pdf)
    print(f'fons de la tarifa publicada a {len(pags)} pàgines: {[i + 1 for i, _ in pags]}')


def codis_originals(grup):
    f = os.path.join(ROOT, 'dades', 'pagines-afegides.yaml')
    cfg = (yaml.safe_load(open(f, encoding='utf8')) or {}) if os.path.exists(f) else {}
    f = os.path.join(ROOT, 'dades', 'fons-original.yaml')      # i els de les pàgines de fons que no estan marcats per al catàleg
    fons = ((yaml.safe_load(open(f, encoding='utf8')) or {}).get(grup) or []) if os.path.exists(f) else []
    return sorted({str(c) for e in (cfg.get(grup) or []) for k in ('preus', 'preus_lloc') for c in e.get(k) or {}} | {str(c) for e in fons for c in e.get('altres') or []})


TIPUS = {'pagina_original': pagina_original, 'pagina_imatge': pagina_imatge, 'portada_grup': pagina_portada, 'index_grup': pagina_index, 'informacio_general': pagina_info,
         'producte': pagina_producte, 'accessoris': pagina_accessoris, 'simbologia': pagina_simbologia,
         'condicions_venda': pagina_condicions, 'contraportada': pagina_contraportada}

# ----------------------------------------------------------------------------- document
# Les fonts del .pub (Franklin Gothic...) no són aquí: les columnes de text d'una pàgina d'informació poden sortir més altes; es redueix
# la mida de lletra fins que no passen del peu de pàgina.
AJUST_JS = '''
/* Taules sobre el fons publicat: han de fer exactament el requadre de la taula publicada. La lletra es redueix (zoom, mínim 55 %) fins que hi càpiga
   i l'alçada que sobra es reparteix entre les files. */
window.addEventListener('load', function(){
  document.querySelectorAll('.fons-t').forEach(function(b){
    var t = b.querySelector('table'), W = b.clientWidth, H = b.clientHeight, k = 1, n = 0;
    function posa(){ t.style.zoom = k; t.style.width = (W / k) + 'px'; }
    function alt(){ return t.getBoundingClientRect().height; }
    posa();
    while (alt() > H && k > .55 && n++ < 60) { k -= .01; posa(); }
    b.dataset.k = k.toFixed(2);
    var files = Array.from(t.tBodies[0].rows), sobra = (H - alt()) / k / files.length;
    if (sobra > 0) { var hs = files.map(function(r){ return r.getBoundingClientRect().height / k; });
      files.forEach(function(r, i){ var a = Math.min(hs[i] + sobra, 34); Array.from(r.cells).forEach(function(c){ c.style.height = a + 'px'; }); }); }
  });
});
/* Accessoris amb la disposició del .pub (G10 p30, 2/12): les files no es comprimeixen (les fotos tapaven files de taula); si no hi caben,
   les fotos es redueixen (factor --f, fins al 45 %) i la separació entre files s'estreny. */
window.addEventListener('load', function(){
  document.querySelectorAll('.acc-pub').forEach(function(a){
    /* 18/12 (G10 p30): el requadre del títol de les taules d'una fila fa la mateixa alçada (el més alt), perquè les capçaleres i les files
       comencin a la mateixa altura encara que un títol tingui una línia més. Una pila compta amb la seva primera fila. */
    a.querySelectorAll('.acc-fila').forEach(function(fl){
      var ths = [];
      Array.from(fl.children).forEach(function(c){
        var cs = c.classList.contains('acc-pila') ? (c.firstElementChild ? Array.from(c.firstElementChild.children) : []) : [c];
        cs.forEach(function(x){ var t = x.querySelector('th.tit'); if (t) ths.push(t); });
      });
      if (ths.length < 2) return;
      var m = Math.max.apply(null, ths.map(function(t){ return t.getBoundingClientRect().height; }));
      ths.forEach(function(t){ if (t.getBoundingClientRect().height < m - .5) t.style.height = m + 'px'; });
    });
    function alt(){ var k = a.children, u = k[k.length - 1].getBoundingClientRect().bottom - k[0].getBoundingClientRect().top; return u; }
    var f = 1, n = 0, marge = a.querySelector('.acc-card.marc') ? 6 : 2;      /* cel·les amb marc: la vora de baix també ha de quedar sobre el peu */
    while (alt() > a.clientHeight - marge && f > .45 && n++ < 40) { f -= .03; a.style.setProperty('--f', f.toFixed(2)); }
  });
});
/* Escala de les fotos segons l'amplada real del producte (Sergi 30/11: un de 800 mm no es pot veure més gran que un de 1200 mm).
   Només entre mobles de terra comparables (mateix fons i alt, alt de 700 mm o més, amplada almenys un 20 % diferent) i només si queden invertits: el més estret
   es dibuixa tan ample o més que el més ample. Llavors (i només llavors) es redueix l'estret; mai per sota del 75 %. */
window.addEventListener('load', function(){
  document.querySelectorAll('.page.producte .fotos').forEach(function(g){
    var d = Array.from(g.querySelectorAll('figure[data-ample]')).filter(function(f){ return f.querySelector('img'); }).map(function(f){
      var i = f.querySelector('img'), w = Math.min(i.clientWidth, i.clientHeight * i.naturalWidth / i.naturalHeight);
      return {i: i, a: +f.dataset.ample, fons: f.dataset.fons, w: w, t: w}; });
    d.sort(function(a, b){ return b.a - a.a; }).forEach(function(x){
      d.forEach(function(y){
        if (x.w && y.w && y.fons === x.fons && +x.fons.split('x')[1] >= 600 && y.a >= 1.2 * x.a && (x.w >= y.w || +x.fons.split('x')[1] < 700))
          x.t = Math.max(.75 * x.w, Math.min(x.t, y.t * Math.sqrt(x.a / y.a))); }); });
    /* Només es redueix el dibuix (transform): la graella, els codis i les alineacions no es mouen. */
    d.forEach(function(x){ if (x.t < x.w - 1) { x.i.style.transformOrigin = 'center bottom'; x.i.style.transform = 'scale(' + (x.t / x.w) + ')'; x.i.dataset.escala = (x.t / x.w).toFixed(2); } });
  });
});
/* Capçaleres: tot ha de cabre dins la franja (2 cm) amb qualsevol lletra (al núvol no hi ha les del Mac i els títols llargs es partien i
   empenyien la línia F fora de la franja, Sergi 30/11): 1) l'ES en una línia; 2) les línies E/F/D en una línia; 3) tot més petit. */
document.querySelectorAll('.cap-tit').forEach(function(c){
  var lim = c.closest('.page').getBoundingClientRect().top + 1.97 * 37.795;
  function mal(){ var l = c.lastElementChild; return l && l.getBoundingClientRect().bottom > lim; }
  function una(e){ e.style.whiteSpace = 'nowrap'; var f = parseFloat(getComputedStyle(e).fontSize), n = 0;
    while (e.scrollWidth > c.clientWidth && n++ < 60) { f -= 0.2; e.style.fontSize = f + 'px'; } }
  /* una línia que ja va sense partir (títol ES llarg, 10,5 pt) no pot sortir per la dreta del full (G6 p19, 1/12) */
  Array.from(c.children).forEach(function(e){ if (getComputedStyle(e).whiteSpace === 'nowrap' && e.scrollWidth > c.clientWidth) una(e); });
  if (!mal()) return;
  c.querySelectorAll('.t-es').forEach(una);
  if (mal()) c.querySelectorAll('.t-x').forEach(una);
  var n = 0;
  while (mal() && n++ < 30) Array.from(c.children).forEach(function(e){ e.style.fontSize = (parseFloat(getComputedStyle(e).fontSize) - 0.25) + 'px'; });
});
/* Portada: el títol vertical fa la llargada que té a la tarifa publicada (data-len, cm): la mida de lletra s'hi ajusta entre un 85 % i un 125 % de la base. */
document.querySelectorAll('.grup-nom[data-len]').forEach(function(t){
  var base = parseFloat(t.dataset.mida), tgt = parseFloat(t.dataset.len) * 37.795, h = t.getBoundingClientRect().height;
  if (h > 0) t.style.fontSize = (base * Math.max(0.85, Math.min(1.25, tgt / h))) + 'pt';
});
/* Pàgines d'informació. 1) Mode del .pub (coordenades absolutes): el text es redueix fins que càpiga, però mai per sota de 7 pt.
   2) Si així no hi cap sense trepitjar una foto/una altra columna o sortir del full, o una columna fa menys de 5 cm d'ample,
   la pàgina és «problemàtica» i es passa al mode FLUID (flux normal: fotos en fila a dalt, text en 2 columnes a sota). Vegeu fluid(). */
var MIN_PX = 7 * 4 / 3, FLUID_PGS = [];
document.querySelectorAll('.page.info').forEach(function(pg){
  var CM = 37.795, r0 = pg.getBoundingClientRect(), cols = Array.from(pg.querySelectorAll('.info-col')), fots = Array.from(pg.querySelectorAll('.foto-ref'));
  var base = r0.top + 28.1 * CM, mal = false;
  function marge(c){
    var b = c.getBoundingClientRect(), lim = base;
    fots.forEach(function(f){ var q = f.getBoundingClientRect(); if (q.top > b.top && q.left < b.right && q.right > b.left) lim = Math.min(lim, q.top - 0.2 * CM); });
    cols.forEach(function(o){ if (o === c) return; var q = o.getBoundingClientRect(); if (q.top > b.top + 0.1 * CM && q.left < b.right && q.right > b.left) lim = Math.min(lim, q.top - 0.15 * CM); });
    return lim;
  }
  cols.forEach(function(c){
    var lim = marge(c), fs = parseFloat(getComputedStyle(c).fontSize), n = 0;
    if (c.getBoundingClientRect().width < 5 * CM) { mal = true; pg.dataset.why = (pg.dataset.why||'') + ' ample' + (c.getBoundingClientRect().width/CM).toFixed(1); }
    while (c.getBoundingClientRect().bottom > lim && fs > MIN_PX && n < 120) { fs -= 0.2; c.style.fontSize = fs + 'px'; n++; }
    if (c.getBoundingClientRect().bottom > lim + 1) { mal = true; pg.dataset.why = (pg.dataset.why||'') + ' noCap'; }
    if (n == 0 && fs < 10.5 * 4 / 3) {          // lletra petita de l'original: s'augmenta fins on càpiga (màx. 10,5 pt) perquè no quedi mig full en blanc
      while (fs < 10.5 * 4 / 3 && n < 60) { c.style.fontSize = (fs + 0.3) + 'px'; if (c.getBoundingClientRect().bottom > lim) { c.style.fontSize = fs + 'px'; break; } fs += 0.3; n++; }
    }
  });
  function inter(a, b){ return Math.min(a.right, b.right) - Math.max(a.left, b.left) > 3 && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 3; }
  cols.forEach(function(c, i){
    var b = c.getBoundingClientRect();
    fots.forEach(function(f){ if (inter(b, f.getBoundingClientRect())) { mal = true; pg.dataset.why = (pg.dataset.why||'') + ' foto'; } });
    cols.forEach(function(o, j){ if (j > i && inter(b, o.getBoundingClientRect())) { mal = true; pg.dataset.why = (pg.dataset.why||'') + ' cols'; } });
  });
  if (mal) FLUID_PGS.push(pg);
});
function fluid(pg){
  var CM = 37.795, r0 = pg.getBoundingClientRect(), base = r0.top + 28.1 * CM;
  var cols = Array.from(pg.querySelectorAll('.info-col')), fots = Array.from(pg.querySelectorAll('.foto-ref'));
  pg.classList.add('fluid');
  var body = document.createElement('div'), fz = document.createElement('div'), tx = document.createElement('div');
  body.className = 'fl-body'; fz.className = 'fl-fotos'; tx.className = 'fl-text';
  fots.forEach(function(f){ f.removeAttribute('style'); f.classList.remove('abs'); fz.appendChild(f); });
  Array.from(pg.children).forEach(function(e){ if (e.tagName == 'IMG' && e.classList.contains('abs')) { e.removeAttribute('style'); e.classList.remove('abs'); e.classList.add('ins'); fz.appendChild(e); fots.push(e); } });     // tires d'icones del .pub (alineades al text): ara van a la fila de fotos
  var rang = {es: 0, e: 1, f: 2, d: 3}, ant = '';
  cols = cols.map(function(c, i){ var m = c.querySelector('.col-lang .lt'); return {c: c, i: i, l: m ? m.textContent.trim().toLowerCase() : 'es'}; })
            .sort(function(a, b){ return ((rang[a.l] === undefined ? 9 : rang[a.l]) - (rang[b.l] === undefined ? 9 : rang[b.l])) || a.i - b.i; });
  cols.forEach(function(o){          // els idiomes junts (ES, EN, FR, DE); una columna del mateix idioma que l'anterior no repeteix el quadret E/F/D
    var c = o.c; c.removeAttribute('style');
    var m = c.querySelector('.col-lang'); if (m && o.l == ant) m.parentNode.removeChild(m);
    ant = o.l; tx.appendChild(c);
  });
  body.appendChild(fz); body.appendChild(tx);
  pg.insertBefore(body, pg.querySelector('.peu'));
  var asp = fots.map(function(f){ var im = f.tagName == 'IMG' ? f : f.querySelector('img'); return im && im.naturalHeight ? im.naturalWidth / im.naturalHeight : 1; });
  function posa(h){ fots.forEach(function(f, i){ f.style.height = h + 'cm'; f.style.width = Math.min(h * asp[i], 17) + 'cm'; }); }
  function cap(){ return tx.getBoundingClientRect().bottom <= base; }
  if (!fots.length) fz.style.display = 'none';
  var ok = false, sizes = [9.5, 9, 8.5, 8, 7.5, 7];      // lletra preferida: la més gran que càpiga; les fotos baixen fins a 2,4 cm abans de reduir la lletra
  function prova(fs, hmin){ tx.style.fontSize = fs + 'pt'; for (var h = 5.2; h >= hmin - 1e-6; h -= 0.2) { posa(h); if (cap()) return true; } return false; }
  for (var k = 0; k < sizes.length && !ok; k++) ok = prova(sizes[k], 2.4);
  if (!ok) {          // massa text per a 2 columnes a 7 pt: 3 columnes (≥ 5 cm cadascuna)
    tx.style.columnCount = 3;
    for (var k3 = 0; k3 < sizes.length - 2 && !ok; k3++) ok = prova(sizes[k3 + 2], 2.0);
  }
  if (!ok) {          // darrer recurs: 6,5 pt (el mínim absolut), interlineat ajustat i fotos fins a 1,6 cm
    tx.style.fontSize = '6.5pt'; tx.style.lineHeight = '1.08';
    for (var h2 = 2.4; h2 >= 1.6 - 1e-6 && !ok; h2 -= 0.2) { posa(h2); if (cap()) ok = true; }
    if (!ok) posa(1.6);
  }
  if (ok) {          // sobra lloc: es fa créixer la lletra (fins a 10,5 pt) i, si encara sobra, les fotos
    var fsz = parseFloat(tx.style.fontSize);
    while (fsz < 10.5) { tx.style.fontSize = (fsz + 0.25) + 'pt'; if (!cap()) { tx.style.fontSize = fsz + 'pt'; break; } fsz += 0.25; }
    var hh = parseFloat(fots.length ? fots[0].style.height : 0);
    while (fots.length && hh < 7) { posa(hh + 0.2); if (!cap()) { posa(hh); break; } hh += 0.2; }
  }
}
window.addEventListener('load', function(){ FLUID_PGS.forEach(fluid); });

/* Pàgines d'informació en mode «blocs» (.page.blocs): la lletra dels blocs és la més gran que càpiga (6,5-9,5 pt); si ni a 6,5 pt hi cap, les files de fotos s'encongeixen. */
document.querySelectorAll('.page.blocs').forEach(function(pg){
  var cos = pg.querySelector('.bl-cos'), fil = Array.from(pg.querySelectorAll('.bl-fila')), blocs = Array.from(pg.querySelectorAll('.bl-bloc,.bl-text'));
  function cap(){ return cos.scrollHeight <= cos.clientHeight + 1; }
  function fs(pt){ blocs.forEach(function(b){ b.style.fontSize = pt + 'pt'; }); }
  var h0 = fil.map(function(f){ return parseFloat(f.style.height); }), w0 = fil.map(function(f){ return Array.from(f.children).map(function(c){ return parseFloat(c.style.width); }); }), ok = false;
  for (var esc = 1.0; esc >= 0.45 && !ok; esc -= 0.05) {
    fil.forEach(function(f, i){ f.style.height = (h0[i] * esc) + 'cm'; Array.from(f.children).forEach(function(c, k){ c.style.width = (w0[i][k] * esc) + 'cm'; }); });
    for (var pt = 9.5; pt >= 6.5 && !ok; pt -= 0.25) { fs(pt); ok = cap(); }
  }
});
'''
CSS = open(os.path.join(HERE, 'estil.css'), encoding='utf8').read()


def fotos_dins_taula(p):
    """Accessoris on cada família és una cel·la amb marc i la foto a dalt, dins el requadre de la taula (G10 p30-31, 18/12): al .pub el requadre
    de la taula comença on comença la foto, i el «taula_ordre» que arriba d'Odoo hi va desplaçat (la foto anava a la taula següent). Regla: una foto
    que comença a la part de dalt d'una sola taula (com a molt 0,7 cm per sota del seu cantó superior, amb el centre dins la seva amplada) és d'aquella
    taula, i la pàgina es dibuixa amb cel·les amb marc («marc»). A la resta de pàgines la foto va damunt la taula, fora del requadre: no canvia res."""
    taules = [t for t in p.get('taules', []) if t['format'] == 'taula_producte']
    fotos, dins = [], 0
    for f in p.get('fotos', []):
        q = f.get('pos') or {}
        if 'x' in q and 'y' in q:
            cx = q['x'] + q.get('w', 0) / 2
            c = [k for k, t in enumerate(taules, 1) if (t.get('pos') or {}).get('w') and t['pos']['x'] <= cx <= t['pos']['x'] + t['pos']['w']
                 and 0 <= q['y'] - t['pos']['y'] <= .7]
            if len(c) == 1:
                dins += 1
                if f.get('taula_ordre') != c[0]: f = dict(f, taula_ordre=c[0])
        fotos.append(f)
    return dict(p, fotos=fotos, marc=True) if dins else p


def expandeix(p, k):
    if p.get('_fons') is not None: return [p]
    if p['tipus'] == 'producte': return parteix_pagina(p, k)
    if p['tipus'] == 'accessoris': return [dict(q, estret=k) for q in parteix_accessoris(fotos_dins_taula(p), k)]
    return [p]


def construeix_html(dades, preus, estrenyer=None):
    """estrenyer: {n original: k} pàgines que a la passada anterior es desbordaven (es parteixen més)."""
    estrenyer = estrenyer or {}
    dades = dict(dades, pagines=[q for p in dades['pagines'] for q in expandeix(titol_text_franja(p), estrenyer.get(p['n'], 0))])
    ctx = Ctx(dades, preus)
    for i, p in enumerate(dades['pagines'], 1):      # les pàgines ajuntades: els enllaços a la 2a, la 3a... van a la que les porta
        for n_ in p.get('_n_ajuntades') or []: ctx.num_de.setdefault(n_, i)
    vars_ = ':root{' + ''.join(f'--{k.replace("_", "-")}:{v};' for k, v in ctx.colors.items()) + '}'
    cos = [(pagina_fons if p.get('_fons') is not None else TIPUS[p['tipus']])(ctx, p, i) for i, p in enumerate(dades['pagines'], 1)]
    doc = ('<!doctype html><html lang="es"><head><meta charset="utf-8"><title>Tarifa Eurast - Grupo %s</title><style>%s\n%s</style></head><body class="g%s">%s<script>%s</script>%s</body></html>'
           % (ctx.grup, vars_, CSS, ctx.grup, '\n'.join(cos), AJUST_JS, AJUST_TITOL_JS))
    if any(p.get('_fons') is not None for p in dades['pagines']): doc = doc.replace('</style></head>', 'html,body{background:transparent !important}</style></head>', 1)      # el fons publicat s'hi posa per sota
    doc = re.sub(r'(TARIFA|PRICE LIST|TARIF) □ ', r'\1 · ', doc)      # portada: separador d'idiomes
    doc = re.sub(r' {2,}', ' ', doc.replace('\u25a1', ''))          # □ = glifo que no existeix (número de referència del .pub): mai ha de sortir al paper
    return doc, ctx


def genera_pdf(html_path, pdf_path):
    perfil = tempfile.mkdtemp(prefix='chrome-', dir=os.path.join(ROOT, 'treball'))       # perfil propi: es poden generar diversos grups alhora
    try:
        cmd = CHROME_ARGS() + ['--no-pdf-header-footer', f'--user-data-dir={perfil}', f'--print-to-pdf={pdf_path}', 'file://' + os.path.abspath(html_path)]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    finally:
        shutil.rmtree(perfil, ignore_errors=True)
    if not os.path.exists(pdf_path): raise RuntimeError('Chrome no ha generat el PDF: ' + r.stderr[-500:])


MESURA_JS = r'''<script>window.addEventListener('load', function(){ var CM = 37.795, r = [];
  document.querySelectorAll('.page.producte, .page.accessoris').forEach(function(pg, i){
    var t = pg.getBoundingClientRect().top, lim = t + (pg.classList.contains('fons') ? 28.65 : 29.7 - 1.4) * CM + 2;
    var mal = Array.from(pg.querySelectorAll('.tau tr, .acc-card, .llegenda, .nota-caixa')).some(function(e){ var b = e.getBoundingClientRect(); return b.height > 0 && (b.bottom > lim || b.right > pg.getBoundingClientRect().right + 2); });
    if (mal) r.push(Array.prototype.indexOf.call(document.querySelectorAll('.page'), pg) + 1);
  });
  var av = [], pags = Array.from(document.querySelectorAll('.page'));
  pags.forEach(function(pg, i){
    pg.querySelectorAll('.tau td.cod').forEach(function(td){ var g = document.createRange(); g.selectNodeContents(td);
      if (td.textContent && g.getBoundingClientRect().width > td.getBoundingClientRect().width - 1) av.push('p' + (i + 1) + ': CODI TALLAT per la columna: ' + td.textContent); });
    pg.querySelectorAll('.cap-tit').forEach(function(c){ var l = c.lastElementChild;
      if (l && l.getBoundingClientRect().bottom > pg.getBoundingClientRect().top + 2 * CM + 1) av.push('p' + (i + 1) + ': CAPÇALERA que no cap a la franja'); });
  });
  var pa = document.createElement('pre'); pa.id = 'avisos'; pa.textContent = encodeURIComponent(JSON.stringify(av)); document.body.appendChild(pa);
  var pre = document.createElement('pre'); pre.id = 'mesura'; pre.textContent = JSON.stringify(r); document.body.appendChild(pre); });</script>'''


def pagines_desbordades(html_path, avisos=None):
    """Mesura real al Chrome: pàgines (1..N) on alguna fila o targeta passa per sota del peu o fora del full."""
    doc = open(html_path, encoding='utf8').read().replace('</body>', MESURA_JS + '</body>')
    tmp = html_path + '.mesura.html'
    open(tmp, 'w', encoding='utf8').write(doc)
    perfil = tempfile.mkdtemp(prefix='chrome-m-', dir=os.path.join(ROOT, 'treball'))
    try:
        r = subprocess.run(CHROME_ARGS() + [f'--user-data-dir={perfil}', '--window-size=794,1123', '--virtual-time-budget=60000', '--dump-dom',
                                            'file://' + os.path.abspath(tmp)], capture_output=True, text=True, timeout=300)
    finally:
        shutil.rmtree(perfil, ignore_errors=True); os.remove(tmp)
    m = re.search(r'<pre id="mesura">(.*?)</pre>', r.stdout, re.S)
    a = re.search(r'<pre id="avisos">(.*?)</pre>', r.stdout, re.S)
    if avisos is not None: avisos += json.loads(unquote(a.group(1))) if a else ['no s\'ha pogut fer la mesura de codis i capçaleres']
    return json.loads(m.group(1)) if m else []


def renderitza(dades, preus, sortida):
    global BASE
    os.makedirs(os.path.dirname(sortida), exist_ok=True)
    BASE = os.path.relpath(ROOT, os.path.dirname(os.path.abspath(sortida))) + '/'
    estrenyer = {}
    for passada in range(4):
        doc, ctx = construeix_html(dades, preus, estrenyer)
        open(sortida + '.html', 'w', encoding='utf8').write(doc)
        if passada == 0 and os.environ.get('DEBUG_P0'): open(sortida + '.p0.html', 'w', encoding='utf8').write(doc)
        manca = sorted({x for x in re.findall(r'<img[^>]*? src="([^"]+)"', doc) if not x.startswith('data:')
                        and not os.path.exists(os.path.join(os.path.dirname(os.path.abspath(sortida)), html.unescape(x)))})
        mesura = []
        desb = pagines_desbordades(sortida + '.html', mesura)
        if not desb: break
        for i in desb:
            n = ctx.pagines[i - 1]['n']
            if ctx.pagines[i - 1]['tipus'] in ('producte', 'accessoris'): estrenyer[n] = estrenyer.get(n, 0) + 1
        if passada == 3 or not any(ctx.pagines[i - 1]['tipus'] in ('producte', 'accessoris') for i in desb):
            ctx.avisos += [f'p{i} (renderitzada): el contingut no hi cap i queda tallat' for i in desb]; break
    ctx.avisos += mesura
    ctx.avisos += [f'IMATGE QUE FALTA: {x[len(BASE):] if x.startswith(BASE) else x}' for x in manca]
    if os.path.exists(sortida + '.pdf'): os.remove(sortida + '.pdf')
    genera_pdf(sortida + '.html', sortida + '.pdf')
    posa_fons(ctx, sortida + '.pdf')
    posa_pagines_slides(ctx, sortida + '.pdf')
    aplica_pegats(ctx, sortida + '.pdf')
    etiqueta_serie_visible(ctx, sortida + '.pdf')
    treu_text_tapat(sortida + '.pdf')
    comprova_capcaleres(ctx, sortida + '.pdf')
    return ctx


def etiqueta_serie_visible(ctx, pdf):
    """Diapositives de Slides (G2-G5) amb l'etiqueta de sèrie («600 SNACK», «700», «900») a sota del logo SERIE MASTER, on no es veu:
    es torna a escriure, igual que a les pàgines generades (blanc, negreta 12 pt, a sota del logo). Les pàgines generades no es toquen."""
    import fitz
    CM = 72 / 2.54
    doc = fitz.open(pdf); fets = []
    for i, pg in enumerate(doc):
        logos = [fitz.Rect(im['bbox']) for im in pg.get_image_info() if im['bbox'][1] < 1.5 * CM and im['bbox'][0] < 4 * CM and im['bbox'][3] > .8 * CM]
        if not logos: continue
        for b in pg.get_text('dict')['blocks']:
            for l in b.get('lines', []):
                t = ''.join(s['text'] for s in l['spans']).strip(); r = fitz.Rect(l['bbox'])
                if not t or r.x0 > 3.6 * CM or r.y0 > 1.5 * CM or not any(r.intersects(lg) for lg in logos): continue
                if not re.fullmatch(r'\d{3}(?: [A-Z]+)?', t): continue
                lg = next(lg for lg in logos if r.intersects(lg))
                mida = 12 if fitz.get_text_length(t, 'hebo', 12) < lg.width - 4 else 10.5
                amp = fitz.get_text_length(t, 'hebo', mida)
                pg.insert_text(fitz.Point((lg.x0 + lg.x1) / 2 - amp / 2, 1.7 * CM), t, fontsize=mida, fontname='hebo', color=(1, 1, 1), overlay=True)
                fets.append(i + 1)
    if fets:
        tmp = pdf + '.ser.pdf'; doc.save(tmp, garbage=3, deflate=True); doc.close(); os.replace(tmp, pdf)
        print(f'etiqueta de sèrie tornada a escriure a les pàgines {fets}')
    else: doc.close()


def baixa_slide(sid, ctx, pag):
    """PDF de la diapositiva (export de Google Slides). Funciona sense credencials si la carpeta del Drive és «qualsevol amb l'enllaç
    pot veure»; si no, es fa servir l'última còpia baixada (treball/slides/<id>.pdf) i es deixa un avís."""
    import urllib.request
    dest = os.path.join(ROOT, 'treball', 'slides', f'{sid}.pdf')
    try:
        with urllib.request.urlopen(f'https://docs.google.com/presentation/d/{sid}/export/pdf', timeout=60) as r:
            dades = r.read()
        if dades[:5] == b'%PDF-':
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            open(dest, 'wb').write(dades)
            return dest
        ctx.avisos.append(f'p{pag}: la diapositiva {sid} no és pública (cal «qualsevol amb l\'enllaç pot veure» a la carpeta); es fa servir la còpia local')
    except Exception as e:
        ctx.avisos.append(f'p{pag}: no s\'ha pogut baixar la diapositiva {sid} ({e}); es fa servir la còpia local')
    return dest if os.path.exists(dest) else None


def clau_pagines_slides(ctx):
    """Per cada pàgina renderitzada del grup: «<id Odoo>:<k>» (k = ordre dins del mateix registre d'Odoo) o None si no ve d'una pàgina d'Odoo."""
    if any('_clau' in p for p in ctx.pagines): return [p.get('_clau') for p in ctx.pagines]      # ja fixades (amaga_sense_producte)
    visites, claus = {}, []
    for p in ctx.pagines:
        oid = p.get('_odoo_id')
        if not oid:      # la pàgina que en substitueix una d'Odoo en conserva el lloc al compte: si no, les següents del mateix registre agafarien la diapositiva de l'anterior
            sub = p.get('_substitueix_odoo_id')
            if sub: visites[sub] = visites.get(sub, 0) + 1
            claus.append(None); continue
        visites[oid] = visites.get(oid, 0) + 1
        claus.append(f'{oid}:{visites[oid]}')
    return claus


def recolora_pdf(src, dst, grup):
    """Recolora una diapositiva de Google Slides (plantilla en vermell de cocció) amb els colors del grup (dades/colors-grup.yaml).
    Canvia només els operadors de color de farciment/traç (rg/RG) del content stream: el text i les imatges no es toquen
    (una imatge raster amb vermell encastat no es pot canviar). No fa res als grups sense colors propis (cocció G1-G9).
    Paleta vermella de la plantilla -> rol: #772f32 pestanya de sèrie -> chip; #a22b2d capçalera i títols -> vermell_titols;
    #cc0000 subtítols i números de referència -> vermell_referencies; #bf5130 capçalera de taula -> taronja_icones.
    Torna True si ha canviat algun color (i ha escrit dst)."""
    c = colors_grup({}, grup)
    if not c or not all(k in c for k in ('chip', 'vermell_titols', 'vermell_referencies', 'taronja_icones')):
        return False
    def rgb(h): return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))
    # (color de la plantilla, color si pinta una forma, color si pinta text). A la tarifa publicada la capçalera és #600060 però els
    # títols de text són #800080 (rol «titol»); a la diapositiva tots dos són #a22b2d, i només es distingeixen pel que pinten.
    mapa = [(rgb('#772f32'), rgb(c['chip']), rgb(c['chip'])), (rgb('#a22b2d'), rgb(c['vermell_titols']), rgb(c.get('titol', c['vermell_titols']))),
            (rgb('#cc0000'), rgb(c['vermell_referencies']), rgb(c['vermell_referencies'])), (rgb('#bf5130'), rgb(c['taronja_icones']), rgb(c['taronja_icones']))]
    r = subprocess.run(['qpdf', '--qdf', '--object-streams=disable', src, '-'], capture_output=True)
    if r.returncode not in (0, 3): return False
    pat = re.compile(rb'(?<![\w.])(-?\d*\.?\d+)(\s+)(-?\d*\.?\d+)(\s+)(-?\d*\.?\d+)(\s+)(rg|RG)\b')
    canvis = [0]
    def fmt(x): return (b'%.6f' % (x / 255)).rstrip(b'0').rstrip(b'.') or b'0'
    # primer operador de pintat que ve després d'un «rg» (saltant cadenes de text): Tj/TJ = el color és de text
    pinta = re.compile(rb'\((?:\\.|[^\\()])*\)|<[0-9a-fA-F\s]*>|(?<![\w.])(Tj|TJ|f\*|f|F|B\*|B|b\*|b)(?![\w.])')
    def es_text(dades, pos):
        for q in pinta.finditer(dades, pos):
            if q.group(1): return q.group(1) in (b'Tj', b'TJ')
        return False
    def sub(m):
        v = tuple(round(float(m.group(i)) * 255) for i in (1, 3, 5))
        for o, n_forma, n_text in mapa:
            if max(abs(a - b) for a, b in zip(v, o)) <= 3:      # variants properes (arrodoniments de l'exportador)
                canvis[0] += 1
                n = n_text if (m.group(7) == b'rg' and es_text(m.string, m.end())) else n_forma
                return fmt(n[0]) + m.group(2) + fmt(n[1]) + m.group(4) + fmt(n[2]) + m.group(6) + m.group(7)
        return m.group(0)
    dades = pat.sub(sub, r.stdout)
    if not canvis[0]: return False
    f = subprocess.run(['fix-qdf'], input=dades, capture_output=True)
    qdf = dst + '.qdf'
    open(qdf, 'wb').write(f.stdout)
    r = subprocess.run(['qpdf', qdf, dst], capture_output=True, text=True)
    os.remove(qdf)
    return r.returncode in (0, 3)


def retalls_pagina(ctx, p):
    """[(asset original, còpia retallada, rect o None)] de les fotos d'una pàgina d'informació que porten el retall de la tarifa original."""
    out = []
    for b in p.get('blocs') or []:
        if b['k'] == 'fotos':
            for f in b['fotos']:          # blocs_html() ja ha posat la còpia retallada a f['asset']
                o = _ORIGEN_RETALL.get(f['asset'])
                if o: out.append((o[0], f['asset'], o[1]))
    for i_, f in enumerate(p.get('fotos', []), 1):
        r = recorta_pub(f['asset'], clau=(ctx.grup, p['n'], f['referencia'] if f.get('referencia') is not None else i_))
        o = _ORIGEN_RETALL.get(r)
        if o: out.append((o[0], r, o[1]))
    return out


def _rect_aspecte(w, h, rect, asp):
    """Rectangle (px) que conté el retall `rect` (fraccions) amb l'aspecte `asp` (ample/alt): s'eixampla dins de la foto i, si no hi cap, es retalla."""
    x0, y0, x1, y1 = rect[0] * w, rect[1] * h, rect[2] * w, rect[3] * h
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    nw, nh = (y1 - y0) * asp, y1 - y0
    if nw < x1 - x0: nw, nh = x1 - x0, (x1 - x0) / asp
    if nw > w: nw, nh = w, w / asp
    if nh > h: nw, nh = h * asp, h
    cx = min(max(cx, nw / 2), w - nw / 2); cy = min(max(cy, nh / 2), h - nh / 2)
    return (round(cx - nw / 2), round(cy - nh / 2), round(cx + nw / 2), round(cy + nh / 2))


def retalla_fotos_slide(src, dst, retalls):
    """Una diapositiva de Google Slides porta les fotos tal com eren quan es va fer, sense el retall de la tarifa original (i substitueix la pàgina
    generada, que sí que el porta). Aquí cada bitmap de la diapositiva que és la mateixa foto (dHash <= 18) que un asset amb retall es canvia pel
    retall, ajustat a l'aspecte del marc de la diapositiva (no es deforma ni es mou res). Una foto que ja és el retall es deixa. Torna quantes en canvia."""
    import io
    import fitz
    from PIL import Image
    cands = []
    for orig, talla, rect in retalls:
        try: cands.append((int(_dhash(Image.open(os.path.join(ROOT, orig))), 16), int(_dhash(Image.open(os.path.join(ROOT, talla))), 16), orig, talla, rect))
        except Exception: pass
    if not cands: return 0
    dist = lambda a, b: bin(a ^ b).count('1')
    doc = fitz.open(src); pg = doc[0]; n = 0; vistos = set()
    for x in pg.get_images(full=True):
        xref = x[0]
        if xref in vistos: continue
        vistos.add(xref)
        try:
            rs = pg.get_image_rects(xref)
            if not rs or rs[0].width < 5 or rs[0].height < 5: continue
            pm = fitz.Pixmap(doc, xref)
            if pm.colorspace is None or pm.colorspace.n not in (1, 3) or pm.alpha: pm = fitz.Pixmap(fitz.csRGB, pm)
            dh = int(_dhash(Image.open(io.BytesIO(pm.tobytes('png')))), 16)
            d, c = min(((dist(dh, c[0]), c) for c in cands), key=lambda t: t[0])
            if d > 18 or dist(dh, c[1]) <= d: continue           # no és cap d'aquestes fotos, o ja és el retall
            asp = rs[0].width / rs[0].height
            if c[4]:
                im = Image.open(os.path.join(ROOT, c[2])).convert('RGB'); im = im.crop(_rect_aspecte(im.width, im.height, c[4], asp))
            else:
                im = Image.open(os.path.join(ROOT, c[3])).convert('RGB'); im = im.crop(_rect_aspecte(im.width, im.height, (0, 0, 1, 1), asp))
            im.thumbnail((MAX_PX, MAX_PX))
            b = io.BytesIO(); im.save(b, 'JPEG', quality=88, optimize=True)
            pg.replace_image(xref, stream=b.getvalue()); n += 1
        except Exception:
            continue
    if n: doc.save(dst, garbage=3, deflate=True)
    doc.close()
    return n


CAP_D_MAX = 1.52      # cm: posició més baixa de la línia D dins la franja de capçalera


# A l'edició nova del G11 unes quantes pàgines porten, tapat sota la franja, el títol de la pàgina d'on es van copiar: no es veu i no compta.
_TITOL_TAPAT = re.compile(r'^(E |F )?(MESAS FRÍAS DE PASTELERÍA|PATISSERIE COLD TABLES|TOURS RÉFRIGÉRÉES PÂTISSERIE)$')


def _linies_capcalera(pg):
    """Línies de títol de la franja d'una pàgina de la tarifa: [(y0, x0, text, x1, y1, base, mida)] en cm (mida en pt), i la y més baixa."""
    # una lletra sola que surt de la franja (y1 > 2,2) és la marca E/F del cos de la pàgina, no de la capçalera (G11 p32 i G8, només amb PyMuPDF 1.27)
    trossos = []      # sense «clip»: tallaria lletres de les capçaleres que comencen abans dels 4 cm; el text del logo de sèrie acaba abans dels 3,6 cm
    for b in pg.get_text('dict')['blocks']:
        for l in b.get('lines', []):
            t = ''.join(x['text'] for x in l['spans']).replace('\u25a1', '').strip()
            x0, y0, x1, y1 = (v * 2.54 / 72 for v in l['bbox'])
            txt = [x for x in l['spans'] if len(x['text'].replace('\u25a1', '').strip()) > 1]
            base = max((x['origin'][1] for x in txt), default=l['bbox'][3]) * 2.54 / 72
            mida = max((x['size'] for x in txt), default=0)
            if t and y0 < 2.05 and x1 > 3.6 and not re.match(r'SERIE\b', t) and not _TITOL_TAPAT.search(t) \
                    and not (len(t) == 1 and y1 > 2.2): trossos.append((y0, x0, t, x1, y1, base, mida))
    linies = []      # el marcador (E/F) pot venir separat del seu text: s'ajunten els trossos de la mateixa alçada
    for tr in sorted(trossos):
        if linies and abs(linies[-1][0] - tr[0]) < .15: linies[-1][1].append(tr[1:])
        else: linies.append((tr[0], [tr[1:]]))
    baix = max((v[3] for _, l in linies for v in l), default=0)
    return [(y0, min(l)[0], ' '.join(v[1] for v in sorted(l)), max(v[2] for v in l), max(v[3] for v in l), max(v[4] for v in l), max(v[5] for v in l))
            for y0, l in linies], baix


def _escala_lletra(pg):
    """Proporció entre l'amplada real de les línies de títol de la franja (Franklin Gothic Book) i la mateixa línia en Helvetica, la lletra
    que fa servir el navegador: la línia D que s'hi afegeix s'escala amb aquesta proporció per veure's igual que E i F."""
    import fitz
    real = helv = 0
    for b in pg.get_text('dict')['blocks']:
        for l in b.get('lines', []):
            for x in l['spans']:
                t = x['text'].strip()
                if x['bbox'][1] < 2.05 * 72 / 2.54 and len(t) > 3 and 'franklin' in x['font'].lower():
                    real += x['bbox'][2] - x['bbox'][0]; helv += fitz.get_text_length(x['text'], 'helv', x['size'])
    return min(1, max(.75, real / helv)) if helv else 1


def _pes_lletra(pg):
    """Gruix de la lletra de les línies E/F de la franja: 700 si són en negreta (G10 p7, G4 p26), si no 500 (la Franklin Gothic Book de la
    tarifa es veu més gruixuda que una Helvetica normal). Alex 18/12: la D ha de tenir el mateix aspecte que E i F. Es mira la línia que porta
    la marca E o F; si no se'n troba cap, la primera línia de text petit de la franja."""
    fr = 2.05 * 72 / 2.54
    linies = [[s for s in l['spans'] if s['text'].strip()] for b in pg.get_text('dict')['blocks'] for l in b.get('lines', []) if l['bbox'][1] < fr]
    gros = lambda x: bool(x['flags'] & 16 or 'bold' in x['font'].lower())
    # (bbox[2]: els títols sense requadre de sèrie comencen més a l'esquerra dels 3,6 cm)
    tit = [x for l in linies for x in l if x['bbox'][2] > 3.6 * 72 / 2.54 and len(x['text'].strip()) > 3 and 'gamekeys' not in x['font'].lower()]
    marques = [(x['bbox'][1] + x['bbox'][3]) / 2 for l in linies for x in l if x['text'].strip()[:2].strip() in ('E', 'F')]
    ef = [x for x in tit if any(x['bbox'][1] < y < x['bbox'][3] for y in marques)] or [x for x in tit if x['size'] < 12]
    return 700 if ef and all(gros(x) for x in ef) else 500


def linia_de_capcalera(ctx, pagina_pdf, pdf_car, refer=False):
    """Línia «D» (alemany) per a la capçalera d'una pàgina de característiques original que només porta E i F (Sergi 30/11: alemany a tots els títols).
    Regla (1/12, G7): la D va amb la mateixa mida de lletra que E i F i, a sota, només si hi cap amb el mateix interlineat; si no, a la dreta
    de la línia més curta; si tampoc, i «refer», torna None: la capçalera E/F es torna a escriure sencera amb la D (refes_capcalera_ef)."""
    if not AMB_DE: return ''
    import fitz
    doc = fitz.open(pdf_car)
    linies, baix = _linies_capcalera(doc[pagina_pdf])
    escala = _escala_lletra(doc[pagina_pdf])
    pes = _pes_lletra(doc[pagina_pdf])
    doc.close()
    lletres = {x[2].split()[0] for x in linies}      # a les pàgines ES+E la D ja va a la pàgina parella (F+D)
    if 'F' not in lletres or 'D' in lletres or any(' D ' in x[2] for x in linies): return ''
    clau_l = 'E' if 'E' in lletres else 'F'          # pàgina que només porta la F: la D es busca pel títol francès
    en, dins = [], False
    for _, _, t, *_ in linies:
        if t.startswith(clau_l + ' '): dins = True; t = t[2:]
        elif t[:2] in ('E ', 'F '): dins = False
        if dins: en.append(t.strip())
    if not en: return ''
    de = titol_de({'en': ' '.join(en)})
    if not de:
        ctx.avisos.append(f'capçalera sense alemany (pàgina de característiques): {" ".join(en)}'); return ''
    ef = [l for l in linies if l[2][:2] in ('E ', 'F ')]
    # La D es veu de la mateixa mida que E i F (1/12, verificador: G7 p6, p19 sortia més gran). La tarifa és en Franklin Gothic Book, que aquí no hi
    # és: el navegador fa servir una lletra més ampla i alta (Helvetica). Es corregeix amb la proporció d'amplades real de les línies E/F.
    mida = round(min(max((l[6] for l in ef), default=0) or 10, 13) * escala, 2)
    k = mida / 10
    ample_de = lambda m: fitz.get_text_length(de, 'helv', m) * 2.54 / 72
    petita = False
    nomes_ef = all(l[2][:2] in ('E ', 'F ') for l in linies)
    y, x = max(linies[-1][0] + .52, baix + .01), next(l[1] for l in linies if l[2].startswith(clau_l + ' ')) + .03
    # La franja acaba als 2 cm i les lletres de la línia D ocupen de y+0,13 a y+0,46: com a màxim y = 1,52 (el text és blanc i, si surt, no es veu)
    if baix - .13 <= CAP_D_MAX: y = min(y, CAP_D_MAX)
    # a sota, amb lletra gran: la base de la D ha d'anar com a mínim una línia (1,15 x la mida) per sota de la base de l'última línia
    if k > 1 and y + .38 * k < linies[-1][5] + mida * 1.15 * 2.54 / 72: y = 9
    if y + .38 * k - .38 > CAP_D_MAX:      # no hi ha franja per a una línia més: la D va a la dreta de la línia E o F més curta, si hi ha lloc
        lin = min(linies[1:] or linies, key=lambda l: l[3])
        y = min(lin[5] - .38 * k, CAP_D_MAX)      # la base, la de la línia del costat
        x = max([lin[3]] + [l[3] for l in linies if min(l[5] - l[6] * .0254, l[0] + .15) < y + .46 * k and l[0] + .4 > y + .13]) + .8      # .0254: alçada de majúscula en cm per punt (la caixa canvia segons la versió de PyMuPDF)
        if 20.6 - x - .68 < ample_de(mida) * .8 and not (refer and nomes_ef) and mida > 8.5 * escala:
            # capçalera amb el títol ES (no es pot tornar a escriure): la D una mica més petita (com 10 pt de la tarifa) en lloc de perdre-la (G3 p4, 1/12)
            mida = round(min(mida, 10 * escala), 2); k = mida / 10
            y = min(lin[5] - .38 * k, CAP_D_MAX)
            petita = True
        if 20.6 - x - .68 < ample_de(mida) * .8:
            if refer and nomes_ef: return None
            ctx.avisos.append(f'capçalera sense alemany: no hi cap la línia D sota «{" ".join(en)}»'); return ''
        if petita: ctx.avisos.append(f'capçalera: la línia D va més petita que E/F perquè no hi cap ({de})')
    ample = min(ample_de(mida), 20.6 - x - .68)
    # Alex 18/12 (G2): la D es veia més prima i baixa que E i F. La lletra va a la mida real de E/F (no a la reduïda) i amb el gruix de la
    # Franklin Gothic Book; l'amplada es fixa a la que tindria en Franklin (textLength), i els títols llargs, a més, es comprimeixen.
    fsz = round(mida / escala, 2)
    ajust = f' textLength="{ample * 37.795:.0f}" lengthAdjust="spacingAndGlyphs"'
    # Gruix mitjà de la Franklin Gothic Book (Alex 18/12): el servidor només té Liberation Sans normal i negreta. El 20/12 es feia amb un
    # contorn (stroke) i Chrome ho desa com a lletra Type3, que alguns visors deixen de pintar en ampliar (Armand 21/12, G2 p10). Ara: la
    # mateixa línia dues vegades, la segona desplaçada 0,015 em: negreta simulada amb lletra normal, que es veu a tot arreu
    # (mesurat al G2 p5: la mateixa tinta que les línies E i F, com el contorn d'abans).
    estil = f"font-family:'Liberation Sans',Arial,sans-serif;font-size:{fsz:g}pt;font-weight:{700 if pes == 700 else 400}"
    txt = lambda dx: f'<text x="{dx:.2f}pt" y="{.38 * k + .1:.2f}cm" fill="#fff" style="{estil}"{ajust}>{E(de)}</text>'
    x -= .04      # el requadre «D» a plom amb els de E i F (el glif de la tarifa comença una mica abans que la seva caixa)
    # 21/12 (mesurat al G2 p5 i p10): el requadre D quedava 0,025 cm a l'esquerra dels de E i F i el text, 0,04 cm a la dreta
    return (f'<div style="position:absolute;left:{x + .025:.2f}cm;top:{y + .38 * k - .38:.2f}cm;color:#fff"><span class="lt lt-w" style="padding:1px 2px">D</span></div>'
            f'<svg style="position:absolute;left:{x + .705:.2f}cm;top:{y - .1:.2f}cm" width="{20.7 - x - .705:.2f}cm" height="{.5 * k + .14:.2f}cm">'
            + txt(0) + (txt(fsz * .015) if pes != 700 else '') + '</svg>')


def refes_capcalera_ef(ctx, pdf_car, pagina_pdf, dst):
    """Pàgina de la tarifa amb títol E + F de lletra gran on la D no hi cap ni a sota ni al costat (G7 p24, p30): es treuen les línies
    E i F del PDF i es tornen a escriure les tres (E, F, D) amb la mateixa lletra, ajustada a la franja (AJUST_TITOL_JS).
    Escriu «dst» (una pàgina) i torna el HTML que va al damunt."""
    import fitz
    d = fitz.open(pdf_car)
    out = fitz.open(); out.insert_pdf(d, from_page=pagina_pdf, to_page=pagina_pdf, links=False, annots=False); d.close()
    pg = out[0]
    linies, _ = _linies_capcalera(pg)
    tit, act = {}, None
    for l in linies:
        if l[2][:2] in ('E ', 'F '): act = {'E': 'en', 'F': 'fr'}[l[2][0]]; tit[act] = l[2][2:].strip()
        elif act: tit[act] += ' ' + l[2].strip()
    tit['de'] = titol_de({'en': tit.get('en') or tit.get('fr')})
    c = 72 / 2.54
    x0 = min(l[1] for l in linies)
    for l in linies:
        pg.add_redact_annot(fitz.Rect(l[1] * c - 1, l[0] * c, l[3] * c + 1, l[4] * c), fill=False)
    pg.apply_redactions(images=fitz.PDF_REDACT_IMAGE_NONE, graphics=fitz.PDF_REDACT_LINE_ART_NONE)
    out.save(dst, garbage=3, deflate=True); out.close()
    h = ''.join(f'<div class="ce-g"><span class="lt lt-w">{l[0].upper()}</span>{E(tit[l])}</div>' for l in ('en', 'fr', 'de') if tit.get(l))
    return f'<div class="cap-ext cap-ef" style="left:{x0:.2f}cm;width:{20.5 - x0:.2f}cm"><div>{h}</div></div>'


_SIMB_DE = None


def clau_simbol(t):
    """Clau d'un nom de la simbologia: els PDF originals perden la lligadura «ti» («automa c», «Sta3c») i en troquen «tt» («BoHles»)."""
    import unicodedata
    t = unicodedata.normalize('NFKC', t or '')
    t = re.sub(r'(?<=[a-z])[HO](?=[a-z])', 'tt', t)
    t = re.sub(r'(?<=[a-z])[368](?=[a-z])', '', t)
    return re.sub(r'tti|ti|tt|[^a-zø0-9]', '', t.lower())


def treu_alemany_simbologia(src, num, dst):
    """Treu les línies «D» de la simbologia publicada (la del G9 és l'única de G2-G16 que en porta). Escriu «dst» i torna True si n'hi havia."""
    import fitz
    with fitz.open(src) as d:
        out = fitz.open(); out.insert_pdf(d, from_page=num, to_page=num, links=False, annots=False)
    pg = out[0]; rs = []
    spans = [s for b in pg.get_text('dict')['blocks'] for l in b.get('lines', []) for s in l['spans'] if s['text'].strip()]
    for m in spans:
        if 'gamekeys' not in m['font'].lower() or m['text'].strip() != 'D': continue
        y = (m['bbox'][1] + m['bbox'][3]) / 2
        rs += [fitz.Rect(s['bbox']) for s in spans if s['bbox'][1] < y < s['bbox'][3] and (s is m or -2 < s['bbox'][0] - m['bbox'][2] < 12)]
    for r in rs: pg.add_redact_annot(r + (0, r.height * .25, 0, -r.height * .25), fill=False)      # prima: que no toqui la línia de sobre
    if rs:
        pg.apply_redactions(images=fitz.PDF_REDACT_IMAGE_NONE, graphics=fitz.PDF_REDACT_LINE_ART_NONE); out.save(dst, garbage=3, deflate=True)
    out.close()
    return bool(rs)


def refes_capcalera_simbologia(src, num, dst):
    """Capçalera de la simbologia original amb E i F i sense D (G2-G16): a sota de la F no hi cap una línia més, i la D quedava a la dreta de
    «SYMBOLS» (Alex 18/12, G2 p16). Es treuen les línies E/F del PDF i es tornen a escriure E, F i D en tres línies més juntes, com la del G1.
    Escriu «dst» (una pàgina) i torna el HTML que va al damunt; None si no cal."""
    if not AMB_DE: return None
    import fitz
    d = fitz.open(src); pg = d[num]
    lin = []
    for b in pg.get_text('dict')['blocks']:
        for l in b.get('lines', []):
            sps = [s for s in l['spans'] if s['text'].strip()]
            if not sps or l['bbox'][3] > PEU_CAP: continue
            if 'gamekeys' in sps[0]['font'].lower() and sps[0]['text'].strip() in ('E', 'F', 'D'):
                lin.append((fitz.Rect(l['bbox']), sps[0]['text'].strip(), ' '.join(s['text'].strip() for s in sps[1:]).strip(), sps[-1]['size']))
    lletres = [x[1] for x in lin]
    if 'D' in lletres or 'E' not in lletres or 'F' not in lletres: d.close(); return None
    en = next(x[2] for x in lin if x[1] == 'E'); fr = next(x[2] for x in lin if x[1] == 'F')
    de = titol_de({'es': 'SIMBOLOGÍA', 'en': en}) or 'SYMBOLOGIE'      # com la del G1
    x0, y_e, mida = min(x[0].x0 for x in lin), min(x[0].y0 for x in lin), min(x[3] for x in lin)
    out = fitz.open(); out.insert_pdf(d, from_page=num, to_page=num, links=False, annots=False); d.close()
    q = out[0]
    for r, *_ in lin: q.add_redact_annot(r + (-1, -.5, 1, .5), fill=False)
    q.apply_redactions(images=fitz.PDF_REDACT_IMAGE_NONE, graphics=fitz.PDF_REDACT_LINE_ART_NONE)
    out.save(dst, garbage=3, deflate=True); out.close()
    y_e = max(y_e - 3.5, 23)      # just sota la ratlla del títol (a 22,4 pt): les tres línies hi caben amb lletra de 9 pt
    pas = min(11.5, (PEU_CAP - 1.5 - y_e) / 3)
    mida = min(mida, pas * .82)
    cm = 2.54 / 72
    h = ''.join(f'<div style="position:absolute;left:{x0 * cm:.3f}cm;top:{(y_e + i * pas) * cm:.3f}cm;height:{pas * cm:.3f}cm;display:flex;align-items:center;white-space:nowrap;'
                f'color:#fff;font:400 {mida:.2f}pt \'Franklin Gothic Book\',\'Libre Franklin\',\'Helvetica Neue\',Helvetica,Arial,sans-serif">'
                f'<span class="lt lt-w" style="font-size:{mida * .62:.2f}pt;margin-right:{mida * .45:.2f}pt">{l}</span>{E(t)}</div>'
                for i, (l, t) in enumerate((('E', en), ('F', fr), ('D', de))))
    return h


def simbologia_alemany(ctx, pdf_src, num):
    """Línies «D» sota cada «F» de la pàgina de simbologia que només porta E i F (com la de G1, que ja les duu)."""
    global _SIMB_DE
    if not AMB_DE: return ''
    import fitz
    if _SIMB_DE is None:
        f = os.path.join(ROOT, 'dades', 'simbologia-de.yaml')
        _SIMB_DE = {clau_simbol(k): v for k, v in ((yaml.safe_load(open(f, encoding='utf8')) or {}) if os.path.exists(f) else {}).items()}
    with fitz.open(pdf_src) as d:
        W = d[num].rect.width
        # icones i requadres (imatges i dibuixos petits): la línia D no els pot trepitjar
        caixes = [fitz.Rect(i['bbox']) for i in d[num].get_image_info()] + [x['rect'] for x in d[num].get_drawings()]
        caixes = [c for c in caixes if 8 < c.width < W * .45 and 18 < c.height < 150 and c.y1 > PEU_CAP]      # 18: ni línies ni restes del peu original
        L = [(fitz.Rect(l['bbox']), ''.join(s['text'] for s in l['spans']).replace('\u25a1', '').strip())
             for b in d[num].get_text('dict')['blocks'] for l in b.get('lines', [])]
    L = [(r, t) for r, t in L if t]
    marca = lambda t: re.match(r'([EFD])(\s+|$)', t)
    if any(marca(t) and t[0] == 'D' and r.y0 > PEU_CAP for r, t in L): return ''
    def text_de(r, t):      # el text d'una línia amb marcador; si el marcador va sol, el text és el tros de la dreta a la mateixa alçada
        resta = t[1:].strip()
        if resta: return resta, r
        for r2, t2 in sorted(L, key=lambda x: x[0].x0):
            if abs(r2.y0 - r.y0) < 3 and r.x1 - 2 <= r2.x0 < r.x1 + 15: return t2, r | r2
        return '', r
    def seguit(r):          # línies de continuació (text massa llarg per a una línia)
        text, caixa = '', fitz.Rect(r)
        for r2, t2 in sorted(L, key=lambda x: x[0].y0):
            if not marca(t2) and caixa.y1 - 3 < r2.y0 < caixa.y1 + 2 and r.x0 + 6 < r2.x0 < r.x0 + 40: text += ' ' + t2; caixa |= r2
        return text, caixa
    with fitz.open(pdf_src) as d:
        SP = [(fitz.Rect(l['bbox']), l['spans']) for b in d[num].get_text('rawdict')['blocks'] for l in b.get('lines', [])]
        def tinta(rr):      # requadre real (tinta) del marcador E/F: el glif és més petit que la seva caixa
            pix = d[num].get_pixmap(matrix=fitz.Matrix(4, 4), clip=rr, colorspace=fitz.csGRAY, alpha=False)
            xs, ys = [], []
            for j in range(pix.height):
                fila = pix.samples[j * pix.stride:j * pix.stride + pix.width]
                for i_, v in enumerate(fila):
                    if v < 140: xs.append(i_); ys.append(j)
            if not xs: return fitz.Rect(rr)
            return fitz.Rect(rr.x0 + min(xs) / 4, rr.y0 + min(ys) / 4, rr.x0 + (max(xs) + 1) / 4, rr.y0 + (max(ys) + 1) / 4)
        estil_f = {}
        for rr, sps in SP:
            if rr.y0 <= PEU_CAP: continue
            cs = [(c, s) for s in sps for c in s['chars'] if c['c'].strip()]      # caràcters visibles (el marcador i el text poden anar en un sol tros)
            if len(cs) < 2 or cs[0][0]['c'] != 'F': continue
            (cm_, sm), (c0, s0) = cs[0], cs[1]
            if c0['bbox'][0] - cm_['bbox'][2] < 1.5: continue      # «F» seguida d'una lletra: no és el marcador
            # requadre del marcador: el glif de SWGamekeys (G2, G10) o una «F» de text dins d'un requadre dibuixat (G3)
            zona_mk = fitz.Rect(cm_['bbox'][0] - 3, sm['bbox'][1] - 2, min(cm_['bbox'][0] + sm['size'] * 1.1, c0['bbox'][0] - 1), sm['bbox'][3] + 2)
            estil_f[(round(rr.x0), round(rr.y0))] = (tinta(zona_mk), c0['bbox'][0], c0['origin'][1], s0['size'], s0['font'].split(',')[0].split('+')[-1])
    out = ''
    for r, t in L:
        if not (marca(t) and t[0] == 'F') or r.y0 <= PEU_CAP: continue
        ang = [(r2, t2) for r2, t2 in L if marca(t2) and t2[0] == 'E' and abs(r2.x0 - r.x0) < 4 and 0 < r.y0 - r2.y0 < 32]
        if not ang: continue
        re_, te = max(ang, key=lambda x: x[0].y0)
        en, caixa_en = text_de(re_, te)
        if re_.y1 < r.y0 - 4: en += seguit(caixa_en)[0]
        _, caixa_fr = text_de(r, t)
        baix = seguit(caixa_fr)[1].y1
        de = _SIMB_DE.get(clau_simbol(en))
        if not de:
            ctx.avisos.append(f'simbologia sense alemany: «{en}»'); continue
        pas, alt = r.y0 - re_.y0 if re_.y1 < r.y0 + 4 else r.height, r.height
        def lliure(x, y):      # fins on es pot escriure cap a la dreta d'una línia que comença a (x, y)
            talls = [r2.x0 - 38 for r2, _ in L if r2.x0 > x + 60 and r2.y0 < y + alt and r2.y1 > y]
            talls += [c.x0 - 3 for c in caixes if c.x0 > x + 20 and c.y0 < y + alt * .8 and c.y1 > y + alt * .25]
            return min(talls + [W - 8])

        def ocupat(x, y, x1):
            zona = fitz.Rect(x, y + alt * .25, x1, y + alt * .85)
            return y + alt * .85 > PEU_LIM + 3 or any(zona.intersects(c) and c.x0 >= x - 2 for c in caixes) or any(zona.intersects(r2) and r2.y0 > y - 2 for r2, _ in L)
        ef = estil_f.get((round(r.x0), round(r.y0)))
        if ef and re_.y1 < r.y0 + 4:
            # Alex 18/12 (G2 p16): la D, una línia més avall amb el mateix pas que E→F, el requadre de la mateixa mida i el text alineat amb el de E i F
            caixa, tx0, base, tsz, font = ef
            if 'calibri' in font.lower(): tsz *= .92      # sense Calibri, la Helvetica es veu més gran
            dy = (baix - caixa_fr.y1) + pas
            zona = fitz.Rect(caixa.x0, caixa.y0 + dy, tx0 + len(de) * tsz * .5, base + dy)
            lloc = base + dy < PEU_LIM + 3 and not any(zona.intersects(c) and c.x0 >= caixa.x0 - 2 for c in caixes) \
                and not any(zona.intersects(r2) and r2.y0 > r.y1 - 1 for r2, _ in L)
            if lloc:
                dreta = lliure(tx0, caixa.y0 + dy)
                ample = dreta - tx0
                ajust = f' textLength="{ample:.1f}" lengthAdjust="spacingAndGlyphs"' if len(de) * tsz * .5 > ample else ''
                cm = 2.54 / 72
                x0, y0 = caixa.x0 - 1, caixa.y0 + dy - 1
                w, h = dreta - x0, base + dy + tsz * .3 - y0
                out += (f'<svg style="position:absolute;left:{x0 * cm:.3f}cm;top:{y0 * cm:.3f}cm;overflow:visible" width="{w:.1f}pt" height="{h:.1f}pt" viewBox="0 0 {w:.1f} {h:.1f}">'
                        f'<rect x="{caixa.x0 - x0 + .3:.2f}" y="{caixa.y0 + dy - y0 + .3:.2f}" width="{caixa.width - .6:.2f}" height="{caixa.height - .6:.2f}" rx=".8" fill="none" stroke="#000" stroke-width=".6"/>'
                        f'<text x="{caixa.x0 - x0 + caixa.width / 2:.2f}" y="{caixa.y1 + dy - y0 - caixa.height * .2:.2f}" text-anchor="middle" fill="#000" '
                        f'style="font:400 {caixa.height * .72:.2f}px \'Helvetica Neue\',Helvetica,Arial,sans-serif">D</text>'
                        f'<text x="{tx0 - x0:.2f}" y="{base + dy - y0:.2f}" fill="#000" style="font:400 {tsz:.2f}px \'{font}\',\'Franklin Gothic Book\',\'Libre Franklin\',\'Helvetica Neue\',Helvetica,Arial,sans-serif"{ajust}>{E(de)}</text></svg>')
                continue
        mida = min(11.5, alt * .9)
        x, y = r.x0, baix - 1
        cal = len(de) * mida * .52 + mida * 1.35
        dreta = lliure(x, y)
        if ocupat(x, y, min(dreta, x + cal)):      # sense lloc a sota (últim símbol de la columna): a la dreta de la línia F
            x, y = caixa_fr.x1 + 6, r.y0
            dreta = lliure(x, y)
            if dreta - x < cal * .7:
                ctx.avisos.append(f'simbologia: no hi cap la línia D de «{en}»'); continue
        ample = max(dreta - x - mida * 1.35, 20)
        ajust = f' textLength="{ample * 4 / 3:.0f}" lengthAdjust="spacingAndGlyphs"' if len(de) * mida * .52 > ample else ''
        cm = 2.54 / 72
        out += (f'<svg style="position:absolute;left:{x * cm:.3f}cm;top:{y * cm:.3f}cm;overflow:visible" width="{(dreta - x) * cm:.2f}cm" height="{alt * cm:.3f}cm">'
                f'<rect x=".4pt" y="{alt * .16:.1f}pt" width="{mida * .9:.1f}pt" height="{mida * .9:.1f}pt" rx="1" fill="none" stroke="#222" stroke-width=".6pt"/>'
                f'<g style="font-family:\'Franklin Gothic Book\',\'Libre Franklin\',sans-serif" fill="#222">'
                f'<text x="{mida * .45 + .4:.1f}pt" y="{alt * .16 + mida * .74:.1f}pt" text-anchor="middle" style="font-size:{mida * .75:.1f}pt">D</text>'
                f'<text x="{mida * 1.35:.1f}pt" y="{alt * .16 + mida * .82:.1f}pt" style="font-size:{mida:.1f}pt"{ajust}>{E(de)}</text></g></svg>')
    return out


# Pàgines que venen d'un PDF extern (diapositiva o tarifa original): el peu nou en tapa la franja de baix (1,45 cm).
PEU_CAP, PEU_LIM, PEU_FI = 56.7, 800.0, 835.0      # punts: fi de la capçalera, límit del contingut sota el peu, fins on es busca contingut


def fi_contingut(pg, tarifa=True):
    """Última fila (punts) amb tinta, mirant la pàgina dibuixada (també fotos fora del full). Les fotos de la tarifa original poden baixar
    fins al costat del peu: per sota de 800 només es descarta la franja central on hi ha el peu original (grup/data, logo i número);
    a les diapositives (tarifa=False), que no porten peu, només el quadret del número."""
    import fitz
    z, y0 = 2, 600
    pix = pg.get_pixmap(matrix=fitz.Matrix(z, z), clip=fitz.Rect(0, y0, pg.rect.width, PEU_FI), colorspace=fitz.csGRAY, alpha=False)
    w, dades = pix.width, pix.samples
    for f in range(pix.height - 1, -1, -1):
        fila = bytearray(dades[f * pix.stride:f * pix.stride + w])
        if (pix.y + f) / z >= PEU_LIM:
            a_, b_ = (105, 325) if tarifa else (282, 314)
            fila[a_ * z:b_ * z] = b'\xff' * ((b_ - a_) * z)
        if min(fila) < 235: return (pix.y + f + 1) / z
    return y0


def encaixa_peu(src, num, dst, lim=PEU_LIM, tarifa=True):
    """Si el contingut de la pàgina `num` de `src` baixa fins sota del peu nou, escriu a `dst` la mateixa pàgina amb el cos
    (sota la capçalera) una mica comprimit en vertical perquè hi càpiga sencer. Torna True si ha calgut."""
    import fitz
    d = fitz.open(src); n = int(num) - 1; pg = d[n]; W, H = pg.rect.width, pg.rect.height
    if not tarifa:
        # el peu que la diapositiva porta de casa (grup, data, logo i número) no és contingut: si el comptés, la pàgina s'encongiria i
        # el peu antic quedaria dalt del nou (G8 p9, 1/12). Es tapa pels seus propis requadres.
        for w in pg.get_text('words'):
            if w[1] >= 808 and w[0] < 330: pg.draw_rect(fitz.Rect(w[0] - 1, w[1] - 1, w[2] + 1, w[3] + 1), color=None, fill=(1, 1, 1), width=0)
        for im in pg.get_image_info():
            b = im['bbox']
            if b[1] >= 808 and b[2] - b[0] < 80 and b[3] - b[1] < 20 and b[0] < 330: pg.draw_rect(fitz.Rect(*b) + (-1, -1, 1, 1), color=None, fill=(1, 1, 1), width=0)
        for dr in pg.get_drawings():
            r = dr['rect']
            if r.y0 >= 800 and r.y1 <= pg.rect.height and r.width <= 100 and r.height <= 40 and r.x0 < 330: pg.draw_rect(r, color=None, fill=(1, 1, 1), width=0)
    fi = fi_contingut(pg, tarifa)
    if fi <= lim: d.close(); return False
    if tarifa:
        # El peu antic (data, logo i quadret del número) cau dins del retall que es comprimeix i en sortiria un filet:
        # es tapa de blanc, deixant intactes les fotos de contingut que hi baixen.
        fotos = [i['bbox'] for i in pg.get_image_info() if i['bbox'][1] < PEU_LIM]
        # peu original (data, grup, logo, número): també es tapa pels seus propis requadres, perquè una foto que baixa fins al peu no el deixi enrere (G8 p9, 1/12)
        for w in pg.get_text('words'):
            if w[1] >= 815 and w[0] < 330: pg.draw_rect(fitz.Rect(w[0] - 1, w[1] - 1, w[2] + 1, w[3] + 1), color=None, fill=(1, 1, 1), width=0)
        for im in pg.get_image_info():
            b = im['bbox']
            if b[1] >= 815 and b[2] - b[0] < 80 and b[3] - b[1] < 20 and b[0] < 330: pg.draw_rect(fitz.Rect(*b) + (-1, -1, 1, 1), color=None, fill=(1, 1, 1), width=0)
        for x0, y0, x1 in ((105, 817, 325), (283, 813.4, 312.5)):
            trossos = [(x0, x1)]
            for f in fotos:
                if f[3] <= y0: continue
                trossos = [t for a, b in trossos for t in ((a, min(b, f[0])), (max(a, f[2]), b)) if t[1] > t[0]]
            for a, b in trossos:
                pg.draw_rect(fitz.Rect(a, y0, b, H), color=None, fill=(1, 1, 1), width=0)
    out = fitz.open(); q = out.new_page(width=W, height=H)
    q.show_pdf_page(fitz.Rect(0, PEU_CAP, W, lim), d, n, clip=fitz.Rect(0, PEU_CAP, W, fi), keep_proportion=False)
    q.show_pdf_page(fitz.Rect(0, 0, W, PEU_CAP + 1), d, n, clip=fitz.Rect(0, 0, W, PEU_CAP + 1))
    q.show_pdf_page(fitz.Rect(0, 0, 110, 72), d, n, clip=fitz.Rect(0, 0, 110, 72))
    out.save(dst, garbage=3, deflate=True); out.close(); d.close()
    return True


def posa_pagines_slides(ctx, pdf):
    """Pàgines dissenyades a Google Slides (slides-pagines.yaml: grup -> {pàgina renderitzada: id de la presentació}).
    El PDF de la diapositiva substitueix aquella pàgina tal qual; el peu (data, número de pàgina, enllaç) el posa el generador
    al damunt, perquè quedi bé encara que la pàgina canviï de lloc. Tots els peus d'un grup es fan en UNA sola execució de Chrome."""
    clau_de = clau_pagines_slides(ctx)
    if os.environ.get('DUMP_CLAUS_SLIDES'):
        print('CLAUS_SLIDES ' + json.dumps({i + 1: c for i, c in enumerate(clau_de) if c}))
    cfg_p = os.path.join(ROOT, 'slides-pagines.yaml')
    brut = {} if (SENSE_SLIDES or not os.path.exists(cfg_p)) else ((yaml.safe_load(open(cfg_p, encoding='utf8')) or {}).get(ctx.grup) or {})
    # La clau d'una diapositiva és «<id de la pàgina d'Odoo>:<k>» (k = 1a, 2a... pàgina d'aquell registre), no el número de pàgina:
    # així afegir o treure productes o pàgines no desquadra el mapa. Les claus numèriques antigues encara es respecten.
    mapa = {}
    for k, sid in brut.items():
        if isinstance(k, str) and ':' in k:
            if k in clau_de: mapa[clau_de.index(k) + 1] = sid
            elif k not in ctx.d.get('claus_amagades', ()): ctx.avisos.append(f'diapositiva {sid} (clau {k}): aquesta pàgina d\'Odoo ja no existeix al catàleg; no es fa servir')
        else: mapa[int(k)] = sid
    if OPC['llegenda'] == 'original':       # simbologia = la pàgina de la tarifa publicada (assets/simbologia-original/gN.pdf, vectorial); el peu el posa el generador al damunt
        orig = os.path.join(ROOT, 'assets', 'simbologia-original', f'g{ctx.grup}.pdf')
        if os.path.exists(orig):
            for i, q in enumerate(ctx.pagines, 1):
                if q['tipus'] == 'simbologia' and i not in mapa: mapa[i] = 'file:' + orig
    for i, q in enumerate(ctx.pagines, 1):
        if q.get('_original'): mapa[i] = 'file:' + q['_original']
    if not mapa: return
    # Pàgines de característiques com a l'original (Sergi 30/11): mentre la diapositiva no s'ha editat des que es va lligar amb la pàgina de la
    # tarifa (dades/caracteristiques-original.yaml, scripts/lliga_caracteristiques.py), surt la pàgina original; si s'edita, surt la diapositiva.
    f_car = os.path.join(ROOT, 'dades', 'caracteristiques-original.yaml')
    carac = (yaml.safe_load(open(f_car, encoding='utf8')) or {}).get(ctx.grup) or {} if os.path.exists(f_car) else {}
    pdf_car = os.path.join(ROOT, 'assets', 'pagines-originals', 'caracteristiques.pdf')
    ctx.originals = set()
    html_p = pdf[:-4] + '.html'
    cap = open(html_p, encoding='utf8').read().split('<body', 1)[0]
    fetes = []; extra = {}
    for pag, sid in sorted(mapa.items(), key=lambda x: -int(x[0])):
        pag = int(pag)
        src = sid[5:] if str(sid).startswith('file:') else baixa_slide(sid, ctx, pag)
        if not src:
            ctx.avisos.append(f'p{pag}: no hi ha el PDF de la diapositiva {sid}; es deixa la pàgina generada'); continue
        rec = pdf + f'.rec{pag}.pdf'      # colors del grup (fred = blau, neutres/campanes = lila); als grups de cocció no fa res
        q = ctx.pagines[pag - 1]
        if q['tipus'] == 'contraportada' and q.get('_original'):        # pàgina sencera, sense peu
            tmp = pdf + '.tmp.pdf'
            r = subprocess.run(['qpdf', '--empty', '--pages'] + ([pdf, f'1-{pag - 1}'] if pag > 1 else []) + [src, '1'] + ([pdf, f'{pag + 1}-z'] if pag < len(ctx.pagines) else []) + ['--', tmp], capture_output=True, text=True)
            if r.returncode in (0, 3): os.replace(tmp, pdf)
            else: ctx.avisos.append(f'p{pag}: no s\'ha pogut posar la contraportada ({r.stderr.strip()[:200]})')
            continue
        num_src, ori = '1', carac.get(str(clau_de[pag - 1]))
        if ori and os.path.exists(pdf_car) and empremta(src) == ori['empremta']:
            src, num_src = pdf_car, str(ori['pagina'] + 1)
            ctx.originals.add(clau_de[pag - 1])
            extra[pag] = linia_de_capcalera(ctx, ori['pagina'], pdf_car, refer=True)
            if extra[pag] is None:
                cap_e = pdf + f'.capef{pag}.pdf'
                extra[pag] = refes_capcalera_ef(ctx, pdf_car, ori['pagina'], cap_e)
                src, num_src = cap_e, '1'
                print(f'p{pag}: capçalera E/F tornada a escriure amb la D (no hi cabia)')
        elif ori:
            print(f'p{pag}: la diapositiva {sid} s\'ha editat des que es va lligar amb l\'original (pàg. {ori["tarifa"]}): surt la diapositiva')
        if num_src == '1' and not src.endswith(f'.capef{pag}.pdf') and recolora_pdf(src, rec, ctx.grup): src = rec
        if clau_de[pag - 1] not in ctx.originals and q['tipus'] == 'informacio_general':        # fotos amb el retall de la tarifa original (la diapositiva porta la foto sencera)
            ret = pdf + f'.ret{pag}.pdf'
            k = retalla_fotos_slide(src, ret, retalls_pagina(ctx, q))
            if k: src = ret; print(f'p{pag}: {k} foto(s) de la diapositiva {sid} amb el retall de la tarifa original')
        if clau_de[pag - 1] not in ctx.originals and q['tipus'] == 'informacio_general' and not str(sid).startswith('file:'):
            net = pdf + f'.net{pag}.pdf'      # vinyetes soltes que queden de l'original (« • ① », G15 p38)
            if ampliacio_text.treu_restes(src, net): src = net; print(f'p{pag}: vinyeta solta treta de la diapositiva {sid}')
            amp = pdf + f'.amp{pag}.pdf'      # text minúscul amb mitja pàgina en blanc (1/12): es torna a compondre amb la lletra més gran que hi càpiga
            k = ampliacio_text.amplia(src, amp)
            if k: src = amp; num_src = '1'; print(f'p{pag}: text de la diapositiva {sid} ampliat de {k[0]:.1f} a {k[1]:.1f} pt')
        if not AMB_DE and q['tipus'] == 'informacio_general':
            nd = pdf + f'.nod{pag}.pdf'
            if ampliacio_text.treu_alemany(src, num_src, nd):
                src, num_src = nd, '1'; extra.pop(pag, None)
                print(f'p{pag}: columna en alemany treta')
        cap_n = pdf + f'.cap{pag}.pdf'
        refet = None
        ctx.avisos[:] = [a for a in ctx.avisos if not a.startswith(f'p{pag}: capçalera sense alemany')]      # eren de la pàgina generada que se substitueix
        if clau_de[pag - 1] not in ctx.originals and not str(sid).startswith('file:'):
            registre = str(clau_de[pag - 1]).split(':')[0]
            refet = refes_capcalera(ctx, q, src, num_src, cap_n, pag, sum(str(c).split(':')[0] == registre for c in clau_de + ctx.d.get('claus_amagades', [])) <= 2)
        if refet is not None: src, num_src, extra[pag] = cap_n, '1', refet
        if q['tipus'] == 'simbologia' and not AMB_DE:
            nd = pdf + f'.nod{pag}.pdf'
            if treu_alemany_simbologia(src, int(num_src) - 1, nd): src, num_src = nd, '1'
        if q['tipus'] == 'simbologia' and pag not in extra:
            cap_s = pdf + f'.caps{pag}.pdf'
            h_s = refes_capcalera_simbologia(src, int(num_src) - 1, cap_s)
            if h_s is not None: src, num_src, extra[pag] = cap_s, '1', h_s
        if pag not in extra: extra[pag] = linia_de_capcalera(ctx, 0, src)      # diapositives i simbologia: també la línia D
        for c, rr in (q.get('_preus_lloc') or {}).items():      # pàgina afegida amb els preus esborrats: s'hi escriuen els d'Odoo
            pv = ctx.d.get('preus_originals', {}).get(c)
            if pv is None: ctx.avisos.append(f'{c}: sense preu a Odoo (p{pag}, en blanc)'); continue
            extra[pag] += ''.join(preu_fons(c, pv, r) for r in rr)
        enc = pdf + f'.enc{pag}.pdf'
        # a la simbologia que només porta E i F cal deixar lloc a baix per a la línia D de l'últim símbol de cada columna
        amb_d = q['tipus'] == 'simbologia' and bool(simbologia_alemany(types.SimpleNamespace(avisos=[]), src, int(num_src) - 1))
        de_tarifa = clau_de[pag - 1] in ctx.originals or str(sid).startswith('file:')
        if encaixa_peu(src, num_src, enc, PEU_LIM - (13 if amb_d else 0), de_tarifa):
            src, num_src = enc, '1'
            import fitz
            with fitz.open(enc) as d_:
                fi = fi_contingut(d_[0], de_tarifa)
            if fi > PEU_LIM + .6: ctx.avisos.append(f'p{pag}: CONTINGUT TALLAT PEL PEU (arriba a {fi:.0f} pt, límit {PEU_LIM:.0f})')
        if q['tipus'] == 'simbologia': extra[pag] += simbologia_alemany(ctx, src, int(num_src) - 1)
        tmp = pdf + '.tmp.pdf'
        parts = ([pdf, f'1-{pag - 1}'] if pag > 1 else []) + [src, num_src] + [pdf, f'{pag + 1}-z']
        r = subprocess.run(['qpdf', '--empty', '--pages'] + parts + ['--', tmp], capture_output=True, text=True)
        if r.returncode not in (0, 3):
            ctx.avisos.append(f'p{pag}: no s\'ha pogut posar la diapositiva ({r.stderr.strip()[:200]})'); continue
        os.replace(tmp, pdf)
        for f_ in (pdf + f'.rec{pag}.pdf', pdf + f'.ret{pag}.pdf', pdf + f'.amp{pag}.pdf', pdf + f'.net{pag}.pdf', pdf + f'.nod{pag}.pdf', cap_n, enc, pdf + f'.capef{pag}.pdf', pdf + f'.caps{pag}.pdf'):
            if os.path.exists(f_): os.remove(f_)
        fetes.append(pag)
    if not fetes: return
    fetes.sort()
    peus = ''.join('<div class="page" style="background:transparent !important;page-break-after:always">'
                   '<div style="position:absolute;left:0;bottom:0;width:21cm;height:1.45cm;background:#fff"></div>'
                   + extra.get(p, '') + peu(ctx, ctx.pagines[p - 1], p) + '</div>' for p in fetes)
    sob_html = pdf[:-4] + '.peus.html'; sob_pdf = pdf[:-4] + '.peus.pdf'
    open(sob_html, 'w', encoding='utf8').write(cap + f'<body class="g{ctx.grup}"><style>html,body{{background:transparent !important}}</style>' + peus + AJUST_TITOL_JS + '</body></html>')
    genera_pdf(sob_html, sob_pdf)
    tmp = pdf + '.tmp.pdf'
    r = subprocess.run(['qpdf', pdf, '--overlay', sob_pdf, '--from=1-' + str(len(fetes)), '--to=' + ','.join(map(str, fetes)), '--', tmp], capture_output=True, text=True)
    if r.returncode in (0, 3): os.replace(tmp, pdf)
    else: ctx.avisos.append(f'no s\'han pogut posar els peus de les diapositives ({r.stderr.strip()[:200]})')
    for f in (sob_html, sob_pdf):
        if os.path.exists(f): os.remove(f)


def treu_text_tapat(pdf):
    """El text que les passes anteriors han deixat tapat o retallat (peus i capçaleres velles) no es veu però surt en cercar o copiar: es treu."""
    tmp = pdf + '.net.pdf'; fets = neteja_text_ocult.neteja(pdf, tmp); os.replace(tmp, pdf)
    if fets: print(f'text tapat tret a {len(fets)} pàgines')


def treu_alemany_portada(pg):
    """Treu de la portada publicada la línia «D KATALOG / PREISLISTE», amb el requadre de la D."""
    import fitz
    for r in pg.search_for('KATALOG / PREISLISTE'):
        m = r.height * .12
        pg.add_redact_annot(fitz.Rect(r.x0 - 24, r.y0 + m, r.x1 + 4, r.y1 + m), fill=False)
    pg.apply_redactions(images=fitz.PDF_REDACT_IMAGE_NONE, graphics=fitz.PDF_REDACT_LINE_ART_REMOVE_IF_COVERED)


def aplica_pegats(ctx, pdf):
    """Trossos de la tarifa original (dades/pegats-original.yaml) enganxats damunt les pàgines del grup: es pinta de blanc el rectangle i s'hi
    posa el mateix rectangle de la pàgina original (vectorial, fitz.show_pdf_page). «sencera» substitueix tota la pàgina (portada) i «segell»
    hi torna a posar el segell de data del catàleg. Es fa al final (després de les diapositives i els peus), perquè cap altra passa no ho desfaci."""
    f = os.path.join(ROOT, 'dades', 'pegats-original.yaml')
    if not os.path.exists(f): return
    cfg = (yaml.safe_load(open(f, encoding='utf8')) or {}).get(ctx.grup) or {}
    if not cfg: return
    import fitz
    clau_de = clau_pagines_slides(ctx)
    CM = 72 / 2.54
    doc = fitz.open(pdf); fets = []; segells = []
    for k, pg_cfg in cfg.items():
        if str(k) == 'portada':      # clau fixa: la portada del grup (la pàgina amb el segell de data), no depèn dels ids d'Odoo
            i = next((j for j, q in enumerate(ctx.pagines) if any(x.get('rol') == 'segell_data' for x in q.get('imatges', []) or [])), None)
            if i is None:
                ctx.avisos.append('pegat portada: el grup no té portada amb segell de data; no es fa servir'); continue
        elif re.fullmatch(r'index\d', str(k)):      # targetes de la pàgina d'índex, mentre els intervals de pàgines que surten d'Odoo siguin els de quan es va lligar
            idx = [j for j, q in enumerate(ctx.pagines) if q['tipus'] == 'index_grup']; i = idx[int(str(k)[5:]) - 1] if len(idx) >= int(str(k)[5:]) else None
            ara = [ctx.enllac_pags(t['enllac_pagines']) for t in ctx.pagines[i]['targetes']] if i is not None else None
            if ara != pg_cfg['pags']: ctx.avisos.append(f'pegat {k}: les pàgines que diu l\'índex han canviat ({ara}); surt el generat'); continue
        elif str(k).startswith('titol:'):     # pàgina de producte (sense registre de pàgina d'Odoo): pel títol ES de la capçalera, la 1a que hi coincideixi
            t_ = U.net(str(k)[6:]).upper()
            i = next((j for j, q in enumerate(ctx.pagines) if U.net(((q.get('capcalera') or {}).get('titol') or {}).get('es') or '').upper() == t_), None)
            if i is None:
                ctx.avisos.append(f'pegat {k}: cap pàgina amb aquest títol; no es fa servir'); continue
            if ctx.pagines[i].get('_fons') is not None: continue      # ja porta la pàgina publicada de fons
        elif str(k) in ctx.d.get('claus_amagades', ()): continue
        elif str(k) not in clau_de:
            ctx.avisos.append(f'pegat {k}: aquesta pàgina d\'Odoo ja no és al catàleg; no es fa servir'); continue
        else: i = clau_de.index(str(k))
        pg = doc[i]
        # una pàgina que ja és l'original porta els seus números: no s'hi tornen a dibuixar les marques
        for m in (pg_cfg.get('marques') or []) if str(k) not in getattr(ctx, 'originals', ()) else []:      # número de referència (cercle vermell): al final d'una frase del text o a la cantonada d'una foto
            if m.get('busca'):
                trobats = pg.search_for(m['busca'])
                if not trobats: ctx.avisos.append(f'pegat {k}: no trobo «{m["busca"]}» per posar-hi el {m["n"]}'); continue
                r_ = trobats[-1]; d_ = r_.height * .95; c_ = fitz.Point(r_.x1 + d_ * .75, (r_.y0 + r_.y1) / 2)
            else:
                d_ = .5 * CM; c_ = fitz.Point(m['foto'][0] * CM + d_ / 2, m['foto'][1] * CM + d_ / 2)
            vm = (.75, .1, .12)
            pg.draw_circle(c_, d_ / 2, color=vm, fill=(1, 1, 1), width=max(.6, d_ / 14), overlay=True)
            pg.insert_textbox(fitz.Rect(c_.x - d_, c_.y - d_ * .42, c_.x + d_, c_.y + d_), str(m['n']), fontsize=d_ * .72, fontname='hebo', color=vm, align=1)
        if pg_cfg.get('marques') and not pg_cfg.get('font'): fets.append(i + 1); continue
        # un pegat només de títol (supleix el de la diapositiva) no va damunt una pàgina original: ja el porta i li taparia la línia D
        rects_ = pg_cfg.get('rects') or []
        if str(k) in getattr(ctx, 'originals', ()) and rects_ and all(r_[0] >= 3.6 and r_[3] <= 1.98 for r_ in rects_): continue
        src_p = os.path.join(ROOT, 'assets', 'pagines-originals', pg_cfg['font'])
        if not os.path.exists(src_p):
            ctx.avisos.append(f'pegat {k}: falta {src_p}'); continue
        # un tros d'una pàgina que baixa fins sota el peu nou s'hi enganxa amb la mateixa compressió vertical que les pàgines senceres (encaixa_peu)
        enc = pdf + '.enc.pdf'; baix = PEU_FI
        # només si algun tros arriba a la part baixa (els pegats de la part de dalt es queden a lloc)
        if not pg_cfg.get('sencera') and not pg_cfg.get('pags') and max([r_[3] for r_ in pg_cfg.get('rects') or []] or [0]) * CM > 760:
            with fitz.open(src_p) as d_: baix = fi_contingut(d_[0])
            if encaixa_peu(src_p, '1', enc): src_p = enc
        def y_encaixada(y):
            if pg_cfg.get('sencera') or pg_cfg.get('pags') or baix <= PEU_LIM or y <= PEU_CAP: return y
            return min(PEU_LIM, PEU_CAP + (y - PEU_CAP) * (PEU_LIM - PEU_CAP) / (baix - PEU_CAP))
        src = fitz.open(src_p)
        if str(k) == 'portada' and not AMB_DE: treu_alemany_portada(src[0])
        if pg_cfg.get('sencera'):
            pg.draw_rect(pg.rect, color=None, fill=(1, 1, 1), overlay=True)
            pg.show_pdf_page(pg.rect, src, 0)
            if pg_cfg.get('segell'): segells.append(i)
        for x0, y0, x1, y1 in pg_cfg.get('rects') or []:
            r = fitz.Rect(x0 * CM, y_encaixada(y0 * CM), x1 * CM, y_encaixada(y1 * CM))
            if not pg_cfg.get('sencera'): r.y1 = min(r.y1, 28.62 * CM if pg_cfg.get('pags') else PEU_LIM)      # mai damunt del peu (els índexs hi baixen fins al mateix lloc que la tarifa)
            if r.is_empty: continue
            pg.draw_rect(r, color=None, fill=(1, 1, 1), overlay=True)
            pg.show_pdf_page(r, src, 0, clip=r)
        for x0, y0, x1, y1 in pg_cfg.get('blancs') or []:      # tapa en blanc un tros que l'original porta i no ha de sortir (p. ex. la seva caixeta de sèrie)
            pg.draw_rect(fitz.Rect(x0 * CM, y0 * CM, x1 * CM, y1 * CM), color=None, fill=(1, 1, 1), overlay=True)
        src.close(); fets.append(i + 1)
        if os.path.exists(enc): os.remove(enc)
    if not fets: doc.close(); return
    tmp = pdf + '.peg.pdf'; doc.save(tmp, garbage=3, deflate=True); doc.close(); os.replace(tmp, pdf)
    print(f'pegats de la tarifa original a les pàgines {fets}')
    for i in segells:       # segell de data del catàleg (no el de l'original) damunt la portada original, amb un disc blanc que tapa el vell
        im = next((x for x in ctx.pagines[i].get('imatges', []) if x.get('rol') == 'segell_data'), None)
        if not im: continue
        pos = im['pos']; a_, m_ = ctx.data.split('/')
        html_p = pdf[:-4] + '.html'
        cap = open(html_p, encoding='utf8').read().split('<body', 1)[0]
        dsc = (f'<div style="position:absolute;left:{pos["x"] + .12}cm;top:{pos["y"] + .12}cm;width:{pos["w"] - .24}cm;height:{pos["h"] - .24}cm;'
               f'border-radius:50%;background:#fff"></div>')
        sob_html = pdf[:-4] + '.seg.html'; sob_pdf = pdf[:-4] + '.seg.pdf'
        open(sob_html, 'w', encoding='utf8').write(cap + f'<body class="g{ctx.grup}"><style>html,body{{background:transparent !important}}</style>'
                                                   '<div class="page portada" style="background:transparent !important">' + dsc + segell_svg(a_, m_, pos) + '</div></body></html>')
        genera_pdf(sob_html, sob_pdf)
        tmp = pdf + '.tmp.pdf'
        r = subprocess.run(['qpdf', pdf, '--overlay', sob_pdf, '--from=1', f'--to={i + 1}', '--', tmp], capture_output=True, text=True)
        if r.returncode in (0, 3): os.replace(tmp, pdf)
        else: ctx.avisos.append(f'no s\'ha pogut posar el segell a la portada ({r.stderr.strip()[:200]})')
        for x in (sob_html, sob_pdf):
            if os.path.exists(x): os.remove(x)


def prepara(a):
    """Retorna (dades, preus, font, avisos_composicio)."""
    import font_odoo as FO
    grup = a.grup
    dades = U.carrega_dades(grup)
    cfg = FO.carrega_config(grup)
    lect = None
    cache = os.path.join(ROOT, 'treball', f'estat_odoo_g{grup}.json')
    if a.estat:
        estat = json.load(open(a.estat, encoding='utf8')); font = f'estat simulat ({a.estat})'
    elif a.cache_estat:
        estat = json.load(open(cache, encoding='utf8')); font = f'Odoo (cache {estat["llegit"]})'
    else:
        from odoo_w import crida_lectura as lect
        extra = [r['codi'] for lst in cfg['repeticions'].values() for r in lst]
        estat = FO.llegeix_estat(cfg['grup']['codi_odoo'], lect, extra); font = 'Odoo Staging en viu (lectura)'
        import pagines_odoo as PG
        estat['pagines'] = PG.llegeix_pagines(lect, cfg['grup']['codi_odoo'])                 # pàgines genèriques d'Odoo (x_cataleg_pagina), amb les imatges baixades
        estat['n_fotos_odoo'] = PG.imatges_catalog_productes(lect, estat['productes'])         # fotos de catàleg (x_cataleg_imatge) dels productes
        pw = [p['write_date'] for p in estat['pagines'] if p.get('write_date')] + [i['write_date'] for p in estat['pagines'] for i in p['imatges'] if i.get('write_date')]
        if pw: estat['data_edicio_auto'] = max([estat.get('data_edicio_auto') or ''] + [w[:7].replace('-', '/') for w in pw])
        cod_ = codis_originals(grup)       # preus de les pàgines originals afegides (dades/pagines-afegides.yaml): productes que no són al catàleg d'Odoo
        estat['preus_originals'] = {r['default_code']: r['list_price'] for r in lect('product.template', 'search_read', domain=[['default_code', 'in', cod_]], fields=['default_code', 'list_price'])} if cod_ else {}
        json.dump(estat, open(cache, 'w', encoding='utf8'), indent=1, ensure_ascii=False)
    if not estat['productes'] or not estat['families']:
        return None, None, font, [], estat
    d2, preus, avisos = FO.compon(dades, estat, cfg, grup, lect if not (a.estat or a.cache_estat) else None, a.pagines)
    preus = dict(estat.get('preus_originals') or {}, **preus)      # també els articles que surten sense estar marcats per al catàleg
    d2['pagines'] = aplica_fons(d2['pagines'], grup, avisos, preus)
    d2['pagines'] = afegeix_originals(d2['pagines'], grup, estat.get('preus_originals') or {}, avisos)
    font_pag = U.carrega_dades(grup)['pagines']
    d2['pagines'], d2['claus_amagades'] = amaga_sense_producte(d2['pagines'], font_pag, grup, {p['default_code'] for p in estat['productes']}, avisos)
    barra_accessoris(d2['pagines'], font_pag)
    data, origen = a.data, 'forçada (--data)'
    if not data and estat.get('data_edicio_auto'): data, origen = estat['data_edicio_auto'], "última modificació de les dades del grup a Odoo"
    if not data: data, origen = dades['grup']['data_edicio'], f'la del .pub (gN.yaml): {"estat sense write_date" if (a.estat or a.cache_estat) else "Odoo no en dóna"}'
    d2['grup'] = dict(d2['grup'], data_edicio=data)
    d2['preus_originals'] = estat.get('preus_originals') or {}
    font += f' | data d\'edició {data} ({origen})'
    for o in a.preu:
        k, v = o.split('='); preus[k] = float(v.replace(',', '.')); font += f' + simulat {k}={v}'
    for o in a.sense:       # simula desmarcar un producte (en memòria)
        pass
    return d2, preus, font, avisos, estat


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--grup', type=int, required=True, help='número de grup (G01..G16); cal dades/gN-config.yaml (scripts/genera_config.py) i el grup carregat a Odoo')
    ap.add_argument('--data', default=None, metavar='AAAA/MM', help="força la data d'edició (peus i segell de portada)")
    ap.add_argument('--sortida', default=None, help='ruta sense extensió (defecte: sortida/gN)')
    ap.add_argument('--estat', default=None, help="JSON amb un estat d'Odoo (simulació en memòria, no llegeix Odoo)")
    ap.add_argument('--cache-estat', action='store_true', help="usa l'última lectura d'Odoo (treball/estat_odoo_gN.json)")
    ap.add_argument('--preu', action='append', default=[], help='CODI=VALOR (simula un canvi de preu a Odoo, en memòria)')
    ap.add_argument('--sense', action='append', default=[], help=argparse.SUPPRESS)
    ap.add_argument('--capcalera', choices=['text', 'icona'], default='text',
                    help="text (defecte): nom de la columna + icona estàndard petita opcional; icona: mode antic (només la icona d'Odoo)")
    ap.add_argument('--idioma', choices=['es', 'en', 'fr'], default='es', help='idioma del nom a les capçaleres de columna (defecte es)')
    ap.add_argument('--pagines', choices=['odoo', 'yaml'], default='odoo',
                    help="odoo (defecte): pàgines genèriques i fotos de producte d'Odoo si n'hi ha per al grup; yaml: les de dades/gN.yaml (comportament antic)")
    ap.add_argument('--llegenda', choices=['original', 'auto', 'fixa'], default='original',
                    help='original (defecte): la pàgina de simbologia de la tarifa publicada (assets/simbologia-original/gN.pdf; si no hi és, cau a auto); auto: generada de les columnes del grup; fixa: la de gN.yaml')
    ap.add_argument('--caixes-ull', action='store_true', help="torna les caixes amb l'ull i la foto sota la foto del producte (retirades per defecte)")
    ap.add_argument('--icones-etiqueta-foto', action='store_true', help="torna les fotos petites al costat dels codis (retirades per defecte)")
    ap.add_argument('--capcalera-nom', action='store_true', help='torna el nom petit sota el símbol a les capçaleres de taula (retirat per defecte)')
    ap.add_argument('--sense-slides', action='store_true', help='no posa les diapositives de Google Slides (slides-pagines.yaml): genera la pàgina objectiu del codi')
    ap.add_argument('--sense-fons', action='store_true', help='no posa de fons la pàgina publicada (dades/fons-original.yaml): totes les pàgines de producte generades')
    a = ap.parse_args(argv)
    global SENSE_SLIDES, SENSE_FONS
    SENSE_SLIDES = a.sense_slides; SENSE_FONS = a.sense_fons
    OPC.update(capcalera=a.capcalera, idioma=a.idioma, llegenda=a.llegenda, caixes_ull=a.caixes_ull,
               icones_etiqueta_foto=a.icones_etiqueta_foto, capcalera_simbol=not a.capcalera_nom)
    sortida = a.sortida or os.path.join(ROOT, 'sortida', f'g{a.grup}')
    if a.data and not re.fullmatch(r'\d{4}/(0[1-9]|1[0-2])', a.data): raise SystemExit('--data ha de ser AAAA/MM (p. ex. 2026/10)')
    dades, preus, font, avisos, estat = prepara(a)
    if dades is None:
        print(f"Grup {a.grup} | {font}\nNo hi ha cap producte marcat al catàleg (x_cataleg) a Odoo per al grup G{a.grup:02d}: no es genera cap PDF.\n"
              f"  Per carregar-lo: python3 scripts/genera_config.py --grup {a.grup}; python3 scripts/carrega_grup.py --grup {a.grup} (dry-run) i després --aplica.")
        return None
    global AMB_DE
    AMB_DE = a.grup == 1
    if not AMB_DE: dades = sense_de(dades)
    ctx = renderitza(dades, preus, sortida)
    print(f'Grup {a.grup} | {font}\nHTML: {sortida}.html\nPDF:  {sortida}.pdf')
    for av in sorted(set(avisos + ctx.avisos)): print('AVIS:', av)
    return ctx


if __name__ == '__main__':
    main()
