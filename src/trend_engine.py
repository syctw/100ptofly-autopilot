"""Viral Travel Trend & Policy Alert engine (Free Google News/PTT RSS + Free Gemini API).

Discovers trending outbound travel rules & hot discussions (Japan tax-free reform,
power bank cabin regulations, airline baggage rules, immigration changes, etc.)
separately for Taiwan (zh-TW) and Korea (ko-KR), and transforms them into punchy
3-point Shorts scripts & YouTube-funnel social copy.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple
from urllib.parse import quote

import requests

from .config import MARKETS, SharedCredentials
from .copywriter import PlatformCopyBundle
from .db import AutopilotDB

logger = logging.getLogger(__name__)

# Market-isolated Google News RSS search queries targeting high-viral travel rules & trends
RSS_QUERIES: Dict[str, List[str]] = {
    "tw": [
        "日本 退稅 新制 機場",
        "行動電源 登機 規定 航空",
        "出國 入境 新規定 2026",
        "日本 旅遊 注意 規定 廉航",
        "韓國 旅遊 入境 規定 電子",
    ],
    "kr": [
        "보조배터리 기내 반입 규정 항공사",
        "일본 면세 개편 공항 환급",
        "해외여행 입국 규정 변경 주의",
        "인천공항 스마트패스 수하물 규정",
        "일본 여행 주의사항 신제도",
    ],
}

# Boost keywords indicating high-shareability practical travel alerts
VIRAL_KEYWORDS: Dict[str, Tuple[str, ...]] = {
    "tw": (
        "退稅", "行動電源", "電池", "新制", "規定", "禁止", "沒收", "開罰",
        "行李", "手提", "托運", "入境", "免稅", "護照", "簽證", "廉航", "虎航", "日本", "韓國",
    ),
    "kr": (
        "보조배터리", "기내", "반입", "면세", "환급", "규정", "금지", "압수", "벌금",
        "수하물", "입국", "출국", "여권", "비자", "스마트패스", "일본", "항공사", "주의",
    ),
}


@dataclass
class TrendTopic:
    market: str
    trend_key: str
    badge: str
    hook_headline: str
    points: List[Tuple[str, str]]  # [(bold_title, short_detail), ...] x3
    takeaway: str
    image_queries: List[str]
    source_title: str
    source_url: str
    tts_script: str
    engagement_question: str
    hashtags: List[str] = field(default_factory=list)


# High-retention curated evergreen travel alert library (zero-key fallback + demo mode)
EVERGREEN_TRENDS: Dict[str, List[dict]] = {
    "kr": [
        {
            "key": "kr-powerbank-cabin-rules",
            "badge": "TRAVEL ALERT  •  기내 필독",
            "hook_headline": "비행기 보조배터리 이러면 바로 압수!",
            "points": [
                ("선반 보관 금지!", "기내 선반(오버헤드빈)에 넣으면 안 되고 반드시 몸에 소지하거나 앞좌석 주머니에 보관!"),
                ("투명 비닐팩·절연테이프 필수", "단자 쇼트 방지를 위해 개별 지퍼백에 넣거나 단자에 테이프를 붙여야 안전해요."),
                ("기내 충전 절대 금지", "비행 중 보조배터리로 폰 충전하거나 기내 USB로 보조배터리 충전하는 건 금지!"),
            ],
            "takeaway": "100Wh 이하 최대 5개까지 기내 반입 가능 (위탁 수하물 절대 불가)",
            "image_queries": ["Mount Fuji sunset landscape", "airplane wing above clouds sunset", "Kyoto Fushimi Inari sunset"],
            "source_title": "항공사 보조배터리 기내 반입 강화 규정 총정리",
            "tts_script": (
                "잠깐! 비행기 탈 때 보조배터리 이렇게 넣으면 바로 걸립니다! "
                "첫째, 기내 선반에 올리지 말고 반드시 몸에 지니거나 앞좌석 주머니에 넣으세요. "
                "둘째, 단자 보호용 투명 지퍼백에 따로 담아야 합니다. "
                "셋째, 기내에서 보조배터리 충전은 금지! "
                "출국 전 꼭 저장해두고, 매일 해외여행 꿀팁 구독해두세요!"
            ),
            "engagement_question": "최근 출국할 때 보조배터리 검사 받아보신 분 있나요? 댓글로 경험 공유해주세요 👇",
            "hashtags": ["#연차쓰는100가지비행", "#보조배터리규정", "#기내반입", "#해외여행꿀팁", "#공항꿀팁"],
        },
        {
            "key": "kr-japan-taxfree-reform",
            "badge": "TRAVEL ALERT  •  일본 여행 필독",
            "hook_headline": "일본 면세 제도 바뀐다! 모르면 손해",
            "points": [
                ("매장 즉시 면세 → 공항 환급", "이제 매장에서 세금 포함 가격으로 먼저 결제하고, 출국 시 공항에서 환급받는 방식으로 전환!"),
                ("면세 봉투 밀봉 스트레스 끝", "사후 환급으로 바뀌면서 소모품 특수 포장·개봉 금지 규정이 대폭 완화됩니다."),
                ("여권 원본 + 세관 확인 필수", "출국 전 공항 세관 키오스크에서 구매 내역과 물품 확인 절차를 꼭 여유 있게 챙기세요!"),
            ],
            "takeaway": "일본 쇼핑 전 최신 면세 환급 절차와 공항 도착 시간 여유(+30분) 확보!",
            "image_queries": ["Osaka Dotonbori night", "Mount Fuji cherry blossom landscape", "Kyoto Yasaka Pagoda sunset"],
            "source_title": "일본 외국인 면세 제도 개편(사후 환급제) 핵심 정리",
            "tts_script": (
                "일본 여행 가기 전 꼭 아셔야 할 면세 신제도 핵심 3가지! "
                "첫째, 매장에서 바로 할인받는 대신 세금 포함 결제 후 공항에서 환급받는 방식으로 바뀝니다. "
                "둘째, 대신 소모품 비닐 밀봉 제한이 완화돼 훨씬 편해져요. "
                "셋째, 출국 공항에서 확인 시간이 필요하니 최소 30분 일찍 도착하세요! "
                "일본 특가 항공권과 여행 꿀팁, 구독하고 매일 받아가세요!"
            ),
            "engagement_question": "바뀌는 일본 면세 방식, 편해질 것 같나요 불편해질 것 같나요? 댓글로 알려주세요 👇",
            "hashtags": ["#연차쓰는100가지비행", "#일본면세", "#일본여행꿀팁", "#도쿄여행", "#오사카여행"],
        },
        {
            "key": "kr-icn-smartpass-liquids",
            "badge": "TRAVEL ALERT  •  인천공항 꿀팁",
            "hook_headline": "인천공항 줄 서지 마세요! 5분 컷 출국법",
            "points": [
                ("인천공항 스마트패스 미리 등록", "앱에 여권과 얼굴만 미리 등록하면 전용 라인으로 출국장 대기 시간 대폭 단축!"),
                ("액체류는 100ml 이하 · 1L 지퍼백", "화장품·치약·젤류 모두 용기 표기 기준 100ml 이하만 기내 반입 가능합니다."),
                ("출국 전 모바일 탑승권 캡처", "공항 와이파이 끊겨도 바로 스캔할 수 있게 바코드를 사진으로 저장해두세요!"),
            ],
            "takeaway": "스마트패스 + 셀프 백드랍 조합이면 성수기에도 출국 10분 컷!",
            "image_queries": ["Okinawa turquoise ocean beach", "airplane wing above clouds sunset", "Tokyo skyline sunset"],
            "source_title": "인천공항 출국 대기 줄이는 스마트패스 및 수하물 체크리스트",
            "tts_script": (
                "인천공항 성수기에 줄 서서 시간 버리지 마세요! "
                "첫째, 출발 전 스마트패스 앱에 얼굴을 미리 등록하면 전용 라인으로 5분 컷 통과! "
                "둘째, 액체와 젤류는 무조건 용기 기준 100밀리 이하, 1리터 지퍼백에 담으세요. "
                "셋째, 모바일 탑승권은 꼭 캡처해두기! "
                "매일 뜨는 초특가 항공권과 여행 꿀팁, 구독해두세요!"
            ),
            "engagement_question": "인천공항 스마트패스 써보신 분들 체감 속도 어땠나요? 댓글로 공유해주세요 👇",
            "hashtags": ["#연차쓰는100가지비행", "#인천공항", "#스마트패스", "#출국꿀팁", "#해외여행준비"],
        },
    ],
    "tw": [
        {
            "key": "tw-powerbank-cabin-rules",
            "badge": "TRAVEL ALERT  •  登機必看新制",
            "hook_headline": "行動電源這樣放直接被攔！登機3新規",
            "points": [
                ("嚴禁放頭頂行李櫃！", "多數國籍與日韓航空明文規定，行動電源必須隨身保管或放前方座椅袋，不可放上方置物櫃！"),
                ("全程禁止機上充電", "飛行途中禁止用行動電源幫手機充電，也不可用機上插座幫行動電源充電。"),
                ("標示瓦時 Wh＋單獨絕緣", "需清楚標示容量（100Wh以下），建議個別裝進透明夾鏈袋防短路最保險！"),
            ],
            "takeaway": "行動電源一律隨身手提、不可托運、不可放頭頂置物櫃！",
            "image_queries": ["Mount Fuji sunrise landscape", "airplane wing above clouds sunset", "Okinawa turquoise beach"],
            "source_title": "航空公司行動電源登機與機上使用新規定整理",
            "tts_script": (
                "出國注意！行動電源放錯地方上機直接被警告！"
                "第一，絕對不能放頭頂行李櫃，一定要隨身或放前座口袋。"
                "第二，飛行途中全程禁止用行動電源充電。"
                "第三，一定要裝進透明夾鏈袋保護接點，而且容量標示要清楚！"
                "出國前快收藏轉發，訂閱頻道每天看最新旅遊規定跟跳水機票！"
            ),
            "engagement_question": "你最近搭飛機有被空服員檢查行動電源嗎？搭哪家航空留言分享 👇",
            "hashtags": ["#特休的100種飛法", "#行動電源規定", "#出國必看", "#搭機須知", "#旅遊新制"],
        },
        {
            "key": "tw-japan-taxfree-reform",
            "badge": "TRAVEL ALERT  •  日本退稅新制",
            "hook_headline": "飛日本注意！退稅新制大改，買完先付稅",
            "points": [
                ("改為「先付含稅價、機場退稅」", "新制改為結帳先付 10% 含稅價，出境時到機場海關確認後再退稅金。"),
                ("免稅袋不再怕拆封！", "未來不再強制區分一般品與消耗品，也不用擔心密封袋被打開踩雷。"),
                ("機場退稅記得提早 30 分鐘", "大額採購或高單價精品海關抽查率高，務必提早到機場並保留商品與收據！"),
            ],
            "takeaway": "去日本大採購前記得先確認最新退稅流程，出境時間多留 30 分鐘！",
            "image_queries": ["Osaka Dotonbori night", "Tokyo Shibuya Crossing night", "Tokyo Tower night"],
            "source_title": "日本免稅退稅制度改版（機場事後退稅）三大重點",
            "tts_script": (
                "準備飛日本血拼的人注意！日本退稅新制三大重點一次看懂！"
                "第一，未來改成店裡先付含稅價，離境再到機場確認後退稅。"
                "第二，好消息是消耗品密封袋限制大幅放寬，打包更輕鬆。"
                "第三，離境海關核對需要時間，記得比平常提早三十分鐘到機場！"
                "快訂閱頻道，每天掌握最新旅遊新制跟日本跳水機票！"
            ),
            "engagement_question": "你覺得日本改成機場退稅比較方便還是更麻煩？留言說說你的看法 👇",
            "hashtags": ["#特休的100種飛法", "#日本退稅", "#日本自由行", "#東京旅遊", "#大阪旅遊"],
        },
    ],
}


def _clean_html(raw: str) -> str:
    text = re.sub(r"<[^>]+>", " ", raw or "")
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _fetch_rss_candidates(market_code: str) -> List[Dict[str, str]]:
    """Fetch recent travel rule & trend headlines from free Google News RSS (+ PTT for TW)."""
    headers = {"User-Agent": "100ptofly-autopilot/1.0 (https://github.com/syctw/100ptofly-autopilot)"}
    items: List[Dict[str, str]] = []
    seen_titles: set[str] = set()

    if market_code == "tw":
        locale_q = "hl=zh-TW&gl=TW&ceid=TW:zh-Hant"
    else:
        locale_q = "hl=ko&gl=KR&ceid=KR:ko"

    for query in RSS_QUERIES.get(market_code, []):
        url = f"https://news.google.com/rss/search?q={quote(query)}+when:14d&{locale_q}"
        try:
            resp = requests.get(url, headers=headers, timeout=15)
            if resp.status_code != 200:
                continue
            root = ET.fromstring(resp.content)
            for item in root.findall(".//item")[:5]:
                title = _clean_html(item.findtext("title") or "")
                # Strip trailing publisher name (" - 聯合新聞網")
                title = re.sub(r"\s+[-–|]\s+[^-–|]{2,30}$", "", title).strip()
                link = (item.findtext("link") or "").strip()
                desc = _clean_html(item.findtext("description") or "")
                if not title or title in seen_titles:
                    continue
                seen_titles.add(title)
                items.append({"title": title, "link": link, "summary": desc[:320], "query": query})
        except Exception as exc:
            logger.warning("[%s] Google News RSS failed (%s): %s", market_code.upper(), query, exc)

    # Supplement Taiwan with PTT Japan_Travel public Atom feed
    if market_code == "tw":
        try:
            resp = requests.get("https://www.ptt.cc/atom/Japan_Travel.xml", headers=headers, timeout=15)
            if resp.status_code == 200:
                ns = {"atom": "http://www.w3.org/2005/Atom"}
                root = ET.fromstring(resp.content)
                for entry in root.findall("atom:entry", ns)[:15]:
                    title = _clean_html(entry.findtext("atom:title", "", ns))
                    link_el = entry.find("atom:link", ns)
                    link = link_el.attrib.get("href", "") if link_el is not None else ""
                    if any(tag in title for tag in ("[資訊]", "[新聞]", "退稅", "行動電源", "新制", "規定")):
                        if title not in seen_titles:
                            seen_titles.add(title)
                            items.append({"title": title, "link": link, "summary": title, "query": "PTT Japan_Travel"})
        except Exception as exc:
            logger.warning("[TW] PTT Atom feed skipped: %s", exc)

    # Rank by viral travel-alert keyword hits
    keywords = VIRAL_KEYWORDS.get(market_code, ())
    scored = []
    for it in items:
        blob = f"{it['title']} {it['summary']}"
        score = sum(2 for kw in keywords if kw in blob)
        if score > 0:
            scored.append((score, it))
    scored.sort(key=lambda pair: pair[0], reverse=True)
    logger.info("[%s] Collected %d viral travel news candidates from RSS", market_code.upper(), len(scored))
    return [it for _, it in scored]


def _distill_with_gemini(
    market_code: str, news_item: Dict[str, str], api_key: str
) -> Optional[TrendTopic]:
    """Use free-tier Gemini 2.5 Flash to turn a trending travel article into a 3-point viral Short."""
    cfg = MARKETS[market_code]
    lang_label = "Traditional Chinese (Taiwan natural tone, 繁體中文)" if market_code == "tw" else "Korean (natural YouTube creator tone, 한국어)"

    prompt = (
        f"You are a viral YouTube Shorts travel creator for '{cfg.brand_name}' ({cfg.youtube_handle}).\n"
        f"Language: {lang_label}.\n"
        f"Transform this recent travel news headline into a punchy 15-second YouTube Short blueprint.\n"
        f"News Headline: {news_item['title']}\n"
        f"News Context: {news_item['summary']}\n\n"
        "Return STRICT JSON ONLY (no markdown fences) with these exact keys (NEVER use emoji in badge, hook_headline, points, or takeaway):\n"
        "{\n"
        '  "badge": "TRAVEL ALERT  •  <4-6 local chars>",\n'
        '  "hook_headline": "<punchy 12-16 char shock hook headline, plain text NO emoji>",\n'
        '  "points": [\n'
        '    ["<short bold title 1 (<=14 chars, NO emoji)>", "<1-line practical rule (<=32 chars, NO emoji)>"],\n'
        '    ["<short bold title 2 (<=14 chars, NO emoji)>", "<1-line practical rule (<=32 chars, NO emoji)>"],\n'
        '    ["<short bold title 3 (<=14 chars, NO emoji)>", "<1-line practical rule (<=32 chars, NO emoji)>"]\n'
        "  ],\n"
        '  "takeaway": "<1 short summary line (<=34 chars, NO emoji)>",\n'
        '  "image_queries": ["<English scenic outdoor travel landscape photo query 1 (nature/ocean/skyline/sunset, NEVER indoor airport rooms)>", "<scenic landscape query 2>", "<scenic landscape query 3>"],\n'
        '  "tts_script": "<snappy 13-15 second spoken voiceover script (STRICTLY <=130 Korean chars or <=95 Chinese chars) ending with subscribe CTA, plain text no symbols>",\n'
        '  "engagement_question": "<1 short comment-bait question>",\n'
        '  "hashtags": ["#tag1", "#tag2", "#tag3", "#tag4"]\n'
        "}"
    )

    for model_name in ("gemini-3.5-flash-lite", "gemini-2.5-flash-lite", "gemini-2.5-flash"):
        try:
            resp = requests.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent",
                params={"key": api_key},
                headers={"Content-Type": "application/json"},
                json={
                    "contents": [{"parts": [{"text": prompt}]}],
                    "generationConfig": {
                        "temperature": 0.65,
                        "responseMimeType": "application/json",
                    },
                },
                timeout=35,
            )
            if resp.status_code != 200:
                logger.warning("Gemini API (%s) HTTP %s: %s", model_name, resp.status_code, resp.text[:250])
                continue
            raw_text = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
            raw_text = re.sub(r"^```json\s*|\s*```$", "", raw_text.strip())
            data = json.loads(raw_text)

            points = [(str(p[0]), str(p[1])) for p in data["points"][:3]]
            if len(points) < 3:
                return None
            trend_key = f"{market_code}-news-{hashlib.sha1(news_item['title'].encode('utf-8')).hexdigest()[:10]}"
            logger.info("Gemini (%s) distilled trend successfully.", model_name)
            return TrendTopic(
                market=market_code,
                trend_key=trend_key,
                badge=str(data.get("badge", "TRAVEL ALERT")),
                hook_headline=str(data["hook_headline"]),
                points=points,
                takeaway=str(data.get("takeaway", "")),
                image_queries=[str(q) for q in data.get("image_queries", [])[:3]] or ["airport terminal sunset", "Tokyo Shibuya night", "airplane window clouds"],
                source_title=news_item["title"],
                source_url=news_item["link"],
                tts_script=str(data["tts_script"]),
                engagement_question=str(data.get("engagement_question", "")),
                hashtags=[str(h) for h in data.get("hashtags", [])[:5]],
            )
        except Exception as exc:
            logger.warning("Gemini (%s) trend distillation failed: %s", model_name, exc)
    return None


def _pick_evergreen_trend(market_code: str, db: AutopilotDB, *, ignore_dedup: bool = False) -> Optional[TrendTopic]:
    for item in EVERGREEN_TRENDS.get(market_code, []):
        if not ignore_dedup and db.is_trend_duplicate(market_code, item["key"], days=14):
            continue
        return TrendTopic(
            market=market_code,
            trend_key=item["key"],
            badge=item["badge"],
            hook_headline=item["hook_headline"],
            points=list(item["points"]),
            takeaway=item["takeaway"],
            image_queries=list(item["image_queries"]),
            source_title=item["source_title"],
            source_url="",
            tts_script=item["tts_script"],
            engagement_question=item["engagement_question"],
            hashtags=list(item["hashtags"]),
        )
    return None


def fetch_best_trend(
    market_code: str,
    creds: SharedCredentials,
    db: AutopilotDB,
    *,
    demo: bool = False,
    ignore_dedup: bool = False,
) -> Optional[TrendTopic]:
    """Fetch a fresh viral travel trend topic (RSS + Gemini, falling back cleanly to curated evergreen alerts)."""
    if demo:
        return _pick_evergreen_trend(market_code, db, ignore_dedup=True)

    # 1. Try live RSS + Gemini API when GEMINI_API_KEY is available
    if creds.gemini_api_key:
        candidates = _fetch_rss_candidates(market_code)
        for item in candidates[:6]:
            key = f"{market_code}-news-{hashlib.sha1(item['title'].encode('utf-8')).hexdigest()[:10]}"
            if not ignore_dedup and db.is_trend_duplicate(market_code, key, days=14):
                continue
            topic = _distill_with_gemini(market_code, item, creds.gemini_api_key)
            if topic:
                logger.info("[%s] Distilled live RSS trend via Gemini: %s", market_code.upper(), topic.hook_headline)
                return topic

    # 2. Fallback to curated evergreen high-viral travel rules (works out of the box with zero keys!)
    topic = _pick_evergreen_trend(market_code, db, ignore_dedup=ignore_dedup)
    if topic:
        logger.info("[%s] Selected curated travel alert topic: %s", market_code.upper(), topic.hook_headline)
    return topic


def build_trend_copy_bundle(
    topic: TrendTopic,
    creds: SharedCredentials,
    *,
    youtube_url: str = "",
) -> PlatformCopyBundle:
    """Build viral social copy for a TrendTopic — 100% direct YouTube + affiliate monetization (ZERO github.io)."""
    cfg = MARKETS[topic.market]
    yt_target = youtube_url or cfg.youtube_channel_url
    tags_str = " ".join(topic.hashtags)

    if creds.klook_aid:
        klook_url = f"https://www.klook.com/{cfg.klook_lang}/search/result/?query=eSIM+airport+transfer&aid={creds.klook_aid}"
    else:
        klook_url = creds.klook_tp_url
    airalo_url = creds.airalo_tp_url

    pts_lines = "\n".join(
        f"{i + 1}️⃣ {title}：{detail}" if topic.market == "tw" else f"{i + 1}️⃣ {title}: {detail}"
        for i, (title, detail) in enumerate(topic.points)
    )

    if topic.market == "tw":
        threads_main = (
            f"🚨 {topic.hook_headline}\n\n"
            f"準備出國的先存起來，這 3 個重點一定要看：\n"
            f"{pts_lines}\n\n"
            f"💡 {topic.takeaway}\n\n"
            f"💬 {topic.engagement_question}\n"
            f"🎬 15 秒語音整理短片已上 YouTube（{cfg.youtube_handle}），影片直達連結放第一則留言 👇"
        )
        threads_reply = (
            f"🎬 15秒重點影音整理（YouTube Shorts）：\n{yt_target}\n\n"
            f"🏨🎟️ Klook 住宿・機場快線・票券：{klook_url}\n"
            f"📶 出國必備 eSIM (Airalo)：{airalo_url}"
        )
        instagram_caption = (
            f"🚨 {topic.hook_headline}\n\n"
            f"出國前一定要先看這 3 點，別到機場才踩雷 ✈️👇\n"
            f"{pts_lines}\n\n"
            f"💡 重點整理：{topic.takeaway}\n\n"
            f"🎬 想每天看 15 秒最新旅遊規定＋跳水機票快報？\n"
            f"👉 立刻去 YouTube 訂閱「{cfg.brand_name}」（搜 {cfg.youtube_handle}）🔔\n"
            f"💬 {topic.engagement_question}\n\n"
            f"{tags_str}"
        )
        youtube_title = f"🚨 {topic.hook_headline} 出國前必看3重點 #Shorts"[:98]
        youtube_description = (
            f"🚨 {topic.hook_headline}\n\n"
            f"{pts_lines}\n\n"
            f"💡 {topic.takeaway}\n\n"
            f"🏨🎟️ Klook 住宿・機場快線・票券：{klook_url}\n"
            f"📶 出國必備 eSIM (Airalo)：{airalo_url}\n"
            f"🔔 訂閱 {cfg.youtube_handle}，每天掌握出國新制與超值國際機票！\n\n"
            f"#Shorts {tags_str}"
        )
        youtube_comment = (
            f"✈️ 出國必備優惠連結整理：\n"
            f"🏨🎟️ Klook 住宿・門票：{klook_url}\n"
            f"📶 Airalo eSIM 12% 優惠：{airalo_url}\n\n"
            f"💬 {topic.engagement_question}"
        )
        tiktok_caption = f"🚨 {topic.hook_headline} 出國前必看！完整清單在 YouTube {cfg.youtube_handle} {tags_str}"
        x_text = (
            f"🚨 {topic.hook_headline}\n"
            f"{pts_lines}\n"
            f"🎬 15秒影音整理看 YouTube {cfg.youtube_handle} 👆\n"
            f"{tags_str}"
        )[:275]
    else:
        threads_main = (
            f"🚨 {topic.hook_headline}\n\n"
            f"출국 전 꼭 저장해야 할 핵심 3가지:\n"
            f"{pts_lines}\n\n"
            f"💡 {topic.takeaway}\n\n"
            f"💬 {topic.engagement_question}\n"
            f"🎬 15초 음성 브리핑은 유튜브 ({cfg.youtube_handle}) 바로가기 → 링크는 첫 번째 댓글 👇"
        )
        threads_reply = (
            f"🎬 15초 핵심 정리 (유튜브 쇼츠 바로가기):\n{yt_target}\n\n"
            f"🏨🎟️ 클룩(Klook) 숙소·투어·교통 특가: {klook_url}\n"
            f"📶 해외여행 필수 eSIM (Airalo): {airalo_url}"
        )
        instagram_caption = (
            f"🚨 {topic.hook_headline}\n\n"
            f"공항 가기 전 이 3가지만 꼭 체크하세요 ✈️👇\n"
            f"{pts_lines}\n\n"
            f"💡 요약: {topic.takeaway}\n\n"
            f"🎬 매일 최신 해외여행 규정 + 국제선 초특가 15초 쇼츠!\n"
            f"👉 유튜브에서 '{cfg.brand_name}' ({cfg.youtube_handle}) 구독 + 알림 설정 🔔\n"
            f"💬 {topic.engagement_question}\n\n"
            f"{tags_str}"
        )
        youtube_title = f"🚨 {topic.hook_headline} 출국 전 필독 3가지 #Shorts"[:98]
        youtube_description = (
            f"🚨 {topic.hook_headline}\n\n"
            f"{pts_lines}\n\n"
            f"💡 {topic.takeaway}\n\n"
            f"🏨🎟️ 클룩(Klook) 숙소·투어·교통 특가: {klook_url}\n"
            f"📶 해외여행 필수 eSIM (Airalo): {airalo_url}\n"
            f"🔔 {cfg.youtube_handle} 구독하고 매일 여행 꿀팁과 국제선 초특가 받아가세요!\n\n"
            f"#Shorts {tags_str}"
        )
        youtube_comment = (
            f"✈️ 출국 전 필수 할인 링크 모음:\n"
            f"🏨🎟️ 클룩(Klook) 숙소·투어 특가: {klook_url}\n"
            f"📶 해외 필수 eSIM (Airalo): {airalo_url}\n\n"
            f"💬 {topic.engagement_question}"
        )
        tiktok_caption = f"🚨 {topic.hook_headline} 출국 전 필독! 유튜브 {cfg.youtube_handle} 구독 🔔 {tags_str}"
        x_text = (
            f"🚨 {topic.hook_headline}\n"
            f"{pts_lines}\n"
            f"🎬 15초 정리 영상은 유튜브 {cfg.youtube_handle} 👆\n"
            f"{tags_str}"
        )[:275]

    return PlatformCopyBundle(
        threads_main=threads_main,
        threads_reply=threads_reply,
        instagram_caption=instagram_caption,
        youtube_title=youtube_title,
        youtube_description=youtube_description,
        youtube_comment=youtube_comment,
        youtube_tags=[h.lstrip("#") for h in topic.hashtags] + ["Shorts"],
        tiktok_caption=tiktok_caption,
        x_text=x_text,
        x_text_with_link=f"{x_text}\n{yt_target}",
        tts_script=topic.tts_script,
    )
