"""Empremta d'una diapositiva exportada: canvia si s'edita el text o una foto (el PDF en si porta dates i ids que canvien a cada baixada)."""
import hashlib

import fitz


def empremta(pdf):
    d = fitz.open(pdf)
    pg = d[0]
    h = hashlib.sha1()
    for x0, y0, x1, y1, w, *_ in sorted(pg.get_text('words'), key=lambda w: (round(w[1]), round(w[0]))):
        h.update(f'{w}|{round(x0 / 3)}|{round(y0 / 3)};'.encode())
    for im in sorted(pg.get_image_info(hashes=True), key=lambda i: (round(i['bbox'][1]), round(i['bbox'][0]))):
        h.update(im['digest'] + ','.join(str(round(v / 3)) for v in im['bbox']).encode())
    d.close()
    return h.hexdigest()
