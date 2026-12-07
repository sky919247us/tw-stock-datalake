function getSectionState() {
  try {
    return JSON.parse(localStorage.getItem(SEC_STATE_KEY) || "{}") || {};
  } catch {
    return {};
  }
}
function applySectionState(secId, collapsed) {
  const body = document.getElementById(secId);
  const btn = document.querySelector(`[data-sec-btn="${secId}"]`);
  if (body) body.classList.toggle("collapsed", !!collapsed);
  if (btn) btn.textContent = collapsed ? "展開 ▾" : "收合 ▴";
}
function toggleTickerCompact() {
  const state = getSectionState();
  state["tickerCompact"] = !state["tickerCompact"];
  try { localStorage.setItem(SEC_STATE_KEY, JSON.stringify(state)); } catch {}
  renderGlobalTickerBar();
}
function toggleSection(secId) {
  const state = getSectionState();
  const next = !state[secId];
  state[secId] = next;
  try { localStorage.setItem(SEC_STATE_KEY, JSON.stringify(state)); } catch {}
  applySectionState(secId, next);
}
let currentActiveEtf = "00981A";
let activeEtfSubTab = "diff";
let lastActiveEtfData = null;

function selectActiveEtf(code) {
  currentActiveEtf = code;
  document.querySelectorAll("#activeEtfTabs .etf-tab-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.etf === code);
  });
  loadActiveEtf(code, false);
}

function switchActiveEtfSub(sub) {
  activeEtfSubTab = sub;
  if (lastActiveEtfData && lastActiveEtfData.code === currentActiveEtf) {
    renderActiveEtf(lastActiveEtfData);
  }
}

function updateActiveEtfAumLabels(allAum) {
  if (!allAum || typeof allAum !== "object") return;
  document.querySelectorAll("[data-etf-aum]").forEach((el) => {
    const c = el.getAttribute("data-etf-aum");
    const val = Number(allAum[c] || 0);
    if (val > 0) {
      el.innerHTML = `市值 <strong style="color:${val >= 1000 ? "#fbbf24" : "#cbd5e1"};">${fmtNum(val, 1)} 億</strong>`;
    } else {
      el.textContent = "市值 -";
    }
  });
}

