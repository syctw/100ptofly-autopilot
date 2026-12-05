"""Bilingual (zh-TW / ko-KR) platform-native copywriter and TTS script generator."""

from __future__ import annotations

from dataclasses import dataclass

from .config import MARKETS, format_price
from .fetcher import FlightDeal


@dataclass(frozen=True)
class PlatformCopyBundle:
    threads_main: str  # Strictly NO links (avoids reach throttling)
    threads_reply: str  # 1st reply containing Bio + Aviasales + Agoda + Trip.com + Klook links
    instagram_caption: str
    youtube_title: str
    youtube_description: str
    youtube_tags: list[str]
    tiktok_caption: str
    x_text: str  # Default NO link ($0.015 budget mode)
    x_text_with_link: str
    tts_script: str


def _short_date(iso_date: str) -> str:
    # "2026-06-12" -> "06/12"
    return f"{iso_date[5:7]}/{iso_date[8:10]}"


def build_copy_bundle(deal: FlightDeal) -> PlatformCopyBundle:
    cfg = MARKETS[deal.market]
    price_str = format_price(deal.price, deal.market)
    base_str = format_price(deal.baseline_price, deal.market)
    save_str = format_price(deal.savings_amount, deal.market)
    dep_short = _short_date(deal.depart_date)
    ret_short = _short_date(deal.return_date)
    disc_int = int(round(deal.discount_pct))

    if deal.market == "tw":
        flight_type = "直飛來回" if deal.is_direct else "1轉機來回"
        pto_tag = f"請 {deal.pto_days} 天特休玩 {deal.trip_days} 天"

        threads_main = (
            f"{cfg.brand_name} {deal.episode_label} ✈️\n\n"
            f"【{deal.origin_city} → {deal.dest_city}】{flight_type}跳水 {price_str}！\n"
            f"平常均價 {base_str}，這波直接現省 {save_str}（-{disc_int}%）🔥\n\n"
            f"📅 日期：{dep_short} – {ret_short}（{deal.nights}晚{deal.trip_days}天）\n"
            f"🗓️ 特休攻略：{pto_tag}\n"
            f"🛫 航空：{deal.airline_name}\n\n"
            f"👇 同日期機票＋飯店＋體驗連結放第一則留言，手速搶！"
        )

        threads_reply = (
            f"🔗 {deal.episode_label} {deal.origin}→{deal.destination} 同日期一站打包：\n\n"
            f"📌 全部整理頁：{deal.links['bio']}\n"
            f"✈️ 查即時機票：{deal.links['flight']}\n"
            f"🏨 Agoda 同日住宿：{deal.links['agoda']}\n"
            f"🏨 Trip.com 同日飯店：{deal.links['trip']}\n"
            f"🎟️ Klook 票券/eSIM：{deal.links['klook']}"
        )

        instagram_caption = (
            f"{cfg.brand_name} {deal.episode_label} ✈️\n"
            f"{deal.origin_city}({deal.origin}) ➝ {deal.dest_city}({deal.destination}) "
            f"{flight_type} {price_str}（-{disc_int}% OFF）🔥\n\n"
            f"• 均價 {base_str} ➝ 現在只要 {price_str}（省下 {save_str}）\n"
            f"• 推薦日期：{deal.depart_date} ~ {deal.return_date}\n"
            f"• 特休排法：{pto_tag}\n"
            f"• 執飛航空：{deal.airline_name}\n\n"
            f"👉 點主頁 Bio 連結（{cfg.handle}），同日期機票、Agoda / Trip.com 飯店與 Klook 行程一次看！\n"
            f"追蹤 {cfg.handle}，把特休飛成最值得的回憶。\n\n"
            f"#特休的100種飛法 #便宜機票 #機票優惠 #{deal.dest_city}自由行 "
            f"#{deal.origin_city}出發 #出國省錢 #特休攻略"
        )

        youtube_title = (
            f"{deal.episode_label} {deal.origin_city}飛{deal.dest_city}只要{price_str}！"
            f"-{disc_int}%跳水機票 {pto_tag} #Shorts"
        )[:98]

        youtube_description = (
            f"{cfg.brand_name} {deal.episode_label} ({cfg.handle})\n"
            f"{deal.origin_city}({deal.origin}) → {deal.dest_city}({deal.destination}) {flight_type} {price_str}\n"
            f"日期：{deal.depart_date} ~ {deal.return_date}（{pto_tag}）\n"
            f"均價 {base_str}，現省 {save_str}（-{disc_int}%）\n\n"
            f"📌 全部優惠清單：{deal.links['bio']}\n"
            f"✈️ 機票比價：{deal.links['flight']}\n"
            f"🏨 Agoda 住宿：{deal.links['agoda']}\n"
            f"🏨 Trip.com 飯店：{deal.links['trip']}\n"
            f"🎟️ Klook 行程：{deal.links['klook']}\n\n"
            f"#Shorts #特休的100種飛法 #便宜機票 #{deal.dest_city}"
        )

        youtube_tags = [
            "特休的100種飛法",
            "便宜機票",
            "跳水機票",
            deal.dest_city,
            f"{deal.dest_city}機票",
            "Shorts",
        ]

        tiktok_caption = (
            f"{deal.episode_label} {deal.origin_city}飛{deal.dest_city} {price_str} (-{disc_int}%) ✈️ "
            f"{dep_short}-{ret_short} {pto_tag}！同日期機酒連結在主頁 Bio 👆 "
            f"#特休的100種飛法 #便宜機票 #{deal.dest_city}旅遊"
        )

        x_text = (
            f"{cfg.brand_name} {deal.episode_label} ✈️\n"
            f"{deal.origin_city}({deal.origin})→{deal.dest_city}({deal.destination}) {flight_type} {price_str} (-{disc_int}%)\n"
            f"📅 {dep_short}~{ret_short}｜{pto_tag}｜{deal.airline_name}\n"
            f"均價 {base_str} 現省 {save_str}，同日機酒直達連結見主頁 Bio 👆\n"
            f"#便宜機票 #{deal.dest_city} #特休的100種飛法"
        )

        x_text_with_link = f"{x_text}\n{deal.links['bio']}"

        tts_script = (
            f"特休的第{deal.episode_num}種飛法！"
            f"{deal.origin_city}飛{deal.dest_city}{flight_type}跳水只要{deal.price:,}元，"
            f"比平常省下{disc_int}%！"
            f"{deal.depart_date[5:7].lstrip('0')}月{deal.depart_date[8:10].lstrip('0')}號出發，"
            f"只要請{deal.pto_days}天特休就能玩{deal.trip_days}天。"
            f"同日期機票跟飯店連結已經整理在主頁簡介，快去搶票！"
        )

    else:
        # Korean market (kr) — 연차 쓰는 100가지 비행 (@100ptofly.kr)
        flight_type = "직항 왕복" if deal.is_direct else "1회 경유 왕복"
        pto_tag = f"연차 {deal.pto_days}일로 {deal.nights}박 {deal.trip_days}일"

        threads_main = (
            f"{cfg.brand_name} {deal.episode_label} ✈️\n\n"
            f"[{deal.origin_city} → {deal.dest_city}] {flight_type} 특가 {price_str}!\n"
            f"평소 평균 {base_str} 대비 {save_str} 절약 (-{disc_int}%) 🔥\n\n"
            f"📅 일정: {dep_short} – {ret_short} ({deal.nights}박 {deal.trip_days}일)\n"
            f"🗓️ 연차 꿀팁: {pto_tag}\n"
            f"🛫 항공사: {deal.airline_name}\n\n"
            f"👇 같은 날짜 항공권 + 숙소 + 액티비티 링크는 첫 번째 댓글에 바로 남겨뒀어요!"
        )

        threads_reply = (
            f"🔗 {deal.episode_label} {deal.origin}→{deal.destination} 같은 날짜 한 번에 예약:\n\n"
            f"📌 전체 특가 모음: {deal.links['bio']}\n"
            f"✈️ 실시간 항공권: {deal.links['flight']}\n"
            f"🏨 아고다 동일 일정 숙소: {deal.links['agoda']}\n"
            f"🏨 트립닷컴 동일 일정 호텔: {deal.links['trip']}\n"
            f"🎟️ 클룩 투어·유심: {deal.links['klook']}"
        )

        instagram_caption = (
            f"{cfg.brand_name} {deal.episode_label} ✈️\n"
            f"{deal.origin_city}({deal.origin}) ➝ {deal.dest_city}({deal.destination}) "
            f"{flight_type} {price_str} (-{disc_int}% OFF) 🔥\n\n"
            f"• 평소 평균 {base_str} ➝ 지금 {price_str} ({save_str} 절약)\n"
            f"• 추천 일정: {deal.depart_date} ~ {deal.return_date}\n"
            f"• 연차 활용: {pto_tag}\n"
            f"• 운항 항공사: {deal.airline_name}\n\n"
            f"👉 프로필 링크({cfg.handle})에서 같은 날짜 항공권·아고다·트립닷컴·클룩 바로 확인하세요!\n"
            f"팔로우하고 매일 뜨는 초특가 항공권 놓치지 마세요.\n\n"
            f"#연차쓰는100가지비행 #특가항공권 #항공권특가 #{deal.dest_city}여행 "
            f"#{deal.origin_city}출발 #해외여행꿀팁 #연차여행"
        )

        youtube_title = (
            f"{deal.episode_label} {deal.origin_city}→{deal.dest_city} 왕복 {price_str}! "
            f"-{disc_int}% 초특가 {pto_tag} #Shorts"
        )[:98]

        youtube_description = (
            f"{cfg.brand_name} {deal.episode_label} ({cfg.handle})\n"
            f"{deal.origin_city}({deal.origin}) → {deal.dest_city}({deal.destination}) {flight_type} {price_str}\n"
            f"일정: {deal.depart_date} ~ {deal.return_date} ({pto_tag})\n"
            f"평소 {base_str} 대비 {save_str} 절약 (-{disc_int}%)\n\n"
            f"📌 전체 특가 리스트: {deal.links['bio']}\n"
            f"✈️ 항공권 검색: {deal.links['flight']}\n"
            f"🏨 아고다 숙소: {deal.links['agoda']}\n"
            f"🏨 트립닷컴 호텔: {deal.links['trip']}\n"
            f"🎟️ 클룩 액티비티: {deal.links['klook']}\n\n"
            f"#Shorts #연차쓰는100가지비행 #특가항공권 #{deal.dest_city}여행"
        )

        youtube_tags = [
            "연차쓰는100가지비행",
            "특가항공권",
            "항공권특가",
            f"{deal.dest_city}여행",
            f"{deal.dest_city}항공권",
            "Shorts",
        ]

        tiktok_caption = (
            f"{deal.episode_label} {deal.origin_city}→{deal.dest_city} 왕복 {price_str} (-{disc_int}%) ✈️ "
            f"{dep_short}~{ret_short} {pto_tag}! 동일 일정 항공·숙소 링크는 프로필 링크에 👆 "
            f"#연차쓰는100가지비행 #특가항공권 #{deal.dest_city}여행"
        )

        x_text = (
            f"{cfg.brand_name} {deal.episode_label} ✈️\n"
            f"{deal.origin_city}({deal.origin})→{deal.dest_city}({deal.destination}) {flight_type} {price_str} (-{disc_int}%)\n"
            f"📅 {dep_short}~{ret_short} | {pto_tag} | {deal.airline_name}\n"
            f"평균 {base_str} 대비 {save_str} 절약! 동일 날짜 항공+숙소 링크는 프로필 링크 👆\n"
            f"#특가항공권 #{deal.dest_city}여행 #연차쓰는100가지비행"
        )

        x_text_with_link = f"{x_text}\n{deal.links['bio']}"

        price_man = round(deal.price / 10000, 1)
        tts_script = (
            f"연차 쓰는 {deal.episode_num}번째 비행! "
            f"{deal.origin_city}에서 {deal.dest_city} {flight_type} 항공권이 "
            f"{price_man:g}만원대, 평소보다 {disc_int}퍼센트 저렴하게 떴어요. "
            f"{deal.depart_date[5:7].lstrip('0')}월 {deal.depart_date[8:10].lstrip('0')}일 출발, "
            f"연차 {deal.pto_days}일로 {deal.nights}박 {deal.trip_days}일 다녀올 수 있습니다. "
            f"같은 날짜 항공권과 숙소 링크는 프로필에서 바로 확인하세요!"
        )

    return PlatformCopyBundle(
        threads_main=threads_main,
        threads_reply=threads_reply,
        instagram_caption=instagram_caption,
        youtube_title=youtube_title,
        youtube_description=youtube_description,
        youtube_tags=youtube_tags,
        tiktok_caption=tiktok_caption,
        x_text=x_text,
        x_text_with_link=x_text_with_link,
        tts_script=tts_script,
    )
