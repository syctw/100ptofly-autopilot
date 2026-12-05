"""Upgraded 4-scene 9:16 Travel Vlog Short Video pipeline:

- Multi-engine voiceover: ElevenLabs -> OpenAI gpt-4o-mini-tts -> Lively edge-tts (fallback)
- Fetches 3 DISTINCT bright HD destination landmark photos via zero-key Wikimedia Commons API
  (or live vertical travel video via Pexels API if PEXELS_API_KEY is configured)
- 4 vivid fast-paced scenes with smooth xfade transitions (~14-16s total):
    1) Scene 1 (0 ~ 3.6s): Full-bleed Destination Landmark Photo #1 + Floating Price Shock Hook
    2) Scene 2 (3.6 ~ 7.4s): Full-bleed Destination Landmark Photo #2 + Floating PTO & Dates Glass Card
    3) Scene 3 (7.4 ~ 11.4s): Crisp 9:16 Boarding Pass Reveal (Ken Burns zoom)
    4) Scene 4 (last ~3.2s): Full-bleed Destination Landmark Photo #3 + Red YouTube Subscribe CTA
- Burned-in bold CJK subtitles + top golden progress bar + royalty-free Chill-Pop BGM mix.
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
    render_trend_feed_card,
    render_trend_scene_slide,
    render_video_cta_overlay,
    render_video_hook_overlay,
    render_video_scenery_info_slide,
)
from .config import DESTINATIONS, MARKETS, OUTPUT_DIR, PROJECT_ROOT, SharedCredentials, format_price
from .fetcher import FlightDeal

logger = logging.getLogger(__name__)

BGM_DIR = PROJECT_ROOT / "assets" / "bgm"

LANDMARK_QUERIES = {
    "TYO": ["Tokyo Shibuya Crossing night", "Tokyo Tower night", "Sensoji Temple Tokyo"],
    "NRT": ["Tokyo Tower night", "Shibuya Crossing Tokyo", "Mount Fuji Tokyo"],
    "HND": ["Tokyo Rainbow Bridge night", "Shibuya Tokyo night", "Sensoji Temple"],
    "OSA": ["Osaka Dotonbori night", "Osaka Castle cherry blossom", "Shinsekai Osaka night"],
    "KIX": ["Osaka Dotonbori night", "Osaka Castle", "Namba Osaka night"],
    "FUK": ["Fukuoka Nakasu night", "Fukuoka Tower", "Ohori Park Fukuoka"],
    "OKA": ["Okinawa emerald beach", "Shuri Castle Okinawa", "Kouri Island Okinawa"],
    "CTS": ["Sapporo Odori Park", "Otaru Canal night", "Sapporo Clock Tower"],
    "SPK": ["Sapporo Odori Park", "Otaru Canal night", "Sapporo snow"],
    "NGO": ["Nagoya Castle", "Oasis 21 Nagoya night", "Nagoya skyline"],
    "SDJ": ["Sendai city night", "Matsushima Bay Japan"],
    "TAK": ["Ritsurin Garden Takamatsu", "Seto Inland Sea"],
    "TPE": ["Taipei 101 skyline night", "Jiufen night Taiwan", "Chiang Kai-shek Memorial Hall"],
    "KHH": ["Kaohsiung Dragon and Tiger Pagodas", "Kaohsiung skyline night"],
    "BJS": ["Forbidden City Beijing", "Temple of Heaven Beijing", "Great Wall of China sunset"],
    "PEK": ["Forbidden City Beijing", "Temple of Heaven Beijing", "Beijing CBD skyline night"],
    "PKX": ["Forbidden City Beijing", "Temple of Heaven Beijing", "Beijing skyline night"],
    "SHA": ["Shanghai Bund skyline night", "Yu Garden Shanghai", "Pudong Shanghai night"],
    "PVG": ["Shanghai Bund skyline night", "Pudong skyline night", "Yu Garden Shanghai"],
    "TAO": ["Qingdao skyline beach", "Zhanqiao Pier Qingdao"],
    "CAN": ["Canton Tower Guangzhou night", "Guangzhou skyline night"],
    "DLC": ["Dalian skyline night", "Xinghai Square Dalian"],
    "SZX": ["Shenzhen skyline night", "Shenzhen Bay"],
    "BKK": ["Wat Arun Bangkok sunset", "Bangkok skyline night", "Grand Palace Bangkok"],
    "DMK": ["Wat Arun Bangkok sunset", "Bangkok night market", "Bangkok skyline"],
    "CNX": ["Wat Phra That Doi Suthep Chiang Mai", "Chiang Mai lantern night"],
    "HKT": ["Phuket beach Thailand sunset", "Phi Phi Islands beach"],
    "DAD": ["Da Nang Dragon Bridge night", "Golden Bridge Ba Na Hills", "My Khe Beach Da Nang"],
    "SGN": ["Ho Chi Minh City skyline night", "Notre-Dame Cathedral Saigon"],
    "HAN": ["Hoan Kiem Lake Hanoi night", "Ha Long Bay Vietnam"],
    "CXR": ["Nha Trang beach Vietnam", "Vinpearl Nha Trang"],
    "PQC": ["Phu Quoc sunset beach", "Phu Quoc island Vietnam"],
    "HKG": ["Victoria Harbour Hong Kong night", "Victoria Peak Hong Kong"],
    "MFM": ["Ruins of Saint Paul Macau", "Macau skyline night"],
    "SIN": ["Marina Bay Sands Singapore night", "Gardens by the Bay Singapore night"],
    "KUL": ["Petronas Twin Towers night", "Batu Caves Kuala Lumpur"],
    "BKI": ["Kota Kinabalu sunset beach", "Mount Kinabalu Sabah"],
    "CEB": ["Cebu island turquoise beach", "Kawasan Falls Cebu"],
    "MNL": ["Manila Bay sunset", "Bonifacio Global City Manila"],
    "DPS": ["Tanah Lot Bali sunset", "Ubud rice terrace Bali", "Uluwatu Temple Bali"],
    "GUM": ["Tumon Bay Guam beach", "Two Lovers Point Guam"],
    "SYD": ["Sydney Opera House night", "Bondi Beach Sydney"],
    "LAX": ["Santa Monica Pier sunset", "Hollywood Sign Los Angeles"],
    "CDG": ["Eiffel Tower Paris night", "Louvre Paris sunset"],
}

BAD_TITLE_WORDS = (
    "map", "flag", "logo", "seal", "coat", "chart", "diagram", "plan",
    "emblem", "blank", "locator", "icon", "signature", "route", "metro",
    "station_map", "timetable", "schema", "graph", "symbol",
    "painting", "print", "ukiyo", "woodblock", "hiroshige", "hokusai",
    "sketch", "drawing", "illustration", "met_dp", "lacma", "engraving",
    # Exclude dull indoor/waiting-area/utility shots; keep scenic outdoor travel landscapes!
    "waiting", "waiting_area", "lobby", "corridor", "counter", "check-in",
    "checkin", "security", "desk", "office", "toilet", "restroom", "parking",
    "interior", "inside", "hallway", "baggage_claim", "escalator", "elevator",
    "sign", "poster", "notice", "ticket", "bus_stop", "departure_board",
)


async def _synthesize_edge_tts_async(text: str, voice: str, mp3_path: Path) -> Path:
    import edge_tts

    communicate = edge_tts.Communicate(text=text, voice=voice, rate="+14%")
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
    except Exception as exc:
        logger.warning("OpenAI TTS failed: %s", exc)
    return False


def _synthesize_voiceover(
    text: str,
    market_code: str,
    mp3_path: Path,
    creds: Optional[SharedCredentials] = None,
) -> bool:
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


def _fetch_wikimedia_photos_by_queries(
    queries: List[str], out_dir: Path, slug: str, count: int = 3
) -> List[Path]:
    """Download up to `count` distinct real HD photographs from Wikimedia Commons using custom English queries."""
    headers = {"User-Agent": "100ptofly-autopilot/1.0 (https://github.com/syctw/100ptofly-autopilot)"}
    saved: List[Path] = []
    used_urls: set[str] = set()

    for q in queries:
        if len(saved) >= count:
            break
        try:
            resp = requests.get(
                "https://commons.wikimedia.org/w/api.php",
                headers=headers,
                params={
                    "action": "query",
                    "format": "json",
                    "generator": "search",
                    "gsrsearch": f"{q} filetype:bitmap",
                    "gsrnamespace": 6,
                    "gsrlimit": 8,
                    "prop": "imageinfo",
                    "iiprop": "url|size|mime",
                    "iiurlwidth": 1440,
                },
                timeout=18,
            )
            if resp.status_code != 200:
                continue
            pages = resp.json().get("query", {}).get("pages", {})
            candidates = []
            for p in pages.values():
                title_lower = str(p.get("title", "")).lower()
                if any(bad in title_lower for bad in BAD_TITLE_WORDS):
                    continue
                ii_list = p.get("imageinfo") or []
                if not ii_list:
                    continue
                ii = ii_list[0]
                if ii.get("mime") != "image/jpeg":
                    continue
                w = int(ii.get("width") or 0)
                h = int(ii.get("height") or 0)
                img_url = ii.get("thumburl") or ii.get("url")
                if not img_url or img_url in used_urls or w < 900 or h < 650:
                    continue
                portrait_bonus = 1 if h >= w else 0
                candidates.append((portrait_bonus, h * w, img_url, title_lower))

            candidates.sort(reverse=True)
            for _, _, img_url, title_lower in candidates[:2]:
                if len(saved) >= count:
                    break
                dl = requests.get(img_url, headers=headers, timeout=25)
                if dl.status_code == 200 and len(dl.content) > 55_000:
                    out_file = out_dir / f"{slug}_scenery_{len(saved) + 1}.jpg"
                    out_file.write_bytes(dl.content)
                    saved.append(out_file)
                    used_urls.add(img_url)
                    logger.info("Downloaded Wikimedia photo #%d (%s -> %s, %.1f KB)", len(saved), q, title_lower[:45], len(dl.content) / 1024)
                    break
        except Exception as exc:
            logger.warning("Wikimedia photo lookup (%s) failed: %s", q, exc)

    return saved


def _fetch_wikimedia_landmark_photos(deal: FlightDeal, out_dir: Path, slug: str, count: int = 3) -> List[Path]:
    """Download up to `count` distinct real HD destination photographs from Wikimedia Commons (zero API key)."""
    dest_code = deal.destination.upper()
    dest_info = DESTINATIONS.get(dest_code)
    city_en = dest_info.en if dest_info else dest_code
    queries = LANDMARK_QUERIES.get(dest_code, [f"{city_en} skyline night", f"{city_en} landmark", f"{city_en} tourism"])
    return _fetch_wikimedia_photos_by_queries(queries, out_dir, slug, count=count)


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
        return 13.5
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
        return max(11.0, min(float(out), 35.0))
    except Exception:
        return 13.5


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
        f"구독 {MARKETS['kr'].youtube_handle} · 링크는 댓글·설명란!",
    ]


def generate_short_video(
    deal: FlightDeal,
    card_9x16_path: Path,
    tts_script: str,
    output_dir: Path = OUTPUT_DIR,
    creds: Optional[SharedCredentials] = None,
) -> Optional[Path]:
    """Generate a vibrant 4-scene 9:16 1080x1920 Travel Short with real landmark photos, BGM & subtitles."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        logger.warning("ffmpeg not found in PATH — skipping short video generation.")
        return None

    slug = f"{deal.market}_{deal.episode_label.lstrip('#')}_{deal.origin}_{deal.destination}_{deal.depart_date}"
    market_out = Path(output_dir) / deal.market
    market_out.mkdir(parents=True, exist_ok=True)

    audio_path = market_out / f"{slug}_voice.mp3"
    video_path = market_out / f"{slug}_short.mp4"

    # 1. Synthesize voiceover
    has_voice = _synthesize_voiceover(tts_script, deal.market, audio_path, creds=creds)
    voice_dur = _probe_audio_duration(audio_path) if has_voice else 13.0
    total_dur = max(13.0, voice_dur + 0.9)

    # 2. Download up to 3 distinct real HD destination landmark photos (zero API key!)
    photos = _fetch_wikimedia_landmark_photos(deal, market_out, slug, count=3)
    p1 = photos[0] if len(photos) >= 1 else None
    p2 = photos[1] if len(photos) >= 2 else p1
    p3 = photos[2] if len(photos) >= 3 else p1

    # 3. Render 4 vivid scenes + 3 kinetic subtitle PNGs
    scene1_path = render_video_hook_overlay(
        deal, market_out / f"{slug}_scene1_hook.jpg", transparent_bg=False, bg_photo_path=p1
    )
    scene2_path = render_video_scenery_info_slide(
        deal, market_out / f"{slug}_scene2_scenery.jpg", bg_photo_path=p2
    )
    scene3_path = card_9x16_path  # Crisp boarding pass reveal
    scene4_path = render_video_cta_overlay(
        deal, market_out / f"{slug}_scene4_cta.jpg", transparent_bg=False, bg_photo_path=p3
    )

    sub_beats = _build_subtitle_beats(deal)
    sub_paths = [
        render_subtitle_banner(txt, deal.market, market_out / f"{slug}_sub_{i}.png")
        for i, txt in enumerate(sub_beats)
    ]

    # Balanced 4-scene timing: scenery dominates (~72% of video!), boarding pass gives crisp details
    fps = 30
    fade = 0.35
    d1 = max(3.4, total_dur * 0.27)
    d2 = max(3.4, total_dur * 0.27)
    d4 = max(3.0, total_dur * 0.22)
    d3 = max(3.2, total_dur - d1 - d2 - d4 + 3 * fade)
    out_dur = d1 + d2 + d3 + d4 - 3 * fade

    bgm_path = _pick_bgm_track(slug)

    cmd: List[str] = [ffmpeg, "-y"]
    # [0..3] Four scenes
    for spath, sdur in ((scene1_path, d1), (scene2_path, d2), (scene3_path, d3), (scene4_path, d4)):
        cmd.extend(["-loop", "1", "-t", f"{sdur:.2f}", "-i", str(spath)])
    # [4..6] Three subtitle overlays
    for sp in sub_paths:
        cmd.extend(["-loop", "1", "-t", f"{out_dur:.2f}", "-i", str(sp)])

    next_idx = 7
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

    # Filtergraph: smooth Ken Burns motion on all 4 scenes + slide/fade transitions + kinetic subtitles + progress bar
    filters: List[str] = []
    f1, f2, f3, f4 = (int(round(d * fps)) for d in (d1, d2, d3, d4))

    filters.append(
        f"[0:v]scale=1200:2134,zoompan=z='min(zoom+0.0014,1.10)':"
        f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={f1}:s=1080x1920:fps={fps},setpts=PTS-STARTPTS,format=yuv420p[s1]"
    )
    filters.append(
        f"[1:v]scale=1200:2134,zoompan=z='max(1.10-on*0.0012,1.0)':"
        f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={f2}:s=1080x1920:fps={fps},setpts=PTS-STARTPTS,format=yuv420p[s2]"
    )
    filters.append(
        f"[2:v]scale=1188:2112,zoompan=z='min(zoom+0.0008,1.06)':"
        f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={f3}:s=1080x1920:fps={fps},setpts=PTS-STARTPTS,format=yuv420p[s3]"
    )
    filters.append(
        f"[3:v]scale=1200:2134,zoompan=z='min(zoom+0.0012,1.08)':"
        f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={f4}:s=1080x1920:fps={fps},setpts=PTS-STARTPTS,format=yuv420p[s4]"
    )

    off1 = d1 - fade
    off2 = off1 + d2 - fade
    off3 = off2 + d3 - fade
    filters.append(f"[s1][s2]xfade=transition=slideleft:duration={fade:.2f}:offset={off1:.2f}[v12]")
    filters.append(f"[v12][s3]xfade=transition=smoothup:duration={fade:.2f}:offset={off2:.2f}[v123]")
    filters.append(f"[v123][s4]xfade=transition=fade:duration={fade:.2f}:offset={off3:.2f}[vbase]")

    # Overlay 3 synchronized bold CJK subtitle banners at y=1540 (above YouTube Shorts bottom chrome)
    t1_end = off1 + fade * 0.5
    t2_end = off3
    filters.append(f"[vbase][4:v]overlay=0:1530:enable='between(t,0.10,{t1_end:.2f})'[vs1]")
    filters.append(f"[vs1][5:v]overlay=0:1530:enable='between(t,{t1_end:.2f},{t2_end:.2f})'[vs2]")
    filters.append(f"[vs2][6:v]overlay=0:1530:enable='between(t,{t2_end:.2f},{out_dur:.2f})'[vs3]")

    # Top golden progress bar
    filters.append(
        f"color=c=#FFD666:s=1080x12:r={fps}:d={out_dur:.2f}[pbar];"
        f"[vs3][pbar]overlay=x='-1080+1080*(t/{out_dur:.2f})':y=0,format=yuv420p[vout]"
    )

    # Audio mixing: crisp narration + warm ducked BGM
    fade_out_start = max(0.5, out_dur - 1.2)
    if voice_idx is not None and bgm_idx is not None:
        filters.append(f"[{voice_idx}:a]aresample=44100,volume=1.18,apad=whole_dur={out_dur:.2f}[vo]")
        filters.append(
            f"[{bgm_idx}:a]aresample=44100,volume=0.20,"
            f"afade=t=in:st=0:d=0.4,afade=t=out:st={fade_out_start:.2f}:d=1.2[bgm]"
        )
        filters.append("[vo][bgm]amix=inputs=2:duration=first:dropout_transition=2,alimiter=limit=0.95[aout]")
    elif voice_idx is not None:
        filters.append(f"[{voice_idx}:a]aresample=44100,volume=1.15,apad=whole_dur={out_dur:.2f}[aout]")
    elif bgm_idx is not None:
        filters.append(
            f"[{bgm_idx}:a]aresample=44100,volume=0.45,"
            f"afade=t=in:st=0:d=0.4,afade=t=out:st={fade_out_start:.2f}:d=1.2[aout]"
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
        "Rendering 4-scene 9:16 Travel Short (%.1fs, voice=%s, photos=%d, bgm=%s) -> %s",
        out_dur,
        has_voice,
        len(photos),
        bgm_path.name if bgm_path else "none",
        video_path,
    )
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=240)
    if proc.returncode != 0:
        logger.error("ffmpeg failed (rc=%d): %s", proc.returncode, proc.stderr[-700:])
        return None

    logger.info("Generated 4-scene Travel Short: %s (%.2f MB)", video_path, video_path.stat().st_size / (1024 * 1024))
    return video_path


