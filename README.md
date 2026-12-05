# Evangelio del día

Podcast automático: cada mañana se elige un pasaje de los evangelios, se narra con voz sintética y se publica en un feed RSS que Spotify (y Apple Podcasts, etc.) toma solo.

```
GitHub Actions (05:17 UY, todos los días)
  │
  ├─ agentes/selector.py    → elige la perícopa del día (216 en total, sin repetir hasta completar el ciclo)
  ├─ agentes/narrador.py    → TTS (Azure u OpenAI) + ffmpeg → docs/episodios/AAAA-MM-DD.mp3
  └─ agentes/publicador.py  → docs/episodios.json + docs/feed.xml
                                   │
                         GitHub Pages sirve docs/  →  Spotify lee feed.xml
```

Texto: **Reina-Valera 1909** (dominio público), con la ortografía modernizada (`á` → `a`, `fué` → `fue`) para que la voz lea natural. Se omiten las genealogías de Mateo 1 y Lucas 3.

## Puesta en marcha (unos 20 minutos)

1. **Crear el repositorio** en GitHub (público, para que Pages sea gratis) y subir esta carpeta.
2. **Editar `config.json`**: `autor`, `email` (Spotify envía ahí un código de verificación), `url_base` (`https://TU-USUARIO.github.io/NOMBRE-DEL-REPO`).
3. **Voz**: por defecto usa **edge-tts**, que es gratis y no necesita clave (voz uruguaya `es-UY-MateoNeural`). Es un servicio no oficial de Microsoft y podría dejar de funcionar algún día. Para tener respaldo, cargá opcionalmente el secreto `OPENAI_API_KEY` (*Settings → Secrets and variables → Actions*): si edge-tts falla, el episodio se genera con OpenAI. También se puede usar Azure Speech con `"proveedor": "azure"` y el secreto `AZURE_SPEECH_KEY`.
4. **Reflexión (opcional)**: para que cada episodio incluya una reflexión breve generada con Claude, creá una clave en console.anthropic.com (con unos USD 5 de crédito alcanza para meses) y cargala como secreto `ANTHROPIC_API_KEY`. Sin clave, el episodio sale igual, sin reflexión.
5. **Activar GitHub Pages**: *Settings → Pages → Deploy from a branch → main / docs*.
6. **Generar el primer episodio**: *Actions → Episodio diario → Run workflow*. Comprobá que `https://…/feed.xml` abra en el navegador.
7. **Dar de alta en Spotify**: en creators.spotify.com → *Add a new show → Find an existing show*, pegá la URL del `feed.xml` y confirmá con el código que llega al email. Desde ahí Spotify toma solo cada episodio nuevo.

## Comandos útiles (local)

```bash
pip install -r requirements.txt        # también hace falta ffmpeg
python main.py --proximos 14           # ver qué pasajes tocan las próximas 2 semanas
python main.py --fecha 2026-12-25 --solo-texto
python main.py                         # generar el episodio de hoy
python main.py --fecha 2026-12-05 --forzar   # regenerar uno (por ejemplo, tras cambiar la voz)
```

## Calendario litúrgico

El selector sigue el año litúrgico. La Pascua se calcula cada año, así que todas las fechas móviles se ajustan solas.

| Tiempo | Qué se lee |
|---|---|
| **Fiestas** (`data/calendario.txt`) | Lectura fija: Navidad, Epifanía, Ceniza, los domingos de Cuaresma y Adviento, cada día de Semana Santa y de la octava de Pascua, Ascensión, Pentecostés, Todos los Santos, etc. |
| **Adviento** | Espera y vigilancia: Juan el Bautista, anuncios del nacimiento, la venida del Señor |
| **Navidad** (hasta el Bautismo del Señor) | Infancia y comienzos del ministerio |
| **Cuaresma** | Conversión, oración, ayuno, parábolas de misericordia |
| **Pascua** (50 días) | Discursos de Juan, apariciones y misión |
| **Tiempo Ordinario** | Todo lo demás, salvo infancia, pasión y resurrección |

Dentro de cada tiempo no se repite ningún pasaje. En el Tiempo Ordinario (unos 225 días con 176 pasajes posibles) se repiten unos 45 por año.

## Personalizar

- **Fiestas**: `data/calendario.txt`. Se puede agregar cualquier fecha, por ejemplo `11-30 | MAT | 4:12-25 | San Andrés`, o una fecha móvil como `pascua+56`.
- **Pasajes por tiempo**: `data/temporadas.txt`.
- **Pasajes disponibles**: `data/pericopas.txt` (libro | rango | título).
- **Intro y cierre**: `config.json → intro / cierre`.
- **Voz y ritmo**: `tts.edge_voz` (por ejemplo `es-UY-ValentinaNeural`, `es-AR-TomasNeural`), `tts.edge_velocidad`.
- **Reflexión**: `config.json → reflexion` (largo, estilo, modelo, `"activa": false` para quitarla).
- **Música**: `config.json → musica` (volúmenes, segundos de entrada y salida, `"activa": false` para quitarla). `assets/musica.mp3` es una pista ambiental original generada con `tools/generar_musica.py`; se puede reemplazar por cualquier pista libre de derechos (por ejemplo, de la biblioteca de audio de YouTube o de Pixabay Music) con el mismo nombre.
- **Portada**: `docs/portada.jpg` (3000×3000). Se regenera con `tools/generar_portada.py`.

## Notas

- **Espacio**: cada episodio pesa unos 1,5 MB (64 kbps mono), así que un año suma unos 550 MB. Cuando el repo se acerque a 1 GB, conviene pasar los MP3 a Cloudflare R2 o S3 y cambiar la URL del `enclosure` en `publicador.py`.
- **Inactividad**: GitHub desactiva los cron de repos sin actividad durante 60 días. El commit diario del propio workflow cuenta como actividad, pero conviene revisar *Actions* de vez en cuando.
- **Transparencia**: la descripción del show aclara que la narración es sintética.
