"""Pillow vector-style boarding pass card generator (4:5 1080x1350 & 9:16 1080x1920)."""

from __future__ import annotations

import hashlib
import logging
import math
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Tuple

from PIL import Image, ImageDraw, ImageFont

from .config import MARKETS, OUTPUT_DIR, format_price
from .fetcher import FlightDeal

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class GeneratedCards:
    card_4x5_path: Path
    card_9x16_path: Path


def _find_font(market_code: str, bold: bool = True) -> Tuple[Optional[str], int]:
    """Locate the best CJK font (and TTC index) available on Linux (GitHub Actions) or Windows."""
    # In NotoSansCJK-*.ttc on Ubuntu: 0=JP, 1=KR, 2=SC, 3=TC, 4=HK
    cjk_ttc_index = 1 if market_code == "kr" else 3

    if market_code == "kr":
        candidates: List[Tuple[str, int]] = (
            [
                ("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc", cjk_ttc_index),
                ("/usr/share/fonts/truetype/noto/NotoSansKR-Bold.ttf", 0),
                ("/usr/share/fonts/opentype/noto/NotoSansKR-Bold.otf", 0),
                ("C:/Windows/Fonts/malgunbd.ttf", 0),
                ("C:/Windows/Fonts/NotoSansKR-Bold.ttf", 0),
            ]
            if bold
            else [
                ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", cjk_ttc_index),
                ("/usr/share/fonts/truetype/noto/NotoSansKR-Regular.ttf", 0),
                ("/usr/share/fonts/opentype/noto/NotoSansKR-Regular.otf", 0),
                ("C:/Windows/Fonts/malgun.ttf", 0),
                ("C:/Windows/Fonts/NotoSansKR-Regular.ttf", 0),
            ]
        )
    else:
        candidates = (
            [
                ("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc", cjk_ttc_index),
                ("/usr/share/fonts/truetype/noto/NotoSansTC-Bold.ttf", 0),
                ("/usr/share/fonts/opentype/noto/NotoSansTC-Bold.otf", 0),
                ("C:/Windows/Fonts/msjhbd.ttc", 0),
                ("C:/Windows/Fonts/NotoSansTC-Bold.ttf", 0),
            ]
            if bold
            else [
                ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", cjk_ttc_index),
                ("/usr/share/fonts/truetype/noto/NotoSansTC-Regular.ttf", 0),
                ("/usr/share/fonts/opentype/noto/NotoSansTC-Regular.otf", 0),
                ("C:/Windows/Fonts/msjh.ttc", 0),
                ("C:/Windows/Fonts/NotoSansTC-Regular.ttf", 0),
            ]
        )

    # Generic fallback fonts
    candidates.extend(
        [
            ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 0),
            ("C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf", 0),
        ]
    )

    for path_str, index in candidates:
        if Path(path_str).exists():
            return path_str, index
    return None, 0


def _load_font(market_code: str, size: int, bold: bool = True) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    path_str, index = _find_font(market_code, bold=bold)
    if path_str:
        try:
            return ImageFont.truetype(path_str, size=size, index=index)
        except Exception:
            try:
                return ImageFont.truetype(path_str, size=size)
            except Exception:
                pass
    return ImageFont.load_default()


def _create_gradient_bg(width: int, height: int, top_rgb: Tuple[int, int, int], bottom_rgb: Tuple[int, int, int]) -> Image.Image:
    base = Image.new("RGB", (width, height), top_rgb)
    draw = ImageDraw.Draw(base)
    for y in range(height):
        ratio = y / max(1, height - 1)
        r = int(top_rgb[0] + (bottom_rgb[0] - top_rgb[0]) * ratio)
        g = int(top_rgb[1] + (bottom_rgb[1] - top_rgb[1]) * ratio)
        b = int(top_rgb[2] + (bottom_rgb[2] - top_rgb[2]) * ratio)
        draw.line([(0, y), (width, y)], fill=(r, g, b))
    return base


def _draw_vector_airplane(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    scale: float,
    color: Tuple[int, int, int],
) -> None:
    """Draw a crisp right-pointing vector jet airplane silhouette using pure polygons."""
    # Normalized coordinates centered around (0, 0), pointing right (+x)
    fuselage = [
        (1.00, 0.00),   # nose tip
        (0.80, -0.10),
        (0.28, -0.12),
        (-0.22, -0.82),  # upper main wing tip
        (-0.42, -0.82),
        (-0.15, -0.11),
        (-0.68, -0.09),
        (-0.88, -0.36),  # upper tail fin
        (-1.00, -0.36),
        (-0.88, -0.04),
        (-0.96, 0.00),   # tail tip
        (-0.88, 0.04),
        (-1.00, 0.36),   # lower tail fin
        (-0.88, 0.36),
        (-0.68, 0.09),
        (-0.15, 0.11),
        (-0.42, 0.82),   # lower main wing tip
        (-0.22, 0.82),
        (0.28, 0.12),
        (0.80, 0.10),
    ]
    pts = [(cx + x * scale, cy + y * scale) for x, y in fuselage]
    draw.polygon(pts, fill=color)


