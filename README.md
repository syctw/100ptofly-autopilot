# 100ptofly Autopilot — 台＋韓雙市場 × 5 大平台機酒優惠全自動系統

雙語機票＋飯店跳水優惠全自動產線，透過免費 **Travelpayouts Data API v3** 偵測折扣 `>= 22%` 跳水機票，自動生成向量飛機登機證圖卡（`4:5` & `9:16`）與 `edge-tts + ffmpeg` 配音短影音，透過純 Python AWS SigV4 上傳至 **Cloudflare R2**，並同步發佈至 **Threads / Instagram / YouTube Shorts / TikTok / X** 以及雙語 GitHub Pages（`https://syctw.github.io/100ptofly-autopilot/`）。

## 品牌與市場設定（自動連載 `#001` ~ `#100`）

| 市場 | 品牌名稱 | 帳號 | 幣別 | 出發機場 | 憑證前綴 |
| --- | --- | --- | --- | --- | --- |
| 台灣 (`tw`) | 特休的100種飛法 | `@100ptofly.tw` | `TWD` | `TPE`, `KHH` | `TW_*` |
| 韓國 (`kr`) | 연차 쓰는 100가지 비행 | `@100ptofly.kr` | `KRW` | `ICN`, `PUS` | `KR_*` |

> `TW_*` 與 `KR_*` 憑證在程式碼層級完全隔離，單一市場執行時絕不讀取另一市場金鑰；尚未設定金鑰的平台會自動安全略過（`skipped`），不影響其他已就緒平台發文。

## 核心模組架構

- `src/config.py`：台韓品牌規格、機場/城市/航空多語字典、基準票價、嚴格 `TW_*` / `KR_*` 憑證載入器
- `src/db.py`：SQLite 48 小時去重、分市場 `#001`~`#100` 連載編號、歷史票價基準表
- `src/fetcher.py`：Travelpayouts Data API v3 (`/prices_for_dates` + `/get_latest_prices`) 抓取與 `>=22%` 跳水評分、自動計算特休/連假天數
- `src/affiliates.py`：同日期 Aviasales / Agoda / Trip.com / Klook 聯盟深層連結生成與 `bio_site/deals.json` 同步
- `src/card_generator.py`：Pillow 純向量飛機圖示登機證圖卡（`1080x1350` 4:5 與 `1080x1920` 9:16，含條碼與撕線）
- `src/video_generator.py`：`edge-tts`（繁中/韓文女聲）＋ `ffmpeg` 9:16 動態短影音合成
- `src/r2_uploader.py`：純 Python AWS SigV4 Cloudflare R2 上傳器（免 `boto3`）
- `src/publishers/`：
  - `threads.py`：Threads API v1.0（支援 `USER_ID=me`，主文無連結避免限流＋第一則留言放所有聯盟連結）
  - `instagram.py`：Instagram Graph API（自動辨識 `IG*` → `graph.instagram.com` 與 `EAA*` → `graph.facebook.com`）
  - `youtube.py`：YouTube Data API v3 Shorts 公開上傳（OAuth2 Refresh Token）
  - `tiktok.py`：TikTok Content Posting API v2（預設 `inbox` 草稿箱模式，免先過直接發佈審核）
  - `x_twitter.py`：X API v2 純 Python OAuth 1.0a（預設無連結 `$0.015` 省錢純文字模式）
- `bio_site/`：繁中/韓文即時切換的 GitHub Pages 登機證落地頁（自動讀取 `deals.json`）
- `.github/workflows/autopilot.yml`：每日 3 次排程（台北 08:00 / 12:00 / 19:00；首爾 09:00 / 13:00 / 20:00）＋手動測試
- `.github/workflows/pages.yml`：自動部署 `bio_site/` 至 GitHub Pages

## GitHub Secrets 設定總表

前往 `Settings → Secrets and variables → Actions → New repository secret`：

### 1. 共用基礎設施（必設）
| Secret 名稱 | 說明 |
| --- | --- |
| `TRAVELPAYOUTS_TOKEN` | Travelpayouts Data API v3 Token |
| `TRAVELPAYOUTS_MARKER` | Travelpayouts 聯盟 Marker ID（例如 `123456`） |
| `R2_ACCOUNT_ID` | Cloudflare Account ID |
| `R2_ACCESS_KEY_ID` | Cloudflare R2 S3 API Access Key ID |
| `R2_SECRET_ACCESS_KEY` | Cloudflare R2 S3 API Secret Access Key |
| `R2_BUCKET_NAME` | Cloudflare R2 Bucket 名稱 |
| `R2_PUBLIC_BASE_URL` | R2 公開網址（如 `https://pub-xxxx.r2.dev`，勿加結尾 `/`） |

### 2. 聯盟夥伴 ID（選填，有填即自動帶入追蹤碼）
- `AGODA_CID`
- `TRIP_ALLIANCE_ID`、`TRIP_SID`
- `KLOOK_AID`

### 3. 韓國市場 (`KR_*`) / 台灣市場 (`TW_*`) 獨立金鑰
將下方 `{P}` 換成 `KR`（韓國）或 `TW`（台灣）：
- `{P}_THREADS_ACCESS_TOKEN`、`{P}_THREADS_USER_ID`（留空或填 `me` 即可）
- `{P}_IG_ACCESS_TOKEN`（支援 `IGAA...` 或 `EAA...`，系統自動切換 host）、`{P}_IG_USER_ID`（`IGAA` 可留空自動查 `/me`）
- `{P}_YOUTUBE_CLIENT_ID`、`{P}_YOUTUBE_CLIENT_SECRET`、`{P}_YOUTUBE_REFRESH_TOKEN`
- `{P}_TIKTOK_ACCESS_TOKEN`
- `{P}_X_API_KEY`、`{P}_X_API_SECRET`、`{P}_X_ACCESS_TOKEN`、`{P}_X_ACCESS_TOKEN_SECRET`

## 本地測試指令

```bash
pip install -r requirements.txt
python -m unittest discover -s tests -v
python -m src.main --market kr --demo --dry-run --skip-video
python -m src.main --market tw --demo --dry-run --skip-video
```
