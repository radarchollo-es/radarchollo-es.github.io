from __future__ import annotations

import asyncio
import shutil
import subprocess
from pathlib import Path

from ..config import OUTPUT_DIR, Settings
from ..copywriter import build_short_script
from ..models import Deal
from .card_generator import generate_vertical_card


async def _synthesize_edge_tts(text: str, out_mp3: Path, voice: str = "es-ES-AlvaroNeural") -> bool:
    try:
        import edge_tts
    except ImportError:
        return False
    communicate = edge_tts.Communicate(text, voice=voice, rate="+8%")
    await communicate.save(str(out_mp3))
    return out_mp3.exists() and out_mp3.stat().st_size > 0


def generate_short_video(
    deal: Deal,
    settings: Settings,
    output_dir: Path | None = None,
) -> tuple[Path | None, Path, dict[str, str]]:
    """Genera tarjeta 9:16 + audio TTS español + vídeo MP4 animado listo para YouTube Shorts."""
    dest = output_dir or OUTPUT_DIR
    dest.mkdir(parents=True, exist_ok=True)
    meta = build_short_script(deal, settings)

    card_path = generate_vertical_card(deal, settings, dest)
    script_path = dest / f"{deal.deal_id}_script.txt"
    script_path.write_text(
        f"TÍTULO:\n{meta['youtube_title']}\n\n"
        f"VOZ:\n{meta['voiceover']}\n\n"
        f"DESCRIPCIÓN:\n{meta['youtube_description']}\n",
        encoding="utf-8",
    )

    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin or card_path.suffix.lower() != ".png":
        print(
            "[INFO Video] Se generó la tarjeta y el guion en output/. "
            "Para renderizar MP4 en local instala Pillow + ffmpeg + edge-tts "
            "(en GitHub Actions se instalan solos)."
        )
        return None, card_path, meta

    audio_path = dest / f"{deal.deal_id}.mp3"
    has_audio = False
    try:
        has_audio = asyncio.run(_synthesize_edge_tts(meta["voiceover"], audio_path))
    except Exception as exc:
        print(f"[WARN TTS] No se pudo generar voz neuronal: {exc}")

    video_path = dest / f"{deal.deal_id}.mp4"
    # Efecto zoom suave (Ken Burns) 1080x1920 a 30fps
    vf = (
        "scale=1080:1920,"
        "zoompan=z='min(zoom+0.0008,1.08)':d=1:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1080x1920:fps=30,"
        "format=yuv420p"
    )

    if has_audio:
        cmd = [
            ffmpeg_bin,
            "-y",
            "-loop",
            "1",
            "-i",
            str(card_path),
            "-i",
            str(audio_path),
            "-vf",
            vf,
            "-c:v",
            "libx264",
            "-tune",
            "stillimage",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-shortest",
            "-movflags",
            "+faststart",
            str(video_path),
        ]
    else:
        cmd = [
            ffmpeg_bin,
            "-y",
            "-loop",
            "1",
            "-t",
            "12",
            "-i",
            str(card_path),
            "-f",
            "lavfi",
            "-t",
            "12",
            "-i",
            "anullsrc=channel_layout=stereo:sample_rate=44100",
            "-vf",
            vf,
            "-c:v",
            "libx264",
            "-c:a",
            "aac",
            "-shortest",
            "-movflags",
            "+faststart",
            str(video_path),
        ]

    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0 or not video_path.exists():
        print(f"[ERROR FFmpeg] {result.stderr[-400:]}")
        return None, card_path, meta

    return video_path, card_path, meta
