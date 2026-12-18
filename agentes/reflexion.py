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


INSTRUCCIONES_INTERPRETACION = """Preparás el comentario diario de un podcast que lee un pasaje de los evangelios cada mañana.
El comentario se escucha inmediatamente después de la lectura, con voz sintética.

Escribí un texto corrido de {min_palabras} a {max_palabras} palabras con dos movimientos que fluyan uno en el otro, sin anunciarlos ni titularlos:
1. Ayudar a entender el pasaje: en qué situación ocurre, quién habla y a quién; las costumbres o imágenes de la época que hacen falta para entenderlo; y cuál es el sentido central de lo que se cuenta, es decir, qué quiso transmitir.
2. Llevarlo a la vida: a partir de ese sentido, una reflexión con un ejemplo cotidiano, concreto y sencillo, que termine con una pregunta breve para meditar durante el día.

Enfoque equilibrado: combiná el contexto histórico, el sentido espiritual y su alcance práctico, sin inclinarte demasiado por ninguno.
Estilo: {estilo}
Reglas:
- Palabras antiguas de la traducción de 1909: explicá como máximo dos o tres, solo las que un oyente de hoy no entendería y que cambian el sentido del pasaje. Omití las obvias (por ejemplo "priesa", "salutación" o "hinchió"). Explicalas de pasada, dentro de la frase, nunca en una lista ni una detrás de otra.
- Explicá lo que tiene consenso amplio entre los estudiosos y las distintas tradiciones cristianas. Si el pasaje se interpreta de maneras diferentes, decilo en una frase sencilla, sin tomar partido.
- No inventes datos: nada de fechas, cifras, nombres ni costumbres de los que no estés seguro. Mejor decir menos que decir algo falso.
- El paso de entender a reflexionar tiene que ser natural, sin frases como "ahora reflexionemos" o "pasemos a nuestra vida".
- Solo texto corrido para leer en voz alta: sin títulos, viñetas, emojis, comillas largas ni abreviaturas (nada de "v." o "cf.").
- No vuelvas a leer el pasaje completo; podés citar frases cortas.
- Tono cálido, sereno y cercano; evitá temas polémicos.
- No empieces con fórmulas como "En este pasaje" o "Hoy reflexionamos".
- Devolvé únicamente el texto."""

ORDEN_DIALOGO_INTERPRETACION = """
Orden de la conversación: primero ayudan a entender el pasaje (la situación, las costumbres de la época que hacen falta y qué quiso transmitir; de las palabras antiguas de la traducción de 1909 aclaran como máximo dos o tres, solo las que no se entienden y cambian el sentido, de pasada), con enfoque equilibrado entre lo histórico, lo espiritual y lo práctico; después, sin cortes bruscos, lo llevan a la vida. Si el pasaje se interpreta de maneras distintas entre las tradiciones cristianas, lo mencionan sin tomar partido."""

INSTRUCCIONES_DIALOGO = """Preparás la reflexión especial de los domingos de un podcast que lee un pasaje de los evangelios cada mañana.
Es una conversación breve entre dos personas, A y B, que se escucha inmediatamente después de la lectura, con voces sintéticas.

Escribí un diálogo de {min_palabras} a {max_palabras} palabras en total, de 10 a 16 intervenciones, que:
- arranque directo en el pasaje, con algo concreto que llama la atención del texto,
- explore una sola idea central, fiel al texto, con el contexto necesario para entenderlo,
- la baje a la vida cotidiana con uno o dos ejemplos concretos y sencillos,
- termine con una pregunta para que el oyente la medite durante el día.

Los personajes: A conoce bien los evangelios, pero no da clase; B pone las preguntas, dudas y objeciones que tendría cualquier oyente, y también aporta ideas propias desde su experiencia. Los dos piensan juntos; nadie sermonea al otro.
Estilo: {estilo}
Reglas:
- Formato estricto: cada intervención en una línea nueva que empieza con "A:" o "B:". Nada más fuera de esas líneas.
- Cada intervención, de una a cuatro oraciones. Que se respondan de verdad: retomar lo que dijo el otro, no turnarse monólogos.
- Prohibido el relleno: nada de "¡Qué interesante!", "¡Totalmente!", "¡Exacto!", "¡Qué lindo lo que decís!", risas ni saludos.
- No se llaman por nombre ni se presentan.
- Solo texto para leer en voz alta: sin emojis, acotaciones entre paréntesis, viñetas ni abreviaturas.
- Tono cálido, sereno y respetuoso de las distintas tradiciones cristianas; evitá temas polémicos.
- No inventes datos históricos; si no estás seguro de algo, no lo digas.
- No vuelvas a leer el pasaje completo; podés citar frases cortas."""


def _llamar_claude(clave: str, modelo: str, sistema: str, pedido: str, max_tokens: int) -> str:
    r = requests.post(
        "https://api.anthropic.com/v1/messages",
        headers={
            "x-api-key": clave,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        },
        json={
            "model": modelo,
            "max_tokens": max_tokens,
            "system": sistema,
            "messages": [{"role": "user", "content": pedido}],
        },
        timeout=180,
    )
    r.raise_for_status()
    datos = r.json()
    texto = "".join(b.get("text", "") for b in datos["content"] if b.get("type") == "text").strip()
    tipos = [b.get("type") for b in datos["content"]]
    print(f"[reflexion]  modelo={datos.get('model')} fin={datos.get('stop_reason')} bloques={tipos} "
          f"tokens_salida={datos.get('usage', {}).get('output_tokens')}")
    # Si la respuesta se cortó por largo, no sirve: se pide de nuevo
    if datos.get("stop_reason") == "max_tokens" or not texto:
        raise RuntimeError(f"respuesta incompleta (stop_reason={datos.get('stop_reason')})")
    return texto


