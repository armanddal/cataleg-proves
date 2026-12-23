#!/usr/bin/env python3
"""Treu del PDF el text que no es veu (peus, capçaleres i taules velles que han quedat tapats o retallats a les pàgines
que venen d'una diapositiva o de la tarifa publicada): no es veu, però surt doblat en cercar o copiar.

Només s'esborren operadors que escriuen text, mai imatges ni dibuixos, i només si la pàgina dibuixada queda exactament igual
sense ells. Només mira les pàgines amb contingut incrustat (form XObjects), que són les que poden portar text tapat.

Ús: python3 scripts/neteja_text_ocult.py entrada.pdf sortida.pdf
"""
import collections, re, sys
import pymupdf

ZOOM = 150 / 72
ESPAIS = {32, 160, 9}
# cadenes, hexadecimals, diccionaris, comentaris i imatges en línia se salten sencers; la resta són noms, números i operadors
TOKEN = re.compile(rb'(?P<str>\()|(?P<dic><<|>>)|(?P<hex><[^<>]*>)|(?P<com>%[^\r\n]*)|(?P<arr>[\[\]])|(?P<img>(?<![^\s])BI\s.*?\sEI(?!\S))'
                   rb'|(?P<mot>/?[^\s()<>\[\]{}/%]+|/)', re.S)


def fi_cadena(s, i):
    n = 1; i += 1
    while i < len(s) and n:
        if s[i] == 92: i += 1
        elif s[i] == 40: n += 1
        elif s[i] == 41: n -= 1
        i += 1
    return i


def unitats_text(s):
    """[[(inici, fi, substitut), ...]]: els operadors que escriuen text (Tj, TJ, ', "), agrupats quan l'un continua on acaba l'altre
    (sense recol·locar el cursor entremig): treure'n només un mouria el següent."""
    i, operands, dins, out, nou = 0, [], 0, [], True
    while (m := TOKEN.search(s, i)):
        k, a, b = m.lastgroup, m.start(), m.end()
        if k == 'str': b = fi_cadena(s, a)
        i = b
        if k == 'com': continue
        t = s[a:b]
        if k == 'arr':
            if t == b'[':
                if not dins: operands.append([a, b])
                dins += 1
            else:
                dins -= 1
                if operands: operands[-1][1] = b
            continue
        if dins: continue
        if k == 'mot' and t[:1] != b'/' and not re.fullmatch(rb'[-+]?[\d.]+|true|false|null', t):
            op = None
            if t in (b'BT', b'Td', b'TD', b'Tm', b'T*'): nou = True
            elif operands and t in (b'Tj', b'TJ'): op = (operands[-1][0], b, b'')
            elif operands and t == b"'": op = (operands[-1][0], b, b'T*'); nou = True
            elif len(operands) >= 3 and t == b'"':
                aw, ac = (s[x:y] for x, y in operands[-3:-1])
                op = (operands[-3][0], b, aw + b' Tw ' + ac + b' Tc T*'); nou = True
            if op:
                if nou: out.append([])
                out[-1].append(op); nou = False
            operands = []
        else: operands.append([a, b])
    return out


def sense(s, unitats):
    for a, b, nou in sorted((op for u in unitats for op in u), reverse=True): s = s[:a] + b' ' + nou + b' ' + s[b:]
    return s


def pixels(pg, clip=None):
    return pg.get_pixmap(matrix=pymupdf.Matrix(ZOOM, ZOOM), clip=clip, alpha=False).samples


def llocs(doc, i, x, s, unitats):
    """On escriu cada unitat: es pinta cada una d'un color que la numera (còpia de treball) i es llegeix la pàgina. {unitat: (rect, hi ha lletres)}"""
    r = s
    for k in range(len(unitats) - 1, -1, -1):
        c = b' %.6f %.6f %.6f ' % ((k + 1) // 250 / 255, (k + 1) % 250 / 255, 7 / 255)
        a = unitats[k][0][0]; r = r[:a] + c + b'rg' + c + b'RG ' + r[a:]
    doc.update_stream(x, r)
    out = {}
    for sp in doc[i].get_texttrace():
        col = [round(v * 255) for v in sp['color'] or ()]
        if len(col) != 3 or col[2] != 7: continue
        k = col[0] * 250 + col[1] - 1
        rect, lletra = out.get(k, (pymupdf.Rect(), False))
        for ch in sp['chars']: rect |= pymupdf.Rect(ch[3]); lletra |= ch[0] not in ESPAIS
        out[k] = (rect, lletra)
    doc.update_stream(x, s)
    return out


def neteja_pagina(doc, i, streams):
    """Esborra el text invisible dels `streams` de la pàgina i. Torna el nombre de lletres tretes."""
    originals = {x: doc.xref_stream(x) for x in streams}
    abans_tot = pixels(doc[i]); trets = 0
    abans_n = sum(len(sp['chars']) for sp in doc[i].get_texttrace())
    for x in streams:
        s = doc.xref_stream(x); unitats = unitats_text(s)
        if not unitats: continue
        on = llocs(doc, i, x, s, unitats); fets = []
        for k, (rect, lletra) in sorted(on.items()):
            if not lletra: continue
            u = unitats[k]; r = (rect + (-6, -6, 6, 6)) & doc[i].rect
            if not r.is_empty:      # si és fora del full no es veu segur
                actual = pixels(doc[i], r)
                doc.update_stream(x, sense(s, fets + [u]))
                if pixels(doc[i], r) != actual: doc.update_stream(x, sense(s, fets)); continue
            fets.append(u); doc.update_stream(x, sense(s, fets))
        trets += len(fets)
    if not trets: return 0
    if pixels(doc[i]) != abans_tot:      # xarxa de seguretat: si la pàgina sencera canvia gens, es deixa com era
        for x, s in originals.items(): doc.update_stream(x, s)
        print(f'  p{i + 1}: no es pot netejar sense canviar la pàgina; es deixa com era')
        return 0
    return abans_n - sum(len(sp['chars']) for sp in doc[i].get_texttrace())


def neteja(entrada, sortida):
    doc = pymupdf.open(entrada)
    usos = collections.defaultdict(set)      # un contingut compartit entre pàgines no es toca
    per_pagina = []
    for i, pg in enumerate(doc):
        forms = [x[0] for x in pg.get_xobjects()]
        xs = list(dict.fromkeys(forms + pg.get_contents())) if forms else []
        per_pagina.append(xs)
        for x in xs: usos[x].add(i)
    fets = {}
    for i, xs in enumerate(per_pagina):
        n = neteja_pagina(doc, i, [x for x in xs if len(usos[x]) == 1]) if xs else 0
        if n: fets[i + 1] = n
    doc.save(sortida, garbage=3, deflate=True); doc.close()
    return fets


if __name__ == '__main__':
    f = neteja(sys.argv[1], sys.argv[2])
    print(f'text invisible tret a {len(f)} pàgines ({sum(f.values())} caràcters): {list(f)}')
