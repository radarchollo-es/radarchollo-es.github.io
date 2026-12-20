from __future__ import annotations

import asyncio
import shutil
import subprocess
from pathlib import Path

from ..config import OUTPUT_DIR, Settings
from ..copywriter import build_short_script
from ..models import Deal
from .card_generator import generate_spot_frames


async def _synthesize_edge_tts(text: str, out_mp3: Path, voice: str = "es-ES-AlvaroNeural") -> bool:
    try:
        import edge_tts
    except ImportError:
        return False
    communicate = edge_tts.Communicate(text, voice=voice, rate="+10%")
    await communicate.save(str(out_mp3))
    return out_mp3.exists() and out_mp3.stat().st_size > 0


def _probe_duration(ffmpeg_bin: str, media_path: Path) -> float:
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        return 12.0
    res = subprocess.run(
        [
            ffprobe,
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(media_path),
        ],
        capture_output=True,
        text=True,
    )
    try:
        return max(8.0, min(35.0, float(res.stdout.strip())))
    except ValueError:
        return 12.0


def generate_short_video(
    deal: Deal,
    settings: Settings,
    output_dir: Path | None = None,
) -> tuple[Path | None, Path, dict[str, str]]:
    """Genera un vídeo-spot comercial 9:16 multi-escena (3 escenas animadas + voz IA + base musical)."""
    dest = output_dir or OUTPUT_DIR
    dest.mkdir(parents=True, exist_ok=True)
    meta = build_short_script(deal, settings)

    frames = generate_spot_frames(deal, settings, dest)
    main_card = frames[1] if len(frames) >= 2 else frames[0]

    script_path = dest / f"{deal.deal_id}_script.txt"
    script_path.write_text(
        f"TÍTULO:\n{meta['youtube_title']}\n\n"
        f"VOZ:\n{meta['voiceover']}\n\n"
        f"DESCRIPCIÓN:\n{meta['youtube_description']}\n",
        encoding="utf-8",
    )

    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin or len(frames) < 3 or any(f.suffix.lower() != ".png" for f in frames):
        print(
            "[INFO Video] Se generó la creatividad y el guion en output/. "
            "Para renderizar el vídeo-spot MP4 en local instala Pillow + ffmpeg + edge-tts "
            "(en GitHub Actions se instalan automáticamente)."
        )
        return None, main_card, meta

    audio_path = dest / f"{deal.deal_id}.mp3"
    has_audio = False
    try:
        has_audio = asyncio.run(_synthesize_edge_tts(meta["voiceover"], audio_path))
    except Exception as exc:
        print(f"[WARN TTS] No se pudo generar voz neuronal: {exc}")

    total_dur = _probe_duration(ffmpeg_bin, audio_path) + 0.8 if has_audio else 13.0
    d1 = 2.6
    d3 = 3.2
    d2 = max(4.5, round(total_dur - d1 - d3 + 0.8, 2))  # compensa 2 transiciones de 0.4s
    fade = 0.4
    fps = 30
    f1 = max(30, int(round(d1 * fps)))
    f2 = max(60, int(round(d2 * fps)))
    f3 = max(30, int(round(d3 * fps)))
    d1_exact = round(f1 / fps, 3)
    d2_exact = round(f2 / fps, 3)
    d3_exact = round(f3 / fps, 3)
    offset1 = round(d1_exact - fade, 3)
    offset2 = round(offset1 + d2_exact - fade, 3)
    out_dur = round(offset2 + d3_exact, 3)

    video_path = dest / f"{deal.deal_id}.mp4"

    # 3 escenas con zoom lineal suave (sin comas dentro de expresiones FFmpeg) + transiciones
    filter_video = (
        f"[0:v]scale=2160:3840,zoompan=z='1+0.07*on/{f1}':d={f1}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1080x1920:fps={fps},format=yuv420p,setpts=PTS-STARTPTS[v0];"
        f"[1:v]scale=2160:3840,zoompan=z='1+0.05*on/{f2}':d={f2}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1080x1920:fps={fps},format=yuv420p,setpts=PTS-STARTPTS[v1];"
        f"[2:v]scale=2160:3840,zoompan=z='1+0.05*on/{f3}':d={f3}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1080x1920:fps={fps},format=yuv420p,setpts=PTS-STARTPTS[v2];"
        f"[v0][v1]xfade=transition=slideleft:duration={fade}:offset={offset1}[v01];"
        f"[v01][v2]xfade=transition=fade:duration={fade}:offset={offset2}[vout]"
    )

    if has_audio:
        # Mezcla voz comercial + cama musical rítmica suave sin copyright (sin pow/comas)
        fade_st = round(max(1.0, out_dur - 0.8), 2)
        filter_complex = (
            f"{filter_video};"
            f"aevalsrc='0.035*sin(2*PI*110*t)*sin(2*PI*2*t)*sin(2*PI*2*t)+0.018*sin(2*PI*220*t)*sin(2*PI*4*t)*sin(2*PI*4*t)':d={out_dur}:s=44100[bgm];"
            f"[3:a]aresample=44100,volume=1.15[voice];"
            f"[voice][bgm]amix=inputs=2:duration=first:dropout_transition=1,afade=t=out:st={fade_st}:d=0.8[aout]"
        )
        cmd = [
            ffmpeg_bin,
            "-y",
            "-i", str(frames[0]),
            "-i", str(frames[1]),
            "-i", str(frames[2]),
            "-i", str(audio_path),
            "-filter_complex", filter_complex,
            "-map", "[vout]",
            "-map", "[aout]",
            "-c:v", "libx264",
            "-preset", "medium",
            "-crf", "22",
            "-c:a", "aac",
            "-b:a", "192k",
            "-t", str(out_dur),
            "-movflags", "+faststart",
            str(video_path),
        ]
    else:
        filter_complex = (
            f"{filter_video};"
            f"aevalsrc='0.05*sin(2*PI*110*t)*sin(2*PI*2*t)*sin(2*PI*2*t)+0.025*sin(2*PI*220*t)*sin(2*PI*4*t)*sin(2*PI*4*t)':d={out_dur}:s=44100[aout]"
        )
        cmd = [
            ffmpeg_bin,
            "-y",
            "-i", str(frames[0]),
            "-i", str(frames[1]),
            "-i", str(frames[2]),
            "-filter_complex", filter_complex,
            "-map", "[vout]",
            "-map", "[aout]",
            "-c:v", "libx264",
            "-preset", "medium",
            "-crf", "22",
            "-c:a", "aac",
            "-b:a", "192k",
            "-t", str(out_dur),
            "-movflags", "+faststart",
            str(video_path),
        ]

    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0 or not video_path.exists():
        print(f"[ERROR FFmpeg] {result.stderr[-500:]}")
        return None, main_card, meta

    return video_path, main_card, meta
