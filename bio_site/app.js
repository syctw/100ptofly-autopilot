const I18N = {
  tw: {
    brandTitle: "特休的100種飛法",
    brandSubtitle: "@100ptofly.tw · 台北/高雄出發 -22%↑ 跳水機票與同日飯店",
    countLabel: (n) => `最新 ${n} 筆台灣出發跳水優惠`,
    updatedLabel: (s) => `最後更新：${s}`,
    emptyTitle: "台灣特價雷達掃描中",
    emptyDesc: "系統每日自動偵測台北/高雄出發 22% 以上跳水機票，首篇發佈後會即時顯示於此。",
    direct: "直飛來回",
    oneStop: "1轉機來回",
    was: (p) => `平常均價 ${p}`,
    depart: "出發日期",
    ret: "回程日期",
    pto: "特休攻略",
    ptoVal: (d) => `請 ${d.pto_days} 天玩 ${d.trip_days} 天`,
    airline: "執飛航空",
    btnFlight: "✈️ 查同日跳水機票",
    btnYoutube: "▶ 看 15 秒 YouTube 語音攻略",
    btnAgoda: "🏨 Agoda 住宿",
    btnTrip: "🏨 Trip.com 飯店",
    btnKlook: "🎟️ Klook 當地票券 / eSIM",
    ytChannelUrl: "https://www.youtube.com/@100ptofly_tw/shorts",
    disclaimer: "票價由即時機票雷達自動抓取，實際價格與艙等以各訂票平台結帳頁面為準；部分連結含聯盟行銷回饋。",
  },
  kr: {
    brandTitle: "연차 쓰는 100가지 비행",
    brandSubtitle: "@100ptofly.kr · 인천/부산 출발 -22%↑ 초특가 항공권 & 동일 일정 숙소",
    countLabel: (n) => `최신 한국 출발 특가 ${n}건`,
    updatedLabel: (s) => `최근 업데이트: ${s}`,
    emptyTitle: "한국 초특가 레이더 가동 중",
    emptyDesc: "매일 인천/부산 출발 22% 이상 할인 항공권을 자동 탐지합니다. 첫 특가가 발행되면 바로 표시됩니다.",
    direct: "직항 왕복",
    oneStop: "1회 경유",
    was: (p) => `평소 평균 ${p}`,
    depart: "출발일",
    ret: "귀국일",
    pto: "연차 꿀팁",
    ptoVal: (d) => `연차 ${d.pto_days}일 · ${d.nights}박${d.trip_days}일`,
    airline: "항공사",
    btnFlight: "✈️ 동일 일정 최저가 항공권",
    btnYoutube: "▶ 유튜브 15초 특가 브리핑 보기",
    btnAgoda: "🏨 아고다 숙소",
    btnTrip: "🏨 트립닷컴 호텔",
    btnKlook: "🎟️ 클룩 투어 · 유심",
    ytChannelUrl: "https://www.youtube.com/@100ptofly_kr/shorts",
    disclaimer: "항공권 가격은 실시간 변동될 수 있으며 최종 요금은 예약 사이트 기준입니다. 일부 링크에는 제휴 마케팅 수수료가 포함될 수 있습니다.",
  },
};

let allDeals = [];
let updatedAtRaw = "";
let activeMarket = detectInitialMarket();

function detectInitialMarket() {
  const params = new URLSearchParams(window.location.search);
  const q = (params.get("lang") || params.get("market") || "").toLowerCase();
  if (q === "kr" || q === "ko") return "kr";
  if (q === "tw" || q === "zh") return "tw";
  if (window.location.hash.startsWith("#kr-")) return "kr";
  if (window.location.hash.startsWith("#tw-")) return "tw";
  return (navigator.language || "").toLowerCase().startsWith("ko") ? "kr" : "tw";
}

