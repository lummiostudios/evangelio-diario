"""Calendario litúrgico: fecha de Pascua, tiempos del año y fiestas."""
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"

NOMBRES_TIEMPO = {
    "adviento": "Tiempo de Adviento",
    "navidad": "Tiempo de Navidad",
    "cuaresma": "Tiempo de Cuaresma",
    "semana_santa": "Semana Santa",
    "pascua": "Tiempo de Pascua",
    "ordinario": "",
}


def pascua(anio: int) -> date:
    """Domingo de Pascua (algoritmo de Meeus/Jones/Butcher, calendario gregoriano)."""
    a, b, c = anio % 19, anio // 100, anio % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    mes = (h + l - 7 * m + 114) // 31
    dia = (h + l - 7 * m + 114) % 31 + 1
    return date(anio, mes, dia)


def adviento(anio: int) -> date:
    """Primer domingo de Adviento: cuarto domingo antes de Navidad."""
    navidad = date(anio, 12, 25)
    domingo_previo = navidad - timedelta(days=(navidad.isoweekday() % 7) or 7)
    return domingo_previo - timedelta(days=21)


def bautismo(anio: int) -> date:
    """Domingo siguiente al 6 de enero."""
    epifania = date(anio, 1, 6)
    return epifania + timedelta(days=(7 - epifania.isoweekday()) or 7)


def tiempo(f: date) -> tuple:
    """Devuelve (tiempo, clave_de_ciclo, indice_del_dia_dentro_del_tiempo)."""
    adv = adviento(f.year)
    if adv <= f < date(f.year, 12, 25):
        return "adviento", f"adviento-{f.year}", (f - adv).days
    if f >= date(f.year, 12, 25):
        return "navidad", f"navidad-{f.year}", (f - date(f.year, 12, 25)).days
    bau = bautismo(f.year)
    if f <= bau:
        return "navidad", f"navidad-{f.year - 1}", (f - date(f.year - 1, 12, 25)).days

    p = pascua(f.year)
    ceniza, ramos, pentecostes = p - timedelta(46), p - timedelta(7), p + timedelta(49)
    if ceniza <= f < ramos:
        return "cuaresma", f"cuaresma-{f.year}", (f - ceniza).days
    if ramos <= f < p:
        return "semana_santa", f"semana-santa-{f.year}", (f - ramos).days
    if p <= f <= pentecostes:
        return "pascua", f"pascua-{f.year}", (f - p).days

    # Tiempo Ordinario: dos tramos (tras el Bautismo y tras Pentecostés).
    # Se cuentan de corrido para no repetir pasajes dentro del mismo año.
    tramo1 = (ceniza - (bau + timedelta(1))).days
    if f < ceniza:
        return "ordinario", f"ordinario-{f.year}", (f - (bau + timedelta(1))).days
    return "ordinario", f"ordinario-{f.year}", tramo1 + (f - (pentecostes + timedelta(1))).days


def _clave_fecha(clave: str, anio: int):
    if clave == "bautismo":
        return bautismo(anio)
    for base, func in (("pascua", pascua), ("adviento", adviento)):
        if clave.startswith(base):
            return func(anio) + timedelta(days=int(clave[len(base):]))
    mes, dia = map(int, clave.split("-"))
    return date(anio, mes, dia)


@lru_cache(maxsize=1)
def _fiestas() -> tuple:
    filas = []
    for linea in (DATA / "calendario.txt").read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if linea and not linea.startswith("#"):
            filas.append(tuple(x.strip() for x in linea.split("|")))
    return tuple(filas)


def fiesta(f: date):
    """Devuelve (codigo, rango, nombre_fiesta) si la fecha tiene lectura fija."""
    for clave, codigo, rango, nombre in _fiestas():
        if _clave_fecha(clave, f.year) == f:
            return codigo, rango, nombre
    return None


def dias_sin_fiesta_previos(f: date, clave_ciclo: str) -> int:
    """Cuántos días del mismo tiempo litúrgico, sin fiesta, hubo antes de `f`.
    Sirve para recorrer el grupo de pasajes sin saltear ni repetir."""
    n = 0
    for atras in range(1, 400):
        d = f - timedelta(days=atras)
        if tiempo(d)[1] == clave_ciclo and fiesta(d) is None:
            n += 1
    return n


def cargar_temporadas() -> dict:
    secciones, actual = {}, None
    for linea in (DATA / "temporadas.txt").read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#"):
            continue
        if linea.startswith("["):
            actual = linea.strip("[]")
            secciones[actual] = []
        else:
            codigo, rango = linea.split()
            secciones[actual].append((codigo, rango))
    return secciones
