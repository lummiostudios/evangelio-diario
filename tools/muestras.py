"""Genera muestras cortas para comparar voces e instrucciones de OpenAI.
No toca el podcast: deja los MP3 en muestras/ (el workflow los sube como artefacto).

Uso: OPENAI_API_KEY=... python tools/muestras.py
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import requests

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
from agentes import narrador  # noqa: E402
from agentes.selector import extraer_versiculos  # noqa: E402

INSTR_VIEJA = ("Lee en español rioplatense, con tono sereno, pausado y reverente, "
               "como una lectura en voz alta en una capilla.")
INSTR_LECTURA = (
    "Leé este pasaje del evangelio como un buen narrador que cuenta una historia que conoce y ama. "
    "Usá variación natural de tono y de ritmo: la narración fluida y clara; en los diálogos, "
    "la intención de cada personaje (una pregunta suena a pregunta, una sorpresa a sorpresa, "
    "una respuesta firme a firmeza). Hacé una pausa breve antes de las frases importantes y "
    "enfatizalas. Cálido y expresivo, con acento rioplatense, sin teatralizar ni exagerar y "
    "sin tono de sermón."
)
INSTR_REFLEXION = (
    "Hablá como una persona cercana que comparte una reflexión con un amigo a primera hora de la "
    "mañana: cálido, natural y conversado, con una leve sonrisa en la voz cuando corresponde. "
    "Ritmo tranquilo pero vivo, con pausas naturales. La pregunta final, más despacio, invitando "
    "a pensar. Acento rioplatense."
)

REFLEXION = (
    "Jesús está cansado, al mediodía, junto a un pozo. Y en lugar de esperar que alguien lo "
    "atienda, empieza él la conversación: dame de beber. Así de simple. Muchas veces creemos que "
    "para encontrarnos con Dios tenemos que estar en nuestro mejor momento. Pero acá Jesús se "
    "acerca en lo cotidiano, en la rutina de ir a buscar agua. ¿De qué tenés sed hoy?"
)

COMBINACIONES = [
    ("1-onyx-actual", "onyx", INSTR_VIEJA, INSTR_VIEJA),
    ("2-onyx-instrucciones-nuevas", "onyx", INSTR_LECTURA, INSTR_REFLEXION),
    ("3-cedar", "cedar", INSTR_LECTURA, INSTR_REFLEXION),
    ("4-ash", "ash", INSTR_LECTURA, INSTR_REFLEXION),
    ("5-ballad", "ballad", INSTR_LECTURA, INSTR_REFLEXION),
    ("6-marin-voz-femenina", "marin", INSTR_LECTURA, INSTR_REFLEXION),
]


def modelos_tts():
    try:
        r = requests.get("https://api.openai.com/v1/models", timeout=30,
                         headers={"Authorization": f"Bearer {os.environ['OPENAI_API_KEY']}"})
        r.raise_for_status()
        return sorted(m["id"] for m in r.json()["data"] if "tts" in m["id"])
    except Exception as e:
        return [f"(no se pudo listar: {e})"]


def main():
    config = json.loads((RAIZ / "config.json").read_text(encoding="utf-8"))
    evangelios = json.loads((RAIZ / "data" / "evangelios.json").read_text(encoding="utf-8"))
    lectura = " ".join(narrador._suavizar(t) for _, _, t in extraer_versiculos(evangelios, "JHN", "4:5-15"))
    intro = "Evangelio según san Juan. Capítulo 4, versículos 5 al 15. Jesús y la mujer samaritana."
    print("Modelos de voz disponibles:", ", ".join(modelos_tts()))

    salida = RAIZ / "muestras"
    salida.mkdir(exist_ok=True)
    for nombre, voz, instr_lectura, instr_reflexion in COMBINACIONES:
        cfg = dict(config["tts"], openai_voz=voz)
        try:
            with tempfile.TemporaryDirectory() as tmp:
                tmp = Path(tmp)
                partes = [
                    (intro, instr_lectura), (None, 1.0), (lectura, instr_lectura), (None, 1.5),
                    ("Una breve reflexión.", instr_reflexion), (None, 0.6), (REFLEXION, instr_reflexion),
                ]
                archivos = []
                for i, (texto, extra) in enumerate(partes):
                    f = tmp / f"{i}.mp3"
                    if texto is None:
                        narrador._silencio(extra, f)
                    else:
                        narrador._openai(texto, dict(cfg, openai_instrucciones=extra), f)
                    archivos.append(f)
                lista = tmp / "lista.txt"
                lista.write_text("".join(f"file '{f}'\n" for f in archivos))
                subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
                                "-i", str(lista), "-af", "aresample=44100,loudnorm=I=-16:TP=-1.5",
                                "-ac", "1", "-c:a", "libmp3lame", "-b:a", "96k",
                                str(salida / f"{nombre}.mp3")], check=True)
            print("OK", nombre)
        except Exception as e:
            print("FALLÓ", nombre, "->", e)


if __name__ == "__main__":
    main()