def generate_trend_assets_and_video(
    topic,
    output_dir: Path = OUTPUT_DIR,
    creds: Optional[SharedCredentials] = None,
    *,
    skip_video: bool = False,
) -> tuple[Path, Optional[Path]]:
    """Generate the 4:5 Travel Alert Feed Card + optional 4-scene 9:16 Trend Short Video."""
    slug = f"{topic.market}_{topic.trend_key}"
    market_out = Path(output_dir) / topic.market / "trends"
    market_out.mkdir(parents=True, exist_ok=True)

    # Fetch 3 vivid real airport/landmark photos matching the trend topic
    photos = _fetch_wikimedia_photos_by_queries(topic.image_queries, market_out, slug, count=3)
    p1 = photos[0] if len(photos) >= 1 else None
    p2 = photos[1] if len(photos) >= 2 else p1
    p3 = photos[2] if len(photos) >= 3 else p1

    # Always generate the 4:5 IG/Threads Travel Alert feed card
    feed_card = render_trend_feed_card(
        market_code=topic.market,
        badge=topic.badge,
        hook_headline=topic.hook_headline,
        points=topic.points,
        takeaway=topic.takeaway,
        out_path=market_out / f"{slug}_4x5.jpg",
        bg_photo_path=p1,
    )

    if skip_video:
        return feed_card, None

    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        logger.warning("ffmpeg not found in PATH — skipping trend Short video rendering.")
        return feed_card, None

    audio_path = market_out / f"{slug}_voice.mp3"
    video_path = market_out / f"{slug}_short.mp4"

    has_voice = _synthesize_voiceover(topic.tts_script, topic.market, audio_path, creds=creds)
    voice_dur = _probe_audio_duration(audio_path) if has_voice else 14.0
    total_dur = max(13.5, voice_dur + 0.9)

    scene_paths = [
        render_trend_scene_slide(
            market_code=topic.market,
            scene_type=stype,
            badge=topic.badge,
            hook_headline=topic.hook_headline,
            points=topic.points,
            takeaway=topic.takeaway,
            out_path=market_out / f"{slug}_{stype}.jpg",
            bg_photo_path=photo,
        )
        for stype, photo in (("hook", p1), ("point1", p2), ("point2", p3), ("cta", p1))
    ]

    sub_texts = [
        topic.hook_headline,
        f"01 {topic.points[0][0]}  •  02 {topic.points[1][0]}",
        f"03 {topic.points[2][0]}  •  {MARKETS[topic.market].youtube_handle}",
    ]
    sub_paths = [
        render_subtitle_banner(txt, topic.market, market_out / f"{slug}_sub_{i}.png")
        for i, txt in enumerate(sub_texts)
    ]

    fps = 30
    fade = 0.35
    d1 = max(3.2, total_dur * 0.24)
    d2 = max(3.8, total_dur * 0.29)
    d4 = max(3.0, total_dur * 0.21)
    d3 = max(3.4, total_dur - d1 - d2 - d4 + 3 * fade)
    out_dur = d1 + d2 + d3 + d4 - 3 * fade

    bgm_path = _pick_bgm_track(slug)
    cmd: List[str] = [ffmpeg, "-y"]
    for spath, sdur in zip(scene_paths, (d1, d2, d3, d4)):
        cmd.extend(["-loop", "1", "-t", f"{sdur:.2f}", "-i", str(spath)])
    for sp in sub_paths:
        cmd.extend(["-loop", "1", "-t", f"{out_dur:.2f}", "-i", str(sp)])

    next_idx = 7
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

    f1, f2, f3, f4 = (int(round(d * fps)) for d in (d1, d2, d3, d4))
    filters: List[str] = [
        f"[0:v]scale=1200:2134,zoompan=z='min(zoom+0.0014,1.10)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={f1}:s=1080x1920:fps={fps},setpts=PTS-STARTPTS,format=yuv420p[s1]",
        f"[1:v]scale=1200:2134,zoompan=z='max(1.10-on*0.0012,1.0)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={f2}:s=1080x1920:fps={fps},setpts=PTS-STARTPTS,format=yuv420p[s2]",
        f"[2:v]scale=1200:2134,zoompan=z='min(zoom+0.0012,1.08)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={f3}:s=1080x1920:fps={fps},setpts=PTS-STARTPTS,format=yuv420p[s3]",
        f"[3:v]scale=1200:2134,zoompan=z='min(zoom+0.0012,1.08)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={f4}:s=1080x1920:fps={fps},setpts=PTS-STARTPTS,format=yuv420p[s4]",
    ]
    off1 = d1 - fade
    off2 = off1 + d2 - fade
    off3 = off2 + d3 - fade
    filters.append(f"[s1][s2]xfade=transition=slideleft:duration={fade:.2f}:offset={off1:.2f}[v12]")
    filters.append(f"[v12][s3]xfade=transition=slideleft:duration={fade:.2f}:offset={off2:.2f}[v123]")
    filters.append(f"[v123][s4]xfade=transition=fade:duration={fade:.2f}:offset={off3:.2f}[vbase]")

    t1_end = off1 + fade * 0.5
    t2_end = off3
    filters.append(f"[vbase][4:v]overlay=0:1530:enable='between(t,0.10,{t1_end:.2f})'[vs1]")
    filters.append(f"[vs1][5:v]overlay=0:1530:enable='between(t,{t1_end:.2f},{t2_end:.2f})'[vs2]")
    filters.append(f"[vs2][6:v]overlay=0:1530:enable='between(t,{t2_end:.2f},{out_dur:.2f})'[vs3]")
    filters.append(
        f"color=c=#EF3340:s=1080x12:r={fps}:d={out_dur:.2f}[pbar];"
        f"[vs3][pbar]overlay=x='-1080+1080*(t/{out_dur:.2f})':y=0,format=yuv420p[vout]"
    )

    fade_out_start = max(0.5, out_dur - 1.2)
    if voice_idx is not None and bgm_idx is not None:
        filters.append(f"[{voice_idx}:a]aresample=44100,volume=1.18,apad=whole_dur={out_dur:.2f}[vo]")
        filters.append(
            f"[{bgm_idx}:a]aresample=44100,volume=0.20,"
            f"afade=t=in:st=0:d=0.4,afade=t=out:st={fade_out_start:.2f}:d=1.2[bgm]"
        )
        filters.append("[vo][bgm]amix=inputs=2:duration=first:dropout_transition=2,alimiter=limit=0.95[aout]")
    elif voice_idx is not None:
        filters.append(f"[{voice_idx}:a]aresample=44100,volume=1.15,apad=whole_dur={out_dur:.2f}[aout]")
    elif bgm_idx is not None:
        filters.append(
            f"[{bgm_idx}:a]aresample=44100,volume=0.45,"
            f"afade=t=in:st=0:d=0.4,afade=t=out:st={fade_out_start:.2f}:d=1.2[aout]"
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

    logger.info("Rendering 4-scene Trend Alert Short (%.1fs, photos=%d, bgm=%s)", out_dur, len(photos), bgm_path.name if bgm_path else "none")
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=240)
    if proc.returncode != 0:
        logger.error("Trend ffmpeg failed (rc=%d): %s", proc.returncode, proc.stderr[-700:])
        return feed_card, None

    logger.info("Generated Trend Alert Short: %s (%.2f MB)", video_path, video_path.stat().st_size / (1024 * 1024))
    return feed_card, video_path
