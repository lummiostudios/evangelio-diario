"""Genera el mismo episodio en varias variantes de voz/ritmo para compararlas.
Usa exactamente el mismo texto en todas (incluida la reflexión ya publicada
de esa fecha, si existe). No publica nada: deja los MP3 en muestras/.

Uso: python tools/variantes.py --fecha 2026-12-13
"""
import argparse
import copy
import json
import sys
from datetime import date
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
from agentes import narrador, reflexion, selector  # noqa: E402

INSTR_B = {
    "openai_instrucciones_lectura": (
        "Leé este pasaje del evangelio como un buen locutor de radio que lo cuenta con naturalidad: "
        "ritmo ágil y fluido, el de una lectura en voz alta bien hecha, sin arrastrar las palabras ni "
        "hacer pausas largas. Variá la entonación según el sentido: la narración, clara y con movimiento; "
        "los diálogos, con la intención de cada personaje. Expresivo pero sobrio: sin teatralizar, sin "
        "tono de sermón y sin solemnidad. Acento rioplatense suave."),
    "openai_instrucciones_reflexion": (
        "Hablá con naturalidad, como alguien que le comenta algo a un amigo: ritmo de conversación "
        "normal, ágil, sin pausas largas ni hablar despacio. Cálido, con variación de tono y una leve "
        "sonrisa en la voz. Acento rioplatense."),
    "openai_instrucciones_dialogo": (
        "Estás en una charla real y fluida con otra persona: respondé enseguida y con naturalidad a lo "
        "que acaba de decir, a ritmo de conversación normal, sin pausas largas ni lentitud. Variá el "
        "tono: curiosidad en las preguntas, convicción en las afirmaciones. Cálido y espontáneo, sin "
        "teatralizar. Acento rioplatense."),
    "limite_por_pedido": 2000,
    "recortar_silencios": True,
}
PAUSAS_B = {"tras_intro": 0.8, "antes_reflexion": 1.2, "tras_presentacion": 0.4,
            "entre_turnos": 0.15, "antes_cierre": 1.0, "entre_partes": 0.2}

VARIANTES = {
    "A-actual": ({}, {}),
    "B-sin-costuras-ritmo-natural": (INSTR_B, PAUSAS_B),
    "C-igual-que-B-8-por-ciento-mas-rapido": ({**INSTR_B, "tempo": 1.08}, PAUSAS_B),
}


def reflexion_publicada(fecha: date):
    reg = RAIZ / "docs" / "episodios.json"
    for e in json.loads(reg.read_text(encoding="utf-8")) if reg.exists() else []:
        if e["fecha"] == fecha.isoformat() and e.get("reflexion"):
            if e.get("reflexion_conversada"):
                turnos = []
                for linea in e["reflexion"].splitlines():
                    quien, _, texto = linea.partition(": ")
                    turnos.append(("A" if quien == "Voz 1" else "B", texto))
                return turnos
            return e["reflexion"]
    return None


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--fecha", required=True)
    fecha = date.fromisoformat(p.parse_args().fecha)
    base = json.loads((RAIZ / "config.json").read_text(encoding="utf-8"))
    pasaje = selector.elegir(fecha, base)
    texto_ref = reflexion_publicada(fecha) or reflexion.generar(pasaje, base, fecha)
    caracteres = len(pasaje.texto) + len(reflexion.como_texto(texto_ref))
    salida = RAIZ / "muestras"
    salida.mkdir(exist_ok=True)
    print(f"{fecha}: {pasaje.referencia} — {caracteres} caracteres de texto")
    for nombre, (tts, pausas) in VARIANTES.items():
        config = copy.deepcopy(base)
        config["tts"].update(tts)
        config["pausas"] = {**config.get("pausas", {}), **pausas}
        destino = salida / f"{nombre}.mp3"
        seg = narrador.narrar(pasaje, config, destino, texto_ref)
        musica = 9 if (config.get("musica") or {}).get("activa") else 0
        print(f"OK {nombre}: {seg / 60:.1f} min, ~{caracteres / (seg - musica):.1f} caracteres/seg")


if __name__ == "__main__":
    main()
