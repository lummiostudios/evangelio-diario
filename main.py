"""Orquestador: selector -> narrador -> publicador.

Uso:
    python main.py                      # episodio de hoy
    python main.py --fecha 2026-12-25   # una fecha concreta
    python main.py --solo-texto         # muestra el pasaje, sin generar audio
    python main.py --proximos 7         # lista los pasajes de los próximos días
"""
import argparse
import time
import json
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from agentes import narrador, publicador, reflexion, selector

RAIZ = Path(__file__).resolve().parent


def main() -> None:
    config = json.loads((RAIZ / "config.json").read_text(encoding="utf-8"))
    p = argparse.ArgumentParser()
    p.add_argument("--fecha", help="AAAA-MM-DD (por defecto, hoy en la zona horaria configurada)")
    p.add_argument("--solo-texto", action="store_true")
    p.add_argument("--proximos", type=int, default=0)
    p.add_argument("--forzar", action="store_true", help="regenerar aunque ya exista")
    p.add_argument("--formato", choices=["reflexion", "interpretacion"],
                   help="formato de la reflexión (por defecto, el de config.json)")
    p.add_argument("--prueba", action="store_true",
                   help="genera el audio en muestras/ sin publicarlo ni tocar el feed")
    args = p.parse_args()

    if args.formato:
        config.setdefault("reflexion", {})["formato"] = args.formato
    hoy = datetime.now(ZoneInfo(config["zona_horaria"])).date()
    fecha = date.fromisoformat(args.fecha) if args.fecha else hoy

    if args.proximos:
        for i in range(args.proximos):
            f = fecha + timedelta(days=i)
            pz = selector.elegir(f, config)
            etiqueta = pz.ocasion or pz.tiempo
            print(f"{f} {f.strftime('%a')}  {pz.referencia:<17} {pz.titulo:<52} {etiqueta}")
        return

    pasaje = selector.elegir(fecha, config)
    print(f"[selector]   {fecha}: {pasaje.ocasion or pasaje.tiempo or 'Tiempo Ordinario'} | "
          f"{pasaje.referencia} — {pasaje.titulo} "
          f"({len(pasaje.versiculos)} versículos)")
    if args.solo_texto:
        print("\n" + pasaje.texto)
        return

    if args.prueba:
        destino = RAIZ / "muestras" / f"prueba-{fecha.isoformat()}.mp3"
        texto_reflexion = reflexion.generar(pasaje, config, fecha)
        segundos = narrador.narrar(pasaje, config, destino, texto_reflexion)
        (RAIZ / "muestras" / f"prueba-{fecha.isoformat()}.txt").write_text(
            reflexion.como_texto(texto_reflexion), encoding="utf-8")
        print(f"[prueba]     {destino.name}: {segundos / 60:.1f} min (no se publicó)")
        return

    if publicador.ya_publicado(fecha) and not args.forzar:
        publicador.generar_feed(config)
        print("[publicador] El episodio ya existía; feed regenerado con el config actual.")
        return

    # Si se regenera un episodio, se usa otro nombre de archivo (y otro guid):
    # Spotify guarda en caché el audio de cada episodio y no lo vuelve a bajar.
    carpeta = RAIZ / "docs" / "episodios"
    if publicador.ya_publicado(fecha):
        mp3 = carpeta / f"{fecha.isoformat()}-{int(time.time())}.mp3"
    else:
        mp3 = carpeta / f"{fecha.isoformat()}.mp3"
    texto_reflexion = reflexion.generar(pasaje, config, fecha)
    segundos = narrador.narrar(pasaje, config, mp3, texto_reflexion)
    print(f"[narrador]   {mp3.name}: {segundos / 60:.1f} min")

    publicador.registrar(fecha, pasaje, mp3, segundos, texto_reflexion)
    feed = publicador.generar_feed(config)
    print(f"[publicador] feed actualizado: {feed.relative_to(RAIZ)}")


if __name__ == "__main__":
    main()
