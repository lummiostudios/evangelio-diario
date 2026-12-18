"""Agente 2 — Narrador.

Convierte el pasaje en un MP3: intro (referencia y título), lectura y cierre,
con pausas entre las partes. Requiere ffmpeg instalado.

Proveedores de voz (config.json -> tts.proveedor):
    "edge"    gratis, sin clave (voces neuronales de Microsoft vía edge-tts)
    "azure"   requiere AZURE_SPEECH_KEY
    "openai"  requiere OPENAI_API_KEY
Si el proveedor principal falla y existe OPENAI_API_KEY, se usa OpenAI de respaldo.
"""
import asyncio
import os
import subprocess
import tempfile
from pathlib import Path
from xml.sax.saxutils import escape

import requests

MAX_CARACTERES = 3000  # bloque de lectura
LIMITE_POR_PEDIDO = 900  # textos más cortos por pedido = menos omisiones del modelo de voz
# Pausas (segundos). Se pueden cambiar en config.json -> "pausas".
PAUSAS_POR_DEFECTO = {
    "tras_intro": 1.2,
    "antes_reflexion": 2.0,
    "tras_presentacion": 0.6,
    "entre_turnos": 0.35,
    "antes_cierre": 1.5,
    "entre_partes": 0.0,
}
RECORTE = ("silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.06,areverse,"
           "silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.06,areverse")
CARACTERES_POR_SEG_MAX = 24  # más rápido que esto = el modelo se salteó texto


def _partir(texto: str, limite: int) -> list:
    """Divide un texto largo en trozos de hasta `limite` caracteres, cortando
    entre oraciones (o entre frases separadas por coma si no queda otra)."""
    import re
    if len(texto) <= limite:
        return [texto]
    oraciones = re.split(r"(?<=[.!?])\s+", texto)
    piezas = []
    for o in oraciones:
        if len(o) <= limite:
            piezas.append(o)
        else:
            piezas += re.split(r"(?<=,)\s+", o)
    trozos, actual = [], ""
    for p in piezas:
        if actual and len(actual) + len(p) + 1 > limite:
            trozos.append(actual)
            actual = ""
        actual = f"{actual} {p}".strip()
    if actual:
        trozos.append(actual)
    return trozos


def _suavizar(texto: str) -> str:
    """La RV1909 usa muchos ':' y ';' que la voz convierte en pausas largas
    y entrecortadas. Se pasan a comas, salvo los ':' que introducen un diálogo
    (seguidos de mayúscula o de signo de pregunta/exclamación)."""
    import re
    texto = texto.replace(";", ",")
    texto = re.sub(r":\s+(?![A-ZÁÉÍÓÚÑ¿¡])", ", ", texto)
    return texto


def _trozos(versiculos: list) -> list:
    """Agrupa versículos en bloques de hasta MAX_CARACTERES."""
    bloques, actual = [], ""
    for _, _, texto in versiculos:
        if actual and len(actual) + len(texto) + 1 > MAX_CARACTERES:
            bloques.append(actual)
            actual = ""
        actual = f"{actual} {_suavizar(texto)}".strip()
    if actual:
        bloques.append(actual)
    return bloques


def _azure(texto: str, cfg: dict, destino: Path) -> None:
    clave = os.environ["AZURE_SPEECH_KEY"]
    region = cfg["azure_region"]
    voz = cfg["azure_voz"]
    idioma = "-".join(voz.split("-")[:2])
    ssml = (
        f'<speak version="1.0" xml:lang="{idioma}">'
        f'<voice name="{voz}"><prosody rate="{cfg.get("azure_velocidad", "0%")}">'
        f"{escape(texto)}</prosody></voice></speak>"
    )
    r = requests.post(
        f"https://{region}.tts.speech.microsoft.com/cognitiveservices/v1",
        headers={
            "Ocp-Apim-Subscription-Key": clave,
            "Content-Type": "application/ssml+xml",
            "X-Microsoft-OutputFormat": "audio-24khz-96kbitrate-mono-mp3",
            "User-Agent": "evangelio-diario",
        },
        data=ssml.encode("utf-8"),
        timeout=120,
    )
    r.raise_for_status()
    destino.write_bytes(r.content)


