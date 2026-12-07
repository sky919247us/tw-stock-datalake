function fmtCompactYi(v) {
  const n = Number(v || 0);
  if (n >= 1000) return Math.round(n).toLocaleString("en-US");
  if (n >= 100) return n.toFixed(0);
  if (n >= 10) return n.toFixed(1);
  return n.toFixed(2);
}

function buildRevBarSvg(revsNewestFirst) {
  const rows = [...revsNewestFirst].reverse();
  if (!rows.length) return "";
  const W = 500, H = 205;
  const padL = 8, padR = 8, padT = 28, padB = 24;
  const plotW = W - padL - padR;
  const plotH = H - padT - padB;
  const maxVal = Math.max(...rows.map((r) => Math.max(0, Number(r.rev_yi || 0))), 0.01);
  const step = plotW / rows.length;
  const barW = Math.max(14, Math.min(28, step * 0.64));

  const bars = rows.map((r, i) => {
    const val = Math.max(0, Number(r.rev_yi || 0));
    const h = Math.max(4, (val / maxVal) * plotH);
    const x = padL + i * step + (step - barW) / 2;
    const y = padT + plotH - h;
    const cx = x + barW / 2;
    const yoy = r.yoy_pct;
    const fill = "rgba(56,189,248,0.82)";
    const yoyTxt = (yoy !== null && yoy !== undefined)
      ? `${yoy >= 0 ? "+" : ""}${yoy.toFixed(1)}%`
      : "-";
    const [yy, mm] = String(r.short_ym || r.ym || "").split("/");
    const xLbl = (i === 0 || mm === "01") ? `${yy}/${mm}` : `${mm}月`;
    return `
      <rect x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${barW.toFixed(1)}" height="${h.toFixed(1)}" rx="4" fill="${fill}">
        <title>${escapeHtml(r.ym)}：${fmtNum(r.rev_yi, 2)} 億｜YoY ${yoyTxt}</title>
      </rect>
      <text x="${cx.toFixed(1)}" y="${(y - 6).toFixed(1)}" text-anchor="middle" fill="#f1f5f9" font-size="12" font-weight="700">${fmtCompactYi(val)}</text>
      <text x="${cx.toFixed(1)}" y="${(H - 6).toFixed(1)}" text-anchor="middle" fill="#cbd5e1" font-size="11.5" font-weight="600">${escapeHtml(xLbl)}</text>`;
  }).join("");

  return `
    <svg viewBox="0 0 ${W} ${H}" style="width:100%;height:auto;display:block;overflow:visible;">
      <line x1="${padL}" y1="${padT + plotH}" x2="${W - padR}" y2="${padT + plotH}" stroke="#334155" stroke-width="1" />
      ${bars}
    </svg>`;
}

function buildEpsBarSvg(quartersNewestFirst) {
  const rows = [...quartersNewestFirst].reverse();
  if (!rows.length) return "";
  const W = 440, H = 215;
  const padL = 10, padR = 10, padT = 30, padB = 30;
  const plotW = W - padL - padR;
  const plotH = H - padT - padB;
  const vals = rows.map((r) => Number(r.eps || 0));
  const maxPos = Math.max(...vals, 0);
  const minNeg = Math.min(...vals, 0);
  const span = Math.max(maxPos - minNeg, 0.01);
  const zeroY = padT + (maxPos / span) * plotH;
  const step = plotW / rows.length;
  const barW = Math.max(22, Math.min(38, step * 0.58));

  const bars = rows.map((r, i) => {
    const v = Number(r.eps || 0);
    const h = Math.max(4, (Math.abs(v) / span) * plotH);
    const x = padL + i * step + (step - barW) / 2;
    const y = v >= 0 ? zeroY - h : zeroY;
    const cx = x + barW / 2;
    const fill = v >= 0 ? "rgba(56,189,248,0.82)" : "rgba(16,185,129,0.78)";
    const lblY = v >= 0 ? (y - 7) : (y + h + 16);
    const lblColor = v >= 0 ? "#f1f5f9" : "#6ee7b7";
    const qRaw = String(r.quarter || r.short_q || "");
    const mQ = qRaw.match(/(\d{2})\s*([1-4])Q$/);
    const qLbl = mQ ? `${mQ[1]}Q${mQ[2]}` : (r.short_q || qRaw);
    return `
      <rect x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${barW.toFixed(1)}" height="${h.toFixed(1)}" rx="5" fill="${fill}">
        <title>${escapeHtml(r.quarter)}：EPS ${fmtNum(v, 2)} 元</title>
      </rect>
      <text x="${cx.toFixed(1)}" y="${lblY.toFixed(1)}" text-anchor="middle" fill="${lblColor}" font-size="14.5" font-weight="800">${fmtNum(v, 2)}</text>
      <text x="${cx.toFixed(1)}" y="${(H - 6).toFixed(1)}" text-anchor="middle" fill="#cbd5e1" font-size="13" font-weight="600">${escapeHtml(qLbl)}</text>`;
  }).join("");

  return `
    <svg viewBox="0 0 ${W} ${H}" style="width:100%;height:auto;display:block;overflow:visible;">
      <line x1="${padL}" y1="${zeroY.toFixed(1)}" x2="${W - padR}" y2="${zeroY.toFixed(1)}" stroke="#475569" stroke-width="1" />
      ${bars}
    </svg>`;
}

