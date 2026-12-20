from __future__ import annotations

import asyncio
import base64
from collections import deque
import io
import json
import mimetypes
import re
import shutil
import subprocess
import urllib.request
from pathlib import Path
from typing import Any

from ..affiliate import USER_AGENT
from ..config import BASE_DIR, OUTPUT_DIR, Settings
from ..copywriter import build_short_script, format_eur
from ..models import Deal
from ..sources.rss_source import upgrade_image_url
from .card_generator import generate_vertical_card
from .sound_design import generate_commercial_bed_and_sfx

TEMPLATE_PATH = Path(__file__).resolve().parent / "spot_template.html"
LOGO_PATH = BASE_DIR / "assets" / "radarchollo_logo.jpg"
PRESENTER_HOOK_PATH = BASE_DIR / "assets" / "presenter_hook.jpg"
PRESENTER_DEAL_PATH = BASE_DIR / "assets" / "presenter_deal.jpg"
PRESENTER_CTA_PATH = BASE_DIR / "assets" / "presenter_cta.jpg"
FFMPEG_DUR_RE = re.compile(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)")


def _find_ffmpeg() -> str | None:
    found = shutil.which("ffmpeg")
    if found:
        return found
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


def _probe_audio_duration(ffmpeg_bin: str, audio_path: Path) -> float:
    """Mide la duración REAL exacta del MP3 de voz usando FFmpeg (evita cortes al final)."""
    if not audio_path.exists():
        return 0.0
    res = subprocess.run(
        [ffmpeg_bin, "-i", str(audio_path)],
        capture_output=True,
        text=True,
    )
    match = FFMPEG_DUR_RE.search(res.stderr or "")
    if match:
        h, m, s = int(match.group(1)), int(match.group(2)), float(match.group(3))
        return round(h * 3600 + m * 60 + s, 2)
    return 0.0


def _file_to_data_uri(path: Path) -> str:
    if not path.exists():
        return ""
    mime, _ = mimetypes.guess_type(str(path))
    mime = mime or "image/jpeg"
    b64 = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{b64}"


def _prepare_product_visual(url: str) -> tuple[str, bool]:
    """Descarga la foto HD del producto y elimina automáticamente el fondo blanco para efecto 3D flotante."""
    if not url or not url.startswith(("http://", "https://")):
        return "", False
    try:
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = resp.read()
            ctype = resp.headers.get("Content-Type", "image/jpeg").split(";")[0].strip()
        if not data:
            return "", False
    except Exception:
        return "", False

    try:
        from PIL import Image, ImageFilter

        im = Image.open(io.BytesIO(data)).convert("RGBA")
        # Redimensionar a max 720px para que el flood-fill sea ultrarrápido y nítido
        im.thumbnail((720, 720), Image.Resampling.LANCZOS)
        w, h = im.size
        px = im.load()
        assert px is not None

        # Comprobar si las 4 esquinas son fondo blanco/claro de estudio
        corners = [px[0, 0], px[w - 1, 0], px[0, h - 1], px[w - 1, h - 1]]
        white_corners = sum(
            1 for r, g, b, a in corners if a < 30 or (r >= 232 and g >= 232 and b >= 232)
        )
        if white_corners < 3:
            # Es una foto lifestyle / con fondo real: conservar en marco editorial
            b64 = base64.b64encode(data).decode("ascii")
            return f"data:{ctype};base64,{b64}", False

        # BFS flood-fill desde todos los bordes para recortar fondo blanco conectado
        visited = bytearray(w * h)
        bg_mask = bytearray(w * h)
        q: deque[tuple[int, int]] = deque()

        def _is_near_white(r: int, g: int, b: int, a: int) -> bool:
            if a < 20:
                return True
            if r >= 230 and g >= 230 and b >= 230 and (max(r, g, b) - min(r, g, b)) <= 22:
                return True
            return False

        for x in range(w):
            for y in (0, h - 1):
                idx = y * w + x
                if not visited[idx] and _is_near_white(*px[x, y]):
                    visited[idx] = 1
                    q.append((x, y))
        for y in range(h):
            for x in (0, w - 1):
                idx = y * w + x
                if not visited[idx] and _is_near_white(*px[x, y]):
                    visited[idx] = 1
                    q.append((x, y))

        while q:
            cx, cy = q.popleft()
            bg_mask[cy * w + cx] = 1
            for nx, ny in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
                if 0 <= nx < w and 0 <= ny < h:
                    nidx = ny * w + nx
                    if not visited[nidx]:
                        visited[nidx] = 1
                        if _is_near_white(*px[nx, ny]):
                            q.append((nx, ny))

        # Construir canal alfa suave (suavizado en el borde para evitar dientes de sierra)
        alpha = Image.new("L", (w, h), 255)
        apx = alpha.load()
        assert apx is not None
        bg_count = 0
        for y in range(h):
            row_off = y * w
            for x in range(w):
                if bg_mask[row_off + x]:
                    apx[x, y] = 0
                    bg_count += 1

        # Si se eliminó muy poco (<8%) o casi todo (>92%), usar foto normal
        bg_ratio = bg_count / max(1, w * h)
        if bg_ratio < 0.08 or bg_ratio > 0.92:
            b64 = base64.b64encode(data).decode("ascii")
            return f"data:{ctype};base64,{b64}", False

        # Suavizado ligero del contorno alfa y recorte ajustado al producto
        alpha = alpha.filter(ImageFilter.GaussianBlur(radius=0.8))
        im.putalpha(alpha)
        bbox = im.getbbox()
        if bbox:
            pad = 8
            im = im.crop(
                (
                    max(0, bbox[0] - pad),
                    max(0, bbox[1] - pad),
                    min(w, bbox[2] + pad),
                    min(h, bbox[3] + pad),
                )
            )

        out_buf = io.BytesIO()
        im.save(out_buf, format="PNG", optimize=True)
        b64 = base64.b64encode(out_buf.getvalue()).decode("ascii")
        return f"data:image/png;base64,{b64}", True
    except Exception:
        b64 = base64.b64encode(data).decode("ascii")
        return f"data:{ctype};base64,{b64}", False


