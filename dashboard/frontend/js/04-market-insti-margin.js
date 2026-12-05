async function loadMarket(forceRefresh = false) {
  showError("");
  const cacheKey = `market_v4:${currentQueryDate || "latest"}`;
  let shownStale = false;
  if (!forceRefresh) {
    const cached = readLocalCache(cacheKey);
    if (cached) {
      marketData = cached.data;
      renderMarketGrouped(true);
      if (cached.fresh) return;
      shownStale = true;
    }
  }

  const params = new URLSearchParams();
  if (currentQueryDate) params.set("date", currentQueryDate);
  if (forceRefresh) params.set("refresh", "true");
  const qs = params.toString() ? `?${params.toString()}` : "";

  if (!shownStale) {
    document.getElementById("instiOverview").innerHTML = `
      <div class="card"><div class="loading">載入上市三大法人資料中...</div></div>
      <div class="card"><div class="loading">載入上櫃三大法人資料中...</div></div>`;
    document.getElementById("marginOverview").innerHTML = `
      <div class="card"><div class="loading">載入上市信用交易資料中...</div></div>
      <div class="card"><div class="loading">載入上櫃信用交易資料中...</div></div>`;
  }
  try {
    const res = await fetch(`/api/market${qs}`);
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "載入大盤資料失敗");
    marketData = data;
    const mInstiDate = data.twse?.insti?.date || data.tpex?.insti?.date || "";
    const mMarginDate = data.twse?.margin?.date || data.tpex?.margin?.date || "";
    // Empty or backup-based institutional data: re-check in 2 minutes instead of the normal long expiry
    const instiWeak = ["twse", "tpex"].some((k) => !data[k]?.insti?.available || data[k]?.insti?.from_archive);
    const expireAt = (!currentQueryDate && instiWeak) ? Date.now() + 2 * 60 * 1000
      : getSmartExpireAt(currentQueryDate, mInstiDate, mMarginDate);
    writeLocalCache(cacheKey, data, expireAt);
    renderMarketGrouped(false);
  } catch (err) {
    if (!shownStale) showError(err.message);
  }
}

let mktInstiHistState = { market: "twse", who: "foreign", days: 20, data: {} };
const MKT_INSTI_LABELS = {
  foreign: "外資及陸資",
  trust: "投信",
  dealer_self: "自營商(自行)",
  dealer_hedge: "自營商(避險)",
  total: "三大法人合計",
};

function closeMktInstiHistModal() {
  const m = document.getElementById("mktInstiHistModal");
  if (m) m.classList.remove("open");
}

function switchMktInstiHistWho(who) {
  mktInstiHistState.who = MKT_INSTI_LABELS[who] ? who : "foreign";
  renderMktInstiHistModal();
}

function switchMktInstiHistRange(days) {
  mktInstiHistState.days = days;
  renderMktInstiHistModal();
}

async function openMktInstiHistModal(market = "twse", who = "foreign") {
  const m = document.getElementById("mktInstiHistModal");
  if (!m) return;
  const mkt = market === "tpex" ? "tpex" : "twse";
  mktInstiHistState.market = mkt;
  mktInstiHistState.who = MKT_INSTI_LABELS[who] ? who : "foreign";
  document.getElementById("mktInstiHistTitle").textContent = mkt === "tpex" ? "上櫃三大法人" : "上市三大法人";
  m.classList.add("open");

  if (mktInstiHistState.data[mkt]) {
    renderMktInstiHistModal();
    return;
  }
  const cacheKey = `mkt_insti_hist_v2:${mkt}`;
  const cached = readLocalCache(cacheKey);
  if (cached && cached.data) {
    mktInstiHistState.data[mkt] = cached.data;
    renderMktInstiHistModal();
    if (cached.fresh) return;
  } else {
    document.getElementById("mktInstiHistStats").innerHTML = "";
    document.getElementById("mktInstiHistHover").textContent = "";
    document.getElementById("mktInstiHistChart").innerHTML = `<div class="loading" style="text-align:center;padding:28px 0;">⏳ 載入近 60 日大盤三大法人資料中...</div>`;
  }
  try {
    const res = await fetch(`/api/market-insti-history?market=${mkt}&days=60`);
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "載入大盤法人歷史失敗");
    writeLocalCache(cacheKey, data, Date.now() + 30 * 60 * 1000);
    mktInstiHistState.data[mkt] = data;
    if (mktInstiHistState.market === mkt) renderMktInstiHistModal();
  } catch (err) {
    if (mktInstiHistState.market === mkt && !mktInstiHistState.data[mkt]) {
      document.getElementById("mktInstiHistChart").innerHTML = `<div class="error-msg">${escapeHtml(err.message)}</div>`;
    }
  }
}