function renderStockFundHistory(data, fromCache = false) {
  const box = document.getElementById("stockFundCharts");
  if (!box) return;
  const cleanCode = String(data.code || activeFundHistCode || "").trim().toUpperCase();
  if (fundHistState.code === cleanCode) {
    fundHistState.fundData = data;
  }
  const qs = Array.isArray(data.quarters) ? data.quarters : [];
  if (!qs.length) {
    box.innerHTML = `<div class="status-note">此標的查無單季 EPS 資料。</div>`;
    return;
  }
  const latest = qs[0];
  const curEps = Number(latest.eps || 0);
  const prevQ = qs.length > 1 ? Number(qs[1].eps) : null;
  const prevY = qs.length > 4 ? Number(qs[4].eps) : null;
  const qoq = fmtEpsChg(curEps, prevQ);
  const yoy = fmtEpsChg(curEps, prevY);
  const ttm = data.ttm_eps !== null && data.ttm_eps !== undefined ? Number(data.ttm_eps) : null;
  const epsClick = `class="kpi kpi-clickable" onclick="openFundHistModal('${cleanCode}','eps')" title="點擊查看近 ${qs.length} 季 EPS 柱狀圖與明細"`;

  const ms = Array.isArray(data?.margins) ? data.margins : [];
  const lm = ms[0] || null;
  const pm = ms[1] || null;
  const mDiff = (cur, prev) => {
    if (cur == null || prev == null) return { txt: "-", cls: "" };
    const d = Number((cur - prev).toFixed(2));
    return { txt: `${d > 0 ? "+" : ""}${d.toFixed(2)}%`, cls: clsOf(d) };
  };
  const isTripleUp = !!(lm && pm && lm.gross_pct != null && pm.gross_pct != null && lm.gross_pct > pm.gross_pct
    && lm.op_pct != null && pm.op_pct != null && lm.op_pct > pm.op_pct
    && lm.net_pct != null && pm.net_pct != null && lm.net_pct > pm.net_pct);
  const marClick = `class="kpi kpi-clickable" onclick="openFundHistModal('${cleanCode}','margin')" title="點擊查看近 ${ms.length} 季三率走勢與明細"`;
  const gChg = mDiff(lm?.gross_pct, pm?.gross_pct);
  const oChg = mDiff(lm?.op_pct, pm?.op_pct);
  const nChg = mDiff(lm?.net_pct, pm?.net_pct);
  const marginsBlockHtml = lm ? `
      <div>
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:8px;">
          <span style="font-weight:600;color:var(--muted);white-space:nowrap;">單季三率｜${escapeHtml(lm.quarter || lm.short_q || "-")}${isTripleUp ? ` <span class="badge" style="margin-left:4px;font-size:0.68rem;padding:2px 6px 1px;background:rgba(239,68,68,0.22);color:#fca5a5;">🔥 三率三升</span>` : ""}</span>
          <span style="font-size:0.72rem;color:#64748b;white-space:nowrap;flex-shrink:0;">點卡片看歷史</span>
        </div>
        <div style="display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px;">
          <div ${marClick} style="padding:10px 10px;">
            <div class="kpi-label" style="display:flex;justify-content:space-between;align-items:center;gap:4px;"><span>毛利率</span></div>
            <div class="kpi-value" style="font-size:1.12rem;color:#facc15;">${lm.gross_pct != null ? `${fmtNum(lm.gross_pct, 1)}%` : "-"}</div>
            <div class="kpi-sub">季 <span class="${gChg.cls}">${gChg.txt}</span></div>
          </div>
          <div ${marClick} style="padding:10px 10px;">
            <div class="kpi-label" style="display:flex;justify-content:space-between;align-items:center;gap:4px;"><span>營益率</span></div>
            <div class="kpi-value" style="font-size:1.12rem;color:#38bdf8;">${lm.op_pct != null ? `${fmtNum(lm.op_pct, 1)}%` : "-"}</div>
            <div class="kpi-sub">季 <span class="${oChg.cls}">${oChg.txt}</span></div>
          </div>
          <div ${marClick} style="padding:10px 10px;">
            <div class="kpi-label" style="display:flex;justify-content:space-between;align-items:center;gap:4px;"><span>淨利率</span></div>
            <div class="kpi-value" style="font-size:1.12rem;color:#22c55e;">${lm.net_pct != null ? `${fmtNum(lm.net_pct, 1)}%` : "-"}</div>
            <div class="kpi-sub">季 <span class="${nChg.cls}">${nChg.txt}</span></div>
          </div>
        </div>
      </div>` : `<div></div>`;

  box.innerHTML = `
    <div class="grid-2">
      <div>
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:8px;">
          <span style="font-weight:600;color:var(--muted);white-space:nowrap;">單季 EPS｜${escapeHtml(latest.quarter || latest.short_q || "-")}</span>
          <span style="font-size:0.72rem;color:#64748b;white-space:nowrap;flex-shrink:0;">點卡片看歷史</span>
        </div>
        <div class="kpi-grid">
          <div ${epsClick}>
            <div class="kpi-label" style="display:flex;justify-content:space-between;align-items:center;gap:6px;"><span style="white-space:nowrap;">單季 EPS</span>${KPI_HIST_BADGE}</div>
            <div class="kpi-value ${clsOf(curEps)}">${fmtNum(curEps, 2)} 元</div>
            ${kpiSubParts(`QoQ <span class="${qoq.cls}">${qoq.txt}</span>`, `YoY <span class="${yoy.cls}">${yoy.txt}</span>`)}
          </div>
          <div ${epsClick}>
            <div class="kpi-label" style="display:flex;justify-content:space-between;align-items:center;gap:6px;"><span style="white-space:nowrap;">近 4 季 EPS</span>${KPI_HIST_BADGE}</div>
            <div class="kpi-value ${ttm !== null ? clsOf(ttm) : "neutral"}">${ttm !== null ? `${fmtNum(ttm, 2)} 元` : "-"}</div>
            <div class="kpi-sub">共提供近 ${qs.length} 季單季明細</div>
          </div>
        </div>
      </div>
      ${marginsBlockHtml}
    </div>`;
}

