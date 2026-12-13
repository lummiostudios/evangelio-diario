"""Busca voces candidatas en ElevenLabs y baja sus demos (no consume créditos).
Deja en muestras/voces/ un MP3 por voz y un listado voces.txt con sus datos.

Uso: ELEVENLABS_API_KEY=... python tools/elevenlabs_explorar.py
"""
import json
import os
import re
from pathlib import Path

import requests

API = "https://api.elevenlabs.io/v1"
H = {"xi-api-key": os.environ["ELEVENLABS_API_KEY"]}
SALIDA = Path(__file__).resolve().parent.parent / "muestras" / "voces"


def get(ruta, **params):
    r = requests.get(f"{API}{ruta}", headers=H, params=params, timeout=60)
    if not r.ok:
        print(f"  {ruta} {params} -> {r.status_code} {r.text[:200]}")
        return {}
    return r.json()


def main():
    SALIDA.mkdir(parents=True, exist_ok=True)
    print("== Modelos")
    modelos = get("/models")
    for m in modelos if isinstance(modelos, list) else []:
        langs = [l.get("language_id") for l in m.get("languages", [])]
        if "es" in langs or not langs:
            print(f"  {m['model_id']}: {m.get('name')} (máx {m.get('maximum_text_length_per_request')})")

    print("== Créditos")
    sub = get("/user/subscription")
    print(f"  plan={sub.get('tier')} usados={sub.get('character_count')} límite={sub.get('character_limit')}")

    candidatas = {}
    busquedas = [
        {"language": "es", "accent": "argentine"},
        {"language": "es", "accent": "rioplatense"},
        {"language": "es", "accent": "uruguayan"},
        {"language": "es", "search": "argentino"},
        {"language": "es", "search": "rioplatense"},
        {"language": "es", "search": "uruguayo"},
        {"language": "es", "accent": "latin american", "use_cases": "narrative_story"},
        {"language": "es", "search": "narrador"},
        {"language": "es", "search": "podcast"},
    ]
    for b in busquedas:
        for genero in ("male", "female"):
            datos = get("/shared-voices", page_size=30, gender=genero, **b)
            for v in datos.get("voices", []):
                v["_busqueda"] = f"{b} {genero}"
                candidatas.setdefault(v["voice_id"], v)
    print(f"== {len(candidatas)} voces compartidas encontradas")

    # Ordenar por popularidad y quedarse con las mejores de cada género
    def popularidad(v):
        return (v.get("cloned_by_count") or 0) + (v.get("usage_character_count_1y") or 0) / 1e5

    elegidas = []
    for genero in ("male", "female"):
        del_genero = [v for v in candidatas.values() if v.get("gender") == genero]
        # priorizar acento rioplatense/argentino/uruguayo
        def rioplatense(v):
            txt = " ".join(str(v.get(k, "")) for k in ("accent", "locale", "name", "description", "descriptive"))
            return bool(re.search(r"argent|riopla|urugu|es-AR|es-UY", txt, re.I))
        del_genero.sort(key=lambda v: (rioplatense(v), popularidad(v)), reverse=True)
        elegidas += del_genero[:6]

    listado = []
    for i, v in enumerate(elegidas, 1):
        nombre = re.sub(r"[^A-Za-z0-9]+", "-", v.get("name", "voz"))[:30].strip("-")
        archivo = f"{i:02d}-{v.get('gender')}-{nombre}.mp3"
        linea = (f"{archivo} | id={v['voice_id']} | owner={v.get('public_owner_id')} | "
                 f"acento={v.get('accent')} | locale={v.get('locale')} | edad={v.get('age')} | "
                 f"estilo={v.get('descriptive')} | uso={v.get('use_case')} | "
                 f"clonada={v.get('cloned_by_count')} | {(v.get('description') or '')[:160]}")
        listado.append(linea)
        print(" ", linea)
        if v.get("preview_url"):
            try:
                (SALIDA / archivo).write_bytes(requests.get(v["preview_url"], timeout=60).content)
            except Exception as e:
                print("    sin demo:", e)
    (SALIDA / "voces.txt").write_text("\n".join(listado), encoding="utf-8")


if __name__ == "__main__":
    main()