function renderMktInstiHistModal() {
  const { market, who, days } = mktInstiHistState;
  const data = mktInstiHistState.data[market];
  document.getElementById("mktInstiHistTitle").textContent = market === "tpex" ? "上櫃三大法人" : "上市三大法人";
  document.querySelectorAll("#mktInstiHistWhoTabs .tab").forEach((b) => b.classList.toggle("active", b.dataset.who === who));
  document.querySelectorAll("#mktInstiHistRangeTabs .tab").forEach((b) => b.classList.toggle("active", Number(b.dataset.days) === days));

  const statsEl = document.getElementById("mktInstiHistStats");
  const hoverEl = document.getElementById("mktInstiHistHover");
  const chartEl = document.getElementById("mktInstiHistChart");
  const allDays = (data && Array.isArray(data.days)) ? data.days : [];
  if (!allDays.length) {
    statsEl.innerHTML = "";
    hoverEl.textContent = "";
    chartEl.innerHTML = `<div class="status-note" style="text-align:center;padding:24px 0;">尚無大盤三大法人歷史紀錄。</div>`;
    return;
  }

  const rows = allDays.slice(-days);
  const vals = rows.map((r) => Number(r[who] || 0));
  const sumVal = vals.reduce((a, b) => a + b, 0);
  const buyDays = vals.filter((v) => v > 0).length;
  const sellDays = vals.filter((v) => v < 0).length;
  let streak = 0, streakSign = 0;
  for (let i = vals.length - 1; i >= 0; i--) {
    const s = vals[i] > 0 ? 1 : vals[i] < 0 ? -1 : 0;
    if (!streakSign) {
      if (!s) break;
      streakSign = s;
      streak = 1;
    } else if (s === streakSign) {
      streak += 1;
    } else {
      break;
    }
  }
  const streakTxt = streak ? `${streakSign > 0 ? "連買" : "連賣"} ${streak} 日` : "無連續";
  const streakCls = streakSign > 0 ? "up" : streakSign < 0 ? "down" : "neutral";
  const statBox = (lbl, val, cls = "") => `
    <div style="background:rgba(15,23,42,0.7);border:1px solid var(--border);border-radius:7px;padding:6px 8px;">
      <div style="color:var(--muted);font-size:0.7rem;">${lbl}</div>
      <div class="${cls}" style="font-weight:700;font-size:0.86rem;margin-top:2px;font-variant-numeric:tabular-nums;">${val}</div>
    </div>`;
  statsEl.innerHTML =
    statBox(`近 ${rows.length} 日累計`, `${fmtSigned(sumVal, 1, " 億")}`, clsOf(sumVal)) +
    statBox("目前連續", streakTxt, streakCls) +
    statBox("買超 / 賣超", `<span class="up">${buyDays}</span> / <span class="down">${sellDays}</span> 日`);

  const hintTxt = `💡 在柱狀圖上移動滑鼠或手指滑動，可查看各日買賣超（單位：億元）`;
  hoverEl.innerHTML = hintTxt;

  const W = 540, H = 230, padL = 8, padR = 54, padT = 18, padB = 26;
  const plotW = W - padL - padR, plotH = H - padT - padB;
  const maxPos = Math.max(...vals, 0);
  const minNeg = Math.min(...vals, 0);
  const span = Math.max(maxPos - minNeg, 1);
  const zeroY = padT + (maxPos / span) * plotH;
  const step = plotW / rows.length;
  const barW = Math.max(3, Math.min(20, step * 0.72));

  const yTicks = [maxPos, 0, minNeg].filter((v, idx) => idx === 1 || v !== 0).map((v) => {
    const y = padT + ((maxPos - v) / span) * plotH;
    const lbl = v === 0 ? "0" : fmtSigned(v, 0);
    return `
      <line x1="${padL}" y1="${y.toFixed(1)}" x2="${padL + plotW}" y2="${y.toFixed(1)}" stroke="${v === 0 ? "#64748b" : "#334155"}" stroke-width="${v === 0 ? 1.1 : 0.7}" ${v === 0 ? "" : 'stroke-dasharray="3,3"'} opacity="${v === 0 ? 0.9 : 0.55}" />
      <text x="${(padL + plotW + 5).toFixed(1)}" y="${(y + 3.5).toFixed(1)}" fill="#94a3b8" font-size="10" font-family="ui-monospace,Consolas,monospace">${lbl}</text>`;
  }).join("");

  const barsSvg = rows.map((r, i) => {
    const v = vals[i];
    const rawH = (Math.abs(v) / span) * plotH;
    const h = v === 0 ? 1 : Math.max(2, rawH);
    const x = padL + i * step + (step - barW) / 2;
    const y = v >= 0 ? zeroY - h : zeroY;
    const fill = v > 0 ? "rgba(239,68,68,0.88)" : v < 0 ? "rgba(16,185,129,0.86)" : "#475569";
    return `<rect x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${barW.toFixed(1)}" height="${h.toFixed(1)}" rx="1.5" fill="${fill}" />`;
  }).join("");

  const xSpots = rows.length === 1
    ? [{ i: 0, anchor: "middle" }]
    : [{ i: 0, anchor: "start" }, { i: Math.floor((rows.length - 1) / 2), anchor: "middle" }, { i: rows.length - 1, anchor: "end" }];
  const xTicks = xSpots.map((s) => {
    const dt = String(rows[s.i]?.date || "").slice(5).replace("-", "/");
    const cx = padL + s.i * step + step / 2;
    return dt ? `<text x="${cx.toFixed(1)}" y="${(H - 6).toFixed(1)}" text-anchor="${s.anchor}" fill="#94a3b8" font-size="10" font-family="ui-monospace,Consolas,monospace">${escapeHtml(dt)}</text>` : "";
  }).join("");

  const mktIdxSvg = buildHistCloseOverlaySvg(rows, padL, padT, plotH, step, document.getElementById("chkMktInstiIdx")?.checked !== false);
  const idxName = market === "tpex" ? "櫃買" : "加權";
  const idxDec = market === "tpex" ? 2 : 0;
  chartEl.innerHTML = `
    <svg id="mktInstiHistSvg" viewBox="0 0 ${W} ${H}" style="width:100%;height:auto;display:block;background:rgba(15,23,42,0.55);border:1px solid var(--border);border-radius:10px;">
      ${yTicks}${xTicks}${barsSvg}${mktIdxSvg}
      <line id="mktInstiHistCross" x1="0" y1="${padT}" x2="0" y2="${padT + plotH}" stroke="#38bdf8" stroke-width="1" stroke-dasharray="3,2" style="display:none;" />
    </svg>`;
  const svg = document.getElementById("mktInstiHistSvg");
  const cross = document.getElementById("mktInstiHistCross");
  const updateHover = (clientX) => {
    const rect = svg.getBoundingClientRect();
    const relX = ((clientX - rect.left) / rect.width) * W;
    const idx = Math.max(0, Math.min(rows.length - 1, Math.floor((relX - padL) / step)));
    const r = rows[idx];
    const v = vals[idx];
    const cx = padL + idx * step + step / 2;
    cross.setAttribute("x1", cx.toFixed(1));
    cross.setAttribute("x2", cx.toFixed(1));
    cross.style.display = "block";
    const idxTxt = r.close > 0 ? ` ｜ ${idxName} <strong style="color:#fbbf24;">${fmtNum(r.close, idxDec)}</strong>` : "";
    hoverEl.innerHTML = `<span style="color:#7dd3fc;font-weight:700;">${escapeHtml(r.date)}</span> ｜ ${MKT_INSTI_LABELS[who]}：<strong class="${clsOf(v)}">${fmtSigned(v, 2, " 億")}</strong>${idxTxt}`;
  };
  svg.addEventListener("pointermove", (e) => updateHover(e.clientX));
  svg.addEventListener("pointerdown", (e) => updateHover(e.clientX));
  svg.addEventListener("pointerleave", () => { cross.style.display = "none"; hoverEl.innerHTML = hintTxt; });
}