async function loadStockFundHistory(code, forceRefresh = false) {
  const box = document.getElementById("stockFundCharts");
  if (!box) return;
  activeFundHistCode = code;
  const cacheKey = `stock_fund_hist_v6:${code}`;
  if (!forceRefresh) {
    const cached = readLocalCache(cacheKey);
    if (cached) {
      renderStockFundHistory(cached.data, true);
      if (cached.fresh) return;
    }
  }
  if (!box.innerHTML || forceRefresh || !readLocalCache(cacheKey)) {
    box.innerHTML = `<div class="card"><div class="loading">⏳ 載入近 12 個月營收與近 8 季 EPS 統計圖中...</div></div>`;
  }
  try {
    const res = await fetch(`/api/stock-fundamentals/${encodeURIComponent(code)}${forceRefresh ? "?refresh=true" : ""}`);
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "載入歷史營收與 EPS 失敗");
    const hasBoth = Array.isArray(data.revenues) && data.revenues.length > 0 && Array.isArray(data.quarters) && data.quarters.length > 0;
    writeLocalCache(cacheKey, data, Date.now() + (hasBoth ? 12 * 60 * 60 * 1000 : 2 * 60 * 1000));
    if (activeFundHistCode === code) {
      renderStockFundHistory(data, false);
    }
  } catch (err) {
    if (isNavAbortError(err)) return;
    box.innerHTML = `<div class="card"><div class="error-msg">${escapeHtml(err.message)}</div></div>`;
  }
}

let activeDivHistCode = "";

function renderStockDividends(data) {
  const box = document.getElementById("stockDivHistory");
  if (!box) return;
  const evs = Array.isArray(data?.events) ? data.events : [];
  if (!evs.length) {
    box.innerHTML = `<div class="card" style="margin:0;"><div class="card-header"><h3 class="card-title" style="margin:0;">💰 近 5 年配息填息</h3></div><div class="status-note">近 5 年查無現金除息紀錄。</div></div>`;
    return;
  }
  const statBadges = [
    data.fill_rate != null ? `<span class="badge">填息率 ${Math.round(data.fill_rate)}%</span>` : "",
    data.avg_fill_days != null ? `<span class="badge">平均 ${fmtNum(data.avg_fill_days, 1)} 日填息</span>` : "",
  ].filter(Boolean).join(" ");
  const rowsHtml = evs.map((e) => {
    const fillHtml = e.fill_days === 1
      ? `<span class="up"><strong>1 日秒填</strong></span>`
      : e.fill_days != null
        ? `<span class="up">${e.fill_days} 日</span>`
        : `<span style="color:var(--muted);">未填息</span>`;
    return `
      <tr>
        <td style="white-space:nowrap;">${escapeHtml(e.ex_date)}</td>
        <td class="num"><strong>${fmtNum(e.cash_div, 2)} 元</strong></td>
        <td class="num">${e.yield_pct != null ? `${fmtNum(e.yield_pct, 2)}%` : "-"}</td>
        <td class="num">${fillHtml}</td>
      </tr>`;
  }).join("");
  box.innerHTML = `
    <div class="card" style="margin:0;">
      <div class="card-header" style="flex-wrap:wrap;gap:6px;">
        <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
          <h3 class="card-title" style="margin:0;">💰 近 5 年配息填息</h3>
          ${statBadges}
        </div>
      </div>
      <div class="table-wrap expanded" style="max-height:none;">
        <table>
          <thead>
            <tr>
              <th>除息日</th>
              <th class="num">現金股利</th>
              <th class="num">單次殖利率</th>
              <th class="num">填息天數</th>
            </tr>
          </thead>
          <tbody>${rowsHtml}</tbody>
        </table>
      </div>
    </div>`;
}

