from __future__ import annotations

import array
import math
import random
import wave
from pathlib import Path

SR = 44100


def _midi_to_hz(note: int) -> float:
    return 440.0 * (2.0 ** ((note - 69) / 12.0))


def _clamp16(x: float) -> int:
    if x > 0.98:
        x = 0.98
    elif x < -0.98:
        x = -0.98
    return int(x * 32767.0)


def _add_kick(buf_l: list[float], buf_r: list[float], start_sec: float, gain: float = 0.34) -> None:
    """Bombo moderno cálido con caída rápida de pitch (135 Hz -> 44 Hz)."""
    n = int(0.24 * SR)
    idx0 = int(start_sec * SR)
    total = len(buf_l)
    phase = 0.0
    for i in range(n):
        idx = idx0 + i
        if idx >= total:
            break
        t = i / SR
        freq = 44.0 + 95.0 * math.exp(-t * 36.0)
        phase += 2.0 * math.pi * freq / SR
        env = math.exp(-t * 14.0) * min(1.0, i / 40.0)
        click = math.sin(2.0 * math.pi * 1600.0 * t) * math.exp(-t * 180.0) * 0.25
        val = (math.sin(phase) * env + click) * gain
        buf_l[idx] += val
        buf_r[idx] += val


def _add_hat(
    buf_l: list[float],
    buf_r: list[float],
    start_sec: float,
    gain: float = 0.065,
    decay: float = 48.0,
    pan: float = 0.0,
    rng: random.Random | None = None,
) -> None:
    """Hi-hat nítido filtrado paso-alto (diferencia de ruido blanco)."""
    rng = rng or random.Random(42)
    n = int(0.09 * SR)
    idx0 = int(start_sec * SR)
    total = len(buf_l)
    prev = 0.0
    gl = gain * (1.0 - max(0.0, pan))
    gr = gain * (1.0 + min(0.0, pan))
    for i in range(n):
        idx = idx0 + i
        if idx >= total:
            break
        t = i / SR
        white = rng.uniform(-1.0, 1.0)
        hp = white - 0.85 * prev
        prev = white
        env = math.exp(-t * decay)
        val = hp * env
        buf_l[idx] += val * gl
        buf_r[idx] += val * gr


def _add_clap(
    buf_l: list[float],
    buf_r: list[float],
    start_sec: float,
    gain: float = 0.14,
    rng: random.Random | None = None,
) -> None:
    """Clap/snare moderno suave en beats 2 y 4."""
    rng = rng or random.Random(99)
    n = int(0.18 * SR)
    idx0 = int(start_sec * SR)
    total = len(buf_l)
    lp = 0.0
    prev = 0.0
    for i in range(n):
        idx = idx0 + i
        if idx >= total:
            break
        t = i / SR
        burst = 1.0 if (t < 0.012 or 0.018 < t < 0.028 or t >= 0.032) else 0.35
        white = rng.uniform(-1.0, 1.0)
        lp = 0.65 * lp + 0.35 * white
        bp = lp - 0.6 * prev
        prev = lp
        env = math.exp(-t * 22.0) * burst
        val = bp * env * gain
        buf_l[idx] += val
        buf_r[idx] += val


def _add_pluck(
    buf_l: list[float],
    buf_r: list[float],
    start_sec: float,
    midi_note: int,
    dur: float = 0.38,
    gain: float = 0.075,
    pan: float = 0.0,
) -> None:
    """Sintetizador pluck cálido estilo pop-electrónico moderno (armónicos suaves)."""
    n = int(dur * SR)
    idx0 = int(start_sec * SR)
    total = len(buf_l)
    f0 = _midi_to_hz(midi_note)
    gl = gain * (1.0 - max(0.0, pan) * 0.5)
    gr = gain * (1.0 + min(0.0, pan) * 0.5)
    for i in range(n):
        idx = idx0 + i
        if idx >= total:
            break
        t = i / SR
        attack = min(1.0, i / 160.0)
        env = attack * math.exp(-t * 7.5)
        bright = math.exp(-t * 16.0)
        sig = (
            0.70 * math.sin(2.0 * math.pi * f0 * t)
            + 0.24 * bright * math.sin(2.0 * math.pi * 2.0 * f0 * t)
            + 0.08 * bright * math.sin(2.0 * math.pi * 3.0 * f0 * t)
        ) * env
        buf_l[idx] += sig * gl
        buf_r[idx] += sig * gr


def _add_bass(
    buf_l: list[float],
    buf_r: list[float],
    start_sec: float,
    midi_note: int,
    dur: float,
    beat_sec: float,
    gain: float = 0.16,
) -> None:
    """Sub-bajo cálido con sidechain ducking respecto al bombo."""
    n = int(dur * SR)
    idx0 = int(start_sec * SR)
    total = len(buf_l)
    f0 = _midi_to_hz(midi_note)
    for i in range(n):
        idx = idx0 + i
        if idx >= total:
            break
        t = i / SR
        # Ducking suave cada negra (sidechain)
        beat_pos = (start_sec + t) % beat_sec
        duck = min(1.0, beat_pos / 0.11)
        env = min(1.0, i / 400.0) * min(1.0, (n - i) / 800.0) * (0.25 + 0.75 * duck)
        sig = (
            0.82 * math.sin(2.0 * math.pi * f0 * t)
            + 0.18 * math.sin(2.0 * math.pi * 2.0 * f0 * t)
        ) * env * gain
        buf_l[idx] += sig
        buf_r[idx] += sig


