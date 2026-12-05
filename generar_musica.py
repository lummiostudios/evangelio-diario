"""Genera assets/musica.mp3: un fondo ambiental suave, original y sin derechos
de autor, que se repite sin cortes (loop). Se puede reemplazar por cualquier
otra pista libre de derechos con el mismo nombre.

Uso: python tools/generar_musica.py
"""
import subprocess
import wave
from pathlib import Path

import numpy as np
from scipy.signal import fftconvolve

SR = 44100
ACORDE_SEG = 8.0
# Re mayor: D(add9) - Bm7 - Gmaj7 - Asus4 (en Hz)
ACORDES = [
    [146.83, 220.00, 293.66, 369.99, 440.00],
    [123.47, 185.00, 246.94, 293.66, 440.00],
    [98.00, 196.00, 246.94, 293.66, 369.99],
    [110.00, 164.81, 220.00, 293.66, 329.63],
]
CAMPANAS = [587.33, 659.25, 739.99, 880.00, 987.77]  # notas agudas de la escala
CICLOS = 2

total = int(SR * ACORDE_SEG * len(ACORDES) * CICLOS)
t = np.arange(total) / SR
rng = np.random.default_rng(7)
mezcla = np.zeros((2, total))


def envolvente_circular(centro, ancho):
    """Campana coseno centrada en `centro`, que da la vuelta al final (loop)."""
    d = (t - centro + total / SR / 2) % (total / SR) - total / SR / 2
    return np.where(np.abs(d) < ancho / 2, 0.5 * (1 + np.cos(2 * np.pi * d / ancho)), 0.0)


# Colchón de acordes
for i in range(len(ACORDES) * CICLOS):
    acorde = ACORDES[i % len(ACORDES)]
    env = envolvente_circular((i + 0.5) * ACORDE_SEG, ACORDE_SEG * 2)  # ancho 2x: las campanas suman constante
    for nota in acorde:
        for canal, desafinado in ((0, -0.18), (1, 0.18)):
            f = nota + desafinado
            fase = rng.uniform(0, 2 * np.pi)
            tono = (np.sin(2 * np.pi * f * t + fase)
                    + 0.25 * np.sin(4 * np.pi * f * t + fase)
                    + 0.06 * np.sin(6 * np.pi * f * t + fase))
            vaiven = 0.85 + 0.15 * np.sin(2 * np.pi * 0.07 * t + fase)
            mezcla[canal] += tono * env * vaiven / len(acorde)

# Campanitas suaves, espaciadas
for k in range(int(total / SR / 4)):
    inicio = k * 4.0 + rng.uniform(0.3, 1.5)
    if rng.random() < 0.35:
        continue
    f = rng.choice(CAMPANAS)
    d = (t - inicio) % (total / SR)
    env = np.where(d < 6, np.exp(-d * 0.9) * np.minimum(d / 0.02, 1), 0)
    paneo = rng.uniform(0.3, 0.7)
    nota = np.sin(2 * np.pi * f * t) * env * 0.18
    mezcla[0] += nota * (1 - paneo)
    mezcla[1] += nota * paneo

# Reverberación circular (la cola vuelve al inicio para que el loop no se note)
largo_ir = int(SR * 3.5)
for canal in range(2):
    ir = rng.standard_normal(largo_ir) * np.exp(-np.arange(largo_ir) / SR * 1.6)
    ir[0] = 25
    humeda = fftconvolve(mezcla[canal], ir)
    humeda[:largo_ir - 1] += humeda[total:]
    mezcla[canal] = humeda[:total]

# Filtro pasa bajos suave y normalización
for canal in range(2):
    espectro = np.fft.rfft(mezcla[canal])
    frec = np.fft.rfftfreq(total, 1 / SR)
    espectro *= 1 / np.sqrt(1 + (frec / 3500) ** 4)
    mezcla[canal] = np.fft.irfft(espectro, total)
mezcla /= np.abs(mezcla).max() / 0.89

destino = Path(__file__).resolve().parent.parent / "assets" / "musica.mp3"
destino.parent.mkdir(exist_ok=True)
wav = destino.with_suffix(".wav")
with wave.open(str(wav), "wb") as w:
    w.setnchannels(2)
    w.setsampwidth(2)
    w.setframerate(SR)
    w.writeframes((mezcla.T * 32767).astype("<i2").tobytes())
subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(wav),
                "-c:a", "libmp3lame", "-b:a", "128k", str(destino)], check=True)
wav.unlink()
print("OK ->", destino, f"({total / SR:.0f} s, en loop)")