def _edge(texto: str, cfg: dict, destino: Path) -> None:
    import edge_tts

    async def _generar():
        com = edge_tts.Communicate(
            texto, cfg.get("edge_voz", "es-UY-MateoNeural"),
            rate=cfg.get("edge_velocidad", "-5%"),
        )
        await com.save(str(destino))

    for intento in range(3):
        try:
            asyncio.run(_generar())
            if destino.exists() and destino.stat().st_size > 0:
                return
        except Exception as e:  # reintenta ante cortes de red
            if intento == 2:
                raise
            print(f"[narrador]   edge-tts falló ({e}); reintentando...")
    raise RuntimeError("edge-tts no devolvió audio")


def _openai(texto: str, cfg: dict, destino: Path) -> None:
    r = requests.post(
        "https://api.openai.com/v1/audio/speech",
        headers={"Authorization": f"Bearer {os.environ['OPENAI_API_KEY']}"},
        json={
            "model": cfg["openai_modelo"],
            "voice": cfg["openai_voz"],
            "input": texto,
            "instructions": cfg.get("openai_instrucciones", ""),
            "response_format": "mp3",
        },
        timeout=180,
    )
    r.raise_for_status()
    destino.write_bytes(r.content)


def _elevenlabs(texto: str, cfg: dict, destino: Path) -> None:
    voz = cfg["elevenlabs_voz"]
    r = requests.post(
        f"https://api.elevenlabs.io/v1/text-to-speech/{voz}",
        params={"output_format": "mp3_44100_128"},
        headers={"xi-api-key": os.environ["ELEVENLABS_API_KEY"]},
        json={
            "text": texto,
            "model_id": cfg.get("elevenlabs_modelo", "eleven_v3"),
            "language_code": "es",
            "voice_settings": {
                "stability": float(cfg.get("elevenlabs_estabilidad", 0.5)),
                "similarity_boost": 0.75,
            },
        },
        timeout=300,
    )
    if not r.ok:
        raise RuntimeError(f"ElevenLabs {r.status_code}: {r.text[:300]}")
    destino.write_bytes(r.content)


def _silencio(segundos: float, destino: Path) -> None:
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi",
         "-i", "anullsrc=r=24000:cl=mono", "-t", str(segundos),
         "-c:a", "libmp3lame", "-b:a", "64k", str(destino)],
        check=True,
    )


def cfg_para(cfg: dict, modo: str) -> dict:
    """Instrucciones de voz distintas para la lectura y para la reflexión."""
    instrucciones = (cfg.get(f"openai_instrucciones_{modo}")
                     or (modo == "dialogo" and cfg.get("openai_instrucciones_reflexion"))
                     or cfg.get("openai_instrucciones", ""))
    return dict(cfg, openai_instrucciones=instrucciones)


