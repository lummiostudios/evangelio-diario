"""Agente 1 — Selector.

Elige el pasaje del día siguiendo el calendario litúrgico:
  1. Si la fecha es una fiesta (data/calendario.txt), usa su lectura fija.
  2. Si no, toma un pasaje del grupo del tiempo litúrgico en curso
     (data/temporadas.txt): Adviento, Navidad, Cuaresma o Pascua.
  3. En Tiempo Ordinario, cualquier perícopa salvo infancia, pasión y resurrección.
Dentro de cada tiempo el orden es aleatorio pero determinístico (semilla fija),
así no se repiten pasajes y no hace falta guardar estado.
"""
import json
import random
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from agentes import calendario

DATA = Path(__file__).resolve().parent.parent / "data"


@dataclass
class Pasaje:
    libro: str            # "Juan"
    codigo: str           # "JHN"
    rango: str            # "3:1-21"
    titulo: str           # "Jesús y Nicodemo"
    versiculos: list = field(default_factory=list)  # [(cap, ver, texto)]
    ocasion: str = ""     # "Navidad", "Miércoles de Ceniza"... o vacío
    tiempo: str = ""      # "Tiempo de Adviento"... o vacío en Tiempo Ordinario

    @property
    def referencia(self) -> str:
        return f"{self.libro} {self.rango}"

    @property
    def referencia_hablada(self) -> str:
        inicio, fin = self.rango.split("-")
        c1, v1 = inicio.split(":")
        if ":" in fin:
            c2, v2 = fin.split(":")
            return (f"Desde el capítulo {c1}, versículo {v1}, "
                    f"hasta el capítulo {c2}, versículo {v2}")
        return f"Capítulo {c1}, versículos {v1} al {fin}"

    @property
    def texto(self) -> str:
        return " ".join(t for _, _, t in self.versiculos)


def cargar_pericopas() -> list:
    filas = []
    for linea in (DATA / "pericopas.txt").read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#"):
            continue
        codigo, rango, titulo = [x.strip() for x in linea.split("|")]
        filas.append((codigo, rango, titulo))
    return filas


def extraer_versiculos(evangelios: dict, codigo: str, rango: str) -> list:
    inicio, fin = rango.split("-")
    c1, v1 = map(int, inicio.split(":"))
    if ":" in fin:
        c2, v2 = map(int, fin.split(":"))
    else:
        c2, v2 = c1, int(fin)
    caps = evangelios[codigo]["capitulos"]
    salida = []
    for c in range(c1, c2 + 1):
        versos = caps[str(c)]
        desde = v1 if c == c1 else 1
        hasta = v2 if c == c2 else max(map(int, versos))
        for v in range(desde, hasta + 1):
            salida.append((c, v, versos[str(v)]))
    return salida


def _de_grupo(grupo: list, clave: str, indice: int, semilla: str) -> tuple:
    vuelta, posicion = divmod(indice, len(grupo))
    orden = list(grupo)
    random.Random(f"{semilla}-{clave}-{vuelta}").shuffle(orden)
    return orden[posicion]


def elegir(fecha: date, config: dict) -> Pasaje:
    pericopas = cargar_pericopas()
    titulos = {(c, r): t for c, r, t in pericopas}
    nombre_tiempo, clave, indice = calendario.tiempo(fecha)

    fiesta = calendario.fiesta(fecha)
    if fiesta:
        codigo, rango, ocasion = fiesta
    else:
        ocasion = ""
        grupos = calendario.cargar_temporadas()
        if nombre_tiempo in grupos:
            grupo = grupos[nombre_tiempo]
        else:  # ordinario
            excluir = set(grupos["excluir_del_ordinario"])
            grupo = [(c, r) for c, r, _ in pericopas if (c, r) not in excluir]
        indice = calendario.dias_sin_fiesta_previos(fecha, clave)
        codigo, rango = _de_grupo(grupo, clave, indice, config["semilla"])

    if (codigo, rango) not in titulos:
        raise ValueError(f"{codigo} {rango} no está en data/pericopas.txt")
    evangelios = json.loads((DATA / "evangelios.json").read_text(encoding="utf-8"))
    return Pasaje(
        libro=evangelios[codigo]["nombre"],
        codigo=codigo,
        rango=rango,
        titulo=titulos[(codigo, rango)],
        versiculos=extraer_versiculos(evangelios, codigo, rango),
        ocasion=ocasion,
        tiempo=calendario.NOMBRES_TIEMPO[nombre_tiempo],
    )