function buildInstiCard(key, label, badgeCls) {
  const insti = marketData[key]?.insti;
  const instiDate = insti?.date || "-";
  if (!insti || !insti.available) {
    return `<div class="card"><div class="card-header"><div style="display:flex;align-items:center;gap:6px;"><h3 class="card-title">三大法人買賣超</h3><span class="badge ${badgeCls}">${label}</span></div></div><div class="status-note">該日期尚無三大法人資料（可能為休市日或尚未公布）。</div></div>`;
  }
  const f = toYi(insti.foreign.net);
  const t = toYi(insti.trust.net);
  const dsObj = insti.dealer_self || { buy: 0, sell: 0, net: 0 };
  const dhObj = insti.dealer_hedge || { buy: 0, sell: 0, net: 0 };
  const ds = toYi(dsObj.net);
  const dh = toYi(dhObj.net);
  const dl = toYi(insti.dealer.net);
  const tot = toYi(insti.total.net);
  const maxAbs = Math.max(Math.abs(f), Math.abs(t), Math.abs(ds), Math.abs(dh), 1);
  const rp = insti.ratio_pct || null;
  const turnYi = insti.turnover ? toYi(insti.turnover) : 0;
  const ratioTag = (k) => (rp && rp[k] !== undefined ? `｜占比 <strong>${fmtNum(rp[k], 1)}%</strong>` : "");

  const barRow = (name, val) => {
    const pct = Math.min(100, Math.round((Math.abs(val) / maxAbs) * 100));
    const c = clsOf(val);
    return `
      <div class="bar-row">
        <span>${name}</span>
        <div class="bar-track"><div class="bar-fill ${c}" style="width:${pct}%"></div></div>
        <span class="${c}" style="text-align:right;font-weight:600;">${fmtSigned(val, 2, " 億")}</span>
      </div>`;
  };

  const mktClick = (who) => `class="kpi kpi-clickable" onclick="openMktInstiHistModal('${key}','${who}')" title="點擊查看近 60 日大盤買賣超柱狀圖"`;

  return `
    <div class="card">
      <div class="card-header">
        <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
          <h3 class="card-title">三大法人買賣超</h3>
          <span class="badge ${badgeCls}">${label}</span>
        </div>
        <span class="badge">${instiDate}</span>
      </div>
      <div class="kpi-grid">
        <div ${mktClick("foreign")}>
          <div class="kpi-label" style="display:flex;justify-content:space-between;align-items:center;gap:6px;"><span>外資及陸資</span>${KPI_HIST_BADGE}</div>
          <div class="kpi-value ${clsOf(f)}">${fmtSigned(f, 2, " 億")}</div>
          <div class="kpi-sub">買 ${fmtNum(toYi(insti.foreign.buy), 1)} 億<br>賣 ${fmtNum(toYi(insti.foreign.sell), 1)} 億</div>
        </div>
        <div ${mktClick("trust")}>
          <div class="kpi-label" style="display:flex;justify-content:space-between;align-items:center;gap:6px;"><span>投信</span>${KPI_HIST_BADGE}</div>
          <div class="kpi-value ${clsOf(t)}">${fmtSigned(t, 2, " 億")}</div>
          <div class="kpi-sub">買 ${fmtNum(toYi(insti.trust.buy), 1)} 億<br>賣 ${fmtNum(toYi(insti.trust.sell), 1)} 億</div>
        </div>
        <div ${mktClick("dealer_self")}>
          <div class="kpi-label" style="display:flex;justify-content:space-between;align-items:center;gap:6px;"><span style="white-space:nowrap;">自營商（自行）</span>${KPI_HIST_BADGE}</div>
          <div class="kpi-value ${clsOf(ds)}">${fmtSigned(ds, 2, " 億")}</div>
          <div class="kpi-sub">買 ${fmtNum(toYi(dsObj.buy), 1)} 億<br>賣 ${fmtNum(toYi(dsObj.sell), 1)} 億</div>
        </div>
        <div ${mktClick("dealer_hedge")}>
          <div class="kpi-label" style="display:flex;justify-content:space-between;align-items:center;gap:6px;"><span>自營商（避險）</span>${KPI_HIST_BADGE}</div>
          <div class="kpi-value ${clsOf(dh)}">${fmtSigned(dh, 2, " 億")}</div>
          <div class="kpi-sub">買 ${fmtNum(toYi(dhObj.buy), 1)} 億<br>賣 ${fmtNum(toYi(dhObj.sell), 1)} 億</div>
        </div>
        <div ${mktClick("total")} style="grid-column:1 / -1;">
          <div class="kpi-label" style="display:flex;justify-content:space-between;align-items:center;gap:6px;"><span>三大法人合計${rp?.total !== undefined ? `（占比 ${fmtNum(rp.total, 1)}%）` : ""}</span>${KPI_HIST_BADGE}</div>
          <div class="kpi-value ${clsOf(tot)}">${fmtSigned(tot, 2, " 億")}</div>
          <div class="kpi-sub kpi-sub-row" style="column-gap:8px;">
            <span>買 ${fmtNum(toYi(insti.total.buy), 1)} 億</span>
            <span style="color:#475569;">｜</span>
            <span>賣 ${fmtNum(toYi(insti.total.sell), 1)} 億</span>
            ${turnYi ? `<span style="color:#475569;">｜</span><span>總成交 ${fmtNum(turnYi, 0)} 億</span>` : ""}
          </div>
        </div>
      </div>
      <div class="bar-list">
        ${barRow("外資及陸資", f)}
        ${barRow("投信", t)}
        ${barRow("自營(自行)", ds)}
        ${barRow("自營(避險)", dh)}
      </div>
    </div>`;
}

