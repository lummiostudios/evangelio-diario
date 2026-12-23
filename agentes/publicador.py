"""Agente 3 — Publicador.

Registra el episodio en docs/episodios.json y regenera docs/feed.xml
(el RSS que lee Spotify). La carpeta docs/ se publica con GitHub Pages,
así que el MP3 y el feed quedan accesibles en `url_base`.
"""
import json
from datetime import date, datetime
from email.utils import format_datetime
from pathlib import Path
from xml.sax.saxutils import escape
from zoneinfo import ZoneInfo

from agentes.reflexion import como_texto as reflexion_texto

DOCS = Path(__file__).resolve().parent.parent / "docs"
REGISTRO = DOCS / "episodios.json"


def cargar_registro() -> list:
    if REGISTRO.exists():
        return json.loads(REGISTRO.read_text(encoding="utf-8"))
    return []


def ya_publicado(fecha: date) -> bool:
    return any(e["fecha"] == fecha.isoformat() for e in cargar_registro())


def registrar(fecha: date, pasaje, mp3: Path, segundos: float, reflexion: str = None) -> None:
    episodios = []
    for e in cargar_registro():
        if e["fecha"] == fecha.isoformat():
            viejo = DOCS / e["archivo"]
            if viejo.exists() and viejo != mp3:
                viejo.unlink()
        else:
            episodios.append(e)
    episodios.append({
        "fecha": fecha.isoformat(),
        "referencia": pasaje.referencia,
        "titulo": pasaje.titulo,
        "ocasion": pasaje.ocasion,
        "texto": pasaje.texto,
        "reflexion": reflexion_texto(reflexion),
        "reflexion_conversada": isinstance(reflexion, list),
        "archivo": f"episodios/{mp3.name}",
        "bytes": mp3.stat().st_size,
        "segundos": round(segundos),
    })
    episodios.sort(key=lambda e: e["fecha"])
    REGISTRO.write_text(json.dumps(episodios, ensure_ascii=False, indent=1), encoding="utf-8")


def _hms(segundos: int) -> str:
    h, resto = divmod(segundos, 3600)
    m, s = divmod(resto, 60)
    return f"{h:02d}:{m:02d}:{s:02d}"


def generar_feed(config: dict) -> Path:
    base = config["url_base"].rstrip("/")
    tz = ZoneInfo(config["zona_horaria"])
    hora, minuto = map(int, config["hora_publicacion"].split(":"))
    items = []
    for e in reversed(cargar_registro()):
        f = date.fromisoformat(e["fecha"])
        pub = datetime(f.year, f.month, f.day, hora, minuto, tzinfo=tz)
        titulo = f"{e['referencia']} · {e['titulo']}"
        if e.get("ocasion"):
            titulo = f"{e['ocasion']} · {titulo}"
        # Sin el texto leído: solo la referencia y qué trae el episodio
        encabezado = f"{e['ocasion']}. " if e.get("ocasion") else ""
        descripcion = (
            f"{encabezado}{e['referencia']}: {e['titulo']}.\n\n"
            "Lectura del evangelio y comentario para entenderlo, meditarlo y llevarlo a la vida"
            + (", hoy en formato de conversación." if e.get("reflexion_conversada") else ".")
            + "\n\nTexto bíblico: Reina-Valera 1909 (dominio público). "
            "Comentario y voces generados con inteligencia artificial."
        )
        items.append(f"""    <item>
      <title>{escape(titulo)}</title>
      <description>{escape(descripcion)}</description>
      <itunes:summary>{escape(descripcion)}</itunes:summary>
      <pubDate>{format_datetime(pub)}</pubDate>
      <guid isPermaLink="false">evangelio-{Path(e['archivo']).stem}</guid>
      <enclosure url="{base}/{e['archivo']}" length="{e['bytes']}" type="audio/mpeg"/>
      <itunes:duration>{_hms(e['segundos'])}</itunes:duration>
      <itunes:explicit>false</itunes:explicit>
      <itunes:episodeType>full</itunes:episodeType>
    </item>""")

    feed = f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd" xmlns:atom="http://www.w3.org/2005/Atom">
  <channel>
    <title>{escape(config['titulo'])}</title>
    <link>{base}/</link>
    <atom:link href="{base}/feed.xml" rel="self" type="application/rss+xml"/>
    <language>{config['idioma']}</language>
    <description>{escape(config['descripcion'])}</description>
    <itunes:summary>{escape(config['descripcion'])}</itunes:summary>
    <itunes:author>{escape(config['autor'])}</itunes:author>
    <itunes:owner>
      <itunes:name>{escape(config['autor'])}</itunes:name>
      <itunes:email>{escape(config['email'])}</itunes:email>
    </itunes:owner>
    <itunes:image href="{base}/portada.jpg"/>
    <image><url>{base}/portada.jpg</url><title>{escape(config['titulo'])}</title><link>{base}/</link></image>
    <itunes:category text="{escape(config['categoria'])}">
      <itunes:category text="{escape(config['subcategoria'])}"/>
    </itunes:category>
    <itunes:explicit>false</itunes:explicit>
    <itunes:type>episodic</itunes:type>
{chr(10).join(items)}
  </channel>
</rss>
"""
    destino = DOCS / "feed.xml"
    destino.write_text(feed, encoding="utf-8")
    return destino
