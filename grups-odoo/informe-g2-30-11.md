# G2: correccions del 30/11 (regles del generador per als 16 grups)

Estat: fet en local i copiat a cataleg-cloud. Sense commit, push ni publicació. Odoo només lectura (Staging).

PDF: /Users/armanddalmau/dev/tarifa-projecte/grups-odoo/sortida/g2.pdf (i g1.pdf ... g16.pdf a la mateixa carpeta).
Pàgina impresa N del G2 = visor N+46.

## Punt per punt

| # | Què | Estat | Regla o pegat |
|---|---|---|---|
| 1 | p2: dues fotos que no sortien | Fet. Faltaven 3 imatges al repo del núvol | Fitxers afegits + avís "IMATGE QUE FALTA" |
| 2 | p2,3,7,8: banda lateral de sèrie | Fet (p2-3 com l'original; p7-8 la mateixa caixa de sèrie a la capçalera) | Regla |
| 3 | Logo SERIE MASTER blanc | Fet | Regla (logos negres sobre transparent) |
| 4 | p7: faltava el francès | Fet (capçaleres s'ajusten perquè no es perdi cap línia) | Regla + avís |
| 5 | EN+FR+DE a tot arreu | Fet als títols de capçalera i d'accessoris, també a diapositives i simbologia. No: enllaços del peu, i uns 15 tipus de títol llarg on no hi cap la línia D (queden amb EN+FR; el registre ho avisa) | Regla + titols-de.yaml (traducció nostra, per revisar) |
| 6 | Fotos numerades amb marc i quadret | Fet a les pàgines de característiques lligades (158 de 325) | Regla "original mentre no s'editi" |
| 7 | p9 foto 8 = porta del forn | Fet (surt la pàgina original) | La mateixa regla |
| 8 | p9 foto 9 safata+reixa petita | Fet | La mateixa regla |
| 9 | Lletra mida original, pàgina plena | Fet a les 158 lligades; 167 segueixen sent diapositiva | La mateixa regla |
| 10 | Fotos al mateix lloc que el text, editables | Parcial: en editar la diapositiva surt la diapositiva (text i fotos junts), no l'original | Regla |
| 11 | p11 | Sense canvis (li agrada) | - |
| 12 | p11-12 graella | Fet | Regla (veure a sota) |
| 13 | p13: 2 focs semblaven més grans que 3 | Fet | Regla (escala per amplada real) |
| 14 | p13: mides del forn | Fet, confirmat que són INTERIORS | Regla (icona mesures_interiors_forn) |
| 15 | Com es col·loquen els accessoris | Explicat a sota | - |
| 16 | p14-15 menys blanc, com l'original | Fet (p14 una columna centrada; p15 files 2/1/2) | Regla (posicions del .pub) |
| 17 | Codis tallats per la línia COD | Fet | Regla + avís "CODI TALLAT" |
| 18 | "aquest 3" a dins | Fet (interpretat: l'últim 3 de 4A835993) | La de 17 |
| extra | p6 segell Modelos nuevos | Fet (imatge que faltava al núvol) | Fitxer afegit |
| extra | p2-3 línies verticals granat | Fet | Regla |
| extra | p13 dues icones a 33048055 i 33021255 | No canviat: Odoo diu gas_elec (grill elèctric 2,25 kW), és coherent | - |
| extra | p14 4A085021 absent del panell REFS | Fet. De passada, "320 x 260" ja no surt com a referència | Regla (disposició + build_refs.py) |

Punt 14, com s'ha confirmat: el requadre de l'original usa la mateixa icona que la simbologia (p16) anomena "Medidas interiores del horno". Odoo no té cap camp interior i el 315 no surt a Odoo. Per confirmar amb el Sergi: el text de la p9 diu que la reixa inclosa fa 660x440, més fonda que els 400 del forn.

## Resposta per al Sergi (punts 12 i 15)

Fotos de producte: manen el nombre de fotos i la forma del producte.
1, 2 o 3 productes apaïsats: una columna, un sota l'altre (p11 i p12).
3 productes drets (més alts que amples): dos a dalt i un a baix (p6, com l'original).
Molt alts (armaris, vitrines): de costat només si així es veuen clarament més grans (més d'un 15 %). Dues sèries a la mateixa pàgina: una sèrie per fila.
4: quadrícula 2x2. 5 o 6: dues columnes. 7 a 9: tres. 10 a 16: quatre.
Mida: només es redueix un moble de peu (700 mm d'alt o més) quan al costat n'hi ha un del mateix fons i alçada, més ample, que quedaria més petit (p13). Mai per sota del 75 %.
Si afegeixes o treus un producte, la pàgina passa sola al format del nou nombre.
Accessoris: cada requadre va on era a la tarifa original (mateixes files, columnes i mida de foto).
Si afegeixes a Odoo un accessori nou (sense posició a l'original) o ja no hi cap, aquella pàgina passa sencera a quadrícula automàtica de dues columnes.

## Segona volta (el que el verificador va rebutjar)

| # | Què | Fet |
|---|---|---|
| 1 | Pàgines originals tallades pel peu (G2 p4, G1 p8, 9, 17, 24, 27, 29, 35) | Regla: la pàgina es comprimeix una mica en vertical + avís "CONTINGUT TALLAT PEL PEU" |
| 2 | G1 p28 fregidores a mitja mida | Regla de columnes (2+1) |
| 3 | G1 p18, 31, 32, 36, 37 fotos més petites | Regla d'escala limitada a mobles de peu; G1 no en redueix cap. p37: la franja de sèrie ja no resta alçada |
| 4 | G1 p25 requadre BAR23 tapat | Pegat existent retocat (dades/pegats-original.yaml); els pegats de la part baixa segueixen la mateixa compressió |
| 5 | SERIE 5 sense marc | Regla (marc blanc al logo) |
| 6 | PARA SOPORTES / KIT CAMBIO sense EN-FR; alemany | Regla a les taules d'accessoris; D a la simbologia de tots els grups (dades/simbologia-de.yaml); D a la franja de condicions de venda. El text legal de les condicions NO es tradueix: no hi cap |
| 7 | Osques blanques a les barres de l'índex | Regla (barres per sobre de les fotos) |

Les icones de p13 no s'han tocat (es preguntarà al client).


## Tercera passada (1/12, matinada): revisió a ull i dos defectes més

Revisades les 158 pàgines originals lligades dels 16 grups (miniatura i capçalera) i els punts 1-7 de la segona volta contra l'original. Els punts de la segona volta estan fets. S'han trobat i corregit dos defectes de la línia D (regles, per als 16 grups):

| Què es veia | Regla |
|---|---|
| La línia en alemany sortia mig fora de la franja de capçalera (text blanc sobre blanc): G3, G15, G11 botellers, entre altres | La línia D no baixa mai de 1,52 cm; si no hi cap a sota, va a la dreta (CAP_D_MAX a renderitza.py) |
| BARBACOAS (G4 p30-31, G5 p29-30) sense línia D: el pegat de títol antic la tapava | Un pegat que només és de títol no es posa damunt una pàgina original (ja el porta) |

Comprovació automàtica del tall pel peu: avís «CONTINGUT TALLAT PEL PEU» (renderitza.py, posa_pagines_slides). Cap als 16 grups.

## Què queda sense fer (per revisar o preguntar)

- Línia D omesa perquè no hi cap: 13 títols llargs (surten amb EN+FR). Són els avisos «capçalera sense alemany» del registre, a G8, G10, G13, G15, entre d'altres.
- Avisos «capçalera sense EN/FR»: títols només en castellà (pàgina esquerra d'un parell, o text que no té traducció a Odoo). No s'han inventat traduccions.
- Text legal de les condicions de venda: sense alemany.
- Simbologia: la tarifa original diu «Gfaz» al francès de «Gas» (hauria de ser «Gaz»). No s'ha tocat.
- Simbologia: el títol alemany queda a la dreta de «SYMBOLS», no a sota de «SYMBOLOGIE» (no hi cap).
- G2 p13: icones sense canviar (preguntar al Sergi: original només gas, Odoo gas + elèctric).
- G2 p9: reixa de 660x440 en un forn de 400 de fons (preguntar al Sergi).
- Les traduccions a l'alemany (dades/titols-de.yaml, simbologia-de.yaml) són nostres: per revisar.
- Renderitzat amb --cache-estat (última lectura d'Odoo guardada, no una lectura nova).

## Capçaleres il·legibles (1/12): títol negre sobre la franja fosca

**Causa.** Al .pub molts títols són en un requadre col·locat dins la franja, no al camp de títol de la capçalera. El generador (i les diapositives fetes a partir d'ell) el tractaven com a text de cos: negre, amb els requadrets d'idioma convertits en ①② i línies que sortien de la franja.

| Regla (renderitza.py, per als 16 grups) | Efecte |
|---|---|
| Un requadre dins la franja és el títol (parteix_titol, titol_franja): ES subratllat + E/F/D en blanc; la lletra s'encongeix fins que hi cap | Les 28 pàgines surten llegibles, dins la franja i sense trepitjar «SERIE» |
| Diapositiva amb text de capçalera sense contrast: es treu del PDF i es torna a pintar (refes_capcalera). El text de cos colat dins la franja baixa a sota | Inclou les continuacions curtes («DE VERRE», «AND FRYTOPS») que quedaven sota el requadre de sèrie |
| Franja buida i el cos d'Odoo comença amb un títol ES/EN/FR: es posa (només registres d'una o dues pàgines) | 10 pàgines que sortien sense títol: G8 p45; G14 p4, p8; G16 p4, p5, p18, p19, p23, p24, p34 |
| Comprovació automàtica (comprova_capcaleres): avisos CAPÇALERA CONTRAST / FORA DE LA FRANJA / TREPITJA LA SÈRIE / BUIDA | 16 grups: cap CONTRAST, FORA ni TREPITJA; 77 BUIDA |

**Comprovat.** Les 28 pàgines mirades a ull. G1 i G2 idèntics píxel a píxel als aprovats (60 ppp). Cap avís CODI TALLAT, queda tallat, IMATGE QUE FALTA ni TALLAT PEL PEU. cataleg-cloud sincronitzat (renderitza.py, pagines_odoo.py, estil.css). Sense commit.

**Queda pendent (no ve d'aquest canvi).**

- 77 franges sense cap títol, que ja hi sortien abans: G10 7, G11 40, G12 12, G13 6, G14 3, G15 5, G16 4 (p12, p13, p22, p45). Odoo no té el títol d'aquestes pàgines (accessoris, característiques, registres llargs com BOTELLEROS FRÍOS al G11). Cal decidir d'on surt el títol (camp a Odoo o diapositiva).
- Títols sense alemany (no hi ha traducció a dades/titols-de.yaml): avisos «capçalera sense alemany» del registre.
- G15 p38: sota la franja queda una vinyeta solta «• ①» de la diapositiva.
- G11 p18: el text anglès diu «SITH GLASS DOORS» (hauria de ser «WITH»). És al contingut; no s'ha tocat.
- Renderitzat amb --cache-estat.

## 1/12: fallades d'altres grups

Tot són regles del generador (16 grups), sense pegats de pàgina. Renderitzat amb --cache-estat. Odoo només lectura. Sense commit.

| # | Què | Regla que ha canviat | Pàgines mirades |
|---|---|---|---|
| 1 | G6 p8: «660 x 880 x 315» sense «Medidas interior horno» | La icona de mides interiors del forn també es busca entre les insígnies (no només entre les icones soltes); si surt el requadre de mides, la icona no es repeteix com a insígnia (renderitza.py, icona_forn) | G6 p8 |
| 2 | G6 p11, p17, p34 amb format de diapositiva | Enllaçador de característiques més tolerant amb l'extracció de la tarifa: peu tallat pel text «Grupo», xifres-lligadura («ac2») i lletres-lligadura («ved», «bovom») (lliga_caracteristiques.py). Lligades: 178 de 325 (abans 158), cap de les d'abans perduda. G6 p11 = tarifa p217, p17 = p223, p34 = p240 | G6 p5, 11, 17, 34; noves de G4, G5, G7, G8, G9, G10, G12, G13 |
| 3 | G3 p12, G4 p4-5, G9 p39: mida de lletra | La mateixa regla: ara surten com la pàgina original (G4 p4-5 = tarifa p96-97, G9 p39 = p380; G9 p6 = p347 també) | G3 p12, G4 p4-5, G9 p6, p39 |
| 4 | Capçaleres: G7 p6, 19, 24 (D sobre F), G7 p30 (mides barrejades), G6 p19-20 (títol fora) | Línia D: amb la mida de E/F; a sota només si hi cap amb l'interlineat; si no, a la dreta de la línia més curta; si tampoc, la capçalera E/F es torna a escriure sencera amb E, F i D a la mateixa lletra (refes_capcalera_ef). Si la capçalera porta el títol ES (no es pot refer), la D va a 10 pt com abans. Títols de franja: cada línia que no hi cap s'encongeix (AJUST_JS) | G7 p5, 6, 14, 19, 24, 30; G3 p4, 5; G4 p5, 18, 23, 36, 44, 49; G5 p5, 17, 36, 43, 47; G6 p19, 20; G11 (la D ara té la mateixa mida petita que E i F, abans 10 pt) |
| 5 | G12 p68-70, p82; G16 p6-7 «250/1500» | Taula doble on el bloc 2 repeteix els valors i preus del bloc 1: una sola taula amb dues columnes de codi, com la tarifa p565 (compacta_doble). Amplades: cada columna rep el que necessita i, si no hi cap, tota la taula s'escala (mín. 65 %, lletra mín. 6,5 pt); textos llargs en més línies amb lletra més petita. G16 p7: l'original també posa 250/1500 sobre 2500/11000; ara hi cap | G12 p68, 69, 70, 82; G16 p6, 7 |
| 6 | G3 p12: castellà a la columna E | Ve de la diapositiva de Google Slides (G3 25:2), no d'Odoo. Es lliga a la pàgina original (p76, en anglès) amb dades/caracteristiques-forcades.yaml. **Cal corregir la diapositiva a Slides**: si s'edita, surt la diapositiva | G3 p12 |
| 7a | G11 p35, 36, 38, 40, 47, 51, 53: castellà a E/F (només informar) | A la tarifa cada pàgina té ES, EN i FR en pàgines separades (p. ex. p441 ES, p442 EN, p443 FR). Al nostre, la columna E porta el text castellà i la F el francès i l'anglès junts (p51 sí que porta anglès a E). Ve d'Odoo: el camp anglès del cos d'aquestes pàgines (estat_odoo_g11.json, pagines[].cos.en) conté el text castellà. No tocat | G11 p40 contra tarifa p441-443 |
| 7b | G16 p41-45: blanc a dalt | Era diferent de l'original (p856: tot a dalt). Regla d'accessoris amb posicions del .pub: les taules d'una fila comencen a la mateixa alçada (com a la tarifa) i una pàgina d'una sola fila va a dalt, no centrada (estil.css .acc-pub.una) | G16 p41, 42; G2 p15 (ara com la tarifa p61); G4 p53-55; G9 p44-46 |

**Comprovat.** G1 idèntic píxel a píxel a l'anterior. G11: canvien la mida de la D (com E/F) i les taules amb textos llargs (p73, p117: 6,5 pt en dues línies). G2: només canvia p15 (taules de la fila de dalt alineades, com la tarifa p61). Re-renderitzats G1-G16. Cap Traceback ni avís nou de TALLAT, FORA, CONTRAST, TREPITJA ni IMATGE QUE FALTA. Els avisos «no hi cap la línia D» de G8 i G10 ja hi eren (títols llargs).

**Queda pendent.**

- Diapositiva G3 25:2: passar la columna E a anglès a Slides (mentrestant surt l'original per la llista de forçades).
- G11: el camp anglès del cos de 6 pàgines d'Odoo porta castellà (cal corregir-ho a Odoo o decidir-ho amb el Sergi).
- 147 diapositives de característiques segueixen sense lligar (text diferent de l'original): surten com a diapositiva.
- G16 p42-44: la 3a columna de la taula de cubetes no té icona (quadre buit). Ja hi era.

### 1/12, segona volta (3 defectes del verificador)

| # | Què | Causa i regla | Comprovat |
|---|---|---|---|
| 1 | G7 p6, p19: la D es veia més gran que E/F | La tarifa és en Franklin Gothic Book, que aquí no hi és: el navegador pinta la D en Helvetica, més ampla i alta. Regla: la D s'escala amb la proporció real d'amplades de les línies E/F de la mateixa pàgina (Franklin/Helvetica, ~0,86) i va en Helvetica; l'amplada del text es calcula amb les mètriques reals. Si a la dreta no hi cap ni comprimint un 20 %, s'avisa «la línia D va més petita» (un sol cas: G15 «DROP-IN / VITRINEN UND WANNEN FÜR SPEISEEIS», que abans no tenia D) | G7 p5, 6, 19: SALAMANDER 74 pt al costat de SALAMANDRES 81 pt (10 i 11 lletres); BAIN-MARIE 63,6 pt al costat de BAIN MARIE 63 pt. També s'iguala la D de G2 i G11 |
| 2 | G12 p82: la porta tapada per la reixa | No venia de l'escalat: la columna «0» ja era més estreta que el seu símbol. Regla: cap columna amb símbol a la capçalera no es fa més estreta que el símbol (amplada real de la imatge a la mida d'estil.css); el que falta surt de les columnes amb més marge | G12 p82 com l'original p576. Cerca automàtica de símbols de capçalera solapats als 16 grups: abans G12 p68-72 i p82; ara cap |
| 3 | G16: cubetes en 5 pàgines (l'original en 2) | Venia del generador, no d'Odoo: Odoo/el .pub donen 2 pàgines (p856 i p857, 4 i 5 taules), però el càlcul d'alçada (0,85 cm per fila) deia que no hi cabien i les partia. Regla: abans de partir una pàgina d'accessoris amb posicions de la tarifa, es prova la versió compacta de l'original (files de 0,47 cm, lletra 8 pt); si hi cap, no es parteix | G16 p41-42 com la tarifa p856-857; G16 passa de 47 a 45 pàgines |

**Comprovat.** G1 idèntic píxel a píxel a l'aprovat. G2: p5, p10, p16 (D igualada) i p15 (de la primera volta). Cap Traceback ni avís nou; els «no hi cap la línia D» de G8 i G10 ja hi eren (G8 en té un menys; G15 un menys). Re-renderitzats G1-G16 amb --cache-estat.

## 1/12, tercera volta

Regles generals canviades (cap dada d'Odoo ni de Slides tocada; Odoo només lectura):

1. **Text minúscul a les pàgines de característiques de diapositiva** (G10 p7/p27, G11, G12, G13, G15, G16, G8 p16/17): nou `scripts/ampliacio_text.py`. Si la lletra del cos és < 9,6 pt, el text es torna a compondre amb la lletra més gran que hi càpiga (màx. 10 pt, com l'original), per columnes, sense tocar fotos ni números; les lletres E/F/D passen a marcadors en línia. Cridat des de `posa_pagines_slides`. Quan la pàgina és lligada a l'original (`lliga_caracteristiques.py`) no s'hi toca.
2. **Vinyetes i quadrets sols** (« • ① », G15 p38): `ampliacio_text.treu_restes`.
3. **Peu duplicat** (G8 p9): el peu que porta la diapositiva ja no compta com a contingut a `encaixa_peu` i es tapa pels seus propis requadres (també a les pàgines de tarifa).
4. **Caixes de nota buides** (G11 p62, G14, G16): `nota_html` no dibuixa una caixa sense text.
5. Revertit: mesura de solapament de fotos a `acc-pub` (partia G10 p30 en 4 pàgines).

Pàgines canviades (comparades amb la còpia d'abans): G1 i G2 cap.
G8: 9, 16, 17 · G10: 7, 27 · G11: 4, 8, 9, 14, 19, 24, 31, 33, 35, 36, 39, 42, 44, 45, 46, 48, 50, 52, 54, 62, 80, 81, 82, 94, 97, 98, 102, 103, 104, 106, 108, 110, 112, 127, 129, 131 · G12: 14, 15, 26, 29, 30, 47, 48, 49, 50, 52, 73 · G13: 25, 40, 41, 60 · G14: 4, 19, 21, 25, 27, 31, 33, 39, 40 · G15: 9, 38, 57, 68 · G16: 5, 18, 30, 33, 34, 38.

Pendent / a la font (no resolt amb regla general): G10 p30 (fotos de la fila 1 mal assignades a les taules: dades/mapatge), G14 p93 (fotos d'anells duplicades), G11 p59/p60 (diapositives sense text) i p79 (una sola vinyeta), G11 p18 «SITH», G12 p46 (tipus «desconeguda»), avisos «sense alemany» de capçalera (títol alemany absent a Odoo). Sense investigar: ítems de G12-G13 (p52 MEAT AGING, línia D, fotos de detall sense marc, p62 ALUMINIUM, p88, G13 p21-22/63-64, final a p71), G6 p36, etiqueta G1 «450 BAR», G14 p50-72 fotos petites, G15 p82, G16 p41-42.