let mktMarginHistState = { market: "twse", days: 20, data: {} };

function closeMktMarginHistModal() {
  const m = document.getElementById("mktMarginHistModal");
  if (m) m.classList.remove("open");
}

function switchMktMarginHistRange(days) {
  mktMarginHistState.days = days;
  renderMktMarginHistModal();
}

async function openMktMarginHistModal(market = "twse") {
  const m = document.getElementById("mktMarginHistModal");
  if (!m) return;
  const mkt = market === "tpex" ? "tpex" : "twse";
  mktMarginHistState.market = mkt;
  document.getElementById("mktMarginHistTitle").textContent = mkt === "tpex" ? "上櫃融資金額增減" : "上市融資金額增減";
  m.classList.add("open");

  if (mktMarginHistState.data[mkt]) {
    renderMktMarginHistModal();
    return;
  }
  const cacheKey = `mkt_margin_hist_v2:${mkt}`;
  const cached = readLocalCache(cacheKey);
  if (cached && cached.data) {
    mktMarginHistState.data[mkt] = cached.data;
    renderMktMarginHistModal();
    if (cached.fresh) return;
  } else {
    document.getElementById("mktMarginHistStats").innerHTML = "";
    document.getElementById("mktMarginHistHover").textContent = "";
    document.getElementById("mktMarginHistChart").innerHTML = `<div class="loading" style="text-align:center;padding:28px 0;">⏳ 載入近 60 日融資金額歷史中...</div>`;
  }
  try {
    const res = await fetch(`/api/market-margin-history?market=${mkt}&days=60`);
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "載入融資金額歷史失敗");
    writeLocalCache(cacheKey, data, Date.now() + 30 * 60 * 1000);
    mktMarginHistState.data[mkt] = data;
    if (mktMarginHistState.market === mkt) renderMktMarginHistModal();
  } catch (err) {
    if (mktMarginHistState.market === mkt && !mktMarginHistState.data[mkt]) {
      document.getElementById("mktMarginHistChart").innerHTML = `<div class="error-msg">${escapeHtml(err.message)}</div>`;
    }
  }
}

