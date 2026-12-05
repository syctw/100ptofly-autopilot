"""Bilingual (zh-TW / ko-KR) viral copywriter — 100% direct monetization (YouTube + Affiliates only, ZERO github.io)."""

from __future__ import annotations

from dataclasses import dataclass

from .config import MARKETS, format_price
from .fetcher import FlightDeal


@dataclass(frozen=True)
class PlatformCopyBundle:
    threads_main: str  # Strictly NO links (protects reach; hooks -> YouTube + 1st reply)
    threads_reply: str  # 1st reply <= 500 chars: YouTube Shorts URL + Direct Affiliate Links (NO github.io)
    instagram_caption: str  # Viral caption funneling straight to YouTube Shorts
    youtube_title: str
    youtube_description: str  # Direct clickable affiliate links ONLY (Aviasales / Agoda / Trip / Klook)
    youtube_comment: str  # Auto-posted 1st comment on YouTube Shorts (2-3x higher CTR than description!)
    youtube_tags: list[str]
    tiktok_caption: str
    x_text: str  # Default NO link ($0.015 budget mode) funneling to YouTube
    x_text_with_link: str
    tts_script: str  # Snappy ~13-15s scroll-stopping Shorts voiceover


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
            f"🎬 15 秒實景語音攻略短片已上 YouTube（搜 {cfg.youtube_handle}）\n"
            f"👇 YouTube 影片＋同日期 Agoda / Trip.com / Klook 直達連結放第一則留言，手速慢就沒了！"
        )

        reply_parts = [f"🎬 15秒影音攻略＋即時機票連結（YouTube）：\n{yt_target}"]
        if deal.links.get("has_agoda_tracking"):
            reply_parts.append(f"🏨 Agoda 同日住宿：{deal.links['agoda']}")
        if deal.links.get("has_trip_tracking"):
            reply_parts.append(f"✈️ Trip.com 同日機票：{deal.links['trip_flight']}")
        reply_parts.append(f"🏨🎟️ Klook 住宿＋門票優惠：{deal.links['klook']}")
        if deal.links.get("airalo"):
            reply_parts.append(f"📶 出國必備 eSIM (Airalo)：{deal.links['airalo']}")
        threads_reply = "\n\n".join(reply_parts)

        instagram_caption = (
            f"🚨 {deal.origin_city}飛{deal.dest_city} {price_str}（-{disc_int}% OFF）！特休真的可以請下去了 ✈️🔥\n\n"
            f"別人買來回都要 {base_str}，這組直接幫你省下 {save_str} 💸\n"
            f"不用請長假，{pto_tag} 剛剛好說走就走！\n\n"
            f"📋 登機證重點（{cfg.brand_name} {deal.episode_label}）\n"
            f"• 航線：{deal.origin_city}({deal.origin}) ➝ {deal.dest_city}({deal.destination}) {flight_type}\n"
            f"• 日期：{deal.depart_date} ~ {deal.return_date}（{deal.nights}晚{deal.trip_days}天）\n"
            f"• 航空：{deal.airline_name}\n\n"
            f"🎬 完整 15 秒實景語音攻略＋同日期訂票連結：\n"
            f"👉 立刻去 YouTube 搜尋「{cfg.youtube_handle}」看最新 Shorts 留言區並開啟小鈴鐺 🔔\n\n"
            f"👇 留言「機票」或「+1」＋追蹤 {cfg.handle}，直接領同日搶票連結與攻略！\n\n"
            f"#特休的100種飛法 #便宜機票 #跳水機票 #{deal.dest_city}自由行 "
            f"#{deal.origin_city}出發 #出國省錢 #特休攻略"
        )

        youtube_title = (
            f"{deal.episode_label} {deal.origin_city}飛{deal.dest_city}只要{price_str}？！"
            f"現省{disc_int}% {pto_tag} #Shorts"
        )[:98]

        yt_link_lines = [f"✈️ 即時機票比價：{deal.links['flight']}"]
        if deal.links.get("has_trip_tracking"):
            yt_link_lines.append(f"✈️ Trip.com 同日來回機票：{deal.links['trip_flight']}")
            yt_link_lines.append(f"🏨 Trip.com 同日飯店：{deal.links['trip']}")
        if deal.links.get("has_agoda_tracking"):
            yt_link_lines.append(f"🏨 Agoda 同日住宿：{deal.links['agoda']}")
        yt_link_lines.append(f"🏨🎟️ Klook 住宿・票券・機場快線：{deal.links['klook']}")
        if deal.links.get("airalo"):
            yt_link_lines.append(f"📶 出國上網 eSIM (Airalo)：{deal.links['airalo']}")

        youtube_description = (
            f"🚨 {cfg.brand_name} {deal.episode_label}｜每日自動抓國際線 -22%↑ 跳水機票！\n"
            f"✈️ {deal.origin_city}({deal.origin}) → {deal.dest_city}({deal.destination}) {flight_type} {price_str}\n"
            f"📅 日期：{deal.depart_date} ~ {deal.return_date}（{pto_tag}）\n"
            f"💸 均價 {base_str} ➝ 現省 {save_str}（-{disc_int}%）\n\n"
            f"👇 同日期機酒直達搶票（手速慢就漲價）：\n"
            + "\n".join(yt_link_lines)
            + f"\n\n🔔 訂閱 {cfg.youtube_handle}，每天幫你掃出最划算的出國機票！\n"
            f"#Shorts #特休的100種飛法 #便宜機票 #{deal.dest_city}"
        )

        youtube_comment = (
            f"🔥 {deal.episode_label} {deal.origin_city}→{deal.dest_city} {price_str} 同日期直達搶票連結：\n"
            + "\n".join(yt_link_lines)
            + f"\n\n💬 你最想看飛哪個城市的跳水機票？留言告訴我，雷達立刻幫你盯！✈️"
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
            f"{pto_tag}！完整影音＋訂票連結在 YouTube 搜 {cfg.youtube_handle} 🔔 "
            f"#特休的100種飛法 #便宜機票 #{deal.dest_city}"
        )

        x_text = (
            f"🚨 {cfg.brand_name} {deal.episode_label} ✈️\n"
            f"{deal.origin_city}({deal.origin})→{deal.dest_city}({deal.destination}) {flight_type} {price_str} (-{disc_int}%)\n"
            f"📅 {dep_short}~{ret_short}｜{pto_tag}｜省 {save_str}\n"
            f"🎬 完整15秒攻略＋訂票連結看 YouTube {cfg.youtube_handle} 👆\n"
            f"#便宜機票 #{deal.dest_city}"
        )

        x_text_with_link = f"{x_text}\n{yt_target}"

        tts_script = (
            f"先別滑走！{deal.origin_city}飛{deal.dest_city}只要{deal.price:,}元，狂省{disc_int}%！"
            f"{deal.depart_date[5:7].lstrip('0')}月{deal.depart_date[8:10].lstrip('0')}號出發，"
            f"請{deal.pto_days}天特休玩{deal.trip_days}天！"
            f"搶票連結放在留言區跟資訊欄，快訂閱每天搶特價！"
        )

    else:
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
            f"🎬 15초 현지 실경 음성 브리핑은 유튜브 '{cfg.brand_name}' ({cfg.youtube_handle})!\n"
            f"👇 유튜브 쇼츠 + 아고다·트립닷컴·클룩 바로 예약 링크는 첫 번째 댓글에 남겨뒀어요!"
        )

        reply_parts = [f"🎬 15초 특가 브리핑 + 항공권 링크 (유튜브 쇼츠):\n{yt_target}"]
        if deal.links.get("has_trip_tracking"):
            reply_parts.append(f"✈️ 트립닷컴 동일 일정 항공권: {deal.links['trip_flight']}")
        if deal.links.get("has_agoda_tracking"):
            reply_parts.append(f"🏨 아고다 동일 일정 숙소: {deal.links['agoda']}")
        reply_parts.append(f"🏨🎟️ 클룩(Klook) 숙소·투어 특가: {deal.links['klook']}")
        if deal.links.get("airalo"):
            reply_parts.append(f"📶 해외 필수 eSIM (Airalo): {deal.links['airalo']}")
        threads_reply = "\n\n".join(reply_parts)

        instagram_caption = (
            f"🚨 {deal.origin_city}→{deal.dest_city} 왕복 {price_str} (-{disc_int}% OFF)!! 연차 쓸 타이밍 왔다 ✈️🔥\n\n"
            f"남들 다 {base_str} 낼 때 지금 잡으면 무려 {save_str} 절약 💸\n"
            f"딱 {pto_tag} 일정이라 직장인 연차 쓰기 완벽해요!\n\n"
            f"📋 보딩패스 요약 ({cfg.brand_name} {deal.episode_label})\n"
            f"• 노선: {deal.origin_city}({deal.origin}) ➝ {deal.dest_city}({deal.destination}) {flight_type}\n"
            f"• 일정: {deal.depart_date} ~ {deal.return_date} ({deal.nights}박 {deal.trip_days}일)\n"
            f"• 항공사: {deal.airline_name}\n\n"
            f"🎬 15초 현지 브리핑 + 항공권·숙소·eSIM 바로 예약 링크:\n"
            f"👉 유튜브에서 '{cfg.youtube_handle}' 검색 후 최신 쇼츠 댓글·설명란 확인 + 구독 🔔\n\n"
            f"👇 댓글에 '특가' 또는 '링크' 남기고 팔로우하면 바로 확인 가능! 같이 갈 친구도 태그하세요 ✈️\n\n"
            f"#연차쓰는100가지비행 #특가항공권 #해외여행특가 #{deal.dest_city}여행 "
            f"#{deal.origin_city}출발 #직장인연차 #항공권꿀팁"
        )

        youtube_title = (
            f"{deal.episode_label} {deal.origin_city}→{deal.dest_city} 왕복 {price_str} 실화?! "
            f"-{disc_int}% {pto_tag} #Shorts"
        )[:98]

        yt_link_lines = []
        if deal.links.get("has_trip_tracking"):
            yt_link_lines.append(f"✈️ 트립닷컴(Trip.com) 왕복 항공권: {deal.links['trip_flight']}")
            yt_link_lines.append(f"🏨 트립닷컴 동일 일정 호텔: {deal.links['trip']}")
        yt_link_lines.append(f"✈️ 실시간 최저가 항공권 검색: {deal.links['flight']}")
        if deal.links.get("has_agoda_tracking"):
            yt_link_lines.append(f"🏨 아고다 동일 일정 숙소: {deal.links['agoda']}")
        yt_link_lines.append(f"🏨🎟️ 클룩(Klook) 숙소·투어·교통 특가: {deal.links['klook']}")
        if deal.links.get("airalo"):
            yt_link_lines.append(f"📶 해외여행 필수 eSIM (Airalo): {deal.links['airalo']}")

        youtube_description = (
            f"🚨 {cfg.brand_name} {deal.episode_label} | 매일 국제선 -22%↑ 초특가 자동 레이더!\n"
            f"✈️ {deal.origin_city}({deal.origin}) → {deal.dest_city}({deal.destination}) {flight_type} {price_str}\n"
            f"📅 일정: {deal.depart_date} ~ {deal.return_date} ({pto_tag})\n"
            f"💸 평소 {base_str} 대비 {save_str} 절약 (-{disc_int}%)\n\n"
            f"👇 같은 날짜 항공권 + 숙소·eSIM 바로 예약:\n"
            + "\n".join(yt_link_lines)
            + f"\n\n🔔 {cfg.youtube_handle} 구독하고 매일 뜨는 국제선 초특가 놓치지 마세요!\n"
            f"#Shorts #연차쓰는100가지비행 #특가항공권 #{deal.dest_city}여행"
        )

        youtube_comment = (
            f"🔥 {deal.episode_label} {deal.origin_city}→{deal.dest_city} {price_str} 바로 예약 링크:\n"
            + "\n".join(yt_link_lines)
            + f"\n\n💬 다음엔 어느 도시 특가 찾아드릴까요? 댓글로 남겨주세요! ✈️"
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
            f"{pto_tag}! 예약 링크 & 매일 초특가 알림은 유튜브 {cfg.youtube_handle} 구독 🔔 "
            f"#연차쓰는100가지비행 #특가항공권 #{deal.dest_city}여행"
        )

        x_text = (
            f"🚨 {cfg.brand_name} {deal.episode_label} ✈️\n"
            f"{deal.origin_city}({deal.origin})→{deal.dest_city}({deal.destination}) {flight_type} {price_str} (-{disc_int}%)\n"
            f"📅 {dep_short}~{ret_short} | {pto_tag} | {save_str} 절약\n"
            f"🎬 15초 브리핑 + 예약 링크는 유튜브 {cfg.youtube_handle} 구독! 👆\n"
            f"#특가항공권 #{deal.dest_city}여행"
        )

        x_text_with_link = f"{x_text}\n{yt_target}"

        tts_script = (
            f"잠깐! 연차 {deal.pto_days}일이면 {price_man}만원대로 {deal.dest_city} 갑니다! "
            f"{deal.origin_city} 출발 왕복 평소보다 {disc_int}퍼센트 할인! "
            f"{deal.depart_date[5:7].lstrip('0')}월 {deal.depart_date[8:10].lstrip('0')}일, {deal.nights}박 {deal.trip_days}일! "
            f"예약 링크는 댓글과 설명란에 있고, 매일 특가 구독해두세요!"
        )

    return PlatformCopyBundle(
        threads_main=threads_main,
        threads_reply=threads_reply,
        instagram_caption=instagram_caption,
        youtube_title=youtube_title,
        youtube_description=youtube_description,
        youtube_comment=youtube_comment,
        youtube_tags=youtube_tags,
        tiktok_caption=tiktok_caption,
        x_text=x_text,
        x_text_with_link=x_text_with_link,
        tts_script=tts_script,
    )
