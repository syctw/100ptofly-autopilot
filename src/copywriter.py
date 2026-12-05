"""Bilingual (zh-TW / ko-KR) viral copywriter with YouTube Shorts traffic funneling & TTS script."""

from __future__ import annotations

from dataclasses import dataclass

from .config import MARKETS, format_price
from .fetcher import FlightDeal


@dataclass(frozen=True)
class PlatformCopyBundle:
    threads_main: str  # Strictly NO links (avoids reach throttling; hooks -> YouTube + 1st reply)
    threads_reply: str  # 1st reply <= 500 chars: YouTube Shorts URL + Bio Site + Agoda
    instagram_caption: str  # High-converting viral caption driving viewers to YouTube + Bio link
    youtube_title: str
    youtube_description: str
    youtube_tags: list[str]
    tiktok_caption: str
    x_text: str  # Default NO link ($0.015 budget mode) with YouTube channel callout
    x_text_with_link: str
    tts_script: str  # Fast-paced scroll-stopping Shorts voiceover


def _short_date(iso_date: str) -> str:
    return f"{iso_date[5:7]}/{iso_date[8:10]}"


def build_copy_bundle(deal: FlightDeal, *, youtube_url: str = "") -> PlatformCopyBundle:
    cfg = MARKETS[deal.market]
    price_str = format_price(deal.price, deal.market)
    base_str = format_price(deal.baseline_price, deal.market)
    save_str = format_price(deal.savings_amount, deal.market)
    dep_short = _short_date(deal.depart_date)
    ret_short = _short_date(deal.return_date)
    disc_int = int(round(deal.discount_pct))
    yt_target = youtube_url or cfg.youtube_channel_url

    if deal.market == "tw":
        flight_type = "直飛來回" if deal.is_direct else "1轉機來回"
        pto_tag = f"請 {deal.pto_days} 天特休玩 {deal.trip_days} 天"

        threads_main = (
            f"🚨 確定不是標錯價？！{deal.origin_city}飛{deal.dest_city}來回只要 {price_str}！！\n\n"
            f"這波直接砍掉 {disc_int}%，比平常均價 {base_str} 現省 {save_str} 💸\n"
            f"拿去升級飯店或吃一頓頂級燒肉都還有找！\n\n"
            f"✈️ {cfg.brand_name} {deal.episode_label}\n"
            f"📅 {dep_short} – {ret_short}（{deal.nights}晚{deal.trip_days}天｜{pto_tag}）\n"
            f"🛫 {deal.airline_name}（{flight_type}）\n\n"
            f"🎬 15 秒語音攻略短片已上 YouTube（搜 {cfg.youtube_handle}）\n"
            f"👇 YouTube 影片＋同日期機票／飯店連結放第一則留言，手速慢就沒了！"
        )

        threads_reply = (
            f"🎬 15秒語音攻略＋搶票重點（YouTube）：\n{yt_target}\n\n"
            f"📌 {deal.episode_label} 同日期機票＋Agoda＋Trip＋Klook 一站直達：\n{deal.links['bio']}"
        )

        instagram_caption = (
            f"🚨 {deal.origin_city}飛{deal.dest_city} {price_str}（-{disc_int}% OFF）！特休真的可以請下去了 ✈️🔥\n\n"
            f"別人買來回都要 {base_str}，這組直接幫你省下 {save_str} 💸\n"
            f"不用請長假，{pto_tag} 剛剛好說走就走！\n\n"
            f"📋 登機證重點（{cfg.brand_name} {deal.episode_label}）\n"
            f"• 航線：{deal.origin_city}({deal.origin}) ➝ {deal.dest_city}({deal.destination}) {flight_type}\n"
            f"• 日期：{deal.depart_date} ~ {deal.return_date}（{deal.nights}晚{deal.trip_days}天）\n"
            f"• 航空：{deal.airline_name}\n\n"
            f"🎬 想看每天第一手「15秒跳水機票語音快報」？\n"
            f"👉 立刻去 YouTube 訂閱「{cfg.brand_name}」（搜 {cfg.youtube_handle}）開啟小鈴鐺 🔔\n"
            f"🔗 同日期機票＋Agoda／Trip.com 飯店直達連結就在主頁 Bio！\n\n"
            f"💬 留言「{deal.dest_city}」或標記那個欠你一趟出國的朋友👇\n\n"
            f"#特休的100種飛法 #便宜機票 #跳水機票 #{deal.dest_city}自由行 "
            f"#{deal.origin_city}出發 #出國省錢 #特休攻略"
        )

        youtube_title = (
            f"{deal.episode_label} {deal.origin_city}飛{deal.dest_city}只要{price_str}？！"
            f"現省{disc_int}% {pto_tag} #Shorts"
        )[:98]

        youtube_description = (
            f"🚨 {cfg.brand_name} {deal.episode_label}｜每日自動抓國際線 -22%↑ 跳水機票！\n"
            f"✈️ {deal.origin_city}({deal.origin}) → {deal.dest_city}({deal.destination}) {flight_type} {price_str}\n"
            f"📅 日期：{deal.depart_date} ~ {deal.return_date}（{pto_tag}）\n"
            f"💸 均價 {base_str} ➝ 現省 {save_str}（-{disc_int}%）\n\n"
            f"👇 同日期機酒一站直達（手速搶票）：\n"
            f"📌 全部整理頁：{deal.links['bio']}\n"
            f"✈️ 即時機票比價：{deal.links['flight']}\n"
            f"🏨 Agoda 同日住宿：{deal.links['agoda']}\n"
            f"🏨 Trip.com 飯店：{deal.links['trip']}\n"
            f"🎟️ Klook 票券/eSIM：{deal.links['klook']}\n\n"
            f"🔔 訂閱 {cfg.youtube_handle}，每天幫你掃出最划算的出國機票！\n"
            f"#Shorts #特休的100種飛法 #便宜機票 #{deal.dest_city}"
        )

        youtube_tags = [
            "特休的100種飛法",
            "便宜機票",
            "跳水機票",
            deal.dest_city,
            f"{deal.dest_city}機票",
            "出國省錢",
            "Shorts",
        ]

        tiktok_caption = (
            f"🚨 {deal.episode_label} {deal.origin_city}飛{deal.dest_city} {price_str} (-{disc_int}%) ✈️ "
            f"{pto_tag}！完整語音快報在 YouTube 搜 {cfg.youtube_handle}，同日機酒連結在 Bio 👆 "
            f"#特休的100種飛法 #便宜機票 #{deal.dest_city}"
        )

        x_text = (
            f"🚨 {cfg.brand_name} {deal.episode_label} ✈️\n"
            f"{deal.origin_city}({deal.origin})→{deal.dest_city}({deal.destination}) {flight_type} {price_str} (-{disc_int}%)\n"
            f"📅 {dep_short}~{ret_short}｜{pto_tag}｜省 {save_str}\n"
            f"🎬 完整15秒攻略看 YouTube {cfg.youtube_handle}｜同日機酒連結見主頁 Bio 👆\n"
            f"#便宜機票 #{deal.dest_city}"
        )

        x_text_with_link = f"{x_text}\n{yt_target}"

        tts_script = (
            f"先別滑走！特休的第{deal.episode_num}種飛法來了！"
            f"{deal.origin_city}飛{deal.dest_city}{flight_type}直接跳水只要{deal.price:,}元，"
            f"比平常大省{disc_int}%！"
            f"{deal.depart_date[5:7].lstrip('0')}月{deal.depart_date[8:10].lstrip('0')}號出發，"
            f"只要請{deal.pto_days}天特休就能爽玩{deal.trip_days}天！"
            f"同日期機票跟飯店連結都在下方資訊欄，訂閱頻道每天收第一手跳水機票！"
        )

    else:
        # Korean market (kr) — 연차 쓰는 100가지 비행 (@100ptofly.kr / YouTube @100ptofly_kr)
        flight_type = "직항 왕복" if deal.is_direct else "1회 경유 왕복"
        pto_tag = f"연차 {deal.pto_days}일로 {deal.nights}박 {deal.trip_days}일"
        price_man = round(deal.price / 10000)

        threads_main = (
            f"🚨 이 가격 실화야?! {deal.origin_city}→{deal.dest_city} 왕복 {price_str} 떴다!! ✈️\n\n"
            f"평소 평균 {base_str}인데 지금 {disc_int}% 뚝 떨어져서 {save_str} 바로 세이브 💸\n"
            f"아낀 돈으로 현지 맛집 + 호텔 업그레이드까지 가능!\n\n"
            f"🎫 {cfg.brand_name} {deal.episode_label}\n"
            f"📅 {dep_short} – {ret_short} ({pto_tag})\n"
            f"🛫 {deal.airline_name} ({flight_type})\n\n"
            f"🎬 15초 음성 브리핑은 유튜브 '{cfg.brand_name}' ({cfg.youtube_handle}) 에서 바로 보기!\n"
            f"👇 유튜브 쇼츠 + 같은 날짜 항공권·숙소 링크는 첫 번째 댓글에 남겨뒀어요!"
        )

        threads_reply = (
            f"🎬 15초 특가 브리핑 (유튜브 쇼츠 바로가기):\n{yt_target}\n\n"
            f"📌 {deal.episode_label} 동일 일정 항공권·아고다·트립닷컴·클룩:\n{deal.links['bio']}"
        )

        instagram_caption = (
            f"🚨 {deal.origin_city}→{deal.dest_city} 왕복 {price_str} (-{disc_int}% OFF)!! 연차 쓸 타이밍 왔다 ✈️🔥\n\n"
            f"남들 다 {base_str} 낼 때 지금 잡으면 무려 {save_str} 절약 💸\n"
            f"딱 {pto_tag} 일정이라 직장인 연차 쓰기 완벽해요!\n\n"
            f"📋 보딩패스 요약 ({cfg.brand_name} {deal.episode_label})\n"
            f"• 노선: {deal.origin_city}({deal.origin}) ➝ {deal.dest_city}({deal.destination}) {flight_type}\n"
            f"• 일정: {deal.depart_date} ~ {deal.return_date} ({deal.nights}박 {deal.trip_days}일)\n"
            f"• 항공사: {deal.airline_name}\n\n"
            f"🎬 매일 가장 먼저 뜨는 국제선 초특가 15초 쇼츠!\n"
            f"👉 유튜브에서 '{cfg.brand_name}' ({cfg.youtube_handle}) 구독 + 알림 설정해두세요 🔔\n"
            f"🔗 같은 날짜 항공권·아고다·트립닷컴 예약 링크는 프로필 링크에 정리 완료!\n\n"
            f"💬 같이 떠날 친구 태그하거나 댓글에 '{deal.dest_city}' 남겨보세요 👇\n\n"
            f"#연차쓰는100가지비행 #특가항공권 #해외여행특가 #{deal.dest_city}여행 "
            f"#{deal.origin_city}출발 #직장인연차 #항공권꿀팁"
        )

        youtube_title = (
            f"{deal.episode_label} {deal.origin_city}→{deal.dest_city} 왕복 {price_str} 실화?! "
            f"-{disc_int}% {pto_tag} #Shorts"
        )[:98]

        youtube_description = (
            f"🚨 {cfg.brand_name} {deal.episode_label} | 매일 국제선 -22%↑ 초특가 자동 레이더!\n"
            f"✈️ {deal.origin_city}({deal.origin}) → {deal.dest_city}({deal.destination}) {flight_type} {price_str}\n"
            f"📅 일정: {deal.depart_date} ~ {deal.return_date} ({pto_tag})\n"
            f"💸 평소 {base_str} 대비 {save_str} 절약 (-{disc_int}%)\n\n"
            f"👇 같은 날짜 항공권 + 숙소 한 번에 예약:\n"
            f"📌 전체 특가 모음: {deal.links['bio']}\n"
            f"✈️ 실시간 항공권: {deal.links['flight']}\n"
            f"🏨 아고다 동일 일정 숙소: {deal.links['agoda']}\n"
            f"🏨 트립닷컴 호텔: {deal.links['trip']}\n"
            f"🎟️ 클룩 투어·유심: {deal.links['klook']}\n\n"
            f"🔔 {cfg.youtube_handle} 구독하고 매일 뜨는 국제선 초특가 놓치지 마세요!\n"
            f"#Shorts #연차쓰는100가지비행 #특가항공권 #{deal.dest_city}여행"
        )

        youtube_tags = [
            "연차쓰는100가지비행",
            "특가항공권",
            "해외여행특가",
            f"{deal.dest_city}여행",
            f"{deal.dest_city}항공권",
            "직장인연차",
            "Shorts",
        ]

        tiktok_caption = (
            f"🚨 {deal.episode_label} {deal.origin_city}→{deal.dest_city} 왕복 {price_str} (-{disc_int}%) ✈️ "
            f"{pto_tag}! 매일 초특가 알림은 유튜브 {cfg.youtube_handle} 구독 🔔 링크는 프로필 👆 "
            f"#연차쓰는100가지비행 #특가항공권 #{deal.dest_city}여행"
        )

        x_text = (
            f"🚨 {cfg.brand_name} {deal.episode_label} ✈️\n"
            f"{deal.origin_city}({deal.origin})→{deal.dest_city}({deal.destination}) {flight_type} {price_str} (-{disc_int}%)\n"
            f"📅 {dep_short}~{ret_short} | {pto_tag} | {save_str} 절약\n"
            f"🎬 15초 특가 브리핑은 유튜브 {cfg.youtube_handle} 구독! 예약 링크는 프로필 👆\n"
            f"#특가항공권 #{deal.dest_city}여행"
        )

        x_text_with_link = f"{x_text}\n{yt_target}"

        tts_script = (
            f"잠깐! 연차 {deal.pto_days}일이면 {price_man}만원대로 {deal.dest_city} 갑니다! "
            f"연차 쓰는 {deal.episode_num}번째 비행, "
            f"{deal.origin_city}에서 {deal.dest_city} {flight_type} 항공권이 평소보다 {disc_int}퍼센트나 빠졌어요! "
            f"{deal.depart_date[5:7].lstrip('0')}월 {deal.depart_date[8:10].lstrip('0')}일 출발, {deal.nights}박 {deal.trip_days}일! "
            f"예약 링크는 아래 설명란에 있고, 매일 뜨는 국제선 초특가 구독하고 제일 먼저 받아가세요!"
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