async def _synthesize_voice_with_timings(
    text: str,
    out_mp3: Path,
    voice: str = "es-ES-AlvaroNeural",
) -> tuple[bool, list[dict[str, Any]], float]:
    """Genera voz neuronal española con edge-tts y captura tiempos exactos por palabra."""
    try:
        import edge_tts
    except ImportError:
        return False, [], 0.0

    try:
        communicate = edge_tts.Communicate(
            text, voice=voice, rate="+13%", pitch="+2Hz", boundary="WordBoundary"
        )
    except TypeError:
        communicate = edge_tts.Communicate(text, voice=voice, rate="+13%", pitch="+2Hz")

    words: list[dict[str, Any]] = []
    sentences: list[dict[str, Any]] = []
    audio_bytes = bytearray()

    async for chunk in communicate.stream():
        ctype = chunk.get("type")
        if ctype == "audio":
            audio_bytes.extend(chunk["data"])
        elif ctype == "WordBoundary":
            start = chunk["offset"] / 10_000_000.0
            dur = chunk["duration"] / 10_000_000.0
            word_txt = str(chunk.get("text", "")).strip()
            if word_txt:
                words.append({"text": word_txt, "start": round(start, 3), "end": round(start + dur, 3)})
        elif ctype == "SentenceBoundary":
            start = chunk["offset"] / 10_000_000.0
            dur = chunk["duration"] / 10_000_000.0
            sent_txt = str(chunk.get("text", "")).strip()
            if sent_txt:
                sentences.append({"text": sent_txt, "start": start, "dur": dur})

    if not audio_bytes:
        return False, [], 0.0

    out_mp3.write_bytes(bytes(audio_bytes))

    if not words and sentences:
        for s in sentences:
            tokens = s["text"].split()
            if not tokens:
                continue
            step = s["dur"] / len(tokens)
            for idx_tok, tok in enumerate(tokens):
                ws = s["start"] + idx_tok * step
                words.append({"text": tok, "start": round(ws, 3), "end": round(ws + step, 3)})

    est_dur = (words[-1]["end"] + 0.5) if words else 14.0
    return True, words, round(est_dur, 2)


def _group_caption_chunks(words: list[dict[str, Any]], max_words: int = 3) -> list[dict[str, Any]]:
    """Agrupa palabras en bloques dinámicos de 2-3 palabras estilo TikTok/Reels."""
    chunks: list[dict[str, Any]] = []
    buf: list[dict[str, Any]] = []
    for w in words:
        buf.append(w)
        char_len = sum(len(x["text"]) for x in buf)
        ends_sentence = w["text"].endswith((".", "!", "?", ","))
        if len(buf) >= max_words or char_len >= 18 or ends_sentence:
            chunks.append(
                {
                    "start": buf[0]["start"],
                    "end": buf[-1]["end"],
                    "words": buf,
                }
            )
            buf = []
    if buf:
        chunks.append({"start": buf[0]["start"], "end": buf[-1]["end"], "words": buf})
    return chunks


