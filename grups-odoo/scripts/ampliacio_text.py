"""Diapositives de característiques amb el text minúscul (ES+EN+FR en columnes estretes i mitja pàgina en blanc, 1/12).

Regla general: el text del cos d'una diapositiva (no lligada a la pàgina original) es torna a compondre amb la lletra més gran que hi càpiga
sense tocar les fotos, com fa la tarifa original (lletra ~9-10 pt). Les fotos i els quadrets numerats no es toquen.
Es fa servir des de renderitza.posa_pagines_slides."""
import re
import fitz

LLETRA_MAX = 10.0       # pt: com la tarifa original
LLETRA_MIN = 5.0
LLINDAR = 9.6           # només es refà si la lletra del cos és més petita que això
TOP_CAP = 58.0          # vora baixa de la capçalera (pt)
MARGE_X = 28.0


def _blocs(pg):
    """(blocs de text del cos, blocs d'etiqueta/marcador, ymax de la zona de text, nº de caràcters)"""
    cos, marc = [], []
    fotos = [i['bbox'] for i in pg.get_image_info() if i['bbox'][1] > TOP_CAP + 40]
    for b in pg.get_text('dict')['blocks']:
        if b['type'] != 0: continue
        t = ''.join(s['text'] for l in b['lines'] for s in l['spans']).strip()
        if not t: continue
        x0, y0, x1, y1 = b['bbox']
        if y1 <= TOP_CAP + 1: continue                      # capçalera: no es toca
        if re.fullmatch(r'[EFD]', t) or re.fullmatch(r'\d{1,2}', t): marc.append(b)
        else: cos.append(b)
    return cos, marc, fotos


