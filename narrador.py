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

MAX_CARACTERES = 3000  # por pedido al TTS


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


def _silencio(segundos: float, destino: Path) -> None:
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi",
         "-i", "anullsrc=r=24000:cl=mono", "-t", str(segundos),
         "-c:a", "libmp3lame", "-b:a", "64k", str(destino)],
        check=True,
    )


def narrar(pasaje, config: dict, destino: Path) -> float:
    """Genera el MP3 final en `destino`. Devuelve la duración en segundos."""
    cfg = config["tts"]
    principal = {"edge": _edge, "azure": _azure, "openai": _openai}[cfg["proveedor"]]

    def sintetizar(texto, cfg, destino):
        try:
            principal(texto, cfg, destino)
        except Exception as e:
            if cfg["proveedor"] != "openai" and os.environ.get("OPENAI_API_KEY"):
                print(f"[narrador]   {cfg['proveedor']} falló ({e}); uso OpenAI de respaldo")
                _openai(texto, cfg, destino)
            else:
                raise

    encabezado = pasaje.ocasion or pasaje.tiempo
    intro = config["intro"].format(
        encabezado=f"{encabezado}. " if encabezado else "",
        libro=pasaje.libro,
        referencia_hablada=pasaje.referencia_hablada,
        titulo=pasaje.titulo,
    )
    partes = [("voz", intro), ("pausa", 1.2)]
    partes += [("voz", t) for t in _trozos(pasaje.versiculos)]
    if config.get("cierre"):
        partes += [("pausa", 1.2), ("voz", config["cierre"])]

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        archivos = []
        for i, (tipo, valor) in enumerate(partes):
            f = tmp / f"{i:03d}.mp3"
            if tipo == "voz":
                sintetizar(valor, cfg, f)
            else:
                _silencio(valor, f)
            archivos.append(f)

        # Unir todo y normalizar volumen: MP3 mono 64 kbps (ideal para voz)
        entradas = sum((["-i", str(f)] for f in archivos), [])
        filtro = "".join(f"[{i}:a]" for i in range(len(archivos)))
        filtro += f"concat=n={len(archivos)}:v=0:a=1,loudnorm=I=-16:TP=-1.5:LRA=11[out]"
        destino.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            ["ffmpeg", "-y", "-loglevel", "error", *entradas,
             "-filter_complex", filtro, "-map", "[out]",
             "-ac", "1", "-ar", "44100", "-c:a", "libmp3lame", "-b:a", "64k",
             str(destino)],
            check=True,
        )
    return duracion(destino)


def duracion(mp3: Path) -> float:
    salida = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=nw=1:nk=1", str(mp3)],
        capture_output=True, text=True, check=True,
    )
    return float(salida.stdout.strip())