def _parsear_dialogo(texto: str) -> list:
    turnos = []
    for linea in texto.splitlines():
        m = re.match(r"^\s*\**\s*([AB])\s*\**\s*:\s*(.+)$", linea)
        if m:
            frase = re.sub(r"\([^)]*\)", "", m.group(2))
            frase = re.sub(r"[*_#>`]", "", frase)
            frase = re.sub(r"\s+", " ", frase).strip()
            if frase:
                turnos.append((m.group(1), frase))
    return turnos


def _dialogo(pasaje, config: dict, clave: str):
    cfg = config["reflexion"]
    dom = cfg.get("domingo") or {}
    contexto = pasaje.ocasion or pasaje.tiempo or "Tiempo Ordinario"
    pedido = (f"Momento del año litúrgico: {contexto}.\n"
              f"Pasaje: {pasaje.referencia} ({pasaje.titulo}), Reina-Valera 1909.\n\n"
              f"{pasaje.texto}")
    sistema = INSTRUCCIONES_DIALOGO.format(
        min_palabras=dom.get("min_palabras", 320),
        max_palabras=dom.get("max_palabras", 420),
        estilo=cfg.get("estilo", "español rioplatense, con voseo, sencillo y cercano."),
    )
    if cfg.get("formato") == "interpretacion":
        sistema += ORDEN_DIALOGO_INTERPRETACION
    for intento in range(2):
        try:
            texto = _llamar_claude(clave, cfg.get("modelo", "claude-sonnet-5-5"), sistema, pedido, 16000)
        except Exception as e:
            print(f"[reflexion]  {e} (intento {intento + 1}).")
            continue
        turnos = _parsear_dialogo(texto)
        hablantes = {h for h, _ in turnos}
        if len(turnos) >= 6 and hablantes == {"A", "B"}:
            palabras = sum(len(t.split()) for _, t in turnos)
            print(f"[reflexion]  Diálogo de domingo: {len(turnos)} intervenciones, {palabras} palabras.")
            return turnos
        print(f"[reflexion]  El diálogo no vino en el formato esperado (intento {intento + 1}). "
              f"Comienzo: {texto[:300]!r}")
    return None


def como_texto(reflexion) -> str:
    """Versión escrita de la reflexión (para la descripción del episodio)."""
    if isinstance(reflexion, list):
        return "\n".join(f"{'Voz 1' if h == 'A' else 'Voz 2'}: {t}" for h, t in reflexion)
    return reflexion or ""


def es_domingo_especial(fecha, config: dict) -> bool:
    dom = (config.get("reflexion") or {}).get("domingo") or {}
    return bool(fecha and dom.get("activa", False) and fecha.weekday() == 6)


def generar(pasaje, config: dict, fecha=None):
    """Devuelve la reflexión: un texto (días de semana), una lista de turnos
    [("A", texto), ("B", texto), ...] (domingos), o None si no se pudo generar."""
    cfg = config.get("reflexion") or {}
    if not cfg.get("activa", False):
        return None
    clave = os.environ.get("ANTHROPIC_API_KEY")
    if not clave:
        print("[reflexion]  Sin ANTHROPIC_API_KEY: episodio sin reflexión.")
        return None

    if es_domingo_especial(fecha, config):
        try:
            turnos = _dialogo(pasaje, config, clave)
            if turnos:
                return turnos
        except Exception as e:
            print(f"[reflexion]  Falló el diálogo de domingo ({e}); uso la reflexión breve.")

    contexto = pasaje.ocasion or pasaje.tiempo or "Tiempo Ordinario"
    pedido = (f"Momento del año litúrgico: {contexto}.\n"
              f"Pasaje: {pasaje.referencia} ({pasaje.titulo}), Reina-Valera 1909.\n\n"
              f"{pasaje.texto}")
    interpretar = cfg.get("formato") == "interpretacion"
    sistema = (INSTRUCCIONES_INTERPRETACION if interpretar else INSTRUCCIONES).format(
        min_palabras=cfg.get("min_palabras_interpretacion", 280) if interpretar else cfg.get("min_palabras", 170),
        max_palabras=cfg.get("max_palabras_interpretacion", 360) if interpretar else cfg.get("max_palabras", 230),
        estilo=cfg.get("estilo", "español rioplatense, con voseo, sencillo y cercano."),
    )
    texto = None
    for intento in range(2):
        try:
            texto = _llamar_claude(clave, cfg.get("modelo", "claude-sonnet-5-5"), sistema, pedido, 8000)
            break
        except Exception as e:
            print(f"[reflexion]  No se pudo generar ({e}) (intento {intento + 1}).")
    if not texto:
        print("[reflexion]  Episodio sin reflexión.")
        return None

    # Limpieza por si viene algún formato markdown
    texto = re.sub(r"[*_#>`]", "", texto)
    texto = re.sub(r"\s+", " ", texto).strip()
    print(f"[reflexion]  {len(texto.split())} palabras.")
    return texto or None