def _compute_scene_timings(
    words: list[dict[str, Any]],
    meta: dict[str, str],
    total_dur: float,
) -> tuple[float, float, float]:
    """Sincroniza Escena 2, impacto de precio y Escena 3 (Guarda/Menciona/Comparte) con la voz."""
    hook_word_count = max(5, len(meta.get("hook_voice", "").split()))
    cta_word_count = max(10, len(meta.get("cta_voice", "").split()))

    if len(words) > hook_word_count + cta_word_count + 2:
        scene2_sec = round(max(2.2, min(4.4, words[hook_word_count]["start"] - 0.08)), 2)
        cta_idx = max(hook_word_count + 2, len(words) - cta_word_count)
        scene3_sec = round(max(scene2_sec + 3.2, min(total_dur - 3.6, words[cta_idx]["start"] - 0.12)), 2)

        price_slam_sec = round(scene2_sec + (scene3_sec - scene2_sec) * 0.45, 2)
        for w in words[hook_word_count:cta_idx]:
            tok = w["text"].lower().strip(".,¡!¿?")
            if tok in ("solo", "cae", "baja"):
                price_slam_sec = round(max(scene2_sec + 0.50, w["start"] + 0.25), 2)
                if tok == "solo":
                    break
        return scene2_sec, price_slam_sec, scene3_sec

    scene2_sec = 3.0
    scene3_sec = max(7.5, round(total_dur - 4.8, 2))
    price_slam_sec = round(scene2_sec + (scene3_sec - scene2_sec) * 0.42, 2)
    return scene2_sec, price_slam_sec, scene3_sec


def _render_motion_video_playwright(
    html_path: Path,
    video_path: Path,
    voice_mp3: Path | None,
    bgm_wav: Path,
    duration_sec: float,
    ffmpeg_bin: str,
    fps: int = 30,
) -> bool:
    """Renderiza el template HTML5/Canvas a 30fps deterministas vía Chrome headless -> FFmpeg."""
    from playwright.sync_api import sync_playwright

    total_frames = int(round(duration_sec * fps))

    if voice_mp3 and voice_mp3.exists():
        audio_inputs = ["-i", str(voice_mp3), "-i", str(bgm_wav)]
        filter_audio = (
            "[1:a]aresample=44100,apad,volume=1.35,acompressor=threshold=-16dB:ratio=3:attack=5:release=80[v];"
            "[2:a]aresample=44100,volume=0.40[m];"
            "[v][m]amix=inputs=2:duration=shortest:dropout_transition=2,alimiter=limit=0.95[aout]"
        )
    else:
        audio_inputs = ["-i", str(bgm_wav)]
        filter_audio = "[1:a]aresample=44100,volume=0.75[aout]"

    cmd = [
        ffmpeg_bin,
        "-y",
        "-f", "image2pipe",
        "-vcodec", "mjpeg",
        "-framerate", str(fps),
        "-i", "-",
        *audio_inputs,
        "-filter_complex", filter_audio,
        "-map", "0:v:0",
        "-map", "[aout]",
        "-c:v", "libx264",
        "-preset", "medium",
        "-crf", "19",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "192k",
        "-t", f"{duration_sec:.2f}",
        "-movflags", "+faststart",
        str(video_path),
    ]

    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    assert proc.stdin is not None

    try:
        with sync_playwright() as p:
            try:
                browser = p.chromium.launch(
                    channel="chrome",
                    headless=True,
                    args=["--no-sandbox", "--disable-gpu-sandbox"],
                )
            except Exception:
                browser = p.chromium.launch(headless=True, args=["--no-sandbox"])

            context = browser.new_context(viewport={"width": 1080, "height": 1920}, device_scale_factor=1)
            page = context.new_page()
            page.goto(html_path.resolve().as_uri(), wait_until="load")
            page.evaluate("() => document.fonts ? document.fonts.ready : Promise.resolve()")
            cdp = context.new_cdp_session(page)

            for frame_idx in range(total_frames):
                t = frame_idx / fps
                page.evaluate("(t) => window.renderAt(t)", t)
                shot = cdp.send("Page.captureScreenshot", {"format": "jpeg", "quality": 92})
                proc.stdin.write(base64.b64decode(shot["data"]))

            browser.close()
    finally:
        proc.stdin.close()

    stderr_bytes = proc.stderr.read() if proc.stderr else b""
    ret = proc.wait()
    if ret != 0 or not video_path.exists():
        print(f"[ERROR FFmpeg Motion] {stderr_bytes.decode('utf-8', errors='ignore')[-500:]}")
        return False
    return True