def _draw_barcode(
    draw: ImageDraw.ImageDraw,
    x0: int,
    y0: int,
    width: int,
    height: int,
    seed_text: str,
    color: Tuple[int, int, int] = (20, 32, 56),
) -> None:
    """Draw a sharp deterministic boarding-pass barcode."""
    digest = hashlib.sha256(seed_text.encode("utf-8")).hexdigest()
    bits = "".join(f"{int(ch, 16):04b}" for ch in digest)
    # Build alternating bar widths
    x = x0
    idx = 0
    end_x = x0 + width
    while x < end_x - 3:
        bit = bits[idx % len(bits)]
        bar_w = 5 if bit == "1" else 2
        gap_w = 3 if bits[(idx + 7) % len(bits)] == "1" else 2
        if x + bar_w <= end_x:
            draw.rectangle([x, y0, x + bar_w, y0 + height], fill=color)
        x += bar_w + gap_w
        idx += 1


def _draw_centered_text(
    draw: ImageDraw.ImageDraw,
    cx: float,
    y: float,
    text: str,
    font: ImageFont.ImageFont,
    fill: Tuple[int, int, int],
) -> None:
    bbox = draw.textbbox((0, 0), text, font=font)
    tw = bbox[2] - bbox[0]
    draw.text((cx - tw / 2, y), text, font=font, fill=fill)