async function loadStockDividends(code, market = "", forceRefresh = false) {
  const clean = String(code || "").trim().toUpperCase();
  if (!clean) return;
  activeDivHistCode = clean;
  const box = document.getElementById("stockDivHistory");
  if (!box) return;
  const cacheKey = `stock_div_v1:${clean}`;
  let shownStale = false;
  if (!forceRefresh) {
    const cached = readLocalCache(cacheKey);
    if (cached) {
      renderStockDividends(cached.data);
      if (cached.fresh) return;
      shownStale = true;
    }
  }
  if (!shownStale) {
    box.innerHTML = `<div class="card" style="margin:0;"><div class="loading">⏳ 載入近 5 年配息與填息紀錄中...</div></div>`;
  }
  const qs = new URLSearchParams();
  if (market) qs.set("market", market);
  if (forceRefresh) qs.set("refresh", "true");
  try {
    const res = await fetch(`/api/stock-dividends/${encodeURIComponent(clean)}${qs.toString() ? "?" + qs.toString() : ""}`);
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "載入股利紀錄失敗");
    writeLocalCache(cacheKey, data, Date.now() + 12 * 60 * 60 * 1000);
    if (activeDivHistCode === clean) renderStockDividends(data);
  } catch (err) {
    if (isNavAbortError(err)) return;
    if (!shownStale) {
      box.innerHTML = `<div class="card" style="margin:0;"><div class="status-note">暫無近 5 年配息紀錄。</div></div>`;
    }
  }
}

let currentStockSub = "intraday";
let currentStockMeta = { code: "", name: "", market: "", isEtf: false };

function buildStockSubTabsAndPanesHtml(code, name = "", market = "", chipsInitialHtml = "") {
  const isEtf = /^00/i.test(String(code || "").trim());
  if (isEtf && currentStockSub === "reports") currentStockSub = "holdings";
  if (!isEtf && currentStockSub === "holdings") currentStockSub = "reports";
  const active = currentStockSub || "intraday";
  const tabsHtml = isEtf
    ? `
      <div class="stock-sub-tabs" id="stockSubTabs">
        <button class="sub-card-btn ${active === "intraday" ? "active" : ""}" data-stock-sub="intraday" onclick="switchStockSubTab('intraday')"><span class="tab-ico">📉 </span>走勢五檔</button>
        <button class="sub-card-btn ${active === "kline" ? "active" : ""}" data-stock-sub="kline" onclick="switchStockSubTab('kline')"><span class="tab-ico">🕯️ </span>K線</button>
        <button class="sub-card-btn ${active === "chips" ? "active" : ""}" data-stock-sub="chips" onclick="switchStockSubTab('chips')"><span class="tab-ico">🏛️ </span>籌碼</button>
        <button class="sub-card-btn ${active === "brokers" ? "active" : ""}" data-stock-sub="brokers" onclick="switchStockSubTab('brokers')"><span class="tab-ico">🏦 </span>主力分點</button>
        <button class="sub-card-btn ${active === "fund" ? "active" : ""}" data-stock-sub="fund" onclick="switchStockSubTab('fund')"><span class="tab-ico">💰 </span>預估淨值</button>
        <button class="sub-card-btn ${active === "holdings" ? "active" : ""}" data-stock-sub="holdings" onclick="switchStockSubTab('holdings')"><span class="tab-ico">📋 </span>成分持股</button>
        <button class="sub-card-btn ${active === "news" ? "active" : ""}" data-stock-sub="news" onclick="switchStockSubTab('news')"><span class="tab-ico">📰 </span>新聞事件</button>
        <button class="sub-card-btn ${active === "ptt" ? "active" : ""}" data-stock-sub="ptt" onclick="switchStockSubTab('ptt')"><span class="tab-ico">💬 </span>PTT</button>
      </div>`
    : `
      <div class="stock-sub-tabs" id="stockSubTabs">
        <button class="sub-card-btn ${active === "intraday" ? "active" : ""}" data-stock-sub="intraday" onclick="switchStockSubTab('intraday')"><span class="tab-ico">📉 </span>走勢五檔</button>
        <button class="sub-card-btn ${active === "kline" ? "active" : ""}" data-stock-sub="kline" onclick="switchStockSubTab('kline')"><span class="tab-ico">🕯️ </span>K線</button>
        <button class="sub-card-btn ${active === "chips" ? "active" : ""}" data-stock-sub="chips" onclick="switchStockSubTab('chips')"><span class="tab-ico">🏛️ </span>籌碼</button>
        <button class="sub-card-btn ${active === "brokers" ? "active" : ""}" data-stock-sub="brokers" onclick="switchStockSubTab('brokers')"><span class="tab-ico">🏦 </span>主力分點</button>
        <button class="sub-card-btn ${active === "fund" ? "active" : ""}" data-stock-sub="fund" onclick="switchStockSubTab('fund')"><span class="tab-ico">📊 </span>基本面</button>
        <button class="sub-card-btn ${active === "reports" ? "active" : ""}" data-stock-sub="reports" onclick="switchStockSubTab('reports')"><span class="tab-ico">🎯 </span>目標價</button>
        <button class="sub-card-btn ${active === "news" ? "active" : ""}" data-stock-sub="news" onclick="switchStockSubTab('news')"><span class="tab-ico">📰 </span>新聞事件</button>
        <button class="sub-card-btn ${active === "ptt" ? "active" : ""}" data-stock-sub="ptt" onclick="switchStockSubTab('ptt')"><span class="tab-ico">💬 </span>PTT</button>
      </div>`;

  return `
    ${tabsHtml}
    <div style="min-height:60vh;">
    <div id="stockPaneIntraday" style="display:${active === "intraday" ? "block" : "none"};">
      ${buildIntradayShellHtml(code)}
    </div>
    <div id="stockPaneKline" style="display:${active === "kline" ? "block" : "none"};">
      ${buildKlineShellHtml(code, name, market)}
    </div>
    <div id="stockPaneChips" style="display:${active === "chips" ? "block" : "none"};">
      <div id="stockChipCards">${chipsInitialHtml}</div>
      <div id="stockExtraChips"></div>
    </div>
    <div id="stockPaneBrokers" style="display:${active === "brokers" ? "block" : "none"};">
      <div id="stockBrokerPanel"></div>
    </div>
    <div id="stockPaneFund" style="display:${active === "fund" ? "block" : "none"};">
      ${isEtf ? `<div id="stockEtfNavCard"><div class="status-note">載入 ETF 即時預估淨值中...</div></div>` : `<div id="stockExtraFund"></div><div id="stockFundCharts" style="margin-top:14px;"></div>`}
      <div id="stockDivHistory" style="margin-top:14px;"></div>
    </div>
    ${isEtf ? `
    <div id="stockPaneHoldings" style="display:${active === "holdings" ? "block" : "none"};">
      <div id="stockEtfHoldingsPanel"></div>
    </div>` : `
    <div id="stockPaneReports" style="display:${active === "reports" ? "block" : "none"};">
      <div id="stockReportsPanel"></div>
    </div>`}
    <div id="stockPaneNews" style="display:${active === "news" ? "block" : "none"};">
      <div id="stockExtraNews"></div>
      <div id="stockEventsPanel" style="margin-top:14px;"></div>
    </div>
    <div id="stockPanePtt" style="display:${active === "ptt" ? "block" : "none"};">
      <div id="stockPttPanel"></div>
    </div>
    </div>`;
}

