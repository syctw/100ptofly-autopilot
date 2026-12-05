"""Short-video pipeline: edge-tts bilingual voiceover + ffmpeg 9:16 animated boarding pass."""

from __future__ import annotations

import asyncio
import logging
import shutil
import subprocess
from pathlib import Path
from typing import Optional

from .config import MARKETS, OUTPUT_DIR
from .fetcher import FlightDeal

logger = logging.getLogger(__name__)


async def _synthesize_tts_async(text: str, voice: str, mp3_path: Path) -> Path:
    import edge_tts  # Imported lazily so card-only environments stay lightweight

    communicate = edge_tts.Communicate(text=text, voice=voice, rate="+8%")
    await communicate.save(str(mp3_path))
    return mp3_path


def _probe_audio_duration(audio_path: Path) -> float:
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        return 11.0
    try:
        out = subprocess.check_output(
            [
                ffprobe,
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                str(audio_path),
            ],
            text=True,
            timeout=15,
        ).strip()
        dur = float(out)
        return max(6.0, min(dur, 55.0))
    except Exception:
        return 11.0


def generate_short_video(
    deal: FlightDeal,
    card_9x16_path: Path,
    tts_script: str,
    output_dir: Path = OUTPUT_DIR,
) -> Optional[Path]:
    """Generate a 9:16 1080x1920 MP4 short video using edge-tts + ffmpeg.

    Returns None gracefully if ffmpeg is unavailable in a local dev environment.
    """
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        logger.warning("ffmpeg not found in PATH — skipping short video generation.")
        return None

    cfg = MARKETS[deal.market]
    slug = f"{deal.market}_{deal.episode_label.lstrip('#')}_{deal.origin}_{deal.destination}_{deal.depart_date}"
    market_out = Path(output_dir) / deal.market
    market_out.mkdir(parents=True, exist_ok=True)

    audio_path = market_out / f"{slug}_voice.mp3"
    video_path = market_out / f"{slug}_short.mp4"

    has_audio = False
    try:
        asyncio.run(_synthesize_tts_async(tts_script, cfg.tts_voice, audio_path))
        has_audio = audio_path.exists() and audio_path.stat().st_size > 1000
    except Exception as exc:
        logger.warning("edge-tts synthesis failed (%s); falling back to silent animated video.", exc)

    duration = (_probe_audio_duration(audio_path) + 1.2) if has_audio else 9.0
    fps = 30
    total_frames = int(round(duration * fps))

    # Subtle smooth Ken Burns zoom-in on the 9:16 boarding pass card
    vf = (
        f"scale=1200:2134,"
        f"zoompan=z='min(zoom+0.00055,1.08)':"
        f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
        f"d={total_frames}:s=1080x1920:fps={fps},"
        f"format=yuv420p"
    )

    cmd = [ffmpeg, "-y", "-loop", "1", "-i", str(card_9x16_path)]
    if has_audio:
        cmd.extend(["-i", str(audio_path)])
    else:
        # Generate silent stereo track so YouTube/TikTok/IG always accept the container cleanly
        cmd.extend(["-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=44100"])

    cmd.extend(
        [
            "-vf",
            vf,
            "-t",
            f"{duration:.2f}",
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "21",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "128k",
            "-ar",
            "44100",
            "-movflags",
            "+faststart",
            "-shortest",
            str(video_path),
        ]
    )

    logger.info("Rendering 9:16 short video (%.1fs, voice=%s) -> %s", duration, has_audio, video_path)
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    if proc.returncode != 0:
        logger.error("ffmpeg failed (rc=%d): %s", proc.returncode, proc.stderr[-500:])
        return None

    logger.info("Generated short video: %s (%.2f MB)", video_path, video_path.stat().st_size / (1024 * 1024))
    return video_path