def _render_boarding_pass(deal: FlightDeal, width: int, height: int, out_path: Path) -> Path:
    cfg = MARKETS[deal.market]
    is_tall = height >= 1800  # 9:16 vs 4:5

    accent = cfg.accent_color
    secondary = cfg.secondary_color
    bg_top = (9, 20, 38)
    bg_bottom = (18, 41, 78)
    card_bg = (250, 251, 254)
    ink_dark = (15, 27, 48)
    ink_muted = (100, 116, 139)
    panel_bg = (239, 244, 252)

    img = _create_gradient_bg(width, height, bg_top, bg_bottom)
    draw = ImageDraw.Draw(img, "RGBA")

    # Subtle decorative aviation radar circles on background
    for radius in (260, 420, 580):
        draw.ellipse(
            [width - radius, -radius // 2, width + radius, radius + radius // 2],
            outline=(255, 255, 255, 16),
            width=2,
        )
    for radius in (220, 360):
        draw.ellipse(
            [-radius // 2, height - radius, radius + radius // 2, height + radius],
            outline=(accent[0], accent[1], accent[2], 24),
            width=2,
        )

    # Fonts
    f_brand = _load_font(deal.market, 46 if not is_tall else 52, bold=True)
    f_handle = _load_font(deal.market, 26 if not is_tall else 30, bold=False)
    f_ep = _load_font(deal.market, 34 if not is_tall else 38, bold=True)
    f_strip = _load_font(deal.market, 24, bold=True)
    f_iata = _load_font(deal.market, 106 if not is_tall else 116, bold=True)
    f_city = _load_font(deal.market, 34 if not is_tall else 38, bold=True)
    f_price = _load_font(deal.market, 78 if not is_tall else 86, bold=True)
    f_base = _load_font(deal.market, 30 if not is_tall else 34, bold=False)
    f_badge = _load_font(deal.market, 32 if not is_tall else 36, bold=True)
    f_label = _load_font(deal.market, 22 if not is_tall else 24, bold=False)
    f_val = _load_font(deal.market, 30 if not is_tall else 34, bold=True)
    f_cta = _load_font(deal.market, 27 if not is_tall else 30, bold=True)
    f_small = _load_font(deal.market, 21, bold=False)

    # Layout geometry
    pad_x = 68
    top_y = 66 if not is_tall else 175

    # Brand Header above the boarding pass
    draw.text((pad_x, top_y), cfg.brand_name, font=f_brand, fill=(255, 255, 255))
    draw.text((pad_x, top_y + (60 if not is_tall else 68)), cfg.handle, font=f_handle, fill=(176, 198, 232))

    # Episode Pill (#001 ~ #100) at top right
    ep_text = deal.episode_label
    ep_bbox = draw.textbbox((0, 0), ep_text, font=f_ep)
    ep_w = (ep_bbox[2] - ep_bbox[0]) + 52
    ep_h = 64 if not is_tall else 70
    ep_x1 = width - pad_x
    ep_x0 = ep_x1 - ep_w
    ep_y0 = top_y + 6
    draw.rounded_rectangle([ep_x0, ep_y0, ep_x1, ep_y0 + ep_h], radius=ep_h // 2, fill=accent)
    _draw_centered_text(draw, (ep_x0 + ep_x1) / 2, ep_y0 + (11 if not is_tall else 13), ep_text, f_ep, (255, 255, 255))

    # Boarding Pass Card Container
    card_x0 = pad_x
    card_x1 = width - pad_x
    card_w = card_x1 - card_x0
    card_y0 = top_y + (126 if not is_tall else 160)
    card_y1 = height - (96 if not is_tall else 210)
    tear_y = card_y1 - (235 if not is_tall else 285)

    # Soft drop shadow
    draw.rounded_rectangle(
        [card_x0 + 6, card_y0 + 14, card_x1 + 6, card_y1 + 14],
        radius=38,
        fill=(0, 0, 0, 95),
    )
    # Main card body
    draw.rounded_rectangle([card_x0, card_y0, card_x1, card_y1], radius=38, fill=card_bg)

    # Top colored boarding-pass strip
    strip_h = 84 if not is_tall else 94
    draw.rounded_rectangle([card_x0, card_y0, card_x1, card_y0 + strip_h], radius=38, fill=accent)
    # Square off bottom corners of header strip
    draw.rectangle([card_x0, card_y0 + strip_h - 32, card_x1, card_y0 + strip_h], fill=accent)

    strip_left = "BOARDING PASS  •  SPECIAL FARE"
    draw.text((card_x0 + 36, card_y0 + (strip_h - 30) // 2), strip_left, font=f_strip, fill=(255, 255, 255))

    disc_int = int(round(deal.discount_pct))
    disc_pill = f"-{disc_int}% OFF"
    dp_bbox = draw.textbbox((0, 0), disc_pill, font=f_strip)
    dp_w = (dp_bbox[2] - dp_bbox[0]) + 34
    dp_x1 = card_x1 - 30
    dp_x0 = dp_x1 - dp_w
    dp_y0 = card_y0 + 16
    dp_y1 = card_y0 + strip_h - 16
    draw.rounded_rectangle([dp_x0, dp_y0, dp_x1, dp_y1], radius=24, fill=(15, 27, 48))
    _draw_centered_text(draw, (dp_x0 + dp_x1) / 2, dp_y0 + ((dp_y1 - dp_y0) - 28) // 2, disc_pill, f_strip, (255, 214, 102))

    # Route section: ORIGIN --- ✈ --- DESTINATION
    route_y = card_y0 + strip_h + (42 if not is_tall else 66)
    left_cx = card_x0 + card_w * 0.22
    right_cx = card_x0 + card_w * 0.78
    mid_cx = card_x0 + card_w * 0.50

    _draw_centered_text(draw, left_cx, route_y, deal.origin, f_iata, ink_dark)
    _draw_centered_text(draw, right_cx, route_y, deal.destination, f_iata, ink_dark)

    # Dotted flight path + Vector Airplane in center
    plane_cy = route_y + (64 if not is_tall else 70)
    dot_start = int(card_x0 + card_w * 0.36)
    dot_end = int(card_x0 + card_w * 0.64)
    for dx in range(dot_start, dot_end, 16):
        if abs(dx - mid_cx) > 36:
            draw.ellipse([dx - 3, plane_cy - 3, dx + 3, plane_cy + 3], fill=(175, 190, 212))
    _draw_vector_airplane(draw, mid_cx, plane_cy, scale=30 if not is_tall else 34, color=accent)

    # City names underneath IATA codes
    city_y = route_y + (126 if not is_tall else 142)
    _draw_centered_text(draw, left_cx, city_y, deal.origin_city, f_city, ink_muted)
    _draw_centered_text(draw, right_cx, city_y, deal.dest_city, f_city, ink_dark)

    # Direct / Stops pill between cities
    if deal.market == "tw":
        direct_label = "直飛來回" if deal.is_direct else "1轉機來回"
    else:
        direct_label = "직항 왕복" if deal.is_direct else "1회 경유"
    dl_bbox = draw.textbbox((0, 0), direct_label, font=f_label)
    dl_w = (dl_bbox[2] - dl_bbox[0]) + 32
    draw.rounded_rectangle(
        [mid_cx - dl_w / 2, city_y + 4, mid_cx + dl_w / 2, city_y + 44],
        radius=20,
        fill=(secondary[0], secondary[1], secondary[2], 32),
        outline=secondary,
        width=2,
    )
    _draw_centered_text(draw, mid_cx, city_y + 9, direct_label, f_label, secondary)

    # Price highlight box
    price_box_y0 = city_y + (76 if not is_tall else 104)
    price_box_h = 186 if not is_tall else 220
    draw.rounded_rectangle(
        [card_x0 + 36, price_box_y0, card_x1 - 36, price_box_y0 + price_box_h],
        radius=26,
        fill=panel_bg,
    )

    price_str = format_price(deal.price, deal.market)
    base_str = format_price(deal.baseline_price, deal.market)
    save_str = format_price(deal.savings_amount, deal.market)

    if deal.market == "tw":
        price_kicker = "來回含稅跳水價"
        save_text = f"原均價 {base_str}  •  直接現省 {save_str}"
    else:
        price_kicker = "왕복 초특가 항공권"
        save_text = f"평균 {base_str} 대비  •  {save_str} 절약"

    _draw_centered_text(draw, mid_cx, price_box_y0 + 18, price_kicker, f_label, ink_muted)
    _draw_centered_text(draw, mid_cx, price_box_y0 + (48 if not is_tall else 56), price_str, f_price, accent)
    _draw_centered_text(draw, mid_cx, price_box_y0 + (142 if not is_tall else 166), save_text, f_base, ink_dark)

    # 2x2 Flight & PTO details grid
    grid_y0 = price_box_y0 + price_box_h + (34 if not is_tall else 54)
    col1_x = card_x0 + 44
    col2_x = card_x0 + card_w // 2 + 18
    row_gap = 96 if not is_tall else 118

    if deal.market == "tw":
        labels = [
            ("DEPART / 出發日期", deal.depart_date),
            ("RETURN / 回程日期", deal.return_date),
            ("PTO PLAN / 特休排法", f"請 {deal.pto_days} 天玩 {deal.trip_days} 天"),
            ("AIRLINE / 執飛航空", deal.airline_name),
        ]
    else:
        labels = [
            ("DEPART / 출발일", deal.depart_date),
            ("RETURN / 귀국일", deal.return_date),
            ("PTO PLAN / 연차 꿀팁", f"연차 {deal.pto_days}일 · {deal.nights}박{deal.trip_days}일"),
            ("AIRLINE / 항공사", deal.airline_name),
        ]

    positions = [
        (col1_x, grid_y0),
        (col2_x, grid_y0),
        (col1_x, grid_y0 + row_gap),
        (col2_x, grid_y0 + row_gap),
    ]
    for (lx, ly), (lbl, val) in zip(positions, labels):
        draw.text((lx, ly), lbl, font=f_label, fill=ink_muted)
        draw.text((lx, ly + 30), val, font=f_val, fill=ink_dark)

    # Perforated tear line + semicircular ticket notches
    notch_r = 26
    # Sample approximate background color at tear_y for seamless cutout illusion
    ratio = tear_y / max(1, height - 1)
    notch_rgb = tuple(int(bg_top[i] + (bg_bottom[i] - bg_top[i]) * ratio) for i in range(3))
    draw.ellipse([card_x0 - notch_r, tear_y - notch_r, card_x0 + notch_r, tear_y + notch_r], fill=notch_rgb)
    draw.ellipse([card_x1 - notch_r, tear_y - notch_r, card_x1 + notch_r, tear_y + notch_r], fill=notch_rgb)

    dash_x = card_x0 + notch_r + 14
    while dash_x < card_x1 - notch_r - 14:
        draw.line([(dash_x, tear_y), (min(dash_x + 14, card_x1 - notch_r - 14), tear_y)], fill=(196, 206, 224), width=3)
        dash_x += 26

    # Ticket Stub: Barcode + CTA
    bc_y = tear_y + (28 if not is_tall else 44)
    bc_h = 84 if not is_tall else 100
    bc_w = card_w - 96
    seed = f"{deal.market}-{deal.episode_label}-{deal.origin}-{deal.destination}-{deal.depart_date}-{deal.price}"
    _draw_barcode(draw, card_x0 + 48, bc_y, bc_w, bc_h, seed)

    code_line = f"100PTOFLY  •  {deal.origin}→{deal.destination}  •  {deal.episode_label}  •  {deal.airline or 'AIR'}"
    _draw_centered_text(draw, mid_cx, bc_y + bc_h + 14, code_line, f_small, ink_muted)

    cta_text = (
        f"YouTube 搜 {cfg.youtube_handle} 看影音攻略＋直達訂票"
        if deal.market == "tw"
        else f"유튜브 {cfg.youtube_handle} 에서 영상 브리핑 + 바로 예약"
    )
    _draw_centered_text(draw, mid_cx, bc_y + bc_h + (52 if not is_tall else 64), cta_text, f_cta, accent)

    # Subtle bottom watermark on dark canvas (strictly brand-only, no personal GitHub username)
    footer_note = f"{cfg.brand_name}  |  {cfg.handle}  |  YouTube {cfg.youtube_handle}"
    _draw_centered_text(draw, width / 2, card_y1 + (28 if not is_tall else 48), footer_note, f_small, (160, 182, 214))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").save(out_path, format="JPEG", quality=94, optimize=True)
    logger.info("Generated boarding pass card: %s (%dx%d)", out_path, width, height)
    return out_path


def _cover_crop_bg(photo_path: Path, width: int, height: int) -> Image.Image:
    """Resize and center-crop a real destination photo to fill (width, height)."""
    with Image.open(photo_path) as src:
        rgb = src.convert("RGB")
        sw, sh = rgb.size
        scale = max(width / max(1, sw), height / max(1, sh))
        nw, nh = int(round(sw * scale)), int(round(sh * scale))
        resized = rgb.resize((nw, nh), Image.Resampling.LANCZOS)
        left = (nw - width) // 2
        top = (nh - height) // 2
        return resized.crop((left, top, left + width, top + height)).convert("RGBA")


def _apply_cinematic_vignette(img: Image.Image, top_alpha: int = 135, bottom_alpha: int = 185) -> Image.Image:
    """Apply subtle top/bottom gradient scrim while keeping the middle scenery 100% bright & vivid."""
    width, height = img.size
    overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    top_band = int(height * 0.30)
    bot_start = int(height * 0.56)
    for y in range(top_band):
        a = int(top_alpha * (1.0 - y / max(1, top_band)) ** 1.4)
        od.line([(0, y), (width, y)], fill=(8, 16, 32, a))
    for y in range(bot_start, height):
        ratio = (y - bot_start) / max(1, height - bot_start)
        a = int(bottom_alpha * (ratio ** 1.25))
        od.line([(0, y), (width, y)], fill=(8, 16, 32, a))
    return Image.alpha_composite(img.convert("RGBA"), overlay)


def render_video_hook_overlay(
    deal: FlightDeal,
    out_path: Path,
    *,
    transparent_bg: bool = False,
    bg_photo_path: Optional[Path] = None,
) -> Path:
    """Render Scene 1 (0-3.5s) full-bleed bright destination scenery + floating Price Shock hook."""
    width, height = 1080, 1920
    cfg = MARKETS[deal.market]
    accent = cfg.accent_color
    disc_int = int(round(deal.discount_pct))
    price_str = format_price(deal.price, deal.market)

    if transparent_bg:
        img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    elif bg_photo_path and Path(bg_photo_path).exists():
        img = _apply_cinematic_vignette(_cover_crop_bg(Path(bg_photo_path), width, height), 130, 195)
    else:
        img = _create_gradient_bg(width, height, (9, 20, 38), (22, 48, 92)).convert("RGBA")

    draw = ImageDraw.Draw(img, "RGBA")
    f_kicker = _load_font(deal.market, 40, bold=True)
    f_route = _load_font(deal.market, 84, bold=True)
    f_price = _load_font(deal.market, 124, bold=True)
    f_sub = _load_font(deal.market, 40, bold=True)
    f_badge = _load_font(deal.market, 46, bold=True)

    # Top sleek floating badge (leaves middle 55% of landmark photo wide open!)
    pill_text = f"SPECIAL FARE  -{disc_int}% OFF"
    pb = draw.textbbox((0, 0), pill_text, font=f_badge)
    pw = (pb[2] - pb[0]) + 72
    draw.rounded_rectangle([(width - pw) / 2, 165, (width + pw) / 2, 250], radius=42, fill=accent)
    _draw_centered_text(draw, width / 2, 178, pill_text, f_badge, (255, 255, 255))

    kicker = f"{cfg.brand_name}  {deal.episode_label}"
    _draw_centered_text(draw, width / 2 + 2, 282 + 2, kicker, f_kicker, (0, 0, 0))
    _draw_centered_text(draw, width / 2, 282, kicker, f_kicker, (255, 255, 255))

    # Lower-third floating glass price shock card (scenery shines clearly right above it!)
    draw.rounded_rectangle(
        [68, 1080, width - 68, 1465],
        radius=38,
        fill=(8, 16, 32, 208),
        outline=(255, 214, 102, 235),
        width=4,
    )
    route_text = f"{deal.origin_city}  →  {deal.dest_city}"
    _draw_centered_text(draw, width / 2, 1114, route_text, f_route, (255, 255, 255))
    _draw_centered_text(draw, width / 2, 1226, price_str, f_price, (255, 214, 102))

    if deal.market == "tw":
        pto_line = f"請 {deal.pto_days} 天特休玩 {deal.trip_days} 天 • {deal.airline_name}"
    else:
        pto_line = f"연차 {deal.pto_days}일로 {deal.nights}박 {deal.trip_days}일 • {deal.airline_name}"
    _draw_centered_text(draw, width / 2, 1384, pto_line, f_sub, (226, 238, 255))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    if transparent_bg:
        img.save(out_path, format="PNG")
    else:
        img.convert("RGB").save(out_path, format="JPEG", quality=93)
    return out_path


def render_video_scenery_info_slide(
    deal: FlightDeal,
    out_path: Path,
    *,
    bg_photo_path: Optional[Path] = None,
) -> Path:
    """Render Scene 2 (3.5-7.5s) full-bleed scenery photo #2 + sleek floating PTO & schedule glass pill."""
    width, height = 1080, 1920
    cfg = MARKETS[deal.market]
    accent = cfg.accent_color

    if bg_photo_path and Path(bg_photo_path).exists():
        img = _apply_cinematic_vignette(_cover_crop_bg(Path(bg_photo_path), width, height), 135, 190)
    else:
        img = _create_gradient_bg(width, height, (12, 28, 56), (20, 46, 86)).convert("RGBA")

    draw = ImageDraw.Draw(img, "RGBA")
    f_tag = _load_font(deal.market, 42, bold=True)
    f_big = _load_font(deal.market, 68, bold=True)
    f_med = _load_font(deal.market, 40, bold=True)

    # Top destination location badge (no color emoji to avoid tofu boxes in CJK fonts)
    loc_text = f"DESTINATION  •  {deal.dest_city} ({deal.destination})"
    lb = draw.textbbox((0, 0), loc_text, font=f_tag)
    lw = (lb[2] - lb[0]) + 68
    draw.rounded_rectangle([(width - lw) / 2, 170, (width + lw) / 2, 250], radius=40, fill=(10, 18, 34, 210))
    _draw_centered_text(draw, width / 2, 184, loc_text, f_tag, (255, 255, 255))

    # Lower-third sleek frosted schedule & savings card (keeps middle scenery unobstructed!)
    draw.rounded_rectangle(
        [68, 1130, width - 68, 1460],
        radius=36,
        fill=(10, 18, 34, 210),
        outline=(accent[0], accent[1], accent[2], 220),
        width=4,
    )
    if deal.market == "tw":
        headline = f"請 {deal.pto_days} 天特休  玩 {deal.trip_days} 天！"
        dates_line = f"{deal.depart_date}  →  {deal.return_date}"
        save_line = f"比平常均價 {format_price(deal.baseline_price, deal.market)} 現省 {format_price(deal.savings_amount, deal.market)}"
    else:
        headline = f"연차 {deal.pto_days}일로  {deal.nights}박 {deal.trip_days}일!"
        dates_line = f"{deal.depart_date}  →  {deal.return_date}"
        save_line = f"평균 {format_price(deal.baseline_price, deal.market)} 대비 {format_price(deal.savings_amount, deal.market)} 절약"

    _draw_centered_text(draw, width / 2, 1168, headline, f_big, (255, 214, 102))
    _draw_centered_text(draw, width / 2, 1278, dates_line, f_med, (255, 255, 255))
    _draw_centered_text(draw, width / 2, 1364, save_line, f_med, (186, 214, 252))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").save(out_path, format="JPEG", quality=93)
    return out_path


def render_video_cta_overlay(
    deal: FlightDeal,
    out_path: Path,
    *,
    transparent_bg: bool = False,
    bg_photo_path: Optional[Path] = None,
) -> Path:
    """Render Scene 4 (outro CTA) full-bleed bright scenery + red YouTube Subscribe pill."""
    width, height = 1080, 1920
    cfg = MARKETS[deal.market]

    if transparent_bg:
        img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    elif bg_photo_path and Path(bg_photo_path).exists():
        img = _apply_cinematic_vignette(_cover_crop_bg(Path(bg_photo_path), width, height), 145, 210)
    else:
        img = _create_gradient_bg(width, height, (12, 26, 52), (9, 18, 34)).convert("RGBA")

    draw = ImageDraw.Draw(img, "RGBA")
    f_title = _load_font(deal.market, 60, bold=True)
    f_sub = _load_font(deal.market, 38, bold=True)
    f_yt = _load_font(deal.market, 46, bold=True)
    f_small = _load_font(deal.market, 34, bold=False)

    if deal.market == "tw":
        headline = "每天第一手國際線跳水機票"
        subline = "同日期機票＋飯店連結都在下方資訊欄 ↓"
        yt_btn = f"▶ 訂閱 YouTube  {cfg.youtube_handle}"
    else:
        headline = "매일 국제선 초특가 자동 알림"
        subline = "동일 일정 항공권·숙소 링크는 아래 설명란 ↓"
        yt_btn = f"▶ 유튜브 구독  {cfg.youtube_handle}"

    # Sleek frosted outro card in lower half so landmark photo shines above
    draw.rounded_rectangle(
        [68, 960, width - 68, 1465],
        radius=40,
        fill=(9, 18, 34, 212),
    )
    _draw_centered_text(draw, width / 2, 1005, cfg.brand_name, f_title, (255, 255, 255))
    _draw_centered_text(draw, width / 2, 1095, headline, f_sub, (255, 214, 102))

    # Red YouTube Subscribe CTA Pill
    draw.rounded_rectangle(
        [116, 1175, width - 116, 1295],
        radius=60,
        fill=(255, 0, 51, 250),
    )
    _draw_centered_text(draw, width / 2, 1206, yt_btn, f_yt, (255, 255, 255))

    _draw_centered_text(draw, width / 2, 1345, subline, f_small, (226, 238, 255))
    _draw_centered_text(draw, width / 2, 1400, f"Instagram / Threads  {cfg.handle}", f_small, (168, 190, 224))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    if transparent_bg:
        img.save(out_path, format="PNG")
    else:
        img.convert("RGB").save(out_path, format="JPEG", quality=93)
    return out_path


def render_subtitle_banner(text: str, market_code: str, out_path: Path) -> Path:
    """Render a bold, high-contrast transparent PNG kinetic subtitle banner (1080x220)."""
    width, height = 1080, 220
    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img, "RGBA")
    font = _load_font(market_code, 46, bold=True)

    bbox = draw.textbbox((0, 0), text, font=font)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    if tw > width - 120:
        font = _load_font(market_code, 36, bold=True)
        bbox = draw.textbbox((0, 0), text, font=font)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]

    pad_x, pad_y = 44, 24
    box_w = min(width - 48, tw + pad_x * 2)
    box_h = th + pad_y * 2
    x0 = (width - box_w) / 2
    y0 = (height - box_h) / 2

    draw.rounded_rectangle(
        [x0, y0, x0 + box_w, y0 + box_h],
        radius=28,
        fill=(9, 18, 34, 225),
        outline=(255, 214, 102, 210),
        width=3,
    )
    _draw_centered_text(draw, width / 2, y0 + pad_y - 4, text, font, (255, 255, 255))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, format="PNG")
    return out_path


def _wrap_cjk_text(
    draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, max_width: int
) -> List[str]:
    """Wrap CJK/Korean/Latin text cleanly so it never overflows `max_width`."""
    lines: List[str] = []
    cur = ""
    for ch in text:
        candidate = cur + ch
        bbox = draw.textbbox((0, 0), candidate, font=font)
        if (bbox[2] - bbox[0]) <= max_width or not cur:
            cur = candidate
        else:
            lines.append(cur.strip())
            cur = ch
    if cur.strip():
        lines.append(cur.strip())
    return lines


def render_trend_feed_card(
    *,
    market_code: str,
    badge: str,
    hook_headline: str,
    points: List[Tuple[str, str]],
    takeaway: str,
    out_path: Path,
    bg_photo_path: Optional[Path] = None,
) -> Path:
    """Render a high-impact 4:5 (1080x1350) breaking-news Travel Alert card for IG & Threads."""
    width, height = 1080, 1350
    cfg = MARKETS[market_code]
    alert_red = (239, 51, 64)
    gold = (255, 214, 102)

    if bg_photo_path and Path(bg_photo_path).exists():
        img = _apply_cinematic_vignette(_cover_crop_bg(Path(bg_photo_path), width, height), 195, 230)
        draw = ImageDraw.Draw(img, "RGBA")
        draw.rectangle([0, 0, width, height], fill=(9, 16, 30, 145))
    else:
        img = _create_gradient_bg(width, height, (14, 20, 36), (26, 18, 34)).convert("RGBA")
        draw = ImageDraw.Draw(img, "RGBA")

    f_badge = _load_font(market_code, 30, bold=True)
    # Auto-fit headline size cleanly so no single orphan char wraps onto line 2
    f_head = _load_font(market_code, 56, bold=True)
    for sz in (56, 50, 44):
        cand = _load_font(market_code, sz, bold=True)
        hb = draw.textbbox((0, 0), hook_headline, font=cand)
        if (hb[2] - hb[0]) <= width - 110:
            f_head = cand
            break
    f_num = _load_font(market_code, 38, bold=True)
    f_pt_t = _load_font(market_code, 34, bold=True)
    f_pt_d = _load_font(market_code, 26, bold=False)
    f_take = _load_font(market_code, 28, bold=True)
    f_foot = _load_font(market_code, 22, bold=False)

    # Top breaking alert pill
    bb = draw.textbbox((0, 0), badge, font=f_badge)
    bw = (bb[2] - bb[0]) + 56
    draw.rounded_rectangle([(width - bw) / 2, 62, (width + bw) / 2, 124], radius=31, fill=alert_red)
    _draw_centered_text(draw, width / 2, 74, badge, f_badge, (255, 255, 255))

    # Big wrapped headline
    head_lines = _wrap_cjk_text(draw, hook_headline, f_head, width - 130)[:2]
    hy = 152
    for hl in head_lines:
        _draw_centered_text(draw, width / 2, hy, hl, f_head, gold)
        hy += 74

    # 3 numbered frosted checklist cards
    card_y = max(315, hy + 24)
    for idx, (pt_title, pt_detail) in enumerate(points[:3], start=1):
        box_h = 225
        draw.rounded_rectangle(
            [64, card_y, width - 64, card_y + box_h],
            radius=28,
            fill=(14, 23, 42, 228),
            outline=(255, 255, 255, 48),
            width=2,
        )
        # Number circle badge
        draw.rounded_rectangle([92, card_y + 26, 168, card_y + 102], radius=20, fill=alert_red)
        _draw_centered_text(draw, 130, card_y + 40, f"0{idx}", f_num, (255, 255, 255))

        draw.text((192, card_y + 28), pt_title, font=f_pt_t, fill=(255, 255, 255))
        det_lines = _wrap_cjk_text(draw, pt_detail, f_pt_d, width - 290)[:3]
        dy = card_y + 84
        for dl in det_lines:
            draw.text((192, dy), dl, font=f_pt_d, fill=(208, 222, 244))
            dy += 38
        card_y += box_h + 24

    # Takeaway gold strip
    take_y = min(height - 185, card_y + 8)
    draw.rounded_rectangle([64, take_y, width - 64, take_y + 86], radius=22, fill=(255, 214, 102, 235))
    take_lines = _wrap_cjk_text(draw, takeaway, f_take, width - 170)[:2]
    ty = take_y + (26 if len(take_lines) == 1 else 12)
    for tl in take_lines:
        _draw_centered_text(draw, width / 2, ty, tl, f_take, (15, 23, 42))
        ty += 34

    footer = f"{cfg.brand_name}  |  {cfg.handle}  |  YouTube {cfg.youtube_handle}"
    _draw_centered_text(draw, width / 2, height - 62, footer, f_foot, (186, 204, 232))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").save(out_path, format="JPEG", quality=94, optimize=True)
    return out_path


def render_trend_scene_slide(
    *,
    market_code: str,
    scene_type: str,  # "hook" | "point1" | "point2" | "cta"
    badge: str,
    hook_headline: str,
    points: List[Tuple[str, str]],
    takeaway: str,
    out_path: Path,
    bg_photo_path: Optional[Path] = None,
) -> Path:
    """Render one of the 4 vivid 9:16 (1080x1920) Travel Alert video scenes over real scenery."""
    width, height = 1080, 1920
    cfg = MARKETS[market_code]
    alert_red = (239, 51, 64)
    gold = (255, 214, 102)

    if bg_photo_path and Path(bg_photo_path).exists():
        img = _apply_cinematic_vignette(_cover_crop_bg(Path(bg_photo_path), width, height), 150, 205)
    else:
        img = _create_gradient_bg(width, height, (14, 22, 42), (32, 18, 36)).convert("RGBA")

    draw = ImageDraw.Draw(img, "RGBA")
    f_badge = _load_font(market_code, 38, bold=True)
    f_big = _load_font(market_code, 70, bold=True)
    f_med = _load_font(market_code, 42, bold=True)
    f_det = _load_font(market_code, 34, bold=False)
    f_num = _load_font(market_code, 46, bold=True)

    # Top breaking badge on all scenes
    bb = draw.textbbox((0, 0), badge, font=f_badge)
    bw = (bb[2] - bb[0]) + 64
    draw.rounded_rectangle([(width - bw) / 2, 165, (width + bw) / 2, 240], radius=38, fill=alert_red)
    _draw_centered_text(draw, width / 2, 179, badge, f_badge, (255, 255, 255))

    if scene_type == "hook":
        draw.rounded_rectangle(
            [64, 1040, width - 64, 1465],
            radius=40,
            fill=(10, 16, 30, 216),
            outline=gold,
            width=4,
        )
        lines = _wrap_cjk_text(draw, hook_headline, f_big, width - 200)[:3]
        ly = 1105
        for ln in lines:
            _draw_centered_text(draw, width / 2, ly, ln, f_big, (255, 255, 255))
            ly += 92
        sub = "出國前必看 3 大重點 ↓" if market_code == "tw" else "출국 전 필수 체크 3가지 ↓"
        _draw_centered_text(draw, width / 2, 1385, sub, f_med, gold)

    elif scene_type in ("point1", "point2"):
        # point1 shows Rule 01 & 02; point2 shows Rule 03 + Takeaway
        draw.rounded_rectangle(
            [64, 960, width - 64, 1475],
            radius=38,
            fill=(10, 16, 30, 222),
            outline=(255, 255, 255, 70),
            width=3,
        )
        if scene_type == "point1":
            shown = [(1, points[0]), (2, points[1])]
            py = 1005
            for idx, (pt_t, pt_d) in shown:
                draw.rounded_rectangle([100, py, 186, py + 76], radius=20, fill=alert_red)
                _draw_centered_text(draw, 143, py + 12, f"0{idx}", f_num, (255, 255, 255))
                draw.text((212, py + 8), pt_t, font=f_med, fill=gold)
                dlines = _wrap_cjk_text(draw, pt_d, f_det, width - 300)[:2]
                dy = py + 72
                for dl in dlines:
                    draw.text((212, dy), dl, font=f_det, fill=(235, 242, 255))
                    dy += 44
                py += 225
        else:
            pt_t, pt_d = points[2]
            draw.rounded_rectangle([100, 1010, 186, 1086], radius=20, fill=alert_red)
            _draw_centered_text(draw, 143, 1022, "03", f_num, (255, 255, 255))
            draw.text((212, 1018), pt_t, font=f_med, fill=gold)
            dlines = _wrap_cjk_text(draw, pt_d, f_det, width - 300)[:3]
            dy = 1090
            for dl in dlines:
                draw.text((212, dy), dl, font=f_det, fill=(235, 242, 255))
                dy += 46
            # Gold takeaway box
            draw.rounded_rectangle([100, 1290, width - 100, 1430], radius=24, fill=(255, 214, 102, 238))
            tlines = _wrap_cjk_text(draw, takeaway, f_det, width - 250)[:2]
            ty = 1335 if len(tlines) == 1 else 1312
            for tl in tlines:
                _draw_centered_text(draw, width / 2, ty, tl, f_det, (15, 23, 42))
                ty += 44

    else:  # cta
        draw.rounded_rectangle([64, 960, width - 64, 1465], radius=40, fill=(10, 16, 30, 218))
        _draw_centered_text(draw, width / 2, 1005, cfg.brand_name, _load_font(market_code, 58, bold=True), (255, 255, 255))
        sub = "每天最新旅遊新制＋跳水機票" if market_code == "tw" else "매일 최신 여행 규정 + 초특가 항공권"
        _draw_centered_text(draw, width / 2, 1092, sub, f_med, gold)
        yt_btn = f"▶ 訂閱 YouTube  {cfg.youtube_handle}" if market_code == "tw" else f"▶ 유튜브 구독  {cfg.youtube_handle}"
        draw.rounded_rectangle([110, 1175, width - 110, 1295], radius=60, fill=(255, 0, 51, 250))
        _draw_centered_text(draw, width / 2, 1208, yt_btn, _load_font(market_code, 44, bold=True), (255, 255, 255))
        hint = "今日國際線跳水機票連結在下方資訊欄 ↓" if market_code == "tw" else "오늘 뜬 국제선 초특가 링크는 아래 설명란 ↓"
        _draw_centered_text(draw, width / 2, 1352, hint, f_det, (226, 238, 255))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").save(out_path, format="JPEG", quality=93)
    return out_path


def generate_boarding_pass_cards(deal: FlightDeal, output_dir: Path = OUTPUT_DIR) -> GeneratedCards:
    """Generate both 4:5 (Feed/Threads) and 9:16 (Reels/Shorts/TikTok) boarding pass cards."""
    slug = f"{deal.market}_{deal.episode_label.lstrip('#')}_{deal.origin}_{deal.destination}_{deal.depart_date}"
    market_out = Path(output_dir) / deal.market
    market_out.mkdir(parents=True, exist_ok=True)

    card_4x5 = _render_boarding_pass(deal, 1080, 1350, market_out / f"{slug}_4x5.jpg")
    card_9x16 = _render_boarding_pass(deal, 1080, 1920, market_out / f"{slug}_9x16.jpg")
    return GeneratedCards(card_4x5_path=card_4x5, card_9x16_path=card_9x16)