function triggerActiveStockSubLoad() {
  const { code, name, market, isEtf } = currentStockMeta;
  if (!code) return;
  if (currentStockSub === "intraday") {
    if (activeIntradayCode !== code) {
      loadIntraday(code, market || activeKlineMarket, false);
    }
  } else if (currentStockSub === "kline") {
    if (activeKlineCode !== code) {
      loadKline(code, market || activeKlineMarket, false);
    } else {
      requestAnimationFrame(() => {
        const container = document.getElementById("klineChart");
        if (activeKlineChart && container && container.clientWidth > 0) {
          activeKlineChart.applyOptions({ width: container.clientWidth });
          applyKlineVisibleRange();
        }
      });
    }
  } else if (currentStockSub === "brokers") {
    const bBox = document.getElementById("stockBrokerPanel");
    if (!activeBrokerState.open || activeBrokerState.code !== code || (bBox && !bBox.innerHTML.trim())) {
      const period = activeBrokerState.code === code ? activeBrokerState.period : "1";
      activeBrokerState = { code, name, period, open: true };
      loadStockBrokers(code, period, false);
    }
  } else if (currentStockSub === "fund" && isEtf) {
    loadStockEtfNav(code, false);
    const dBox = document.getElementById("stockDivHistory");
    if (activeDivHistCode !== code || (dBox && !dBox.innerHTML.trim())) {
      loadStockDividends(code, market || activeKlineMarket, false);
    }
  } else if (currentStockSub === "fund" && !isEtf) {
    const fBox = document.getElementById("stockFundCharts");
    if (activeFundHistCode !== code || (fBox && !fBox.innerHTML.trim())) {
      loadStockFundHistory(code, false);
    }
    const dBox = document.getElementById("stockDivHistory");
    if (activeDivHistCode !== code || (dBox && !dBox.innerHTML.trim())) {
      loadStockDividends(code, market || activeKlineMarket, false);
    }
  } else if (currentStockSub === "reports" && !isEtf) {
    const rBox = document.getElementById("stockReportsPanel");
    if (!activeReportsState.open || activeReportsState.code !== code || (rBox && !rBox.innerHTML.trim())) {
      activeReportsState = { code, name, open: true };
      loadStockReports(code, name, false);
    }
  } else if (currentStockSub === "news") {
    const eBox = document.getElementById("stockEventsPanel");
    if (activeEventsCode !== code || (eBox && !eBox.innerHTML.trim())) {
      loadStockEvents(code, name, false);
    }
  } else if (currentStockSub === "ptt") {
    const pBox = document.getElementById("stockPttPanel");
    if (activeStockPttCode !== code || (pBox && !pBox.innerHTML.trim())) {
      loadStockPtt(code, name, false);
    }
  } else if (currentStockSub === "holdings" && isEtf) {
    const hBox = document.getElementById("stockEtfHoldingsPanel");
    if (!activeEtfHoldingsState.open || activeEtfHoldingsState.code !== code || (hBox && !hBox.innerHTML.trim())) {
      activeEtfHoldingsState = { code, name, open: true };
      loadStockEtfHoldings(code, false);
    }
  }
}