function renderMktMarginHistModal() {
  const { market, days } = mktMarginHistState;
  const data = mktMarginHistState.data[market];
  document.getElementById("mktMarginHistTitle").textContent = market === "tpex" ? "上櫃融資金額增減" : "上市融資金額增減";
  document.querySelectorAll("#mktMarginHistRangeTabs .tab").forEach((b) => b.classList.toggle("active", Number(b.dataset.days) === days));

  const statsEl = document.getElementById("mktMarginHistStats");
  const hoverEl = document.getElementById("mktMarginHistHover");
  const chartEl = document.getElementById("mktMarginHistChart");
  const allDays = (data && Array.isArray(data.days)) ? data.days : [];
  if (!allDays.length) {
    statsEl.innerHTML = "";
    hoverEl.textContent = "";
    chartEl.innerHTML = `<div class="status-note" style="text-align:center;padding:24px 0;">尚無融資金額歷史紀錄。</div>`;
    return;
  }

  const rows = allDays.slice(-days);
  const vals = rows.map((r) => Number(r.change || 0));
  const sumVal = vals.reduce((a, b) => a + b, 0);
  const latestBal = Number(rows[rows.length - 1]?.balance || 0);
  let streak = 0, streakSign = 0;
  for (let i = vals.length - 1; i >= 0; i--) {
    const s = vals[i] > 0 ? 1 : vals[i] < 0 ? -1 : 0;
    if (!streakSign) {
      if (!s) break;
      streakSign = s;
      streak = 1;
    } else if (s === streakSign) {
      streak += 1;
    } else {
      break;
    }
  }
  const streakTxt = streak ? `${streakSign > 0 ? "連增" : "連減"} ${streak} 日` : "無連續";
  const streakCls = streakSign > 0 ? "up" : streakSign < 0 ? "down" : "neutral";
  const statBox = (lbl, val, cls = "") => `
    <div style="background:rgba(15,23,42,0.7);border:1px solid var(--border);border-radius:7px;padding:6px 8px;">
      <div style="color:var(--muted);font-size:0.7rem;">${lbl}</div>
      <div class="${cls}" style="font-weight:700;font-size:0.86rem;margin-top:2px;font-variant-numeric:tabular-nums;">${val}</div>
    </div>`;
  statsEl.innerHTML =
    statBox(`近 ${rows.length} 日增減`, `${fmtSigned(sumVal, 1, " 億")}`, clsOf(sumVal)) +
    statBox("目前連續", streakTxt, streakCls) +
    statBox("最新餘額", `${fmtNum(latestBal, 1)} 億`, "neutral");

  const hintTxt = `💡 在柱狀圖上移動滑鼠或手指滑動，可查看各日融資金額增減與餘額（億元）`;
  hoverEl.innerHTML = hintTxt;

  const W = 540, H = 230, padL = 8, padR = 54, padT = 18, padB = 26;
  const plotW = W - padL - padR, plotH = H - padT - padB;
  const maxPos = Math.max(...vals, 0);
  const minNeg = Math.min(...vals, 0);
  const span = Math.max(maxPos - minNeg, 1);
  const zeroY = padT + (maxPos / span) * plotH;
  const step = plotW / rows.length;
  const barW = Math.max(3, Math.min(20, step * 0.72));

  const yTicks = [maxPos, 0, minNeg].filter((v, idx) => idx === 1 || v !== 0).map((v) => {
    const y = padT + ((maxPos - v) / span) * plotH;
    const lbl = v === 0 ? "0" : fmtSigned(v, 0);
    return `
      <line x1="${padL}" y1="${y.toFixed(1)}" x2="${padL + plotW}" y2="${y.toFixed(1)}" stroke="${v === 0 ? "#64748b" : "#334155"}" stroke-width="${v === 0 ? 1.1 : 0.7}" ${v === 0 ? "" : 'stroke-dasharray="3,3"'} opacity="${v === 0 ? 0.9 : 0.55}" />
      <text x="${(padL + plotW + 5).toFixed(1)}" y="${(y + 3.5).toFixed(1)}" fill="#94a3b8" font-size="10" font-family="ui-monospace,Consolas,monospace">${lbl}</text>`;
  }).join("");

  const barsSvg = rows.map((r, i) => {
    const v = vals[i];
    const rawH = (Math.abs(v) / span) * plotH;
    const h = v === 0 ? 1 : Math.max(2, rawH);
    const x = padL + i * step + (step - barW) / 2;
    const y = v >= 0 ? zeroY - h : zeroY;
    const fill = v > 0 ? "rgba(239,68,68,0.88)" : v < 0 ? "rgba(16,185,129,0.86)" : "#475569";
    return `<rect x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${barW.toFixed(1)}" height="${h.toFixed(1)}" rx="1.5" fill="${fill}" />`;
  }).join("");

  const xSpots = rows.length === 1
    ? [{ i: 0, anchor: "middle" }]
    : [{ i: 0, anchor: "start" }, { i: Math.floor((rows.length - 1) / 2), anchor: "middle" }, { i: rows.length - 1, anchor: "end" }];
  const xTicks = xSpots.map((s) => {
    const dt = String(rows[s.i]?.date || "").slice(5).replace("-", "/");
    const cx = padL + s.i * step + step / 2;
    return dt ? `<text x="${cx.toFixed(1)}" y="${(H - 6).toFixed(1)}" text-anchor="${s.anchor}" fill="#94a3b8" font-size="10" font-family="ui-monospace,Consolas,monospace">${escapeHtml(dt)}</text>` : "";
  }).join("");

  const mrgIdxSvg = buildHistCloseOverlaySvg(rows, padL, padT, plotH, step, document.getElementById("chkMktMarginIdx")?.checked !== false);
  const idxName = market === "tpex" ? "櫃買" : "加權";
  const idxDec = market === "tpex" ? 2 : 0;
  chartEl.innerHTML = `
    <svg id="mktMarginHistSvg" viewBox="0 0 ${W} ${H}" style="width:100%;height:auto;display:block;background:rgba(15,23,42,0.55);border:1px solid var(--border);border-radius:10px;">
      ${yTicks}${xTicks}${barsSvg}${mrgIdxSvg}
      <line id="mktMarginHistCross" x1="0" y1="${padT}" x2="0" y2="${padT + plotH}" stroke="#38bdf8" stroke-width="1" stroke-dasharray="3,2" style="display:none;" />
    </svg>`;
  const svg = document.getElementById("mktMarginHistSvg");
  const cross = document.getElementById("mktMarginHistCross");
  const updateHover = (clientX) => {
    const rect = svg.getBoundingClientRect();
    const relX = ((clientX - rect.left) / rect.width) * W;
    const idx = Math.max(0, Math.min(rows.length - 1, Math.floor((relX - padL) / step)));
    const r = rows[idx];
    const v = vals[idx];
    const cx = padL + idx * step + step / 2;
    cross.setAttribute("x1", cx.toFixed(1));
    cross.setAttribute("x2", cx.toFixed(1));
    cross.style.display = "block";
    const idxTxt = r.close > 0 ? ` ｜ ${idxName} <strong style="color:#fbbf24;">${fmtNum(r.close, idxDec)}</strong>` : "";
    hoverEl.innerHTML = `<span style="color:#7dd3fc;font-weight:700;">${escapeHtml(r.date)}</span> ｜ 增減：<strong class="${clsOf(v)}">${fmtSigned(v, 2, " 億")}</strong> ｜ 餘額 ${fmtNum(r.balance, 2)} 億${idxTxt}`;
  };
  svg.addEventListener("pointermove", (e) => updateHover(e.clientX));
  svg.addEventListener("pointerdown", (e) => updateHover(e.clientX));
  svg.addEventListener("pointerleave", () => { cross.style.display = "none"; hoverEl.innerHTML = hintTxt; });
}