function renderActiveEtf(d) {
  const box = document.getElementById("activeEtfBox");
  if (!box) return;
  lastActiveEtfData = d;
  if (d.all_aum) updateActiveEtfAumLabels(d.all_aum);
  const safeName = (s) => String(s || "").replace(/'/g, "");

  const diffTable = (title, badgeCls, rows0, emptyMsg) => { const rows = tableSort("etfdiff", rows0, { diff: (r) => r.diff_lots, lots: (r) => r.lots, weight: (r) => r.weight }); return `
    <div class="card">
      <div class="card-header">
        <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
          <h3 class="card-title">${title}（${rows.length} 檔）${tableSortNote("etfdiff")}</h3>
          <span class="badge ${badgeCls}">${d.prev_date ? `${d.prev_date.slice(5).replace("-", "/")} → ${d.date.slice(5).replace("-", "/")}` : d.date}</span>
        </div>
      </div>
      ${rows.length ? `
      <div class="table-wrap expanded" style="max-height:none;">
        <table style="table-layout:fixed;width:100%;">
          <thead>
            <tr>
              <th style="width:36%;">股票</th>
              <th style="width:22%;">${tableSortHead("etfdiff", "diff", "增減(張)", true)}</th>
              <th style="width:24%;">${tableSortHead("etfdiff", "lots", "目前持股(張)")}</th>
              <th style="width:18%;">${tableSortHead("etfdiff", "weight", "權重(%)")}</th>
            </tr>
          </thead>
          <tbody>
            ${rows.map((r) => `
              <tr>
                <td style="cursor:pointer;" onclick="selectStockFromRanking('${r.code}','${safeName(r.name)}','${r.market}')" title="${r.code} ${r.name}">${stockNameStackHtml(r.code, r.name, { topExtra: r.tag ? ` <span class="badge" style="padding:1px 5px;font-size:0.68rem;background:${r.tag === "新建倉" ? "rgba(239,68,68,0.25);color:#fca5a5;" : "rgba(16,185,129,0.22);color:#6ee7b7;"}">${r.tag}</span>` : "" })}</td>
                <td class="${clsOf(r.diff_lots)}"><strong>${fmtSigned(r.diff_lots)}</strong></td>
                <td>${fmtNum(r.lots)}</td>
                <td>${fmtNum(r.weight, 2)}%</td>
              </tr>`).join("")}
          </tbody>
        </table>
      </div>` : `<div class="status-note">${emptyMsg}</div>`}
    </div>`; };

  const diffSection = d.has_diff
    ? `<div class="grid-rank" style="margin-bottom:16px;">
        ${diffTable(`🔺 ${d.code} 今日買進／加碼`, "twse", d.added || [], "今日無新增或加碼個股。")}
        ${diffTable(`🔻 ${d.code} 今日賣出／減碼`, "tpex", d.reduced || [], "今日無減碼或出清個股。")}
      </div>`
    : `<div class="status-note" style="margin-bottom:12px;">📌 已建立 <strong>${d.code} ${d.name}</strong> 的 <strong>${d.date}</strong> 基準快照（每晚 21:00 自動更新），下個交易日起將自動顯示「今日買進／加碼／減碼」增減張數！</div>`;

  const holdRows = tableSort("etfhold", d.holdings || [], { weight: (r) => r.weight, lots: (r) => r.lots }).map((r, idx) => `
    <tr>
      <td style="cursor:pointer;" onclick="selectStockFromRanking('${r.code}','${safeName(r.name)}','${r.market}')" title="${r.code} ${r.name}">${stockNameStackHtml(r.code, r.name, { rank: idx + 1 })}</td>
      <td><strong>${fmtNum(r.weight, 2)}%</strong></td>
      <td>${fmtNum(r.lots)} 張</td>
    </tr>`).join("");

  const fullCard = `
    <div class="card">
      <div class="card-header">
        <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
          <h3 class="card-title">📋 ${d.code} 完整持股（${(d.holdings || []).length} 檔）${tableSortNote("etfhold")}</h3>
          <span class="badge">${d.date || "-"}</span>
        </div>
      </div>
      <div class="table-wrap expanded" style="max-height:none;">
        <table style="table-layout:fixed;width:100%;">
          <thead>
            <tr>
              <th style="width:46%;">股票</th>
              <th style="width:24%;">${tableSortHead("etfhold", "weight", "權重(%)", true)}</th>
              <th style="width:30%;">${tableSortHead("etfhold", "lots", "持有張數")}</th>
            </tr>
          </thead>
          <tbody>${holdRows}</tbody>
        </table>
      </div>
    </div>`;

  const addedCnt = (d.added || []).length;
  const reducedCnt = (d.reduced || []).length;
  const holdCnt = (d.holdings || []).length;
  const diffLabel = d.has_diff ? `今日買賣（買${addedCnt}／賣${reducedCnt}）` : "今日買賣";
  const subSwitchHtml = `
    <div class="tabs" style="margin:0 0 12px;gap:6px;">
      <button class="tab ${activeEtfSubTab === "diff" ? "active" : ""}" onclick="switchActiveEtfSub('diff')" style="font-size:0.9rem;font-weight:700;padding:8px 14px;">🔄 ${diffLabel}</button>
      <button class="tab ${activeEtfSubTab === "holdings" ? "active" : ""}" onclick="switchActiveEtfSub('holdings')" style="font-size:0.9rem;font-weight:700;padding:8px 14px;">📋 完整持股（${holdCnt}）</button>
    </div>`;

  const navSection = buildEtfNavHtml(d.nav);
  box.innerHTML = navSection + subSwitchHtml + (activeEtfSubTab === "holdings" ? fullCard : diffSection);
  box.querySelectorAll(".table-wrap").forEach((el) => {
    el.addEventListener("wheel", (e) => {
      if (!el.classList.contains("expanded")) {
        e.preventDefault();
        window.scrollBy(0, e.deltaY);
      }
    }, { passive: false });
  });
}

async function loadActiveEtf(code = currentActiveEtf, forceRefresh = false) {
  const box = document.getElementById("activeEtfBox");
  if (!box) return;
  const cacheKey = `active_etf_v4:${code}`;
  let shownStale = false;
  if (!forceRefresh) {
    const cached = readLocalCache(cacheKey);
    if (cached) {
      renderActiveEtf(cached.data);
      if (cached.fresh) return;
      shownStale = true;
    }
  }
  if (!shownStale) {
    box.innerHTML = `<div class="card"><div class="loading">載入 ${code} 持股異動中...</div></div>`;
  }
  try {
    const res = await fetch(`/api/active-etf/${encodeURIComponent(code)}${forceRefresh ? "?refresh=true" : ""}`);
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "載入主動式 ETF 失敗");
    writeLocalCache(cacheKey, data, Date.now() + 5 * 60 * 1000);
    if (currentActiveEtf === code) renderActiveEtf(data);
  } catch (err) {
    if (!shownStale && !isNavAbortError(err)) {
      box.innerHTML = `<div class="error-msg">${err.message}</div>`;
    }
  }
}

function initSections() {
  const state = getSectionState();
  ["secFutures", "secInsti", "secMargin", "secWatchlist", "secStock", "secAlerts", "secPulse", "secActiveEtf"].forEach((id) => {
    if (state[id]) applySectionState(id, true);
  });
}

const MAIN_TAB_KEY = "tw_active_main_tab_v2";
const VALID_MAIN_TABS = new Set([
  "tabHome", "tabFutures", "tabInsti", "tabScreens", "tabTech", "tabMargin", "tabWatchlist",
  "tabStock", "tabActiveEtf", "tabHeatmap", "tabPtt", "tabExdiv", "tabAlerts", "tabEtfReview", "tabMacro",
]);
let currentMainTab = "tabHome";
const loadedMainTabs = new Set();

let chipScreensData = null;
const CHIP_BULL_FILTERS = [
  ["foreign_buy", "外資連買"],
  ["trust_buy", "投信連買"],
  ["first", "投信首買"],
  ["turn", "外資翻多"],
];
const CHIP_BEAR_FILTERS = [
  ["foreign_sell", "外資連賣"],
  ["trust_sell", "投信連賣"],
];
let chipCond = "foreign_buy";