function switchStockSubTab(tab) {
  if (currentStockMeta.isEtf && tab === "reports") tab = "holdings";
  if (!currentStockMeta.isEtf && tab === "holdings") tab = "reports";
  currentStockSub = tab;
  document.querySelectorAll("#stockSubTabs .sub-card-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.stockSub === tab);
  });
  const map = {
    intraday: "stockPaneIntraday",
    kline: "stockPaneKline",
    chips: "stockPaneChips",
    brokers: "stockPaneBrokers",
    fund: "stockPaneFund",
    holdings: "stockPaneHoldings",
    reports: "stockPaneReports",
    news: "stockPaneNews",
    ptt: "stockPanePtt",
  };
  Object.entries(map).forEach(([k, id]) => {
    const el = document.getElementById(id);
    if (el) el.style.display = k === tab ? "block" : "none";
  });
  triggerActiveStockSubLoad();
}

function buildStockHeaderInnerHtml(data, fromCache = false) {
  const marketCls = data.market === "TWSE" ? "twse" : "tpex";
  return `
    <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;width:100%;">
      <span style="font-size:1.18rem;font-weight:800;white-space:nowrap;" data-lim-code="${data.code}">${data.code} ${data.name}</span>
      <span class="badge ${marketCls}" style="white-space:nowrap;flex-shrink:0;">${data.market_label}</span>
      ${buildStarButtonHtml(data.code)}
      ${fromCache ? `<span class="status-note" style="margin:0;white-space:nowrap;">（本機快取）</span>` : ""}
    </div>
    <div data-rt-code="${data.code}" data-rt-mode="pill" style="font-size:0.88rem;line-height:1.45;width:100%;"></div>`;
}

function renderStockChipsOnly(data, fromCache = false) {
  const box = document.getElementById("stockResult");
  const header = box.firstElementChild;
  const isEtf = /^00/i.test(String(data.code || "").trim());
  currentStockMeta = { code: data.code, name: data.name || "", market: data.market || "", isEtf };
  if (data.market) activeKlineMarket = data.market;
  if (header) {
    header.style.display = "flex";
    header.style.flexDirection = "column";
    header.style.alignItems = "flex-start";
    header.style.gap = "6px";
    header.innerHTML = buildStockHeaderInnerHtml(data, fromCache);
  }
  const chipContainer = document.getElementById("stockChipCards");
  if (chipContainer) chipContainer.innerHTML = buildStockChipsHtml(data);
  updateRealtimeSlots();
  loadRealtime(data.code);
  loadStockExtra(data.code, data.market, false);
  if (isEtf) loadStockEtfNav(data.code);
  triggerActiveStockSubLoad();
}

function renderStockResult(data, fromCache = false) {
  const box = document.getElementById("stockResult");
  const isEtf = /^00/i.test(String(data.code || "").trim());
  currentStockMeta = { code: data.code, name: data.name || "", market: data.market || "", isEtf };
  activeKlineMarket = data.market || "";
  activeKlineCode = "";
  activeIntradayCode = "";
  activeStockPttCode = "";
  activeBrokerState = { code: data.code, name: data.name || "", period: "1", open: false };
  activeEtfHoldingsState = { code: data.code, name: data.name || "", open: false };
  activeReportsState = { code: data.code, name: data.name || "", open: false };
  activeFundHistCode = "";
  activeDivHistCode = "";
  box.innerHTML = `
    <div style="display:flex;flex-direction:column;align-items:flex-start;gap:6px;margin-bottom:12px;">
      ${buildStockHeaderInnerHtml(data, fromCache)}
    </div>
    ${buildStockSubTabsAndPanesHtml(data.code, data.name, data.market, buildStockChipsHtml(data))}`;

  updateRealtimeSlots();
  loadRealtime(data.code);
  loadStockExtra(data.code, data.market, false);
  if (isEtf) loadStockEtfNav(data.code);
  triggerActiveStockSubLoad();
}

let currentKlineInterval = "1d";
let currentKlineRange = "1mo";
let activeKlineCode = "";
let activeKlineMarket = "";
let activeKlineBars = [];
let activeKlineChart = null;
let activeKlineResizeObserver = null;

function applyKlineVisibleRange() {
  if (!activeKlineChart || !activeKlineBars.length) return;
  const mode = KLINE_MODES[currentKlineInterval] || KLINE_MODES["1d"];
  const found = mode.ranges.find(([k]) => k === currentKlineRange) || mode.ranges[0];
  const want = found ? found[2] : 24;
  const total = activeKlineBars.length;
  if (total <= want) {
    activeKlineChart.timeScale().fitContent();
  } else {
    activeKlineChart.timeScale().setVisibleRange({
      from: activeKlineBars[total - want].time,
      to: activeKlineBars[total - 1].time,
    });
  }
}