function buildMarginCard(key, label, badgeCls) {
  const margin = marketData[key]?.margin;
  const marginDate = margin?.date || "-";
  if (!margin || !margin.available) {
    return `<div class="card"><div class="card-header"><div style="display:flex;align-items:center;gap:6px;"><h3 class="card-title">信用交易</h3><span class="badge ${badgeCls}">${label}</span></div></div><div class="status-note">該日期尚無融資融券資料（可能為休市日或尚未公布）。</div></div>`;
  }
  const amtBal = kToYi(margin.margin_amount_k.balance);
  const amtChg = kToYi(margin.margin_amount_k.change);
  const amtPrev = kToYi(margin.margin_amount_k.prev_balance);
  const mLotsBal = margin.margin_lots.balance;
  const mLotsChg = margin.margin_lots.change;
  const sLotsBal = margin.short_lots.balance;
  const sLotsChg = margin.short_lots.change;

  const mrgClick = `class="kpi kpi-clickable" onclick="openMktMarginHistModal('${key}')" title="點擊查看近 60 日融資金額增減柱狀圖"`;

  return `
    <div class="card">
      <div class="card-header">
        <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
          <h3 class="card-title">信用交易</h3>
          <span class="badge ${badgeCls}">${label}</span>
        </div>
        <span class="badge">${marginDate}</span>
      </div>
      <div class="kpi-grid">
        <div ${mrgClick}>
          <div class="kpi-label" style="display:flex;justify-content:space-between;align-items:center;gap:6px;"><span style="white-space:nowrap;">融資金額餘額</span>${KPI_HIST_BADGE}</div>
          <div class="kpi-value neutral">${fmtNum(amtBal, 2)} 億</div>
          <div class="kpi-sub">前日餘額 ${fmtNum(amtPrev, 2)} 億</div>
        </div>
        <div ${mrgClick}>
          <div class="kpi-label" style="display:flex;justify-content:space-between;align-items:center;gap:6px;"><span style="white-space:nowrap;">融資金額增減</span>${KPI_HIST_BADGE}</div>
          <div class="kpi-value ${clsOf(amtChg)}">${fmtSigned(amtChg, 2, " 億")}</div>
          ${kpiSubParts(`資買 ${fmtNum(kToYi(margin.margin_amount_k.buy), 1)} 億`, `資賣 ${fmtNum(kToYi(margin.margin_amount_k.sell), 1)} 億`)}
        </div>
        <div class="kpi">
          <div class="kpi-label">融資張數餘額</div>
          <div class="kpi-value neutral">${fmtNum(mLotsBal)} 張</div>
          <div class="kpi-sub">增減 <span class="${clsOf(mLotsChg)}">${fmtSigned(mLotsChg, 0, " 張")}</span></div>
        </div>
        <div class="kpi">
          <div class="kpi-label">融券張數餘額</div>
          <div class="kpi-value neutral">${fmtNum(sLotsBal)} 張</div>
          <div class="kpi-sub">增減 <span class="${clsOf(sLotsChg)}">${fmtSigned(sLotsChg, 0, " 張")}</span></div>
        </div>
      </div>
      <div class="status-note" style="margin-top:14px;">
        融資現金償還：${fmtNum(kToYi(margin.margin_amount_k.repay), 2)} 億元（${fmtNum(margin.margin_lots.repay)} 張）
      </div>
    </div>`;
}

let activeInstiMarket = "twse";
let activeMarginMarket = "twse";

function renderMarketGrouped(fromCache = false) {
  if (!marketData) return;
  document.getElementById("instiOverview").innerHTML = activeInstiMarket === "tpex"
    ? buildInstiCard("tpex", "上櫃 TPEx", "tpex")
    : buildInstiCard("twse", "上市 TWSE", "twse");
  document.getElementById("marginOverview").innerHTML = activeMarginMarket === "tpex"
    ? buildMarginCard("tpex", "上櫃 TPEx", "tpex")
    : buildMarginCard("twse", "上市 TWSE", "twse");

  const twI = marketData.twse?.insti?.date || "-";
  const tpI = marketData.tpex?.insti?.date || "-";
  const twM = marketData.twse?.margin?.date || "-";
  const tpM = marketData.tpex?.margin?.date || "-";
  document.getElementById("instiDateNote").textContent =
    `上市：${twI}｜上櫃：${tpI}${fromCache ? "（本機快取）" : ""}`;
  document.getElementById("marginDateNote").textContent =
    `上市：${twM}｜上櫃：${tpM}${fromCache ? "（本機快取）" : ""}`;
}

let stockSearchSeq = 0;

