"""Genera el episodio de una fecha con voces de ElevenLabs, para compararlo.
No publica nada: deja los MP3 en muestras/.

- La primera voz masculina lee el episodio completo (y es la voz A del domingo).
- La primera voz femenina es la voz B de la conversación del domingo.
- Las demás voces masculinas leen un fragmento corto (para ahorrar créditos).

Uso: ELEVENLABS_API_KEY=... VOCES=id1,id2,id3 python tools/elevenlabs_episodio.py --fecha 2026-12-13
"""
import argparse
import copy
import json
import os
import re
import sys
from datetime import date
from pathlib import Path

import requests

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
from agentes import narrador, reflexion, selector  # noqa: E402
from tools.variantes import reflexion_publicada  # noqa: E402

H = {"xi-api-key": os.environ["ELEVENLABS_API_KEY"]}


def info_voz(voice_id: str) -> dict:
    r = requests.get(f"https://api.elevenlabs.io/v1/voices/{voice_id}", headers=H, timeout=60)
    if r.ok:
        d = r.json()
        labels = d.get("labels") or {}
        return {"id": voice_id, "nombre": d.get("name", voice_id),
                "genero": labels.get("gender", "?"), "acento": labels.get("accent", "?")}
    print(f"  (sin permiso para leer datos de {voice_id}: {r.status_code}); se prueba igual")
    return {"id": voice_id, "nombre": voice_id, "genero": "?", "acento": "?"}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--fecha", required=True)
    fecha = date.fromisoformat(p.parse_args().fecha)
    ids = [v.strip() for v in os.environ["VOCES"].split(",") if v.strip()]
    voces = [info_voz(v) for v in ids]
    for v in voces:
        print(f"Voz {v['id']}: {v['nombre']} | género={v['genero']} | acento={v['acento']}")

    hombres = [v for v in voces if v["genero"] == "male"]
    mujeres = [v for v in voces if v["genero"] == "female"]
    desconocidas = [v for v in voces if v["genero"] not in ("male", "female")]
    # Si no se sabe el género, se respeta el orden: las primeras leen, la última es la voz B
    if not hombres:
        hombres = (desconocidas[:-1] or desconocidas)
    if not mujeres:
        resto = [v for v in voces if v not in hombres]
        mujeres = resto[-1:] or voces[-1:]

    base = json.loads((RAIZ / "config.json").read_text(encoding="utf-8"))
    pasaje = selector.elegir(fecha, base)
    texto_ref = reflexion_publicada(fecha) or reflexion.generar(pasaje, base, fecha)
    salida = RAIZ / "muestras"
    salida.mkdir(exist_ok=True)

    def configurar(narradora, voz_b):
        c = copy.deepcopy(base)
        c["tts"].update({"proveedor": "elevenlabs", "elevenlabs_voz": narradora["id"],
                         "tempo": 1.0})
        dom = c["reflexion"].setdefault("domingo", {})
        dom["voces"] = {"A": {"elevenlabs_voz": narradora["id"]},
                        "B": {"elevenlabs_voz": voz_b["id"]}}
        return c

    def nombre_archivo(v):
        return re.sub(r"[^A-Za-z0-9]+", "-", v["nombre"])[:30].strip("-")

    # 1) Episodio completo con la primera voz masculina
    principal, voz_b = hombres[0], mujeres[0]
    destino = salida / f"ElevenLabs-completo-{nombre_archivo(principal)}-y-{nombre_archivo(voz_b)}.mp3"
    seg = narrador.narrar(pasaje, configurar(principal, voz_b), destino, texto_ref)
    print(f"OK completo: {destino.name} {seg / 60:.1f} min")

    # 2) Fragmento corto con cada voz masculina adicional
    corto = copy.copy(pasaje)
    corto.versiculos = pasaje.versiculos[:5]
    turnos = texto_ref[:4] if isinstance(texto_ref, list) else None
    for v in hombres[1:]:
        destino = salida / f"ElevenLabs-fragmento-{nombre_archivo(v)}.mp3"
        c = configurar(v, voz_b)
        c["cierre"] = ""
        seg = narrador.narrar(corto, c, destino, turnos)
        print(f"OK fragmento: {destino.name} {seg / 60:.1f} min")


if __name__ == "__main__":
    main()
