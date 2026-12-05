"""Genera docs/portada.jpg (3000x3000, el tamaño que recomienda Spotify).
Uso: python tools/generar_portada.py [ruta_a_fuente_serif.ttf]
"""
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

LADO = 3000
FONDO = (28, 32, 46)
DORADO = (201, 168, 106)
CREMA = (238, 230, 214)

fuente = sys.argv[1] if len(sys.argv) > 1 else "DejaVuSerif.ttf"
img = Image.new("RGB", (LADO, LADO), FONDO)
d = ImageDraw.Draw(img)

# Halo suave detrás de la cruz
for r in range(900, 0, -12):
    t = r / 900
    color = tuple(int(FONDO[i] + (DORADO[i] - FONDO[i]) * 0.18 * (1 - t)) for i in range(3))
    d.ellipse([LADO / 2 - r, 1050 - r, LADO / 2 + r, 1050 + r], fill=color)

# Cruz latina
cx, grosor = LADO // 2, 70
d.rectangle([cx - grosor // 2, 520, cx + grosor // 2, 1600], fill=DORADO)
d.rectangle([cx - 340, 820 - grosor // 2, cx + 340, 820 + grosor // 2], fill=DORADO)

def centrado(texto, y, tam, color):
    f = ImageFont.truetype(fuente, tam)
    ancho = d.textlength(texto, font=f)
    d.text(((LADO - ancho) / 2, y), texto, font=f, fill=color)

centrado("Evangelio", 1880, 330, CREMA)
centrado("del día", 2240, 330, CREMA)
d.rectangle([cx - 260, 2680, cx + 260, 2688], fill=DORADO)
centrado("Una lectura diaria de los evangelios", 2750, 105, DORADO)

destino = Path(__file__).resolve().parent.parent / "docs" / "portada.jpg"
img.save(destino, quality=90)
print("OK ->", destino)