function switchKlineRange(range) {
  currentKlineRange = range;
  document.querySelectorAll("#klineRangeTabs .tab").forEach((b) => {
    b.classList.toggle("active", b.dataset.range === range);
  });
  applyKlineVisibleRange();
}

function switchKlineInterval(iv) {
  const mode = KLINE_MODES[iv] || KLINE_MODES["1d"];
  currentKlineInterval = KLINE_MODES[iv] ? iv : "1d";
  currentKlineRange = mode.defaultRange;
  document.querySelectorAll("#klineIntervalTabs .tab").forEach((b) => {
    b.classList.toggle("active", b.dataset.iv === currentKlineInterval);
  });
  const mb = document.getElementById("klineMaBadges");
  if (mb) mb.innerHTML = buildKlineMaBadgesHtml(currentKlineInterval);
  const rt = document.getElementById("klineRangeTabs");
  if (rt) rt.innerHTML = buildKlineRangeTabsHtml(currentKlineInterval, currentKlineRange);
  if (activeKlineCode) {
    loadKline(activeKlineCode, activeKlineMarket, false);
  }
}

const TAB_SHORT_LABELS = {
  tabHome: "首頁",
  tabFutures: "期貨",
  tabInsti: "法人",
  tabMargin: "融資",
  tabWatchlist: "自選",
  tabActiveEtf: "主動ETF",
  tabHeatmap: "熱力圖",
  tabPtt: "股板閒聊",
  tabExdiv: "行事曆",
  tabEtfReview: "換股",
  tabMacro: "總經",
  tabScreens: "選股",
  tabAlerts: "處置",
};
let stockReturnContext = { tabId: "", scrollY: 0, code: "" };

function renderStockBackControls() {
  const box = document.getElementById("stockBackControls");
  if (!box) return;
  const fromTab = stockReturnContext.tabId;
  if (!fromTab || fromTab === "tabStock" || !TAB_SHORT_LABELS[fromTab]) {
    box.style.display = "none";
    box.innerHTML = "";
    return;
  }
  const lbl = TAB_SHORT_LABELS[fromTab];
  let navBtns = "";
  if (fromTab === "tabWatchlist") {
    const wl = getWatchlist();
    const curCode = (stockReturnContext.code || activeKlineCode || "").toUpperCase();
    const idx = wl.indexOf(curCode);
    if (wl.length >= 2 && idx >= 0) {
      navBtns = `
        <button class="secondary" style="padding:5px 9px;font-size:0.8rem;" onclick="stepWatchlistStock(-1)" title="上一檔自選股">‹ 上一檔</button>
        <button class="secondary" style="padding:5px 9px;font-size:0.8rem;" onclick="stepWatchlistStock(1)" title="下一檔自選股">下一檔 ›</button>`;
    }
  }
  box.style.display = "flex";
  box.innerHTML = `
    <button style="background:rgba(56,189,248,0.18);color:#e0f2fe;border:1px solid #38bdf8;padding:5px 10px;font-size:0.8rem;" onclick="returnFromStockTab()">← 返回${lbl}</button>
    ${navBtns}`;
}

function returnFromStockTab() {
  const { tabId, scrollY } = stockReturnContext;
  if (!tabId) return;
  stockReturnContext = { tabId: "", scrollY: 0, code: "" };
  renderStockBackControls();
  switchMainTab(tabId, false);
  requestAnimationFrame(() => {
    window.scrollTo({ top: scrollY || 0, behavior: "instant" });
  });
}

function stepWatchlistStock(delta) {
  const wl = getWatchlist();
  if (wl.length < 2) return;
  const curCode = (stockReturnContext.code || activeKlineCode || "").toUpperCase();
  const idx = wl.indexOf(curCode);
  if (idx < 0) return;
  const nextCode = wl[(idx + delta + wl.length) % wl.length];
  stockReturnContext.code = nextCode;
  renderStockBackControls();
  searchStock(nextCode, false);
}

function selectStockFromRanking(code, name = "", market = "") {
  if (currentMainTab && currentMainTab !== "tabStock") {
    currentStockSub = "intraday";
    stockReturnContext = {
      tabId: currentMainTab,
      scrollY: window.scrollY || 0,
      code: String(code || "").toUpperCase(),
    };
  } else if (stockReturnContext.tabId) {
    stockReturnContext.code = String(code || "").toUpperCase();
  }
  switchMainTab("tabStock", false, true);
  renderStockBackControls();
  const sec = document.getElementById("stockSection");
  if (sec) sec.scrollIntoView({ behavior: "smooth", block: "start" });
  searchStock(code, false, market, name);
}

let activeStockPttCode = "";

