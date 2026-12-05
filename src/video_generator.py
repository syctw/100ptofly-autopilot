"""Upgraded 3-scene 9:16 Short Video pipeline:

- Multi-engine voiceover: ElevenLabs -> OpenAI gpt-4o-mini-tts -> Lively edge-tts (fallback)
- Optional live destination portrait video via free Pexels API (PEXELS_API_KEY)
- 3 fast-paced scenes with smooth xfade transitions:
    1) 0 ~ 3.0s: High-impact Price Shock Hook (over live Pexels city video or kinetic slide)
    2) 3.0 ~ end-3.0s: Animated 9:16 Boarding Pass + Burned-in Bold CJK Subtitles + Top Progress Bar
    3) last 3.0s: YouTube Subscribe & Booking CTA End-Card
- Automatic royalty-free BGM mixing from `assets/bgm/` with voice clarity ducking & fades.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import shutil
import subprocess
from pathlib import Path
from typing import List, Optional

import requests

from .card_generator import (
    render_subtitle_banner,
    render_video_cta_overlay,
    render_video_hook_overlay,
)
from .config import DESTINATIONS, MARKETS, OUTPUT_DIR, PROJECT_ROOT, SharedCredentials, format_price
from .fetcher import FlightDeal

logger = logging.getLogger(__name__)

BGM_DIR = PROJECT_ROOT / "assets" / "bgm"


async def _synthesize_edge_tts_async(text: str, voice: str, mp3_path: Path) -> Path:
    import edge_tts

    communicate = edge_tts.Communicate(text=text, voice=voice, rate="+12%")
    await communicate.save(str(mp3_path))
    return mp3_path


def _synthesize_elevenlabs(text: str, api_key: str, voice_id: str, mp3_path: Path) -> bool:
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"
    try:
        resp = requests.post(
            url,
            headers={
                "xi-api-key": api_key,
                "Content-Type": "application/json",
                "Accept": "audio/mpeg",
            },
            json={
                "text": text,
                "model_id": "eleven_multilingual_v2",
                "voice_settings": {
                    "stability": 0.45,
                    "similarity_boost": 0.78,
                    "style": 0.35,
                    "use_speaker_boost": True,
                },
            },
            timeout=45,
        )
        if resp.status_code == 200 and len(resp.content) > 2000:
            mp3_path.write_bytes(resp.content)
            logger.info("Synthesized voiceover via ElevenLabs (%d bytes)", len(resp.content))
            return True
        logger.warning("ElevenLabs TTS HTTP %s: %s", resp.status_code, resp.text[:200])
    except Exception as exc:
        logger.warning("ElevenLabs TTS failed: %s", exc)
    return False


def _synthesize_openai_tts(text: str, api_key: str, market_code: str, mp3_path: Path) -> bool:
    instructions = (
        "Energetic, friendly Korean travel creator sharing an exciting flash flight deal. "
        "Natural conversational pacing, upbeat intonation, crisp pronunciation."
        if market_code == "kr"
        else "活潑親切的台灣旅遊創作者口吻，語速輕快自然、充滿驚喜感地分享限時跳水機票。"
    )
    voice = "coral" if market_code == "tw" else "nova"
    try:
        resp = requests.post(
            "https://api.openai.com/v1/audio/speech",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": "gpt-4o-mini-tts",
                "voice": voice,
                "input": text,
                "instructions": instructions,
                "response_format": "mp3",
            },
            timeout=45,
        )
        if resp.status_code == 200 and len(resp.content) > 2000:
            mp3_path.write_bytes(resp.content)
            logger.info("Synthesized voiceover via OpenAI gpt-4o-mini-tts (%d bytes)", len(resp.content))
            return True
        logger.warning("OpenAI TTS HTTP %s: %s", resp.status_code, resp.text[:200])
    except Exception as exc:
        logger.warning("OpenAI TTS failed: %s", exc)
    return False


def _synthesize_voiceover(
    text: str,
    market_code: str,
    mp3_path: Path,
    creds: Optional[SharedCredentials] = None,
) -> bool:
    """Synthesize voiceover with priority: ElevenLabs -> OpenAI TTS -> lively edge-tts."""
    cfg = MARKETS[market_code]

    if creds and creds.elevenlabs_api_key:
        voice_id = creds.elevenlabs_voice_id_kr if market_code == "kr" else creds.elevenlabs_voice_id_tw
        if _synthesize_elevenlabs(text, creds.elevenlabs_api_key, voice_id, mp3_path):
            return True

    if creds and creds.openai_api_key:
        if _synthesize_openai_tts(text, creds.openai_api_key, market_code, mp3_path):
            return True

    fallback_voices = (
        [cfg.tts_voice, "ko-KR-InJoonNeural", "ko-KR-SunHiNeural"]
        if market_code == "kr"
        else [cfg.tts_voice, "zh-TW-HsiaoYuNeural", "zh-TW-HsiaoChenNeural"]
    )
    for v in dict.fromkeys(fallback_voices):
        try:
            asyncio.run(_synthesize_edge_tts_async(text, v, mp3_path))
            if mp3_path.exists() and mp3_path.stat().st_size > 1000:
                logger.info("Synthesized voiceover via edge-tts (%s)", v)
                return True
        except Exception as exc:
            logger.warning("edge-tts (%s) failed: %s", v, exc)
    return False


def _fetch_pexels_portrait_video(deal: FlightDeal, api_key: str, dest_mp4: Path) -> Optional[Path]:
    """Fetch a free HD vertical destination travel video from Pexels API."""
    if not api_key:
        return None
    dest_info = DESTINATIONS.get(deal.destination.upper())
    city_en = dest_info.en if dest_info else deal.destination.upper()

    for query in (f"{city_en} city travel", f"{city_en} street", "airplane window clouds travel"):
        try:
            resp = requests.get(
                "https://api.pexels.com/videos/search",
                headers={"Authorization": api_key},
                params={"query": query, "orientation": "portrait", "per_page": 6, "size": "medium"},
                timeout=20,
            )
            if resp.status_code != 200:
                continue
            videos = resp.json().get("videos", [])
            for vid in videos:
                files = vid.get("video_files", [])
                # Prefer portrait MP4 around 720p-1080p
                mp4s = [
                    f for f in files
                    if f.get("file_type") == "video/mp4" and (f.get("height") or 0) >= (f.get("width") or 0)
                ]
                mp4s.sort(key=lambda f: abs((f.get("width") or 0) - 720))
                if not mp4s:
                    continue
                dl = requests.get(mp4s[0]["link"], timeout=40)
                if dl.status_code == 200 and len(dl.content) > 50_000:
                    dest_mp4.write_bytes(dl.content)
                    logger.info("Downloaded Pexels portrait travel clip (%s, %.2f MB)", query, len(dl.content) / 1e6)
                    return dest_mp4
        except Exception as exc:
            logger.warning("Pexels lookup (%s) failed: %s", query, exc)
    return None


LANDMARK_QUERIES = {
    "TYO": "Tokyo Shibuya night", "NRT": "Tokyo Tower night", "HND": "Tokyo Sensoji night",
    "OSA": "Osaka Dotonbori night", "KIX": "Osaka Dotonbori night",
    "FUK": "Fukuoka Nakasu night", "OKA": "Okinawa beach ocean", "CTS": "Sapporo snow city", "SPK": "Sapporo night",
    "NGO": "Nagoya Castle Japan", "SDJ": "Sendai Japan", "TAK": "Takamatsu Japan",
    "TPE": "Taipei 101 skyline night", "KHH": "Kaohsiung skyline",
    "BKK": "Bangkok Wat Arun sunset", "DMK": "Bangkok skyline night", "CNX": "Chiang Mai temple", "HKT": "Phuket beach Thailand",
    "DAD": "Da Nang Dragon Bridge", "SGN": "Ho Chi Minh City skyline", "HAN": "Hanoi Old Quarter", "CXR": "Nha Trang beach", "PQC": "Phu Quoc sunset",
    "HKG": "Hong Kong Victoria Harbour night", "MFM": "Macau skyline night",
    "SIN": "Singapore Marina Bay Sands night", "KUL": "Kuala Lumpur Petronas Towers night", "BKI": "Kota Kinabalu sunset",
    "CEB": "Cebu beach Philippines", "MNL": "Manila skyline", "DPS": "Bali temple sunset",
    "GUM": "Guam Tumon beach", "SYD": "Sydney Opera House sunset", "LAX": "Los Angeles sunset", "CDG": "Paris Eiffel Tower night",
}


def _fetch_wikimedia_landmark_photo(deal: FlightDeal, dest_jpg: Path) -> Optional[Path]:
    """Zero-API-key free CC-licensed landmark photo fetcher via Wikimedia Commons API."""
    dest_code = deal.destination.upper()
    dest_info = DESTINATIONS.get(dest_code)
    city_en = dest_info.en if dest_info else dest_code
    query = LANDMARK_QUERIES.get(dest_code, f"{city_en} skyline")

    headers = {"User-Agent": "100ptofly-autopilot/1.0 (https://github.com/syctw/100ptofly-autopilot)"}
    try:
        resp = requests.get(
            "https://commons.wikimedia.org/w/api.php",
            headers=headers,
            params={
                "action": "query",
                "format": "json",
                "generator": "search",
                "gsrsearch": f"{query} filetype:bitmap",
                "gsrnamespace": 6,
                "gsrlimit": 6,
                "prop": "imageinfo",
                "iiprop": "url|size|mime",
                "iiurlwidth": 1440,
            },
            timeout=18,
        )
        if resp.status_code != 200:
            return None
        pages = resp.json().get("query", {}).get("pages", {})
        candidates = []
        for p in pages.values():
            ii_list = p.get("imageinfo") or []
            if not ii_list:
                continue
            ii = ii_list[0]
            mime = str(ii.get("mime", ""))
            if mime not in ("image/jpeg", "image/png"):
                continue
            w = int(ii.get("width") or 0)
            h = int(ii.get("height") or 0)
            img_url = ii.get("thumburl") or ii.get("url")
            if not img_url or w < 800 or h < 600:
                continue
            # Prefer portrait or high-res photos
            portrait_bonus = 1 if h >= w else 0
            candidates.append((portrait_bonus, h * w, img_url))

        candidates.sort(reverse=True)
        for _, _, img_url in candidates[:3]:
            dl = requests.get(img_url, headers=headers, timeout=25)
            if dl.status_code == 200 and len(dl.content) > 40_000:
                dest_jpg.write_bytes(dl.content)
                logger.info("Downloaded Wikimedia landmark photo (%s, %.1f KB)", query, len(dl.content) / 1024)
                return dest_jpg
    except Exception as exc:
        logger.warning("Wikimedia landmark photo lookup (%s) failed: %s", query, exc)
    return None


def _pick_bgm_track(seed_text: str) -> Optional[Path]:
    if not BGM_DIR.exists():
        return None
    tracks = sorted(
        p for p in BGM_DIR.iterdir()
        if p.is_file() and p.suffix.lower() in (".mp3", ".wav", ".m4a")
    )
    if not tracks:
        return None
    idx = int(hashlib.sha256(seed_text.encode("utf-8")).hexdigest(), 16) % len(tracks)
    return tracks[idx]


def _probe_audio_duration(audio_path: Path) -> float:
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        return 13.0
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
        return max(9.0, min(float(out), 50.0))
    except Exception:
        return 13.0


def _build_subtitle_beats(deal: FlightDeal) -> List[str]:
    price_str = format_price(deal.price, deal.market)
    disc_int = int(round(deal.discount_pct))
    if deal.market == "tw":
        return [
            f"{deal.origin_city}→{deal.dest_city} {price_str} (-{disc_int}%)",
            f"{deal.depart_date[5:]}~{deal.return_date[5:]}｜請{deal.pto_days}天玩{deal.trip_days}天",
            f"訂閱 {MARKETS['tw'].youtube_handle} 搶每天跳水機票!",
        ]
    return [
        f"{deal.origin_city}→{deal.dest_city} {price_str} (-{disc_int}%)",
        f"{deal.depart_date[5:]}~{deal.return_date[5:]} | 연차 {deal.pto_days}일·{deal.nights}박{deal.trip_days}일",
        f"구독 {MARKETS['kr'].youtube_handle} · 링크는 설명란!",
    ]


def generate_short_video(
    deal: FlightDeal,
    card_9x16_path: Path,
    tts_script: str,
    output_dir: Path = OUTPUT_DIR,
    creds: Optional[SharedCredentials] = None,
) -> Optional[Path]:
    """Generate an upbeat 3-scene 9:16 1080x1920 MP4 Short with voiceover, BGM, and kinetic subtitles."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        logger.warning("ffmpeg not found in PATH — skipping short video generation.")
        return None

    slug = f"{deal.market}_{deal.episode_label.lstrip('#')}_{deal.origin}_{deal.destination}_{deal.depart_date}"
    market_out = Path(output_dir) / deal.market
    market_out.mkdir(parents=True, exist_ok=True)

    audio_path = market_out / f"{slug}_voice.mp3"
    video_path = market_out / f"{slug}_short.mp4"
    pexels_raw = market_out / f"{slug}_pexels.mp4"

    # 1. Synthesize voiceover (ElevenLabs -> OpenAI -> lively edge-tts)
    has_voice = _synthesize_voiceover(tts_script, deal.market, audio_path, creds=creds)
    voice_dur = _probe_audio_duration(audio_path) if has_voice else 12.0
    total_dur = max(11.0, voice_dur + 1.0)

    # 2. Fetch optional live Pexels portrait travel clip, or zero-key Wikimedia landmark photo
    pexels_clip = _fetch_pexels_portrait_video(
        deal, creds.pexels_api_key if creds else "", pexels_raw
    )
    use_live_bg = pexels_clip is not None
    landmark_photo: Optional[Path] = None
    if not use_live_bg:
        landmark_photo = _fetch_wikimedia_landmark_photo(deal, market_out / f"{slug}_landmark.jpg")

    # 3. Render 3-scene visual assets + 3 kinetic subtitle PNGs
    hook_path = render_video_hook_overlay(
        deal,
        market_out / f"{slug}_hook.{'png' if use_live_bg else 'jpg'}",
        transparent_bg=use_live_bg,
        bg_photo_path=landmark_photo,
    )
    cta_path = render_video_cta_overlay(
        deal,
        market_out / f"{slug}_cta.{'png' if use_live_bg else 'jpg'}",
        transparent_bg=use_live_bg,
        bg_photo_path=landmark_photo,
    )
    sub_beats = _build_subtitle_beats(deal)
    sub_paths = [
        render_subtitle_banner(txt, deal.market, market_out / f"{slug}_sub_{i}.png")
        for i, txt in enumerate(sub_beats)
    ]

    # Scene timings (smooth 0.4s xfade transitions between Scene 1 -> Scene 2 -> Scene 3)
    fps = 30
    fade = 0.4
    d1 = 3.2
    d3 = 3.2
    d2 = max(4.8, total_dur - d1 - d3 + 2 * fade)
    out_dur = d1 + d2 + d3 - 2 * fade

    bgm_path = _pick_bgm_track(slug)

    # Build ffmpeg inputs
    cmd: List[str] = [ffmpeg, "-y"]
    # [0] Scene 1 overlay/slide
    cmd.extend(["-loop", "1", "-t", f"{d1:.2f}", "-i", str(hook_path)])
    # [1] Scene 2 boarding pass 9:16
    cmd.extend(["-loop", "1", "-t", f"{d2:.2f}", "-i", str(card_9x16_path)])
    # [2] Scene 3 CTA overlay/slide
    cmd.extend(["-loop", "1", "-t", f"{d3:.2f}", "-i", str(cta_path)])
    # [3], [4], [5] Subtitle PNGs
    for sp in sub_paths:
        cmd.extend(["-loop", "1", "-t", f"{out_dur:.2f}", "-i", str(sp)])

    next_idx = 6
    pexels_idx = None
    if use_live_bg and pexels_clip:
        cmd.extend(["-stream_loop", "-1", "-t", f"{out_dur + 2:.2f}", "-i", str(pexels_clip)])
        pexels_idx = next_idx
        next_idx += 1

    voice_idx = None
    if has_voice:
        cmd.extend(["-i", str(audio_path)])
        voice_idx = next_idx
        next_idx += 1

    bgm_idx = None
    if bgm_path:
        cmd.extend(["-stream_loop", "-1", "-t", f"{out_dur:.2f}", "-i", str(bgm_path)])
        bgm_idx = next_idx
        next_idx += 1

    # Filtergraph: 3-scene montage + Pexels live bg (if available) + burned-in kinetic subtitles + top progress bar
    filters: List[str] = []
    f1 = int(round(d1 * fps))
    f2 = int(round(d2 * fps))
    f3 = int(round(d3 * fps))

    if pexels_idx is not None:
        # Prepare cropped 9:16 portrait destination video background for Scene 1 & Scene 3
        filters.append(
            f"[{pexels_idx}:v]scale=1080:1920:force_original_aspect_ratio=increase,"
            f"crop=1080:1920,fps={fps},setpts=PTS-STARTPTS,split=2[px1][px3]"
        )
        filters.append(f"[px1]trim=0:{d1:.2f},setpts=PTS-STARTPTS[bg1]")
        filters.append(f"[0:v]format=rgba,fps={fps}[ov1]")
        filters.append("[bg1][ov1]overlay=0:0:shortest=1,format=yuv420p[s1]")

        filters.append(f"[px3]trim={d1:.2f}:{d1 + d3:.2f},setpts=PTS-STARTPTS[bg3]")
        filters.append(f"[2:v]format=rgba,fps={fps}[ov3]")
        filters.append("[bg3][ov3]overlay=0:0:shortest=1,format=yuv420p[s3]")
    else:
        filters.append(
            f"[0:v]scale=1188:2112,zoompan=z='min(zoom+0.0012,1.08)':"
            f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={f1}:s=1080x1920:fps={fps},"
            f"setpts=PTS-STARTPTS,format=yuv420p[s1]"
        )
        filters.append(
            f"[2:v]scale=1188:2112,zoompan=z='min(zoom+0.0010,1.06)':"
            f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={f3}:s=1080x1920:fps={fps},"
            f"setpts=PTS-STARTPTS,format=yuv420p[s3]"
        )

    # Scene 2: Smooth Ken Burns zoom on the crisp 9:16 Boarding Pass
    filters.append(
        f"[1:v]scale=1200:2134,zoompan=z='min(zoom+0.0006,1.07)':"
        f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={f2}:s=1080x1920:fps={fps},"
        f"setpts=PTS-STARTPTS,format=yuv420p[s2]"
    )

    # Smooth xfade transitions across the 3 scenes
    off1 = max(0.5, d1 - fade)
    off2 = max(off1 + 0.5, d1 + d2 - 2 * fade)
    filters.append(f"[s1][s2]xfade=transition=slideleft:duration={fade:.2f}:offset={off1:.2f}[v12]")
    filters.append(f"[v12][s3]xfade=transition=fade:duration={fade:.2f}:offset={off2:.2f}[vbase]")

    # Overlay 3 synchronized bold CJK subtitle banners at bottom (y=1520, safe above Shorts UI!)
    t1_end = d1
    t2_end = out_dur - d3
    filters.append(f"[vbase][3:v]overlay=0:1510:enable='between(t,0.15,{t1_end:.2f})'[vs1]")
    filters.append(f"[vs1][4:v]overlay=0:1510:enable='between(t,{t1_end:.2f},{t2_end:.2f})'[vs2]")
    filters.append(f"[vs2][5:v]overlay=0:1510:enable='between(t,{t2_end:.2f},{out_dur:.2f})'[vs3]")

    # Animated sleek golden progress bar across top of video
    filters.append(
        f"color=c=#FFD666:s=1080x12:r={fps}:d={out_dur:.2f}[pbar];"
        f"[vs3][pbar]overlay=x='-1080+1080*(t/{out_dur:.2f})':y=0,format=yuv420p[vout]"
    )

    # Audio mixing: crystal-clear voiceover + warm ducked BGM with smooth fades
    fade_out_start = max(0.5, out_dur - 1.2)
    if voice_idx is not None and bgm_idx is not None:
        filters.append(f"[{voice_idx}:a]aresample=44100,volume=1.18,apad=whole_dur={out_dur:.2f}[vo]")
        filters.append(
            f"[{bgm_idx}:a]aresample=44100,volume=0.17,"
            f"afade=t=in:st=0:d=0.5,afade=t=out:st={fade_out_start:.2f}:d=1.2[bgm]"
        )
        filters.append("[vo][bgm]amix=inputs=2:duration=first:dropout_transition=2,alimiter=limit=0.95[aout]")
    elif voice_idx is not None:
        filters.append(f"[{voice_idx}:a]aresample=44100,volume=1.15,apad=whole_dur={out_dur:.2f}[aout]")
    elif bgm_idx is not None:
        filters.append(
            f"[{bgm_idx}:a]aresample=44100,volume=0.45,"
            f"afade=t=in:st=0:d=0.5,afade=t=out:st={fade_out_start:.2f}:d=1.2[aout]"
        )
    else:
        filters.append(f"anullsrc=r=44100:cl=stereo,atrim=0:{out_dur:.2f}[aout]")

    cmd.extend(
        [
            "-filter_complex",
            ";".join(filters),
            "-map",
            "[vout]",
            "-map",
            "[aout]",
            "-t",
            f"{out_dur:.2f}",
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
            "160k",
            "-ar",
            "44100",
            "-movflags",
            "+faststart",
            str(video_path),
        ]
    )

    logger.info(
        "Rendering 3-scene 9:16 Short (%.1fs, voice=%s, bgm=%s, pexels=%s) -> %s",
        out_dur,
        has_voice,
        bgm_path.name if bgm_path else "none",
        use_live_bg,
        video_path,
    )
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=240)
    if proc.returncode != 0:
        logger.error("ffmpeg failed (rc=%d): %s", proc.returncode, proc.stderr[-700:])
        return None

    logger.info("Generated upgraded 3-scene Short: %s (%.2f MB)", video_path, video_path.stat().st_size / (1024 * 1024))
    return video_path