def generate_short_video(
    deal: Deal,
    settings: Settings,
    output_dir: Path | None = None,
) -> tuple[Path | None, Path, dict[str, str]]:
    """Genera un vídeo-spot Motion-Graphics 1080x1920 (30fps) con recorte 3D, subtítulos, voz IA y SFX."""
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

    ffmpeg_bin = _find_ffmpeg()
    if not ffmpeg_bin:
        print("[INFO Video] FFmpeg no disponible en este entorno.")
        return None, card_path, meta

    try:
        import playwright  # noqa: F401
    except ImportError:
        print("[INFO Video] Instala playwright para renderizar el vídeo-spot Motion Graphics.")
        return None, card_path, meta

    # 1. Voz neuronal + medición EXACTA de duración del MP3 (cero cortes!)
    voice_mp3 = dest / f"{deal.deal_id}_voice.mp3"
    has_voice, words, est_dur = False, [], 14.0
    try:
        has_voice, words, est_dur = asyncio.run(
            _synthesize_voice_with_timings(meta["voiceover"], voice_mp3)
        )
    except Exception as exc:
        print(f"[WARN TTS] No se pudo generar voz neuronal: {exc}")

    real_voice_dur = _probe_audio_duration(ffmpeg_bin, voice_mp3) if has_voice else 0.0
    voice_dur = max(real_voice_dur, est_dur) if has_voice else 13.0
    # Siempre añadir 1.35s de respiro tras terminar la última palabra para cierre limpio
    duration_sec = round(max(11.0, min(28.0, voice_dur + 1.35)), 2)

    scene2_sec, price_slam_sec, scene3_sec = _compute_scene_timings(words, meta, duration_sec)
    caption_chunks = _group_caption_chunks(words, max_words=3)

    # 2. Pista musical comercial 122 BPM + SFX sincronizados
    bgm_wav = dest / f"{deal.deal_id}_bgm.wav"
    generate_commercial_bed_and_sfx(
        bgm_wav,
        duration_sec=duration_sec,
        scene2_sec=scene2_sec,
        price_slam_sec=price_slam_sec,
        scene3_sec=scene3_sec,
    )

    # 3. Foto HD con recorte automático de fondo blanco (producto flotando en 3D!)
    product_uri, is_cutout = _prepare_product_visual(upgrade_image_url(deal.image_url))

    spot_data = {
        "brand_name": settings.brand_name,
        "logo_uri": _file_to_data_uri(LOGO_PATH),
        "presenter_hook_uri": _file_to_data_uri(PRESENTER_HOOK_PATH),
        "presenter_deal_uri": _file_to_data_uri(PRESENTER_DEAL_PATH),
        "presenter_cta_uri": _file_to_data_uri(PRESENTER_CTA_PATH),
        "product_uri": product_uri,
        "is_cutout": is_cutout,
        "short_name": meta["short_name"],
        "hook_eyebrow": meta.get("hook_eyebrow", "ALERTA DE CHOLLO"),
        "hook_headline": meta["hook_headline"],
        "discount_badge": f"-{deal.discount_pct}%" if deal.discount_pct else "TOP HOY",
        "merchant": deal.merchant,
        "category_label": deal.category_label,
        "price_now": format_eur(deal.price) or "VER OFERTA",
        "price_old": format_eur(deal.old_price) if (deal.old_price and deal.price and deal.old_price > deal.price) else "",
        "savings_text": (
            f"TE AHORRAS {format_eur(deal.savings_eur)}"
            if (deal.savings_eur and deal.savings_eur >= 3)
            else ""
        ),
        "telegram_handle": settings.telegram_channel_id or "@RadarChollo_es",
        "site_clean": (settings.site_url or "radarchollo-es.github.io").replace("https://", ""),
        "duration_sec": duration_sec,
        "scene2_sec": scene2_sec,
        "price_slam_sec": price_slam_sec,
        "scene3_sec": scene3_sec,
        "caption_chunks": caption_chunks,
    }

    html_content = TEMPLATE_PATH.read_text(encoding="utf-8").replace(
        "__SPOT_DATA_JSON__", json.dumps(spot_data, ensure_ascii=False)
    )
    html_path = dest / f"{deal.deal_id}_spot.html"
    html_path.write_text(html_content, encoding="utf-8")

    # 4. Render 30fps determinista -> MP4 H.264/AAC
    video_path = dest / f"{deal.deal_id}.mp4"
    ok = _render_motion_video_playwright(
        html_path=html_path,
        video_path=video_path,
        voice_mp3=voice_mp3 if has_voice else None,
        bgm_wav=bgm_wav,
        duration_sec=duration_sec,
        ffmpeg_bin=ffmpeg_bin,
        fps=30,
    )
    if not ok:
        return None, card_path, meta

    return video_path, card_path, meta
