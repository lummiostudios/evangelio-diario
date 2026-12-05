"""Agente opcional — Reflexión.

Pide a Claude (API de Anthropic) una reflexión breve sobre el pasaje del día,
pensada para ser leída en voz alta después de la lectura.
Requiere la variable de entorno ANTHROPIC_API_KEY. Si no está o la API falla,
el episodio se publica igual, sin reflexión.
"""
import os
import re

import requests

INSTRUCCIONES = """Preparás la reflexión diaria de un podcast que lee un pasaje de los evangelios cada mañana.
La reflexión se escucha inmediatamente después de la lectura, con voz sintética.

Escribí un texto de {min_palabras} a {max_palabras} palabras que:
- empiece con una o dos frases de contexto (qué está pasando, dónde, a quién habla Jesús),
- desarrolle una sola idea central del pasaje, fiel al texto,
- la acerque a la vida cotidiana con un ejemplo concreto y sencillo,
- termine con una pregunta breve para meditar durante el día.

Estilo: {estilo}
Reglas:
- Solo texto corrido para leer en voz alta: sin títulos, viñetas, emojis, comillas largas ni abreviaturas (nada de "v." o "cf.").
- No vuelvas a leer el pasaje completo; podés citar una frase corta.
- Tono cálido, sereno y respetuoso de las distintas tradiciones cristianas; evitá temas polémicos.
- No inventes datos históricos; si no estás seguro de algo, no lo digas.
- No empieces con fórmulas como "En este pasaje" o "Hoy reflexionamos".
- Devolvé únicamente el texto de la reflexión."""


def generar(pasaje, config: dict):
    """Devuelve el texto de la reflexión, o None si no se pudo generar."""
    cfg = config.get("reflexion") or {}
    if not cfg.get("activa", False):
        return None
    clave = os.environ.get("ANTHROPIC_API_KEY")
    if not clave:
        print("[reflexion]  Sin ANTHROPIC_API_KEY: episodio sin reflexión.")
        return None

    contexto = pasaje.ocasion or pasaje.tiempo or "Tiempo Ordinario"
    pedido = (f"Momento del año litúrgico: {contexto}.\n"
              f"Pasaje: {pasaje.referencia} ({pasaje.titulo}), Reina-Valera 1909.\n\n"
              f"{pasaje.texto}")
    try:
        r = requests.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": clave,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json={
                "model": cfg.get("modelo", "claude-sonnet-5-5"),
                "max_tokens": 1024,
                "system": INSTRUCCIONES.format(
                    min_palabras=cfg.get("min_palabras", 170),
                    max_palabras=cfg.get("max_palabras", 230),
                    estilo=cfg.get("estilo", "español rioplatense, con voseo, sencillo y cercano."),
                ),
                "messages": [{"role": "user", "content": pedido}],
            },
            timeout=120,
        )
        r.raise_for_status()
        texto = "".join(b.get("text", "") for b in r.json()["content"] if b.get("type") == "text")
    except Exception as e:
        print(f"[reflexion]  No se pudo generar ({e}); episodio sin reflexión.")
        return None

    # Limpieza por si viene algún formato markdown
    texto = re.sub(r"[*_#>`]", "", texto)
    texto = re.sub(r"\s+", " ", texto).strip()
    print(f"[reflexion]  {len(texto.split())} palabras.")
    return texto or None
