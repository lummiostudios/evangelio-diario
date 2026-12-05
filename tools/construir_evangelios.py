"""Extrae los cuatro evangelios de la Reina-Valera 1909 (dominio público)
desde el archivo USFX de github.com/seven1m/open-bibles y genera
data/evangelios.json con el texto ya limpio y con ortografía modernizada.

Uso:
    python tools/construir_evangelios.py ruta/a/spa-rv1909.usfx.xml
Solo hace falta correrlo una vez (el JSON ya viene incluido en el repo).
"""
import json
import re
import sys
from pathlib import Path

LIBROS = {"MAT": "Mateo", "MRK": "Marcos", "LUK": "Lucas", "JHN": "Juan"}

# Ortografía de 1909 -> actual (para que la voz lea natural)
REEMPLAZOS = [
    (r"\bá\b", "a"), (r"\bÁ\b", "A"),
    (r"\bé\b", "e"), (r"\bó\b", "o"), (r"\bú\b", "u"),
    (r"\b([Ff])ué\b", r"\1ue"), (r"\b([Ff])uí\b", r"\1ui"),
    (r"\b([Dd])ió\b", r"\1io"), (r"\b([Vv])ió\b", r"\1io"),
]


def modernizar(texto: str, inicio_capitulo: bool = False) -> str:
    texto = re.sub(r"\s+", " ", texto).strip()
    if inicio_capitulo:
        # La edición pone en MAYÚSCULAS la primera palabra del capítulo
        # ("EN el principio", "Y PASADAS estas cosas"): se pasa a minúsculas.
        palabras = texto.split(" ")
        for i in range(min(3, len(palabras))):
            w = palabras[i]
            if len(w) > 1 and w.isupper():
                palabras[i] = w.capitalize() if i == 0 else w.lower()
        texto = " ".join(palabras)
    for patron, nuevo in REEMPLAZOS:
        texto = re.sub(patron, nuevo, texto)
    return texto


def main(ruta_usfx: str) -> None:
    xml = Path(ruta_usfx).read_text(encoding="utf-8")
    salida = {}
    for codigo, nombre in LIBROS.items():
        bloque = re.search(rf'<book id="{codigo}">(.*?)</book>', xml, re.S).group(1)
        capitulos = {}
        for cap in re.split(r'<c id="', bloque)[1:]:
            num_cap, resto = cap.split('"', 1)
            versos = {}
            for m in re.finditer(r'<v id="(\d+)"\s*/>(.*?)(?=<ve\s*/>|<v id=|$)', resto, re.S):
                texto = re.sub(r"<[^>]+>", "", m.group(2))
                versos[m.group(1)] = modernizar(texto, inicio_capitulo=m.group(1) == "1")
            capitulos[num_cap] = versos
        salida[codigo] = {"nombre": nombre, "capitulos": capitulos}
        print(nombre, len(capitulos), "capítulos,",
              sum(len(v) for v in capitulos.values()), "versículos")
    destino = Path(__file__).resolve().parent.parent / "data" / "evangelios.json"
    destino.write_text(json.dumps(salida, ensure_ascii=False, indent=0), encoding="utf-8")
    print("OK ->", destino)


if __name__ == "__main__":
    main(sys.argv[1])