def _add_whoosh(
    buf_l: list[float],
    buf_r: list[float],
    center_sec: float,
    dur: float = 0.36,
    gain: float = 0.24,
) -> None:
    """Efecto de transición whoosh limpio (barrido paso-banda de aire)."""
    rng = random.Random(int(center_sec * 1000) + 7)
    n = int(dur * SR)
    idx0 = max(0, int((center_sec - dur * 0.5) * SR))
    total = len(buf_l)
    lp1 = 0.0
    lp2 = 0.0
    for i in range(n):
        idx = idx0 + i
        if idx >= total:
            break
        u = i / max(1, n - 1)
        env = math.sin(math.pi * u) ** 1.6
        alpha = 0.05 + 0.45 * math.sin(math.pi * u)
        noise = rng.uniform(-1.0, 1.0)
        lp1 += alpha * (noise - lp1)
        lp2 += (alpha * 0.45) * (lp1 - lp2)
        val = (lp1 - lp2) * env * gain
        pan = (u - 0.5) * 0.5
        buf_l[idx] += val * (1.0 - pan)
        buf_r[idx] += val * (1.0 + pan)


def _add_price_slam_sfx(buf_l: list[float], buf_r: list[float], start_sec: float) -> None:
    """Impacto grave + doble campanilla comercial brillante al revelar el precio chollo."""
    # Sub impact
    _add_kick(buf_l, buf_r, start_sec, gain=0.45)
    # Two-note sparkling deal chime (E6 -> B6)
    _add_pluck(buf_l, buf_r, start_sec + 0.02, 88, dur=0.45, gain=0.16, pan=-0.2)
    _add_pluck(buf_l, buf_r, start_sec + 0.11, 95, dur=0.55, gain=0.18, pan=0.2)


def generate_commercial_bed_and_sfx(
    out_wav: Path,
    duration_sec: float,
    scene2_sec: float,
    price_slam_sec: float,
    scene3_sec: float,
) -> Path:
    """Genera pista musical comercial 120 BPM + efectos SFX sincronizados (estéreo 44.1kHz)."""
    total_samples = int((duration_sec + 0.5) * SR)
    buf_l = [0.0] * total_samples
    buf_r = [0.0] * total_samples
    rng = random.Random(2026)

    bpm = 122.0
    beat = 60.0 / bpm
    sixteenth = beat / 4.0

    # Progresión comercial moderna y luminosa (Am9 -> Fmaj7 -> Cmaj7 -> G6)
    chords = [
        (45, [57, 60, 64, 67, 71]),  # Am9
        (41, [53, 57, 60, 64, 69]),  # Fmaj7
        (48, [60, 64, 67, 71, 74]),  # Cmaj7
        (43, [55, 59, 62, 64, 67]),  # G6
    ]

    bar_sec = beat * 4.0
    num_bars = int(math.ceil(duration_sec / bar_sec))

    for bar in range(num_bars):
        bar_t = bar * bar_sec
        bass_note, chord_notes = chords[bar % len(chords)]

        # Bajo cálido con sidechain
        _add_bass(buf_l, buf_r, bar_t, bass_note, min(bar_sec, duration_sec - bar_t), beat, gain=0.17)

        # Batería moderna pop/tech-house
        for b in range(4):
            bt = bar_t + b * beat
            if bt < duration_sec:
                _add_kick(buf_l, buf_r, bt, gain=0.28)
            if b in (1, 3) and bt < duration_sec:
                _add_clap(buf_l, buf_r, bt, gain=0.11, rng=rng)

        # Hi-hats sincopados + arpegio pluck comercial
        arp_pattern = [0, 2, 1, 3, 4, 2, 3, 1]
        for step in range(16):
            st = bar_t + step * sixteenth
            if st >= duration_sec:
                break
            if step % 2 == 0:
                hat_gain = 0.055 if step % 4 == 2 else 0.028
                _add_hat(buf_l, buf_r, st, gain=hat_gain, pan=0.25 if step % 4 == 2 else -0.15, rng=rng)
            if step % 2 == 0:
                note = chord_notes[arp_pattern[(step // 2) % len(arp_pattern)]]
                pan = -0.35 if (step // 2) % 2 == 0 else 0.35
                _add_pluck(buf_l, buf_r, st, note, dur=0.32, gain=0.068, pan=pan)
            # Acorde suave en el tiempo 1 y 3.5 (síncopa moderna)
            if step in (0, 6):
                for idx_n, cn in enumerate(chord_notes[:3]):
                    _add_pluck(buf_l, buf_r, st + idx_n * 0.012, cn - 12, dur=0.55, gain=0.042, pan=(idx_n - 1) * 0.25)

    # SFX cinematográficos en los momentos exactos de impacto visual
    _add_whoosh(buf_l, buf_r, 0.16, dur=0.35, gain=0.28)
    _add_kick(buf_l, buf_r, 0.20, gain=0.40)
    _add_whoosh(buf_l, buf_r, scene2_sec, dur=0.34, gain=0.26)
    _add_price_slam_sfx(buf_l, buf_r, price_slam_sec)
    _add_whoosh(buf_l, buf_r, scene3_sec, dur=0.38, gain=0.26)

    # Fade-out limpio al final
    fade_samples = int(0.8 * SR)
    end_idx = min(total_samples, int(duration_sec * SR))
    for i in range(max(0, end_idx - fade_samples), total_samples):
        if i >= end_idx:
            buf_l[i] = 0.0
            buf_r[i] = 0.0
        else:
            factor = (end_idx - i) / max(1, fade_samples)
            buf_l[i] *= factor
            buf_r[i] *= factor

    # Escribir WAV estéreo 16-bit
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    interleaved = array.array("h", [0] * (total_samples * 2))
    for i in range(total_samples):
        interleaved[2 * i] = _clamp16(buf_l[i])
        interleaved[2 * i + 1] = _clamp16(buf_r[i])

    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(interleaved.tobytes())

    return out_wav
