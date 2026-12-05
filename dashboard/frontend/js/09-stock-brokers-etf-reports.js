function escapeHtml(s) {
  return String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

// Unified stock name + code cell (matches Watchlist: bold name on top, muted code below)
function stockNameStackHtml(code, name, opts = {}) {
  const { rank = 0, nameCls = "", nameAttr = "", topExtra = "", subExtra = "", belowHtml = "" } = opts;
  const nCls = nameCls ? ` class="${nameCls.trim()}"` : "";
  const nAttr = nameAttr ? ` ${nameAttr}` : "";
  const stack = `<div style="min-width:0;"><div class="stock-name-main" style="font-weight:700;color:var(--text);line-height:1.25;white-space:nowrap;"><span${nAttr}${nCls}>${escapeHtml(name || code)}</span>${topExtra}</div><div class="stock-code-sub" style="font-size:0.72rem;color:var(--muted);line-height:1.2;margin-top:3px;white-space:nowrap;">${escapeHtml(code)}${subExtra}</div>${belowHtml}</div>`;
  if (!rank) return stack;
  return `<div style="display:flex;align-items:flex-start;gap:4px;"><span class="rank-num" style="min-width:1.45em;margin:0;line-height:1.25;flex-shrink:0;">${rank}.</span>${stack}</div>`;
}

function buildBrokerLinkHtml(code, name = "") {
  const safeName = String(name || "").replace(/'/g, "");
  return `<button class="btn-star" style="white-space:nowrap;flex-shrink:0;" id="btnStockBrokers" data-broker-code="${code}" onclick="toggleStockBrokers('${code}','${safeName}')" title="點擊載入該股前 15 大主力買賣超分點">🏦 主力分點</button>`;
}

let activeBrokerState = { code: "", name: "", period: "1", side: "buy", open: false };

function switchStockBrokerSide(side) {
  activeBrokerState.side = side === "sell" ? "sell" : "buy";
  const wrap = document.getElementById("brokerSideWrap");
  if (wrap) wrap.dataset.activeSide = activeBrokerState.side;
  document.querySelectorAll("#brokerMobileTabs .tab").forEach((b) => {
    b.classList.toggle("active", b.dataset.side === activeBrokerState.side);
  });
}

function toggleStockBrokers(code, name = "") {
  const panel = document.getElementById("stockBrokerPanel");
  if (!panel) return;
  if (activeBrokerState.open && activeBrokerState.code === code) {
    activeBrokerState.open = false;
    panel.style.display = "none";
    const btn = document.getElementById("btnStockBrokers");
    if (btn) {
      btn.classList.remove("saved");
      btn.textContent = "🏦 展開前 15 大主力買賣超分點（含隔日沖標記）▾";
    }
    return;
  }
  const period = activeBrokerState.code === code ? activeBrokerState.period : "1";
  const side = activeBrokerState.code === code ? (activeBrokerState.side || "buy") : "buy";
  activeBrokerState = { code, name, period, side, open: true };
  panel.style.display = "block";
  const btn = document.getElementById("btnStockBrokers");
  if (btn) {
    btn.classList.add("saved");
    btn.textContent = "🏦 收合主力買賣超分點 ▴";
  }
  loadStockBrokers(code, period, false);
}

function switchStockBrokerPeriod(period) {
  if (!activeBrokerState.code) return;
  activeBrokerState.period = period;
  loadStockBrokers(activeBrokerState.code, period, false);
}

const DAYTRADE_BROKER_EXACT = new Set([
  "凱基",
  "凱基證券",
  "凱基-台北",
  "凱基-松山",
  "凱基-信義",
  "凱基-市政",
  "凱基-城中",
  "凱基城中",
  "凱基-嘉義",
  "富邦-建國",
  "富邦-嘉義",
  "富邦-仁愛",
  "元大",
  "元大證券",
  "元大-土城永寧",
  "元大-敦化",
  "元大敦化",
  "元大-竹科",
  "元大竹科",
  "元大-嘉義",
  "統一-城中",
  "統一城中",
  "國票",
  "國票證券",
  "國票-安和",
  "國票-敦北法人",
  "群益金鼎-大安",
  "群益-大安",
  "永豐金-敦南",
  "國泰-桃園",
  "新光",
  "新光證券",
  "華南永昌",
  "華南永昌證券",
  "台新-松德",
  "台新松德",
  "美林",
]);

function isDaytradeBroker(brokerName) {
  const n = String(brokerName || "").trim();
  if (!n) return false;
  if (DAYTRADE_BROKER_EXACT.has(n)) return true;
  if (n.endsWith("-虎尾") || n.endsWith("-嘉義")) return true;
  return false;
}

function renderStockBrokers(data, fromCache = false) {
  const panel = document.getElementById("stockBrokerPanel");
  if (!panel) return;
  const periods = [
    { k: "1", label: "近1日" },
    { k: "2", label: "近5日" },
    { k: "3", label: "近10日" },
    { k: "4", label: "近20日" },
  ];
  const tabsHtml = periods.map((p) =>
    `<button class="tab ${data.period === p.k ? "active" : ""}" onclick="switchStockBrokerPeriod('${p.k}')">${p.label}</button>`
  ).join("");

  const buildRows = (rows, side) => {
    if (!rows || !rows.length) {
      return `<tr><td colspan="4" style="text-align:center;color:var(--muted);">查無明細</td></tr>`;
    }
    const netCls = side === "buy" ? "up" : "down";
    const sign = side === "buy" ? "+" : "-";
    return rows.map((r, i) => {
      const isDt = isDaytradeBroker(r.broker);
      const rowStyle = isDt ? ` style="background:rgba(245,158,11,0.12);"` : "";
      const nameStyle = isDt ? ` style="white-space:nowrap;color:#fbbf24;font-weight:700;"` : ` style="white-space:nowrap;"`;
      return `
      <tr${rowStyle}>
        <td${nameStyle}><span class="rank-num">${i + 1}.</span>${escapeHtml(r.broker)}</td>
        <td class="num">${fmtNum(r.buy)}</td>
        <td class="num">${fmtNum(r.sell)}</td>
        <td class="num" style="line-height:1.25;"><strong class="${netCls}">${sign}${fmtNum(r.net)}</strong><br><span style="font-size:0.72rem;color:var(--muted);">${escapeHtml(r.pct || "-")}</span></td>
      </tr>`;
    }).join("");
  };

  const diffCls = clsOf(data.net_diff);
  const titleName = activeBrokerState.name ? `${data.code} ${activeBrokerState.name}` : data.code;
  panel.innerHTML = `
    <div class="card" style="margin:0;border:1px solid rgba(56,189,248,0.35);">
      <div class="card-header" style="flex-wrap:wrap;gap:8px;">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
          <h3 class="card-title" style="margin:0;white-space:nowrap;">🏦 主力分點</h3>
          <span class="badge">${data.date || "-"}</span>
          ${fromCache ? `<span class="status-note" style="margin:0;">（快取）</span>` : ""}
        </div>
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
          <div class="tabs">${tabsHtml}</div>
        </div>
      </div>
      <div class="kpi-grid" style="margin-bottom:12px;">
        <div class="kpi">
          <div class="kpi-label" style="white-space:nowrap;">前15買超合計</div>
          <div class="kpi-value up">+${fmtNum(data.buy_total)} 張</div>
          <div class="kpi-sub">平均買超成本 ${data.buy_avg_cost ? fmtNum(data.buy_avg_cost, 2) : "-"}</div>
        </div>
        <div class="kpi">
          <div class="kpi-label" style="white-space:nowrap;">前15賣超合計</div>
          <div class="kpi-value down">-${fmtNum(data.sell_total)} 張</div>
          <div class="kpi-sub">平均賣超成本 ${data.sell_avg_cost ? fmtNum(data.sell_avg_cost, 2) : "-"}</div>
        </div>
      </div>
      <div class="tabs broker-mobile-tabs" id="brokerMobileTabs">
        <button class="tab ${(activeBrokerState.side || "buy") === "buy" ? "active" : ""}" data-side="buy" onclick="switchStockBrokerSide('buy')" style="flex:1;">🔺 買超前 ${data.top_buy?.length || 0} 大</button>
        <button class="tab ${activeBrokerState.side === "sell" ? "active" : ""}" data-side="sell" onclick="switchStockBrokerSide('sell')" style="flex:1;">🔻 賣超前 ${data.top_sell?.length || 0} 大</button>
      </div>
      <div class="grid-2 broker-side-wrap" id="brokerSideWrap" data-active-side="${activeBrokerState.side || "buy"}" style="gap:12px;">
        <div class="card broker-side-buy" style="margin:0;padding:12px;">
          <div class="card-header" style="margin-bottom:8px;">
            <h4 class="card-title up" style="margin:0;font-size:0.95rem;">🔺 買超前 ${data.top_buy?.length || 0} 大分點</h4>
            <span style="font-size:0.75rem;color:#fbbf24;font-weight:600;">⚡ 黃字＝隔日沖</span>
          </div>
          <div class="table-wrap">
            <table style="table-layout:fixed;width:100%;">
              <thead><tr><th style="width:36%;">券商分點</th><th class="num" style="width:19%;">買進</th><th class="num" style="width:19%;">賣出</th><th class="num" style="width:26%;">買超／比重</th></tr></thead>
              <tbody>${buildRows(data.top_buy, "buy")}</tbody>
            </table>
          </div>
        </div>
        <div class="card broker-side-sell" style="margin:0;padding:12px;">
          <div class="card-header" style="margin-bottom:8px;">
            <h4 class="card-title down" style="margin:0;font-size:0.95rem;">🔻 賣超前 ${data.top_sell?.length || 0} 大分點</h4>
            <span style="font-size:0.75rem;color:#fbbf24;font-weight:600;">⚡ 黃字＝隔日沖</span>
          </div>
          <div class="table-wrap">
            <table style="table-layout:fixed;width:100%;">
              <thead><tr><th style="width:36%;">券商分點</th><th class="num" style="width:19%;">買進</th><th class="num" style="width:19%;">賣出</th><th class="num" style="width:26%;">賣超／比重</th></tr></thead>
              <tbody>${buildRows(data.top_sell, "sell")}</tbody>
            </table>
          </div>
        </div>
      </div>
      <div class="status-note" style="margin-top:8px;">※ 盤後 17:00～18:00 更新｜<span style="color:#fbbf24;">⚡</span> 為常見隔日沖分點</div>
    </div>`;
}

async function loadStockBrokers(code, period = "1", forceRefresh = false) {
  const panel = document.getElementById("stockBrokerPanel");
  if (!panel) return;
  const cacheKey = `stock_brokers_v1:${code}:${period}`;
  if (!forceRefresh) {
    const cached = readLocalCache(cacheKey);
    if (cached) {
      renderStockBrokers(cached.data, true);
      if (cached.fresh) return;
    }
  }
  if (!panel.innerHTML || forceRefresh || !readLocalCache(cacheKey)) {
    panel.innerHTML = `<div class="card" style="margin:12px 0;"><div class="loading">⏳ 載入 ${code} 主力買賣超分點中...</div></div>`;
  }
  const qs = new URLSearchParams({ period });
  if (forceRefresh) qs.set("refresh", "true");
  try {
    const res = await fetch(`/api/stock-brokers/${encodeURIComponent(code)}?${qs.toString()}`);
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "載入主力分點失敗");
    writeLocalCache(cacheKey, data, Date.now() + 2 * 60 * 60 * 1000);
    if (activeBrokerState.open && activeBrokerState.code === code && activeBrokerState.period === period) {
      renderStockBrokers(data, false);
    }
  } catch (err) {
    if (isNavAbortError(err)) return;
    panel.innerHTML = `<div class="card" style="margin:12px 0;"><div class="error-msg">${escapeHtml(err.message)}</div></div>`;
  }
}

function buildEtfNavHtml(nav) {
  if (!nav || !nav.available) return "";
  const prem = Number(nav.premium_pct || 0);
  const premCls = prem > 0 ? "up" : prem < 0 ? "down" : "neutral";
  const premTag = prem > 0 ? "溢價" : prem < 0 ? "折價" : "平價";
  const hasChg = nav.price_change !== undefined && nav.price_change !== null && nav.price_pct !== undefined && nav.price_pct !== null;
  const priceCls = hasChg ? clsOf(nav.price_change) : "neutral";
  const priceSub = hasChg
    ? `<div class="kpi-sub ${priceCls}" style="font-weight:600;">${fmtSigned(nav.price_change, 2)} (${fmtSigned(nav.price_pct, 2, "%")})</div>`
    : "";
  const timeNote = [nav.date, nav.time].filter(Boolean).join(" ");
  return `
    <div class="card" style="margin:0 0 12px 0;padding:12px 14px;border:1px solid rgba(56,189,248,0.28);">
      <div class="card-header" style="margin-bottom:8px;">
        <h4 class="card-title" style="margin:0;font-size:0.95rem;">💰 ETF 即時預估淨值</h4>
        ${timeNote ? `<span class="badge">${escapeHtml(timeNote)}</span>` : ""}
      </div>
      <div class="kpi-grid">
        <div class="kpi">
          <div class="kpi-label">市價</div>
          <div class="kpi-value ${priceCls}">${nav.price ? fmtNum(nav.price, 2) : "-"}</div>
          ${priceSub}
        </div>
        <div class="kpi">
          <div class="kpi-label">即時預估淨值</div>
          <div class="kpi-value" style="color:#38bdf8;">${nav.nav ? fmtNum(nav.nav, 2) : "-"}</div>
        </div>
        <div class="kpi">
          <div class="kpi-label">預估折溢價</div>
          <div class="kpi-value ${premCls}">${fmtSigned(prem, 2, "%")}</div>
          <div class="kpi-sub">${premTag}（市價相對淨值）</div>
        </div>
        <div class="kpi">
          <div class="kpi-label">前日淨值</div>
          <div class="kpi-value neutral">${nav.prev_nav ? fmtNum(nav.prev_nav, 2) : "-"}</div>
          ${nav.aum_b ? `<div class="kpi-sub">規模市值 約 ${fmtNum(nav.aum_b, 1)} 億</div>` : ""}
        </div>
      </div>
    </div>`;
}

async function loadStockEtfNav(code, forceRefresh = false) {
  const box = document.getElementById("stockEtfNavCard");
  if (!box) return;
  const clean = String(code || "").trim().toUpperCase();
  if (!/^00/.test(clean)) {
    box.innerHTML = "";
    return;
  }
  const cacheKey = `etf_nav_v2:${clean}`;
  let shownCache = false;
  if (!forceRefresh) {
    const cached = readLocalCache(cacheKey);
    if (cached && cached.data) {
      box.innerHTML = buildEtfNavHtml(cached.data) || `<div class="card"><div class="status-note">此 ETF 目前查無證交所即時預估淨值資料。</div></div>`;
      shownCache = true;
      if (cached.fresh) return;
    }
  }
  if (!shownCache) {
    box.innerHTML = `<div class="card"><div class="loading">⏳ 載入 ${escapeHtml(clean)} 即時預估淨值中...</div></div>`;
  }
  try {
    const res = await fetch(`/api/etf-nav/${encodeURIComponent(clean)}`);
    if (!res.ok) throw new Error("無法取得即時預估淨值");
    const data = await res.json();
    writeLocalCache(cacheKey, data, Date.now() + 2 * 60 * 1000);
    if (activeKlineCode === clean || currentStockMeta.code === clean || document.getElementById("stockInput").value.trim().toUpperCase() === clean) {
      box.innerHTML = buildEtfNavHtml(data) || `<div class="card"><div class="status-note">此 ETF 目前查無證交所即時預估淨值資料（可能為非證交所即時揭露標的）。</div></div>`;
    }
  } catch (err) {
    if (isNavAbortError(err)) return;
    if (!shownCache) {
      box.innerHTML = `<div class="card"><div class="error-msg">載入即時預估淨值逾時或失敗，請點擊 <button class="btn-expand" style="margin-left:6px;" onclick="loadStockEtfNav('${clean}', true)">重試</button></div></div>`;
    }
  }
}

function buildEtfHoldingsBtnHtml(code, name = "") {
  if (!/^00/i.test(String(code || "").trim())) return "";
  const safeName = String(name || "").replace(/'/g, "");
  return `<button class="btn-star" style="white-space:nowrap;flex-shrink:0;" id="btnStockEtfHoldings" data-etf-hold-code="${code}" onclick="toggleStockEtfHoldings('${code}','${safeName}')" title="點擊載入該 ETF 成分持股明細">📋 成分持股</button>`;
}

var lastStockEtfHoldingsData = null;
let activeEtfHoldingsState = { code: "", name: "", open: false };

function toggleStockEtfHoldings(code, name = "") {
  const panel = document.getElementById("stockEtfHoldingsPanel");
  if (!panel) return;
  if (activeEtfHoldingsState.open && activeEtfHoldingsState.code === code) {
    activeEtfHoldingsState.open = false;
    panel.style.display = "none";
    const btn = document.getElementById("btnStockEtfHoldings");
    if (btn) btn.classList.remove("saved");
    return;
  }
  activeEtfHoldingsState = { code, name, open: true };
  panel.style.display = "block";
  const btn = document.getElementById("btnStockEtfHoldings");
  if (btn) btn.classList.add("saved");
  loadStockEtfHoldings(code, false);
}

function renderStockEtfHoldings(data, fromCache = false) {
  const panel = document.getElementById("stockEtfHoldingsPanel");
  if (!panel) return;
  lastStockEtfHoldingsData = data;
  const rows = tableSort("stketf", data.holdings || [], { weight: (r) => r.weight, qty: (r) => r.lots != null ? r.lots : (r.shares != null ? r.shares / 1000 : null) });
  const titleName = activeEtfHoldingsState.name ? `${data.code} ${activeEtfHoldingsState.name}` : data.code;
  const safeName = (s) => String(s || "").replace(/'/g, "");
  const bodyHtml = rows.length
    ? `
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>成分標的</th>
              <th class="num">${tableSortHead("stketf", "weight", "權重(%)", true)}</th>
              <th class="num">${tableSortHead("stketf", "qty", "持有張數／股數")}</th>
            </tr>
          </thead>
          <tbody>
            ${rows.map((r, idx) => {
              const nameCell = r.is_tw && r.code
                ? `<td style="cursor:pointer;" onclick="selectStockFromRanking('${r.code}','${safeName(r.name)}','${r.market}')" title="${r.code} ${escapeHtml(r.name)}">${stockNameStackHtml(r.code, r.name, { rank: idx + 1 })}</td>`
                : `<td><span class="rank-num">${idx + 1}.</span>${escapeHtml(r.name)}</td>`;
              const qtyText = r.is_tw
                ? `${fmtNum(r.lots)} 張`
                : (r.shares ? `${fmtNum(r.shares)} 股` : "-");
              return `
                <tr>
                  ${nameCell}
                  <td class="num"><strong>${fmtNum(r.weight, 2)}%</strong></td>
                  <td class="num">${qtyText}</td>
                </tr>`;
            }).join("")}
          </tbody>
        </table>
      </div>`
    : `<div class="status-note">查無股票成分持股明細（可能為期貨、槓桿／反向或債券型 ETF）。</div>`;

  panel.innerHTML = `
    <div class="card" style="margin:0;border:1px solid rgba(56,189,248,0.35);">
      <div class="card-header" style="flex-wrap:wrap;gap:8px;">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
          <h3 class="card-title" style="margin:0;white-space:nowrap;">📋 成分持股（${rows.length} 檔）</h3>
          ${data.date ? `<span class="badge">${escapeHtml(data.date)}</span>` : ""}
          ${fromCache ? `<span class="status-note" style="margin:0;">（快取）</span>` : ""}
        </div>
        <div style="display:flex;align-items:center;gap:6px;">
          ${rows.length > 10 ? `<button class="btn-expand" onclick="toggleExpandTable(this)">展開全部</button>` : ""}
        </div>
      </div>
      ${bodyHtml}
    </div>`;
}

async function loadStockEtfHoldings(code, forceRefresh = false) {
  const panel = document.getElementById("stockEtfHoldingsPanel");
  if (!panel) return;
  const cacheKey = `etf_holdings_v1:${code}`;
  if (!forceRefresh) {
    const cached = readLocalCache(cacheKey);
    if (cached) {
      renderStockEtfHoldings(cached.data, true);
      if (cached.fresh) return;
    }
  }
  if (!panel.innerHTML || forceRefresh || !readLocalCache(cacheKey)) {
    panel.innerHTML = `<div class="card" style="margin:12px 0;"><div class="loading">⏳ 載入 ${escapeHtml(code)} 成分持股中...</div></div>`;
  }
  try {
    const res = await fetch(`/api/etf-holdings/${encodeURIComponent(code)}${forceRefresh ? "?refresh=true" : ""}`);
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "載入 ETF 持股失敗");
    writeLocalCache(cacheKey, data, Date.now() + 2 * 60 * 60 * 1000);
    if (activeEtfHoldingsState.open && activeEtfHoldingsState.code === code) {
      renderStockEtfHoldings(data, false);
    }
  } catch (err) {
    if (isNavAbortError(err)) return;
    panel.innerHTML = `<div class="card" style="margin:12px 0;"><div class="error-msg">${escapeHtml(err.message)}</div></div>`;
  }
}

function buildStockReportsBtnHtml(code, name = "") {
  if (/^00/i.test(String(code || "").trim())) return "";
  const safeName = String(name || "").replace(/'/g, "");
  return `<button class="btn-star" style="white-space:nowrap;flex-shrink:0;" id="btnStockReports" data-reports-code="${code}" onclick="toggleStockReports('${code}','${safeName}')" title="點擊載入最新外資／投顧目標價與研究報告新聞">🎯 目標價</button>`;
}

let activeReportsState = { code: "", name: "", open: false };

function toggleStockReports(code, name = "") {
  const panel = document.getElementById("stockReportsPanel");
  if (!panel) return;
  if (activeReportsState.open && activeReportsState.code === code) {
    activeReportsState.open = false;
    panel.style.display = "none";
    const btn = document.getElementById("btnStockReports");
    if (btn) btn.classList.remove("saved");
    return;
  }
  activeReportsState = { code, name, open: true };
  panel.style.display = "block";
  const btn = document.getElementById("btnStockReports");
  if (btn) btn.classList.add("saved");
  loadStockReports(code, name, false);
}

let activeReportsItems = [];

function openStockReportDetail(idx) {
  const it = activeReportsItems[idx];
  if (!it) return;
  const tpLabel = it.target_price
    ? `${it.broker ? `${it.broker} ` : ""}目標價 ${it.target_price}`
    : (it.broker || "");
  const meta = [it.date, it.source, tpLabel].filter(Boolean).join(" ｜ ");
  const summaryText = it.summary
    ? it.summary
    : "（此則新聞來源未提供內文摘要，可點擊下方「前往原文網頁」閱讀完整內容。）";
  const detailText = Array.isArray(it.tp_details) && it.tp_details.length
    ? `\n\n各家目標價：\n${it.tp_details.map((d) => `・${d}`).join("\n")}`
    : "";
  const body = `${it.title}\n${meta ? `\n${meta}` : ""}${detailText}\n\n${summaryText}`;
  openReasonModal("🎯 目標價／報告摘要", body, it.url || "");
}

function renderStockReports(data, fromCache = false) {
  const panel = document.getElementById("stockReportsPanel");
  if (!panel) return;
  const items = Array.isArray(data.items) ? data.items : [];
  const others = Array.isArray(data.others) ? data.others : [];
  activeReportsItems = items.concat(others);
  const titleName = activeReportsState.name ? `${data.code} ${activeReportsState.name}` : data.code;
  const safeName = String(activeReportsState.name || data.name || "").replace(/'/g, "");
  const listHtml = items.length
    ? `<div style="display:flex;flex-direction:column;gap:8px;">
        ${items.map((it, idx) => {
          const tpPill = (label) => `<span style="display:inline-block;padding:0 5px;border-radius:999px;background:rgba(245,158,11,0.18);border:1px solid rgba(245,158,11,0.5);color:#fbbf24;font-size:0.68rem;font-weight:700;line-height:1.5;white-space:nowrap;">${escapeHtml(label)}</span>`;
          const tpBadge = Array.isArray(it.tp_details) && it.tp_details.length
            ? it.tp_details.map((d) => {
                const k = String(d).lastIndexOf(" ");
                return tpPill(k > 0 ? `${d.slice(0, k)}｜${d.slice(k + 1)}` : d);
              }).join("")
            : it.target_price
              ? tpPill(it.broker ? `${it.broker}｜${it.target_price}` : `目標價 ${it.target_price}`)
              : (it.broker
                ? `<span style="display:inline-block;padding:0 5px;border-radius:999px;background:rgba(56,189,248,0.14);border:1px solid rgba(56,189,248,0.4);color:#7dd3fc;font-size:0.68rem;font-weight:600;line-height:1.5;white-space:nowrap;">${escapeHtml(it.broker)}</span>`
                : "");
          const srcBadge = it.source
            ? `<span class="badge" style="font-size:0.7rem;padding:1px 6px;">${escapeHtml(it.source)}</span>`
            : "";
          const snippetHtml = it.summary
            ? `<div style="margin-top:4px;font-size:0.79rem;line-height:1.45;color:var(--muted);display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;">${escapeHtml(it.summary)}</div>`
            : "";
          return `
            <div onclick="openStockReportDetail(${idx})"
                 style="cursor:pointer;padding:9px 12px;border-radius:8px;background:rgba(15,23,42,0.72);border:1px solid var(--border);color:var(--text);transition:border-color 0.15s;"
                 onmouseover="this.style.borderColor='#38bdf8'" onmouseout="this.style.borderColor='var(--border)'">
              <div style="display:flex;align-items:center;gap:4px;flex-wrap:wrap;margin-bottom:4px;">
                <span style="font-size:0.74rem;color:var(--muted);white-space:nowrap;">${escapeHtml(it.date || "-")}</span>
                ${srcBadge}
                ${tpBadge}
              </div>
              <div style="font-size:0.88rem;line-height:1.45;font-weight:600;color:#e2e8f0;">${escapeHtml(it.title)}</div>
              ${snippetHtml}
            </div>`;
        }).join("")}
      </div>`
    : `<div class="status-note">近期查無公開目標價或券商評等新聞，可直接點擊下方外部連結查詢。</div>`;
  const othersHtml = others.length
    ? `<div style="margin-top:12px;font-size:0.8rem;color:var(--muted);">其他相關報導（未標出目標價）</div>
        <div style="display:flex;flex-direction:column;gap:6px;margin-top:6px;">
          ${others.map((it, j) => `
            <div onclick="openStockReportDetail(${items.length + j})"
                 style="cursor:pointer;padding:7px 12px;border-radius:8px;background:rgba(15,23,42,0.5);border:1px solid var(--border);">
              <div style="font-size:0.74rem;color:var(--muted);">${escapeHtml(it.date || "-")}${it.source ? ` ｜ ${escapeHtml(it.source)}` : ""}</div>
              <div style="font-size:0.84rem;line-height:1.4;color:#cbd5e1;">${escapeHtml(it.title)}</div>
            </div>`).join("")}
        </div>`
    : "";

  const linksHtml = `
    <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-top:10px;padding-top:10px;border-top:1px solid var(--border);">
      <span style="font-size:0.78rem;color:var(--muted);">更多機構評等：</span>
      <a href="${escapeHtml(data.cnyes_url || `https://www.cnyes.com/twstock/${data.code}`)}" target="_blank" rel="noopener noreferrer"
         class="chip" style="text-decoration:none;font-size:0.8rem;padding:4px 10px;">鉅亨網個股（FactSet 預估）↗</a>
      <a href="${escapeHtml(data.moneydj_url || `https://www.moneydj.com/KMDJ/Report/ReportViewer.aspx?a=${data.code}`)}" target="_blank" rel="noopener noreferrer"
         class="chip" style="text-decoration:none;font-size:0.8rem;padding:4px 10px;">MoneyDJ 券商報告 ↗</a>
    </div>`;

  panel.innerHTML = `
    <div class="card" style="margin:0;border:1px solid rgba(245,158,11,0.38);">
      <div class="card-header" style="flex-wrap:wrap;gap:8px;">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
          <h3 class="card-title" style="margin:0;white-space:nowrap;">🎯 目標價／報告</h3>
          <span class="badge">${items.length} 則</span>
          ${fromCache ? `<span class="status-note" style="margin:0;">（快取）</span>` : ""}
        </div>
        <div style="display:flex;align-items:center;gap:6px;">
          <button class="btn-expand" onclick="loadStockReports('${data.code}','${safeName}',true)">↻ 更新</button>
        </div>
      </div>
      ${listHtml}
      ${othersHtml}
      ${linksHtml}
    </div>`;
}

async function loadStockReports(code, name = "", forceRefresh = false) {
  const panel = document.getElementById("stockReportsPanel");
  if (!panel) return;
  const cacheKey = `stock_reports_v15:${code}`;
  if (!forceRefresh) {
    const cached = readLocalCache(cacheKey);
    if (cached) {
      renderStockReports(cached.data, true);
      if (cached.fresh) return;
    }
  }
  if (!panel.innerHTML || forceRefresh || !readLocalCache(cacheKey)) {
    panel.innerHTML = `<div class="card" style="margin:12px 0;"><div class="loading">⏳ 搜尋 ${escapeHtml(code)} ${escapeHtml(name)} 最新目標價與研究報告中...</div></div>`;
  }
  const qs = new URLSearchParams();
  if (name) qs.set("name", name);
  if (forceRefresh) qs.set("refresh", "true");
  try {
    const res = await fetch(`/api/stock-reports/${encodeURIComponent(code)}${qs.toString() ? `?${qs.toString()}` : ""}`);
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "載入目標價與報告失敗");
    writeLocalCache(cacheKey, data, Date.now() + 60 * 60 * 1000);
    if (activeReportsState.open && activeReportsState.code === code) {
      renderStockReports(data, false);
    }
  } catch (err) {
    if (isNavAbortError(err)) return;
    panel.innerHTML = `<div class="card" style="margin:12px 0;"><div class="error-msg">${escapeHtml(err.message)}</div></div>`;
  }
}

let activeFundHistCode = "";

