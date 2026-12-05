"""Configuration, brand profiles, airport/airline metadata, and strict TW_*/KR_* credential isolation."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
OUTPUT_DIR = PROJECT_ROOT / "output"
BIO_SITE_DIR = PROJECT_ROOT / "bio_site"
DB_PATH = DATA_DIR / "autopilot.db"
DEALS_JSON_PATH = BIO_SITE_DIR / "deals.json"

DEFAULT_BIO_SITE_URL = "https://syctw.github.io/100ptofly-autopilot/"
DEFAULT_MIN_DISCOUNT_PCT = 22.0
DEDUP_HOURS = 48
MAX_SERIES_EPISODE = 100


@dataclass(frozen=True)
class MarketConfig:
    code: str  # "tw" or "kr"
    env_prefix: str  # "TW" or "KR"
    brand_name: str
    tagline: str
    handle: str
    currency: str  # "TWD" or "KRW"
    currency_symbol: str  # "NT$" or "₩"
    origins: Tuple[str, ...]
    locale: str  # "zh-TW" or "ko-KR"
    tp_market: str  # Travelpayouts market parameter
    agoda_hl: str
    trip_locale: str
    klook_lang: str
    tts_voice: str
    youtube_handle: str
    youtube_channel_url: str
    accent_color: Tuple[int, int, int]
    secondary_color: Tuple[int, int, int]


MARKETS: Dict[str, MarketConfig] = {
    "tw": MarketConfig(
        code="tw",
        env_prefix="TW",
        brand_name="特休的100種飛法",
        tagline="把特休飛成最值得的回憶",
        handle="@100ptofly.tw",
        currency="TWD",
        currency_symbol="NT$",
        origins=("TPE", "KHH"),
        locale="zh-TW",
        tp_market="tw",
        agoda_hl="zh-tw",
        trip_locale="zh-TW",
        klook_lang="zh-TW",
        tts_voice="zh-TW-YunJheNeural",
        youtube_handle="@100ptofly_tw",
        youtube_channel_url="https://www.youtube.com/@100ptofly_tw/shorts",
        accent_color=(255, 107, 74),  # Warm coral
        secondary_color=(24, 169, 153),  # Teal
    ),
    "kr": MarketConfig(
        code="kr",
        env_prefix="KR",
        brand_name="연차 쓰는 100가지 비행",
        tagline="연차 하루로 떠나는 최저가 비행",
        handle="@100ptofly.kr",
        currency="KRW",
        currency_symbol="₩",
        origins=("ICN", "PUS"),
        locale="ko-KR",
        tp_market="kr",
        agoda_hl="ko-kr",
        trip_locale="ko-KR",
        klook_lang="ko",
        tts_voice="ko-KR-HyunsuMultilingualNeural",
        youtube_handle="@100ptofly_kr",
        youtube_channel_url="https://www.youtube.com/@100ptofly_kr/shorts",
        accent_color=(79, 129, 255),  # Vivid cobalt
        secondary_color=(255, 92, 138),  # Seoul rose
    ),
}


@dataclass(frozen=True)
class DestinationInfo:
    iata: str
    zh_tw: str
    ko_kr: str
    en: str
    country_tw: str
    country_kr: str
    agoda_city_id: Optional[str] = None
    trip_city_id: Optional[str] = None


DESTINATIONS: Dict[str, DestinationInfo] = {
    # Airports / Cities (Origin + Popular Destinations)
    "TPE": DestinationInfo("TPE", "台北", "타이베이", "Taipei", "台灣", "대만", "4951", "617"),
    "TSA": DestinationInfo("TSA", "台北松山", "타이베이 숭산", "Taipei", "台灣", "대만", "4951", "617"),
    "KHH": DestinationInfo("KHH", "高雄", "가오슝", "Kaohsiung", "台灣", "대만", "756", "720"),
    "RMQ": DestinationInfo("RMQ", "台中", "타이중", "Taichung", "台灣", "대만", "12080", "1369"),
    "ICN": DestinationInfo("ICN", "首爾仁川", "인천", "Seoul", "韓國", "대한민국", "14690", "274"),
    "GMP": DestinationInfo("GMP", "首爾金浦", "김포", "Seoul", "韓國", "대한민국", "14690", "274"),
    "SEL": DestinationInfo("SEL", "首爾", "서울", "Seoul", "韓國", "대한민국", "14690", "274"),
    "PUS": DestinationInfo("PUS", "釜山", "부산", "Busan", "韓國", "대한민국", "17172", "253"),
    "CJU": DestinationInfo("CJU", "濟州", "제주", "Jeju", "韓國", "대한민국", "16901", "737"),
    "TAE": DestinationInfo("TAE", "大邱", "대구", "Daegu", "韓國", "대한민국", "17174", "1379"),
    "NRT": DestinationInfo("NRT", "東京成田", "도쿄", "Tokyo", "日本", "일본", "5085", "228"),
    "HND": DestinationInfo("HND", "東京羽田", "도쿄 하네다", "Tokyo", "日本", "일본", "5085", "228"),
    "TYO": DestinationInfo("TYO", "東京", "도쿄", "Tokyo", "日本", "일본", "5085", "228"),
    "KIX": DestinationInfo("KIX", "大阪", "오사카", "Osaka", "日本", "일본", "9590", "219"),
    "OSA": DestinationInfo("OSA", "大阪", "오사카", "Osaka", "日本", "일본", "9590", "219"),
    "FUK": DestinationInfo("FUK", "福岡", "후쿠오카", "Fukuoka", "日本", "일본", "16527", "248"),
    "CTS": DestinationInfo("CTS", "札幌", "삿포로", "Sapporo", "日本", "일본", "3435", "641"),
    "SPK": DestinationInfo("SPK", "札幌", "삿포로", "Sapporo", "日本", "일본", "3435", "641"),
    "OKA": DestinationInfo("OKA", "沖繩", "오키나와", "Okinawa", "日本", "일본", "177131", "760"),
    "NGO": DestinationInfo("NGO", "名古屋", "나고야", "Nagoya", "日本", "일본", "13740", "360"),
    "SDJ": DestinationInfo("SDJ", "仙台", "센다이", "Sendai", "日本", "일본", "16888", "688"),
    "KMJ": DestinationInfo("KMJ", "熊本", "구마모토", "Kumamoto", "日本", "일본", "17087", "1494"),
    "KOJ": DestinationInfo("KOJ", "鹿兒島", "가고시마", "Kagoshima", "日本", "일본", "17076", "1493"),
    "TAK": DestinationInfo("TAK", "高松", "다카마쓰", "Takamatsu", "日本", "일본", "16879", "1482"),
    "HIJ": DestinationInfo("HIJ", "廣島", "히로시마", "Hiroshima", "日本", "일본", "16552", "689"),
    "HKG": DestinationInfo("HKG", "香港", "홍콩", "Hong Kong", "香港", "홍콩", "16808", "58"),
    "MFM": DestinationInfo("MFM", "澳門", "마카오", "Macau", "澳門", "마카오", "21397", "59"),
    "BJS": DestinationInfo("BJS", "北京", "베이징", "Beijing", "中國", "중국", "16808", "1"),
    "PEK": DestinationInfo("PEK", "北京", "베이징", "Beijing", "中國", "중국", "16808", "1"),
    "PKX": DestinationInfo("PKX", "北京大興", "베이징", "Beijing", "中國", "중국", "16808", "1"),
    "SHA": DestinationInfo("SHA", "上海", "상하이", "Shanghai", "中國", "중국", "3987", "2"),
    "PVG": DestinationInfo("PVG", "上海浦東", "상하이", "Shanghai", "中國", "중국", "3987", "2"),
    "CAN": DestinationInfo("CAN", "廣州", "광저우", "Guangzhou", "中國", "중국", "16807", "32"),
    "TAO": DestinationInfo("TAO", "青島", "칭다오", "Qingdao", "中國", "중국", "17134", "7"),
    "DLC": DestinationInfo("DLC", "大連", "다롄", "Dalian", "中國", "중국", "17126", "6"),
    "SZX": DestinationInfo("SZX", "深圳", "선전", "Shenzhen", "中國", "중국", "16806", "30"),
    "BKK": DestinationInfo("BKK", "曼谷", "방콕", "Bangkok", "泰國", "태국", "9395", "359"),
    "DMK": DestinationInfo("DMK", "曼谷廊曼", "방콕 돈므앙", "Bangkok", "泰國", "태국", "9395", "359"),
    "CNX": DestinationInfo("CNX", "清邁", "치앙마이", "Chiang Mai", "泰國", "태국", "7401", "623"),
    "HKT": DestinationInfo("HKT", "普吉島", "푸켓", "Phuket", "泰國", "태국", "16056", "725"),
    "SIN": DestinationInfo("SIN", "新加坡", "싱가포르", "Singapore", "新加坡", "싱가포르", "4064", "73"),
    "KUL": DestinationInfo("KUL", "吉隆坡", "쿠알라룸푸르", "Kuala Lumpur", "馬來西亞", "말레이시아", "14524", "315"),
    "BKI": DestinationInfo("BKI", "沙巴亞庇", "코타키나발루", "Kota Kinabalu", "馬來西亞", "말레이시아", "16079", "682"),
    "PEN": DestinationInfo("PEN", "檳城", "페낭", "Penang", "馬來西亞", "말레이시아", "16089", "722"),
    "DAD": DestinationInfo("DAD", "峴港", "다낭", "Da Nang", "越南", "베트남", "16440", "1356"),
    "SGN": DestinationInfo("SGN", "胡志明市", "호치민", "Ho Chi Minh City", "越南", "베트남", "13170", "301"),
    "HAN": DestinationInfo("HAN", "河內", "하노이", "Hanoi", "越南", "베트남", "2758", "286"),
    "CXR": DestinationInfo("CXR", "芽莊", "나트랑", "Nha Trang", "越南", "베트남", "2679", "684"),
    "PQC": DestinationInfo("PQC", "富國島", "푸꾸옥", "Phu Quoc", "越南", "베트남", "17188", "1395"),
    "MNL": DestinationInfo("MNL", "馬尼拉", "마닐라", "Manila", "菲律賓", "필리핀", "17193", "364"),
    "CEB": DestinationInfo("CEB", "宿霧", "세부", "Cebu", "菲律賓", "필리핀", "4001", "1239"),
    "KLO": DestinationInfo("KLO", "長灘島", "보라카이", "Boracay", "菲律賓", "필리핀", "15903", "1367"),
    "DPS": DestinationInfo("DPS", "峇里島", "발리", "Bali", "印尼", "인도네시아", "17193", "723"),
    "CGK": DestinationInfo("CGK", "雅加達", "자카르타", "Jakarta", "印尼", "인도네시아", "8691", "524"),
    "GUM": DestinationInfo("GUM", "關島", "괌", "Guam", "美國", "괌", "16915", "734"),
    "SPN": DestinationInfo("SPN", "塞班島", "사이판", "Saipan", "美國", "사이판", "16916", "735"),
    "SYD": DestinationInfo("SYD", "雪梨", "시드니", "Sydney", "澳洲", "호주", "14370", "501"),
    "MEL": DestinationInfo("MEL", "墨爾本", "멜버른", "Melbourne", "澳洲", "호주", "10372", "502"),
    "BNE": DestinationInfo("BNE", "布里斯本", "브리즈번", "Brisbane", "澳洲", "호주", "14932", "680"),
    "LAX": DestinationInfo("LAX", "洛杉磯", "로스앤젤레스", "Los Angeles", "美國", "미국", "12772", "347"),
    "SFO": DestinationInfo("SFO", "舊金山", "샌프란시스코", "San Francisco", "美國", "미국", "13801", "313"),
    "HNL": DestinationInfo("HNL", "夏威夷", "하와이", "Honolulu", "美國", "미국", "15893", "757"),
    "YVR": DestinationInfo("YVR", "溫哥華", "밴쿠버", "Vancouver", "加拿大", "캐나다", "17072", "476"),
    "CDG": DestinationInfo("CDG", "巴黎", "파리", "Paris", "法國", "프랑스", "15470", "192"),
    "PAR": DestinationInfo("PAR", "巴黎", "파리", "Paris", "法國", "프랑스", "15470", "192"),
    "LHR": DestinationInfo("LHR", "倫敦", "런던", "London", "英國", "영국", "233", "338"),
    "LON": DestinationInfo("LON", "倫敦", "런던", "London", "英國", "영국", "233", "338"),
    "FRA": DestinationInfo("FRA", "法蘭克福", "프랑크푸르트", "Frankfurt", "德國", "독일", "16160", "250"),
    "FCO": DestinationInfo("FCO", "羅馬", "로마", "Rome", "義大利", "이탈리아", "16594", "343"),
    "BCN": DestinationInfo("BCN", "巴塞隆納", "바르셀로나", "Barcelona", "西班牙", "스페인", "668", "707"),
    "PRG": DestinationInfo("PRG", "布拉格", "프라하", "Prague", "捷克", "체코", "16583", "1288"),
    "VIE": DestinationInfo("VIE", "維也納", "빈", "Vienna", "奧地利", "오스트리아", "16603", "651"),
    "AMS": DestinationInfo("AMS", "阿姆斯特丹", "암스테르담", "Amsterdam", "荷蘭", "네덜란드", "13868", "176"),
    "IST": DestinationInfo("IST", "伊斯坦堡", "이스탄불", "Istanbul", "土耳其", "튀르키예", "14932", "532"),
    "DXB": DestinationInfo("DXB", "杜拜", "두바이", "Dubai", "阿聯酋", "두바이", "2994", "220"),
    "UBN": DestinationInfo("UBN", "烏蘭巴托", "울란바토르", "Ulaanbaatar", "蒙古", "몽골", "17014", "1325"),
}


AIRLINES: Dict[str, Tuple[str, str]] = {
    # IATA: (zh-TW, ko-KR)
    "BR": ("長榮航空", "에바항공"),
    "CI": ("中華航空", "중화항공"),
    "JX": ("星宇航空", "스타룩스항공"),
    "IT": ("台灣虎航", "타이거에어 타이완"),
    "KE": ("大韓航空", "대한항공"),
    "OZ": ("韓亞航空", "아시아나항공"),
    "7C": ("濟州航空", "제주항공"),
    "TW": ("德威航空", "티웨이항공"),
    "LJ": ("真航空", "진에어"),
    "BX": ("釜山航空", "에어부산"),
    "ZE": ("易斯達航空", "이스타항공"),
    "RS": ("首爾航空", "에어서울"),
    "YP": ("普萊米婭航空", "에어프레미아"),
    "RF": ("可依航空", "에어로케이"),
    "NH": ("全日空 ANA", "전일본공수(ANA)"),
    "JL": ("日本航空 JAL", "일본항공(JAL)"),
    "MM": ("樂桃航空", "피치항공"),
    "GK": ("捷星日本", "젯스타 재팬"),
    "ZG": ("ZIPAIR", "집에어"),
    "CX": ("國泰航空", "캐세이퍼시픽"),
    "UO": ("香港快運", "홍콩익스프레스"),
    "HX": ("香港航空", "홍콩항공"),
    "NX": ("澳門航空", "에어마카오"),
    "SQ": ("新加坡航空", "싱가포르항공"),
    "TR": ("酷航 Scoot", "스쿠트항공"),
    "TG": ("泰國航空", "타이항공"),
    "FD": ("泰國亞洲航空", "타이에어아시아"),
    "XJ": ("泰亞航X", "타이에어아시아X"),
    "VZ": ("泰越捷航空", "타이비엣젯"),
    "SL": ("泰獅航", "타이 라이온 에어"),
    "AK": ("亞洲航空", "에어아시아"),
    "D7": ("全亞洲航空X", "에어아시아X"),
    "MH": ("馬來西亞航空", "말레이시아항공"),
    "OD": ("峇迪航空", "바틱에어"),
    "VJ": ("越捷航空", "비엣젯항공"),
    "VN": ("越南航空", "베트남항공"),
    "PR": ("菲律賓航空", "필리핀항공"),
    "5J": ("宿霧太平洋航空", "세부퍼시픽"),
    "Z2": ("菲亞航", "에어아시아 필리핀"),
    "GA": ("印尼鷹航", "가루다인도네시아"),
    "QF": ("澳洲航空", "콴타스항공"),
    "JQ": ("捷星航空", "젯스타"),
    "UA": ("聯合航空", "유나이티드항공"),
    "DL": ("達美航空", "델타항공"),
    "AA": ("美國航空", "아메리칸항공"),
    "AC": ("加拿大航空", "에어캐나다"),
    "AF": ("法國航空", "에어프랑스"),
    "KL": ("荷蘭皇家航空", "KLM 네덜란드항공"),
    "LH": ("漢莎航空", "루프트한자"),
    "TK": ("土耳其航空", "터키항공"),
    "EK": ("阿聯酋航空", "에미레이트항공"),
    "QR": ("卡達航空", "카타르항공"),
    "CA": ("中國國際航空", "에어차이나"),
    "MU": ("中國東方航空", "중국동방항공"),
    "CZ": ("中國南方航空", "중국남방항공"),
    "SC": ("山東航空", "산동항공"),
    "3U": ("四川航空", "사천항공"),
}


# Realistic typical round-trip economy baselines used to evaluate >=22% deals
# when market sample depth is small or as a sanity anchor.
BASELINE_FARES: Dict[str, Dict[str, int]] = {
    "tw": {  # TWD round-trip typical prices from TPE/KHH
        "NRT": 12800, "HND": 13800, "TYO": 13000,
        "KIX": 11800, "OSA": 11800,
        "FUK": 10500, "OKA": 8200, "CTS": 15800, "SPK": 15800,
        "NGO": 11500, "SDJ": 13200, "KMJ": 11000, "KOJ": 11000, "TAK": 10800, "HIJ": 11200,
        "ICN": 9200, "GMP": 9600, "SEL": 9200, "PUS": 8600, "CJU": 8800, "TAE": 8400,
        "HKG": 7200, "MFM": 6500,
        "BKK": 9500, "DMK": 8800, "CNX": 10800, "HKT": 11800,
        "SIN": 10500, "KUL": 9600, "BKI": 9200, "PEN": 10200,
        "DAD": 8900, "SGN": 8600, "HAN": 8800, "CXR": 9500, "PQC": 10500,
        "MNL": 7200, "CEB": 7900, "KLO": 8500,
        "DPS": 13500, "CGK": 11800,
        "GUM": 16500, "SPN": 16500,
        "SYD": 26500, "MEL": 26500, "BNE": 25500,
        "LAX": 31000, "SFO": 31000, "HNL": 29000, "YVR": 32000,
        "CDG": 33000, "PAR": 33000, "LHR": 35000, "LON": 35000,
        "FRA": 33000, "FCO": 33500, "BCN": 34000, "PRG": 33000, "VIE": 33000, "AMS": 34000,
        "IST": 31000, "DXB": 28000,
    },
    "kr": {  # KRW round-trip typical prices from ICN/PUS
        "NRT": 360000, "HND": 410000, "TYO": 370000,
        "KIX": 320000, "OSA": 320000,
        "FUK": 260000, "OKA": 340000, "CTS": 450000, "SPK": 450000,
        "NGO": 320000, "SDJ": 360000, "KMJ": 290000, "KOJ": 290000, "TAK": 290000, "HIJ": 290000,
        "TPE": 350000, "TSA": 380000, "KHH": 340000, "RMQ": 340000,
        "HKG": 390000, "MFM": 360000,
        "BJS": 340000, "PEK": 340000, "PKX": 340000,
        "SHA": 330000, "PVG": 330000, "TAO": 260000, "CAN": 410000, "DLC": 280000, "SZX": 400000,
        "BKK": 480000, "DMK": 430000, "CNX": 510000, "HKT": 540000,
        "SIN": 560000, "KUL": 490000, "BKI": 430000, "PEN": 510000,
        "DAD": 390000, "SGN": 420000, "HAN": 410000, "CXR": 410000, "PQC": 450000,
        "MNL": 350000, "CEB": 360000, "KLO": 390000,
        "DPS": 620000, "CGK": 560000,
        "GUM": 480000, "SPN": 440000,
        "UBN": 480000,
        "SYD": 1150000, "MEL": 1180000, "BNE": 1120000,
        "LAX": 1280000, "SFO": 1280000, "HNL": 1180000, "YVR": 1280000,
        "CDG": 1350000, "PAR": 1350000, "LHR": 1400000, "LON": 1400000,
        "FRA": 1320000, "FCO": 1320000, "BCN": 1360000, "PRG": 1280000, "VIE": 1300000, "AMS": 1350000,
        "IST": 1180000, "DXB": 1100000,
    },
}

DEFAULT_DESTINATIONS_BY_MARKET: Dict[str, Tuple[str, ...]] = {
    "tw": (
        "TYO", "OSA", "FUK", "OKA", "CTS", "NGO",
        "SEL", "PUS", "CJU",
        "BKK", "CNX", "DAD", "SGN", "HAN", "PQC",
        "HKG", "SIN", "KUL", "CEB", "DPS",
    ),
    "kr": (
        "TYO", "OSA", "FUK", "OKA", "CTS", "NGO",
        "TPE", "KHH",
        "BKK", "CNX", "DAD", "CXR", "PQC", "SGN", "HAN",
        "HKG", "SIN", "BKI", "CEB", "DPS", "GUM",
    ),
}

# Domestic airport codes per market (excluded so autopilot strictly publishes INTERNATIONAL flights)
DOMESTIC_AIRPORTS: Dict[str, set[str]] = {
    "tw": {
        "TPE", "TSA", "KHH", "RMQ", "TNN", "HUN", "TTT", "CYI",
        "MZG", "KNH", "LZN", "MFK", "GNI", "KYD", "CMJ", "WOT", "PIF",
    },
    "kr": {
        "ICN", "GMP", "SEL", "PUS", "CJU", "TAE", "CJJ", "KWJ",
        "MWX", "RSU", "USN", "KUV", "HIN", "KPO", "WJU", "YNY",
    },
}


@dataclass(frozen=True)
class SharedCredentials:
    travelpayouts_token: str
    travelpayouts_marker: str
    agoda_cid: str
    trip_alliance_id: str
    trip_sid: str
    klook_aid: str
    r2_account_id: str
    r2_access_key_id: str
    r2_secret_access_key: str
    r2_bucket_name: str
    r2_public_base_url: str
    bio_site_url: str
    klook_tp_url: str = "https://klook.tpx.gr/M32pTT46"
    airalo_tp_url: str = "https://airalo.tpx.gr/CZan6DMm"
    pexels_api_key: str = ""
    elevenlabs_api_key: str = ""
    elevenlabs_voice_id_tw: str = ""
    elevenlabs_voice_id_kr: str = ""
    openai_api_key: str = ""
    gemini_api_key: str = ""


@dataclass(frozen=True)
class MarketPlatformCredentials:
    """Strictly isolated per-market credentials loaded exclusively from TW_* or KR_* env vars."""

    market: str
    # Threads
    threads_access_token: str
    threads_user_id: str
    # Instagram
    ig_access_token: str
    ig_user_id: str
    ig_media_type: str  # IMAGE (4:5) or REELS (9:16)
    # Facebook Brand Page (strictly dedicated Brand Page ID, NEVER personal profile)
    fb_page_id: str
    fb_page_access_token: str
    # YouTube Shorts
    youtube_client_id: str
    youtube_client_secret: str
    youtube_refresh_token: str
    # TikTok
    tiktok_access_token: str
    tiktok_mode: str  # "inbox" (default) or "direct"
    # X (Twitter)
    x_api_key: str
    x_api_secret: str
    x_access_token: str
    x_access_token_secret: str
    x_include_link: bool


def _env(key: str, default: str = "") -> str:
    return os.getenv(key, default).strip()


def load_shared_credentials() -> SharedCredentials:
    return SharedCredentials(
        travelpayouts_token=_env("TRAVELPAYOUTS_TOKEN"),
        travelpayouts_marker=_env("TRAVELPAYOUTS_MARKER", "100ptofly"),
        agoda_cid=_env("AGODA_CID"),
        trip_alliance_id=_env("TRIP_ALLIANCE_ID"),
        trip_sid=_env("TRIP_SID"),
        klook_aid=_env("KLOOK_AID"),
        klook_tp_url=_env("KLOOK_TP_URL", "https://klook.tpx.gr/M32pTT46"),
        airalo_tp_url=_env("AIRALO_TP_URL", "https://airalo.tpx.gr/CZan6DMm"),
        r2_account_id=_env("R2_ACCOUNT_ID"),
        r2_access_key_id=_env("R2_ACCESS_KEY_ID"),
        r2_secret_access_key=_env("R2_SECRET_ACCESS_KEY"),
        r2_bucket_name=_env("R2_BUCKET_NAME"),
        r2_public_base_url=_env("R2_PUBLIC_BASE_URL").rstrip("/"),
        bio_site_url=_env("BIO_SITE_URL", DEFAULT_BIO_SITE_URL),
        pexels_api_key=_env("PEXELS_API_KEY"),
        elevenlabs_api_key=_env("ELEVENLABS_API_KEY"),
        elevenlabs_voice_id_tw=_env("ELEVENLABS_VOICE_ID_TW", "21m00Tcm4TlvDq8ikWAM"),
        elevenlabs_voice_id_kr=_env("ELEVENLABS_VOICE_ID_KR", "EXAVITQu4vr4xnSDxMaL"),
        openai_api_key=_env("OPENAI_API_KEY"),
        gemini_api_key=_env("GEMINI_API_KEY"),
    )


def load_market_credentials(market_code: str) -> MarketPlatformCredentials:
    """Load credentials using ONLY the target market's prefix (TW_* or KR_*)."""
    if market_code not in MARKETS:
        raise ValueError(f"Unsupported market: {market_code!r}. Expected one of {list(MARKETS)}.")
    p = MARKETS[market_code].env_prefix  # "TW" or "KR"
    return MarketPlatformCredentials(
        market=market_code,
        threads_access_token=_env(f"{p}_THREADS_ACCESS_TOKEN"),
        threads_user_id=_env(f"{p}_THREADS_USER_ID", "me") or "me",
        ig_access_token=_env(f"{p}_IG_ACCESS_TOKEN"),
        ig_user_id=_env(f"{p}_IG_USER_ID"),
        ig_media_type=(_env(f"{p}_IG_MEDIA_TYPE", "IMAGE") or "IMAGE").upper(),
        fb_page_id=_env(f"{p}_FB_PAGE_ID"),
        fb_page_access_token=_env(f"{p}_FB_PAGE_ACCESS_TOKEN"),
        youtube_client_id=_env(f"{p}_YOUTUBE_CLIENT_ID"),
        youtube_client_secret=_env(f"{p}_YOUTUBE_CLIENT_SECRET"),
        youtube_refresh_token=_env(f"{p}_YOUTUBE_REFRESH_TOKEN"),
        tiktok_access_token=_env(f"{p}_TIKTOK_ACCESS_TOKEN"),
        tiktok_mode=(_env(f"{p}_TIKTOK_MODE", "inbox") or "inbox").lower(),
        x_api_key=_env(f"{p}_X_API_KEY"),
        x_api_secret=_env(f"{p}_X_API_SECRET"),
        x_access_token=_env(f"{p}_X_ACCESS_TOKEN"),
        x_access_token_secret=_env(f"{p}_X_ACCESS_TOKEN_SECRET"),
        x_include_link=_env(f"{p}_X_INCLUDE_LINK", "false").lower() in ("1", "true", "yes"),
    )


def get_city_name(iata: str, market_code: str) -> str:
    info = DESTINATIONS.get(iata.upper())
    if not info:
        return iata.upper()
    return info.zh_tw if market_code == "tw" else info.ko_kr


def get_country_name(iata: str, market_code: str) -> str:
    info = DESTINATIONS.get(iata.upper())
    if not info:
        return ""
    return info.country_tw if market_code == "tw" else info.country_kr


def get_airline_name(iata: str, market_code: str) -> str:
    code = (iata or "").upper()
    pair = AIRLINES.get(code)
    if not pair:
        return code or ("精選航空" if market_code == "tw" else "주요 항공사")
    return pair[0] if market_code == "tw" else pair[1]


def format_price(amount: int, market_code: str) -> str:
    cfg = MARKETS[market_code]
    return f"{cfg.currency_symbol}{int(round(amount)):,}"