def narrar(pasaje, config: dict, destino: Path, reflexion=None) -> float:
    """`reflexion` puede ser un texto (una voz) o una lista de turnos
    [("A", texto), ("B", texto), ...] (conversación de los domingos)."""
    """Genera el MP3 final en `destino`. Devuelve la duración en segundos."""
    cfg = config["tts"]
    principal = {"edge": _edge, "azure": _azure, "openai": _openai,
                 "elevenlabs": _elevenlabs}[cfg["proveedor"]]

    def _una_vez(texto, cfg, destino):
        try:
            principal(texto, cfg, destino)
        except Exception as e:
            if cfg["proveedor"] != "openai" and os.environ.get("OPENAI_API_KEY"):
                print(f"[narrador]   {cfg['proveedor']} falló ({e}); uso OpenAI de respaldo")
                _openai(texto, cfg, destino)
            else:
                raise

    def _verificado(texto, cfg, destino):
        """Los modelos de voz a veces se saltean partes de un texto. Si el audio
        dura mucho menos de lo esperable para su largo, se vuelve a generar."""
        minimo = len(texto) / CARACTERES_POR_SEG_MAX
        for intento in range(1, 4):
            _una_vez(texto, cfg, destino)
            seg = duracion(destino)
            if len(texto) < 150 or seg >= minimo:
                return
            print(f"[narrador]   audio sospechosamente corto ({seg:.0f}s para {len(texto)} "
                  f"caracteres, intento {intento}); se regenera")
        print("[narrador]   AVISO: el audio sigue corto tras 3 intentos; se usa igual")

    pausas = {**PAUSAS_POR_DEFECTO, **(config.get("pausas") or {})}

    def sintetizar(texto, cfg, destino):
        """Genera `destino` (WAV). Si el texto es largo lo pide en partes y las une;
        opcionalmente recorta el silencio que el modelo deja al inicio y al final
        de cada parte, para que no queden huecos en las costuras."""
        partes = _partir(texto, int(cfg.get("limite_por_pedido", LIMITE_POR_PEDIDO)))
        clips = []
        for k, p in enumerate(partes):
            t = destino.with_name(f"{destino.stem}_{k}.mp3")
            _verificado(p, cfg, t)
            clips.append(t)
        recortar = cfg.get("recortar_silencios", False)
        entre = float(pausas["entre_partes"])
        entradas = sum((["-i", str(c)] for c in clips), [])
        filtro, etiquetas = "", []
        for k in range(len(clips)):
            filtro += f"[{k}:a]aresample=44100,aformat=channel_layouts=mono"
            if recortar:
                filtro += "," + RECORTE
            filtro += f"[c{k}];"
            if k and entre > 0:
                filtro += f"aevalsrc=0:s=44100:d={entre}[p{k}];"
                etiquetas.append(f"[p{k}]")
            etiquetas.append(f"[c{k}]")
        filtro += "".join(etiquetas) + f"concat=n={len(etiquetas)}:v=0:a=1[out]"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *entradas,
                        "-filter_complex", filtro, "-map", "[out]", str(destino)], check=True)

    encabezado = pasaje.ocasion or pasaje.tiempo
    intro = config["intro"].format(
        encabezado=f"{encabezado}. " if encabezado else "",
        libro=pasaje.libro,
        referencia_hablada=pasaje.referencia_hablada,
        titulo=pasaje.titulo,
    )
    cfg_ref = config.get("reflexion") or {}
    voces = (cfg_ref.get("domingo") or {}).get("voces", {})
    partes = [("voz", intro), ("pausa", pausas["tras_intro"])]
    partes += [("voz", t) for t in _trozos(pasaje.versiculos)]
    if isinstance(reflexion, list):
        titulo_ref = (cfg_ref.get("domingo") or {}).get("presentacion", "Conversamos sobre el evangelio de hoy.")
        partes += [("pausa", pausas["antes_reflexion"]), ("voz_ref", titulo_ref),
                   ("pausa", pausas["tras_presentacion"])]
        for k, (hablante, texto) in enumerate(reflexion):
            if k:
                partes.append(("pausa", pausas["entre_turnos"]))
            partes.append(("voz_dialogo", texto, voces.get(hablante)))
    elif reflexion:
        if cfg_ref.get("formato") == "interpretacion":
            titulo_ref = cfg_ref.get("presentacion_interpretacion",
                                     "Para entender el pasaje y llevarlo a la vida.")
        else:
            titulo_ref = cfg_ref.get("presentacion", "Reflexión.")
        partes += [("pausa", pausas["antes_reflexion"]), ("voz_ref", titulo_ref),
                   ("pausa", pausas["tras_presentacion"]), ("voz_ref", reflexion)]
    if config.get("cierre"):
        partes += [("pausa", pausas["antes_cierre"]), ("voz_ref", config["cierre"])]

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        archivos = []
        for i, (tipo, valor, *extra) in enumerate(partes):
            f = tmp / f"{i:03d}.{'wav' if tipo.startswith('voz') else 'mp3'}"
            if tipo.startswith("voz"):
                modo = {"voz": "lectura", "voz_ref": "reflexion", "voz_dialogo": "dialogo"}[tipo]
                cfg_voz = cfg_para(cfg, modo)
                if extra and extra[0]:  # voz propia de cada hablante en el diálogo
                    cfg_voz = dict(cfg_voz, **extra[0])
                sintetizar(valor, cfg_voz, f)
            else:
                _silencio(valor, f)
            archivos.append(f)

        # 1) Unir todas las partes de voz en un solo WAV
        voz = tmp / "voz.wav"
        entradas = sum((["-i", str(f)] for f in archivos), [])
        filtro = "".join(f"[{i}:a]aresample=44100,aformat=channel_layouts=mono[a{i}];"
                         for i in range(len(archivos)))
        filtro += "".join(f"[a{i}]" for i in range(len(archivos)))
        filtro += f"concat=n={len(archivos)}:v=0:a=1"
        tempo = float(cfg.get("tempo", 1.0))
        if abs(tempo - 1.0) > 0.001:  # acelera sin cambiar el tono de la voz
            filtro += f",atempo={tempo}"
        filtro += "[out]"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *entradas,
                        "-filter_complex", filtro, "-map", "[out]", str(voz)], check=True)

        # 2) Mezclar con la música (si hay) y normalizar: MP3 mono 64 kbps
        destino.parent.mkdir(parents=True, exist_ok=True)
        salida = ["-ac", "1", "-ar", "44100", "-c:a", "libmp3lame", "-b:a", "64k", str(destino)]
        musica = _ruta_musica(config)
        if musica:
            filtro, entradas = _mezcla_con_musica(voz, musica, config["musica"])
        else:
            entradas = ["-i", str(voz)]
            filtro = "[0:a]loudnorm=I=-16:TP=-1.5:LRA=11[out]"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *entradas,
                        "-filter_complex", filtro, "-map", "[out]", *salida], check=True)
    return duracion(destino)