function escapeHtml(str) {
  return String(str || "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function render() {
  const t = I18N[activeMarket];
  document.documentElement.lang = activeMarket === "kr" ? "ko" : "zh-Hant";
  document.body.classList.toggle("theme-kr", activeMarket === "kr");

  document.getElementById("brandTitle").textContent = t.brandTitle;
  document.getElementById("brandSubtitle").textContent = t.brandSubtitle;
  document.getElementById("disclaimerText").textContent = t.disclaimer;
  document.getElementById("emptyTitle").textContent = t.emptyTitle;
  document.getElementById("emptyDesc").textContent = t.emptyDesc;

  document.getElementById("btnTw").classList.toggle("active", activeMarket === "tw");
  document.getElementById("btnKr").classList.toggle("active", activeMarket === "kr");

  const filtered = allDeals.filter((d) => d.market === activeMarket);
  document.getElementById("dealCount").textContent = t.countLabel(filtered.length);
  document.getElementById("updatedAt").textContent = updatedAtRaw
    ? t.updatedLabel(new Date(updatedAtRaw).toLocaleString(activeMarket === "kr" ? "ko-KR" : "zh-TW"))
    : "";

  const grid = document.getElementById("dealsGrid");
  const empty = document.getElementById("emptyState");

  if (!filtered.length) {
    grid.innerHTML = "";
    empty.classList.remove("hidden");
    return;
  }

  empty.classList.add("hidden");
  const targetHash = window.location.hash.replace(/^#/, "");

  grid.innerHTML = filtered
    .map((d) => {
      const links = d.links || {};
      const disc = Math.round(Number(d.discount_pct || 0));
      const highlightClass = targetHash && targetHash === d.id ? " highlight" : "";
      return `
        <article class="ticket${highlightClass}" id="${escapeHtml(d.id)}">
          <div class="ticket-head">
            <span>${escapeHtml(d.episode)} · BOARDING PASS</span>
            <span class="disc-chip">-${disc}% OFF</span>
          </div>
          <div class="ticket-body">
            <div class="route-row">
              <div class="airport">
                <div class="iata">${escapeHtml(d.origin)}</div>
                <div class="city">${escapeHtml(d.origin_city)}</div>
              </div>
              <div class="plane-divider">
                <span>✈</span>
                <span class="direct-tag">${d.is_direct ? t.direct : t.oneStop}</span>
              </div>
              <div class="airport">
                <div class="iata">${escapeHtml(d.destination)}</div>
                <div class="city">${escapeHtml(d.dest_city)}</div>
              </div>
            </div>

            <div class="price-box">
              <div class="price-now">${escapeHtml(d.price_formatted)}</div>
              <div class="price-was">${t.was(escapeHtml(d.baseline_formatted))}</div>
            </div>

            <div class="meta-grid">
              <div>
                <div class="meta-label">${t.depart}</div>
                <div class="meta-val">${escapeHtml(d.depart_date)}</div>
              </div>
              <div>
                <div class="meta-label">${t.ret}</div>
                <div class="meta-val">${escapeHtml(d.return_date)}</div>
              </div>
              <div>
                <div class="meta-label">${t.pto}</div>
                <div class="meta-val">${escapeHtml(t.ptoVal(d))}</div>
              </div>
              <div>
                <div class="meta-label">${t.airline}</div>
                <div class="meta-val">${escapeHtml(d.airline_name)}</div>
              </div>
            </div>
          </div>

          <div class="tear-line"></div>

          <div class="ticket-actions">
            <a class="cta-btn cta-youtube" href="${escapeHtml(d.youtube_url || t.ytChannelUrl)}" target="_blank" rel="noopener noreferrer">${t.btnYoutube}</a>
            <a class="cta-btn cta-flight" href="${escapeHtml(links.flight || "#")}" target="_blank" rel="noopener noreferrer">${t.btnFlight}</a>
            <a class="cta-btn cta-agoda" href="${escapeHtml(links.agoda || "#")}" target="_blank" rel="noopener noreferrer">${t.btnAgoda}</a>
            <a class="cta-btn cta-trip" href="${escapeHtml(links.trip || "#")}" target="_blank" rel="noopener noreferrer">${t.btnTrip}</a>
            <a class="cta-btn cta-klook" href="${escapeHtml(links.klook || "#")}" target="_blank" rel="noopener noreferrer">${t.btnKlook}</a>
          </div>
        </article>
      `;
    })
    .join("");

  if (targetHash) {
    const el = document.getElementById(targetHash);
    if (el) el.scrollIntoView({ behavior: "smooth", block: "center" });
  }
}

async function init() {
  document.getElementById("btnTw").addEventListener("click", () => {
    activeMarket = "tw";
    render();
  });
  document.getElementById("btnKr").addEventListener("click", () => {
    activeMarket = "kr";
    render();
  });

  try {
    const resp = await fetch("./deals.json?t=" + Date.now());
    if (resp.ok) {
      const data = await resp.json();
      allDeals = Array.isArray(data.deals) ? data.deals : [];
      updatedAtRaw = data.updated_at || "";
    }
  } catch (err) {
    console.error("Failed to load deals.json", err);
  }
  render();
}

init();