function renderStockPttPanel(data) {
  const box = document.getElementById("stockPttPanel");
  if (!box) return;
  const posts = Array.isArray(data?.posts) ? data.posts : [];
  const searchUrl = data?.search_url || "https://www.ptt.cc/bbs/Stock/index.html";
  const safeName = String(data?.name || "").replace(/'/g, "");
  const pushBadge = (p) => {
    const s = String(p || "").trim();
    if (!s) return `<span style="display:inline-block;min-width:28px;text-align:center;font-size:0.74rem;padding:2px 5px;border-radius:4px;background:rgba(148,163,184,0.12);color:var(--muted);font-weight:700;">0</span>`;
    if (s === "爆") return `<span style="display:inline-block;min-width:28px;text-align:center;font-size:0.74rem;padding:2px 5px;border-radius:4px;background:rgba(239,68,68,0.22);color:#fca5a5;font-weight:800;">爆</span>`;
    if (s.startsWith("X")) return `<span style="display:inline-block;min-width:28px;text-align:center;font-size:0.74rem;padding:2px 5px;border-radius:4px;background:rgba(16,185,129,0.2);color:#6ee7b7;font-weight:700;">${escapeHtml(s)}</span>`;
    const n = Number(s);
    if (n >= 10) return `<span style="display:inline-block;min-width:28px;text-align:center;font-size:0.74rem;padding:2px 5px;border-radius:4px;background:rgba(245,158,11,0.2);color:#fde68a;font-weight:700;">${escapeHtml(s)}</span>`;
    return `<span style="display:inline-block;min-width:28px;text-align:center;font-size:0.74rem;padding:2px 5px;border-radius:4px;background:rgba(148,163,184,0.14);color:#cbd5e1;font-weight:700;">${escapeHtml(s)}</span>`;
  };
  const rowsHtml = posts.length
    ? posts.map((p) => `
        <a href="${escapeHtml(p.url)}" target="_blank" rel="noopener noreferrer"
           style="display:flex;align-items:center;gap:10px;padding:10px 8px;border-bottom:1px solid var(--border);text-decoration:none;color:var(--text);">
          <div style="flex-shrink:0;">${pushBadge(p.push)}</div>
          <div style="min-width:0;flex:1;">
            <div style="font-size:0.9rem;font-weight:600;line-height:1.4;word-break:break-word;">${escapeHtml(p.title)}</div>
            <div style="font-size:0.74rem;color:var(--muted);margin-top:3px;font-variant-numeric:tabular-nums;">${escapeHtml(p.date)}${p.author ? ` · ${escapeHtml(p.author)}` : ""}</div>
          </div>
          <span style="color:var(--muted);font-size:0.8rem;flex-shrink:0;">↗</span>
        </a>`).join("")
    : `<div class="status-note" style="padding:18px 6px;text-align:center;">近 3 個月 PTT 股版查無「${escapeHtml(data?.name || data?.code || "")}」的非新聞討論文章。</div>`;

  box.innerHTML = `
    <div class="card">
      <div class="card-header">
        <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
          <h3 class="card-title">💬 PTT 股版個股討論</h3>
          <span class="badge">近 3 個月・不含新聞</span>
        </div>
        <div style="display:flex;align-items:center;gap:6px;flex-shrink:0;">
          <a class="btn-expand" href="${escapeHtml(searchUrl)}" target="_blank" rel="noopener noreferrer" style="text-decoration:none;white-space:nowrap;border-radius:7px;">PTT 搜尋 ↗</a>
          <button class="btn-expand" style="white-space:nowrap;border-radius:7px;" onclick="loadStockPtt('${escapeHtml(data?.code || "")}','${safeName}',true)">↻ 更新</button>
        </div>
      </div>
      <div>${rowsHtml}</div>
    </div>`;
}

async function loadStockPtt(code, name = "", forceRefresh = false) {
  const clean = String(code || "").trim().toUpperCase();
  if (!clean) return;
  activeStockPttCode = clean;
  const box = document.getElementById("stockPttPanel");
  if (!box) return;
  const cacheKey = `stock_ptt_v2:${clean}`;
  let shownStale = false;
  if (!forceRefresh) {
    const cached = readLocalCache(cacheKey);
    if (cached) {
      renderStockPttPanel(cached.data);
      if (cached.fresh) return;
      shownStale = true;
    }
  }
  if (!shownStale) {
    box.innerHTML = `<div class="card"><div class="loading">⏳ 搜尋 PTT 股版近 3 個月討論文章中...</div></div>`;
  }
  const qs = new URLSearchParams();
  if (name) qs.set("name", name);
  if (forceRefresh) qs.set("refresh", "true");
  try {
    const res = await fetch(`/api/stock-ptt/${encodeURIComponent(clean)}${qs.toString() ? "?" + qs.toString() : ""}`);
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "讀取 PTT 討論失敗");
    writeLocalCache(cacheKey, data, Date.now() + 10 * 60 * 1000);
    if (activeStockPttCode === clean) renderStockPttPanel(data);
  } catch (err) {
    if (isNavAbortError(err)) return;
    if (!shownStale) {
      box.innerHTML = `<div class="card"><div class="error-msg">${escapeHtml(err.message)}</div></div>`;
    }
  }
}

let activeIntradayCode = "";