def _ruta_musica(config: dict):
    cfg = config.get("musica") or {}
    if not cfg.get("activa", False):
        return None
    ruta = Path(__file__).resolve().parent.parent / cfg.get("archivo", "assets/musica.mp3")
    if not ruta.exists():
        print(f"[narrador]   No encuentro {ruta.name}: episodio sin música.")
        return None
    return ruta


def _mezcla_con_musica(voz: Path, musica: Path, cfg: dict):
    """La música entra sola unos segundos, baja mientras se habla
    y vuelve a subir al final antes de desvanecerse."""
    entrada = float(cfg.get("segundos_entrada", 4))
    salida = float(cfg.get("segundos_salida", 5))
    alto = float(cfg.get("volumen_entrada", 0.45))
    bajo = float(cfg.get("volumen_fondo", 0.10))
    d = duracion(voz)
    total = entrada + d + salida
    rampa = 1.5
    vol = (f"if(lt(t,{entrada - rampa}),{alto},"
           f"if(lt(t,{entrada}),{alto}-({alto}-{bajo})*(t-{entrada - rampa})/{rampa},"
           f"if(lt(t,{entrada + d}),{bajo},"
           f"if(lt(t,{entrada + d + rampa}),{bajo}+({alto}-{bajo})*(t-{entrada + d})/{rampa},{alto}))))")
    filtro = (
        f"[0:a]aformat=channel_layouts=mono,adelay={int(entrada * 1000)}:all=1,"
        f"apad,atrim=0:{total:.3f}[v];"
        f"[1:a]aresample=44100,aformat=channel_layouts=mono,atrim=0:{total:.3f},"
        f"volume='{vol}':eval=frame,afade=t=in:d=1.5,"
        f"afade=t=out:st={total - 3:.3f}:d=3[m];"
        f"[v][m]amix=inputs=2:duration=first:normalize=0,"
        f"loudnorm=I=-16:TP=-1.5:LRA=11[out]"
    )
    entradas = ["-i", str(voz), "-stream_loop", "-1", "-i", str(musica)]
    return filtro, entradas


def duracion(mp3: Path) -> float:
    salida = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=nw=1:nk=1", str(mp3)],
        capture_output=True, text=True, check=True,
    )
    return float(salida.stdout.strip())
