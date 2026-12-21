import pymupdf as fitz, sys
src, out = sys.argv[1], sys.argv[2]
S = fitz.open(src); d = fitz.open(src)
NOU = '650x350'
for p in (17, 18):
    chars = []
    for b in S[p].get_text('rawdict')['blocks']:
        for l in b.get('lines', []):
            for s in l['spans']:
                if 'FranklinGothicBook' in s['font']:
                    for c in s['chars']: chars.append((c, s['size'], s['chars']))
    def glif(ch, sz):      # el glif ch de mida més propera a sz que no formi part d'un «660x440»
        cands = [(abs(z - sz), c, z) for c, z, _ in chars if c['c'] == ch]
        return min(cands, key=lambda x: x[0])[1:] if cands else None
    feines = []
    for b in S[p].get_text('rawdict')['blocks']:
        for l in b.get('lines', []):
            for s in l['spans']:
                cs = s['chars']; t = ''.join(c['c'] for c in cs)
                i = t.find('660x440')
                while i >= 0:
                    feines.append((fitz.Rect(cs[i]['bbox']) | fitz.Rect(cs[i + 6]['bbox']), cs[i]['origin'], s['size']))
                    i = t.find('660x440', i + 1)
    pg = d[p]
    for r, o, sz in feines: pg.add_redact_annot(r, fill=(1, 1, 1))
    pg.apply_redactions(images=fitz.PDF_REDACT_IMAGE_NONE, graphics=fitz.PDF_REDACT_LINE_ART_NONE)
    for r, o, sz in feines:
        x = o[0]
        for ch in NOU:
            c, zs = glif(ch, sz)
            k = sz / zs
            b = fitz.Rect(c['bbox']); oy = c['origin'][1]
            dst = fitz.Rect(x, o[1] - (oy - b.y0) * k, x + b.width * k, o[1] + (b.y1 - oy) * k)
            m = .3      # la caixa del glif pot agafar un bocí del caràcter del costat (punt, coma)
            pg.show_pdf_page(fitz.Rect(dst.x0 + m * k, dst.y0, dst.x1 - m * k, dst.y1), S, p, clip=fitz.Rect(b.x0 + m, b.y0, b.x1 - m, b.y1), keep_proportion=False)
            x += b.width * k
        # Els dígits enganxats es veuen però el visor (pdf.js) no els llegeix com a text: Cmd+F no trobava «650x350» (Armand 21/12).
        # Text invisible a sobre, de la mateixa amplada, perquè es pugui buscar i copiar.
        pg.insert_text((o[0], o[1]), NOU, fontsize=sz * (x - o[0]) / fitz.get_text_length(NOU, 'helv', sz), fontname='helv', render_mode=3)
        print(p, 'fet', [round(v, 1) for v in r], 'ample nou', round(x - o[0], 1), 'vell', round(r.width, 1))
d.save(out, garbage=3, deflate=True)