def mida_cos(pg):
    cos, _, _ = _blocs(pg)
    mides = sorted(s['size'] for b in cos for l in b['lines'] for s in l['spans'] for _ in s['text'])
    return mides[len(mides) // 2] if mides else 99


def _t(b):
    return ''.join(s_['text'] for l in b['lines'] for s_ in l['spans']).strip()


def _html_bloc(b):
    """Un bloc = un paràgraf (vinyeta o títol); les línies s'uneixen, respectant negreta i color."""
    peces = []
    for l in b['lines']:
        ultim = ''
        for s in l['spans']:
            tx = s['text']
            if not tx: continue
            ultim = tx
            e = tx.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
            st = []
            if s['flags'] & 16 or 'Bold' in s['font']: e = f'<b>{e}</b>'
            if s['color'] != 0: st.append('color:#%06x' % s['color'])
            if st: e = f'<span style="{";".join(st)}">{e}</span>'
            peces.append(e)
        if not ultim.rstrip().endswith('-') and not ultim.endswith(' '): peces.append(' ')
    h = ''.join(peces).strip()
    if re.fullmatch(r'[EFD]', _t(b)): return f'<span style="background-color:#000;color:#fff;padding:0 2.5pt;font-weight:bold">{_t(b)}</span>', False, False
    if re.fullmatch(r'•\s*(E|F|D|EN|FR|DE)', _t(b)):
        m = _t(b).replace('•', '').strip()[0]
        return f'<span style="background-color:#000;color:#fff;padding:0 2.5pt;font-weight:bold">{m}</span>', False, False
    primera = ''.join(s['text'] for s in b['lines'][0]['spans']).lstrip()
    amb_vinyeta = primera.startswith('•')
    titol = all((s['flags'] & 16 or 'Bold' in s['font']) for l in b['lines'] for s in l['spans'] if s['text'].strip())
    return h, amb_vinyeta, titol


def _negreta(b):
    return all((s['flags'] & 16 or 'Bold' in s['font']) for l in b['lines'] for s in l['spans'] if s['text'].strip())


def fusiona(cos):
    """Una vinyeta curta que no acaba la frase («• BAINS-», «• CHARIOT POUR MACHINES D'») i el títol en negreta que la continua just a sota
    són un sol paràgraf: s'ajunten (si no, la vinyeta queda sola i el títol penja). Torna una llista nova de blocs."""
    ordre = sorted(cos, key=lambda b: (round(b['bbox'][0] / 14), b['bbox'][1]))
    out, i = [], 0
    while i < len(ordre):
        a = ordre[i]; ta = _t(a)
        if i + 1 < len(ordre):
            b = ordre[i + 1]
            if (ta.startswith('•') and len(ta) < 60 and not re.search(r'[.:;)!?]$', ta) and not re.fullmatch(r'•\s*[EFD]\w?', ta)
                    and abs(a['bbox'][0] - b['bbox'][0]) <= 14 and -2 <= b['bbox'][1] - a['bbox'][3] < 16 and ta == ta.upper()
                    and _negreta(b) and not _t(b).startswith('•') and not re.fullmatch(r'[EFD]', _t(b))):
                x0, y0, x1, y1 = a['bbox']; X0, Y0, X1, Y1 = b['bbox']
                out.append({'lines': a['lines'] + b['lines'], 'bbox': (min(x0, X0), y0, max(x1, X1), Y1), 'type': 0, '_fus': True})
                i += 2; continue
        out.append(a); i += 1
    return out


def _columnes(cos, marc, W):
    """Agrupa els blocs en columnes per x0 (els blocs d'una columna comparteixen vora esquerra)."""
    xs = sorted({round(b['bbox'][0]) for b in cos})
    cl = []
    for x in xs:
        if cl and x - cl[-1][-1] <= 12: cl[-1].append(x)
        else: cl.append([x])
    ini = [min(c) for c in cl]
    cols = []
    for i, x in enumerate(ini):
        fi = ini[i + 1] if i + 1 < len(ini) else None
        bl = [b for b in cos if x - 1 <= b['bbox'][0] < (fi - 1 if fi else 1e9) and round(b['bbox'][0]) <= (cl[i][-1] + 1)]
        if bl: cols.append((x, bl))
    return cols


def _html_col(blocs, f):
    out = []
    for b in sorted(blocs, key=lambda b: b['bbox'][1]):
        h, vin, tit = _html_bloc(b)
        if re.fullmatch(r'[EFD]|•\s*(E|F|D|EN|FR|DE)', _t(b)): out.append(f'<p class="t">{h}</p>')
        elif tit and not vin: out.append(f'<p class="t">{h}</p>')
        else: out.append(f'<p class="v">{h}</p>')
    return ''.join(out)


def _css(f):
    return (f'*{{font-family:sans-serif;font-size:{f:.2f}pt;line-height:1.12;color:#000}} p{{margin:0 0 {f * .22:.2f}pt 0;text-align:left}}'
            f'p.v{{padding-left:{f * .55:.2f}pt;text-indent:-{f * .55:.2f}pt}} p.t{{margin-top:{f * .45:.2f}pt;margin-bottom:{f * .18:.2f}pt}}')


def _cap(rect, html, f):
    d = fitz.open(); p = d.new_page(width=800, height=1200)
    r = p.insert_htmlbox(rect, html, css=_css(f), scale_low=1)
    d.close()
    return r[0] >= 0


ALEMANY = re.compile(r'\b(und|der|die|das|mit|für|ist|auf|ein|eine|werden|aus)\b|ß', re.I)


def treu_alemany(src, num, dst):
    """Pàgines de característiques amb una columna en alemany (G9, Sergi 22/12: alemany només al G1). Treu la columna i la línia D de
    la capçalera. El text que queda no es torna a compondre (les lligadures «ti», «tt» es perdrien). Torna True si ha escrit dst."""
    d = fitz.open(src); n = int(num) - 1
    d.select([n]); pg = d[0]
    cos, marc, _ = _blocs(pg)
    cols = _columnes(cos, marc, pg.rect.width)
    de = [x for x, bl in cols if len(ALEMANY.findall(' '.join(_t(b) for b in bl))) >= 8]
    if not de: d.close(); return False
    x_de = min(de) - 12
    for b in cos + marc:
        x0, y0, x1, y1 = b['bbox']
        if x0 >= x_de and y0 > TOP_CAP and y1 < 795 and not re.fullmatch(r'\d{1,2}', _t(b)): pg.add_redact_annot(fitz.Rect(b['bbox']) + (-1, -1, 1, 1), fill=False)
    for dr in pg.get_drawings():          # quadret de la D
        r = dr['rect']
        if r.x0 >= x_de and TOP_CAP <= r.y0 < TOP_CAP + 60 and 3 < r.width <= 20 and r.height <= 20:
            pg.add_redact_annot(r + (-0.6, -0.6, 0.6, 0.6), fill=False)
    for w in pg.get_text('words'):        # línia «D ...» de la capçalera
        if w[4] == 'D' and w[3] <= TOP_CAP + 2:
            y = (w[1] + w[3]) / 2
            linia = fitz.Rect(w[0] - 5, y - 8, pg.rect.width - 10, y + 8)
            pg.add_redact_annot(fitz.Rect(w[0], w[1] + 1, max(v[2] for v in pg.get_text('words') if linia.y0 < (v[1] + v[3]) / 2 < linia.y1), w[3] - 1), fill=False)
            for dr in pg.get_drawings():
                r = dr['rect']
                if r.intersects(linia) and r.width <= 20 and r.height <= 20: pg.add_redact_annot(r + (-0.6, -0.6, 0.6, 0.6), fill=False)
    pg.apply_redactions(images=fitz.PDF_REDACT_IMAGE_NONE, graphics=fitz.PDF_REDACT_LINE_ART_REMOVE_IF_COVERED, text=fitz.PDF_REDACT_TEXT_REMOVE)
    d.save(dst, garbage=3, deflate=True); d.close()
    return True


def amplia(src, dst, llindar=LLINDAR):
    """Escriu a dst la diapositiva src amb el text més gran. Torna (mida_abans, mida_després) o None si no cal / no es pot."""
    d = fitz.open(src); pg = d[0]; W, H = pg.rect.width, pg.rect.height
    cos, marc, fotos = _blocs(pg)
    if len(cos) < 3: d.close(); return None
    abans = mida_cos(pg)
    # pàgines amb caixes o taules dibuixades (G8 p9): el text va a dins de les caixes, no es recomposa
    for dr in pg.get_drawings():
        r = dr['rect']
        if r.y0 > TOP_CAP + 5 and 180 < r.width < W - 10 and 50 < r.height < H - 150 and dr.get('color') is not None:
            d.close(); return None
    if abans >= llindar: d.close(); return None
    cols = _columnes(cos, marc, W)
    # obstacles: fotos i etiquetes numerades (poden ser a dalt o a baix); la zona de text és l'interval lliure que conté el cos
    obs_all = [tuple(i['bbox']) + (0,) for i in pg.get_image_info() if i['bbox'][1] > TOP_CAP + 5]
    for b in marc:
        t = _t(b)
        if re.fullmatch(r'\d{1,2}', t): obs_all.append(tuple(b['bbox']) + (1,))
    # fotos a un costat del text (p. ex. columna de fotos a la dreta, G13 p40): no tallen la zona en vertical, només limiten l'amplada
    bx0, bx1 = min(b['bbox'][0] for b in cos), max(b['bbox'][2] for b in cos)
    by0, by1 = min(b['bbox'][1] for b in cos), max(b['bbox'][3] for b in cos)
    ample_dreta = W - MARGE_X
    obs = []
    for (x0, y0, x1, y1, et) in obs_all:
        sobre = min(y1, by1) - max(y0, by0)
        if et and sobre > 0:
            if x0 >= bx1 - 12: ample_dreta = min(ample_dreta, x0 - 8)
            continue
        if sobre > .4 * (y1 - y0) and sobre > 30 and x0 >= bx1 - 12: ample_dreta = min(ample_dreta, x0 - 8)
        elif sobre > .4 * (y1 - y0) and sobre > 30 and x1 <= bx0 + 12: pass
        else: obs.append((y0, y1))
    obs.sort()
    forats, cur = [], TOP_CAP
    for y0, y1 in obs:
        if y0 > cur: forats.append((cur, y0))
        cur = max(cur, y1)
    forats.append((cur, H))
    mig = sorted((b['bbox'][1] + b['bbox'][3]) / 2 for b in cos)[len(cos) // 2]
    top, base = max(forats, key=lambda f: (f[0] <= mig <= f[1], f[1] - f[0]))
    fin_gap = base
    base = min(base, H - 46) - 2        # el peu nou comença a ~800 pt
    redact_fi = fin_gap
    top = max(top + 1, TOP_CAP + 14)
    # només es recomposa el que cau dins la zona; el que queda fora no es toca (així no es duplica cap línia)
    cos = [b for b in cos if top - 14 <= (b['bbox'][1] + b['bbox'][3]) / 2 <= fin_gap]
    if len(cos) < 3: d.close(); return None
    gap = 14
    dins = [b for b in marc if re.fullmatch(r'[EFD]', _t(b)) and TOP_CAP - 3 <= b['bbox'][1] <= fin_gap]
    cos = cos + dins
    orig_cos = list(cos)
    cos = fusiona(cos)
    cols = _columnes(cos, marc, W)
    rects, htmls = [], []
    for i, (x, bl) in enumerate(cols):
        x1 = (cols[i + 1][0] - gap) if i + 1 < len(cols) else ample_dreta
        rects.append(fitz.Rect(x, top, x1, base)); htmls.append(_html_col(bl, 1))
    f = LLETRA_MAX
    while f >= LLETRA_MIN and not all(_cap(r, h, f) for r, h in zip(rects, htmls)): f -= .25
    if f < LLETRA_MIN or f < abans + .8: d.close(); return None
    for dr in pg.get_drawings():          # quadrets de les lletres d'idioma, també els que no coincideixen amb el bloc de text
        r = dr['rect']
        if TOP_CAP - 3 <= r.y0 and r.y1 <= fin_gap and r.width <= 20 and r.height <= 20 and r.width > 3:
            pg.add_redact_annot(r + (-0.6, -0.6, 0.6, 0.6), fill=False)
    for b in orig_cos: pg.add_redact_annot(fitz.Rect(b['bbox']) + (-1, -1, 1, 1), fill=False)
    pg.apply_redactions(images=fitz.PDF_REDACT_IMAGE_NONE, graphics=fitz.PDF_REDACT_LINE_ART_REMOVE_IF_COVERED, text=fitz.PDF_REDACT_TEXT_REMOVE)
    for r, h in zip(rects, htmls):
        pg.insert_htmlbox(r, h, css=_css(f), scale_low=1)
    d.save(dst, garbage=3, deflate=True); d.close()
    return abans, f


def treu_restes(src, dst):
    """Treu d'una diapositiva de característiques les vinyetes soltes (« • ① » o « • » sense text) que queden de l'original, i els requadrets
    d'idioma buits (sense lletra a dins) del cos. Torna True si ha canviat alguna cosa."""
    d = fitz.open(src); pg = d[0]
    cos, marc, _ = _blocs(pg)
    n = 0
    for b in cos:
        if re.fullmatch(r'[•\s①-⑳Ⓐ-ⓩ□▪●]*', _t(b)):
            pg.add_redact_annot(fitz.Rect(b['bbox']) + (-1, -1, 1, 1), fill=False); n += 1
    if not n: d.close(); return False
    pg.apply_redactions(images=fitz.PDF_REDACT_IMAGE_NONE, graphics=fitz.PDF_REDACT_LINE_ART_NONE, text=fitz.PDF_REDACT_TEXT_REMOVE)
    d.save(dst, garbage=3, deflate=True); d.close()
    return True
