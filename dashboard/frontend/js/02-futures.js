async function loadFutures(forceRefresh = false) {
  const cacheKey = "futures_v4:latest";
  let shownStale = false;
  if (!forceRefresh) {
    const cached = readLocalCache(cacheKey);
    if (cached) {
      renderFutures(cached.data, true);
      if (cached.fresh) return;
      shownStale = true;
    }
  }

  if (!shownStale) {
    document.getElementById("futuresOverview").innerHTML = `
      <div class="card"><div class="loading">載入外資／三大法人台指期資料中...</div></div>
      <div class="card"><div class="loading">載入台指期日盤／夜盤行情中...</div></div>`;
  }

  try {
    const qs = forceRefresh ? "?refresh=true" : "";
    const res = await fetch(`/api/futures${qs}`);
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "載入期貨資料失敗");
    writeLocalCache(cacheKey, data, getFuturesExpireAt());
    renderFutures(data, false);
  } catch (err) {
    if (!shownStale) {
      document.getElementById("futuresOverview").innerHTML = `<div class="error-msg">${err.message}</div>`;
    }
  }
}

function buildHistCloseOverlaySvg(rows, pL, pT, pH, stp, enabled = true) {
  if (!enabled) return "";
  const pts = [];
  rows.forEach((r, i) => {
    const c = Number(r.close);
    if (c > 0 && isFinite(c)) pts.push({ i, c });
  });
  if (pts.length < 2) return "";
  const minC = Math.min(...pts.map((p) => p.c));
  const maxC = Math.max(...pts.map((p) => p.c));
  const spanC = Math.max(maxC - minC, maxC * 0.005, 0.01);
  const topY = pT + 8;
  const usableH = Math.max(20, pH - 16);
  const coords = pts.map((p) => ({
    x: pL + p.i * stp + stp / 2,
    y: topY + ((maxC - p.c) / spanC) * usableH,
  }));
  const dPath = coords.map((pt, idx) => `${idx === 0 ? "M" : "L"}${pt.x.toFixed(1)},${pt.y.toFixed(1)}`).join(" ");
  const lastPt = coords[coords.length - 1];
  return `<path d="${dPath}" fill="none" stroke="#fbbf24" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round" opacity="0.92" /><circle cx="${lastPt.x.toFixed(1)}" cy="${lastPt.y.toFixed(1)}" r="2.6" fill="#fbbf24" />`;
}

let futInstiHistState = { who: "foreign_oi", days: 20, data: null };
const FUT_INSTI_LABELS = {
  foreign_oi: "外資未平倉淨口數",
  foreign_trade: "外資當日交易淨口數",
  trust_oi: "投信未平倉淨口數",
  dealer_oi: "自營商未平倉淨口數",
};

function closeFutInstiHistModal() {
  const m = document.getElementById("futInstiHistModal");
  if (m) m.classList.remove("open");
}

function switchFutInstiHistWho(who) {
  futInstiHistState.who = FUT_INSTI_LABELS[who] ? who : "foreign_oi";
  renderFutInstiHistModal();
}

function switchFutInstiHistRange(days) {
  futInstiHistState.days = days;
  renderFutInstiHistModal();
}

async function openFutInstiHistModal(who = "foreign_oi") {
  const m = document.getElementById("futInstiHistModal");
  if (!m) return;
  futInstiHistState.who = FUT_INSTI_LABELS[who] ? who : "foreign_oi";
  m.classList.add("open");
  if (futInstiHistState.data) {
    renderFutInstiHistModal();
    return;
  }
  const cacheKey = "fut_insti_hist_v3";
  const cached = readLocalCache(cacheKey);
  if (cached && cached.data) {
    futInstiHistState.data = cached.data;
    renderFutInstiHistModal();
    if (cached.fresh) return;
  } else {
    document.getElementById("futInstiHistStats").innerHTML = "";
    document.getElementById("futInstiHistHover").textContent = "";
    document.getElementById("futInstiHistChart").innerHTML = `<div class="loading" style="text-align:center;padding:28px 0;">⏳ 載入近 60 日台指期口數資料中...</div>`;
  }
  try {
    const res = await fetch("/api/market-futures-history?days=60");
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "載入期貨口數歷史失敗");
    const ttlMs = (data.days && data.days.length >= 5) ? 30 * 60 * 1000 : 60 * 1000;
    writeLocalCache(cacheKey, data, Date.now() + ttlMs);
    futInstiHistState.data = data;
    renderFutInstiHistModal();
  } catch (err) {
    if (!futInstiHistState.data) {
      document.getElementById("futInstiHistChart").innerHTML = `<div class="error-msg">${escapeHtml(err.message)}</div>`;
    }
  }
}

function renderFutInstiHistModal() {
  const { who, days, data } = futInstiHistState;
  document.querySelectorAll("#futInstiHistWhoTabs .tab").forEach((b) => b.classList.toggle("active", b.dataset.who === who));
  document.querySelectorAll("#futInstiHistRangeTabs .tab").forEach((b) => b.classList.toggle("active", Number(b.dataset.days) === days));

  const statsEl = document.getElementById("futInstiHistStats");
  const hoverEl = document.getElementById("futInstiHistHover");
  const chartEl = document.getElementById("futInstiHistChart");
  const allDays = (data && Array.isArray(data.days)) ? data.days : [];
  if (!allDays.length) {
    statsEl.innerHTML = "";
    hoverEl.textContent = "";
    chartEl.innerHTML = `<div class="status-note" style="text-align:center;padding:24px 0;">尚無台指期口數歷史紀錄。</div>`;
    return;
  }

  const rows = allDays.slice(-days);
  const vals = rows.map((r) => Number(r[who] || 0));
  const statBox = (lbl, val, cls = "") => `
    <div style="background:rgba(15,23,42,0.7);border:1px solid var(--border);border-radius:7px;padding:6px 8px;">
      <div style="color:var(--muted);font-size:0.7rem;">${lbl}</div>
      <div class="${cls}" style="font-weight:700;font-size:0.86rem;margin-top:2px;font-variant-numeric:tabular-nums;">${val}</div>
    </div>`;

  if (who === "foreign_trade") {
    const sumVal = vals.reduce((a, b) => a + b, 0);
    const buyDays = vals.filter((v) => v > 0).length;
    const sellDays = vals.filter((v) => v < 0).length;
    let streak = 0, streakSign = 0;
    for (let i = vals.length - 1; i >= 0; i--) {
      const s = vals[i] > 0 ? 1 : vals[i] < 0 ? -1 : 0;
      if (!streakSign) { if (!s) break; streakSign = s; streak = 1; }
      else if (s === streakSign) streak += 1;
      else break;
    }
    const streakTxt = streak ? `${streakSign > 0 ? "連多" : "連空"} ${streak} 日` : "無連續";
    statsEl.innerHTML =
      statBox(`近 ${rows.length} 日累計`, fmtSigned(sumVal, 0, " 口"), clsOf(sumVal)) +
      statBox("目前連續", streakTxt, streakSign > 0 ? "up" : streakSign < 0 ? "down" : "neutral") +
      statBox("偏多 / 偏空", `<span class="up">${buyDays}</span> / <span class="down">${sellDays}</span> 日`);
  } else {
    const latest = vals[vals.length - 1];
    const first = vals[0];
    const diff = latest - first;
    const maxV = Math.max(...vals);
    const minV = Math.min(...vals);
    statsEl.innerHTML =
      statBox("最新淨口數", fmtSigned(latest, 0, " 口"), clsOf(latest)) +
      statBox(`近 ${rows.length} 日變化`, fmtSigned(diff, 0, " 口"), clsOf(diff)) +
      statBox("區間高 / 低", `${fmtNum(maxV)} / ${fmtNum(minV)}`, "neutral");
  }

  const hintTxt = `💡 在柱狀圖上移動滑鼠或手指滑動，可查看各日口數明細（單位：口）`;
  hoverEl.innerHTML = hintTxt;

  const W = 540, H = 230, padL = 8, padR = 58, padT = 18, padB = 26;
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

  const futIdxSvg = buildHistCloseOverlaySvg(rows, padL, padT, plotH, step, document.getElementById("chkFutInstiIdx")?.checked !== false);
  chartEl.innerHTML = `
    <svg id="futInstiHistSvg" viewBox="0 0 ${W} ${H}" style="width:100%;height:auto;display:block;background:rgba(15,23,42,0.55);border:1px solid var(--border);border-radius:10px;">
      ${yTicks}${xTicks}${barsSvg}${futIdxSvg}
      <line id="futInstiHistCross" x1="0" y1="${padT}" x2="0" y2="${padT + plotH}" stroke="#38bdf8" stroke-width="1" stroke-dasharray="3,2" style="display:none;" />
    </svg>`;
  const svg = document.getElementById("futInstiHistSvg");
  const cross = document.getElementById("futInstiHistCross");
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
    const idxTxt = r.close > 0 ? ` ｜ 加權 <strong style="color:#fbbf24;">${fmtNum(r.close, 0)}</strong>` : "";
    hoverEl.innerHTML = `<span style="color:#7dd3fc;font-weight:700;">${escapeHtml(r.date)}</span> ｜ ${FUT_INSTI_LABELS[who]}：<strong class="${clsOf(v)}">${fmtSigned(v, 0, " 口")}</strong>${idxTxt}`;
  };
  svg.addEventListener("pointermove", (e) => updateHover(e.clientX));
  svg.addEventListener("pointerdown", (e) => updateHover(e.clientX));
  svg.addEventListener("pointerleave", () => { cross.style.display = "none"; hoverEl.innerHTML = hintTxt; });
}

function renderFutures(data, fromCache = false) {
  const insti = data.insti || {};
  const quotes = data.quotes || {};
  const pcr = data.pcr || {};
  const mtx = data.mtx_retail || {};

  let instiHtml = "";
  if (!insti.available) {
    instiHtml = `<div class="card"><div class="card-header"><h3 class="card-title">外資／三大法人台指期（TX）</h3></div><div class="status-note">尚無期貨法人資料。</div></div>`;
  } else {
    const f = insti.foreign;
    const t = insti.trust;
    const dl = insti.dealer;
    const pcrCls = pcr.available ? (pcr.oi_ratio >= 100 ? "up" : "down") : "neutral";
    const mtxCls = mtx.available ? clsOf(mtx.ratio_pct) : "neutral";
    const sentimentHtml = (pcr.available || mtx.available)
      ? `
        <div class="kpi-grid" style="margin-top:10px;">
          <div class="kpi">
            <div class="kpi-label" style="white-space:nowrap;">選擇權 P/C Ratio</div>
            <div class="kpi-value ${pcrCls}">${pcr.available ? `${fmtNum(pcr.oi_ratio, 2)}%` : "-"}</div>
            ${pcr.available ? kpiSubParts(pcr.oi_ratio >= 100 ? "≥100% 偏多" : "<100% 偏空", `量比 ${fmtNum(pcr.vol_ratio, 1)}%`) : `<div class="kpi-sub">暫無資料</div>`}
          </div>
          <div class="kpi">
            <div class="kpi-label" style="white-space:nowrap;">散戶小台多空比</div>
            <div class="kpi-value ${mtxCls}">${mtx.available ? fmtSigned(mtx.ratio_pct, 2, "%") : "-"}</div>
            ${mtx.available ? kpiSubParts(`淨部位 ${fmtSigned(mtx.retail_net, 0, " 口")}`, `總OI ${fmtNum(mtx.total_oi)}`) : `<div class="kpi-sub">暫無資料</div>`}
          </div>
        </div>`
      : "";

    const futClick = (who) => `class="kpi kpi-clickable" onclick="openFutInstiHistModal('${who}')" title="點擊查看近 60 日口數歷史柱狀圖"`;
    instiHtml = `
      <div class="card">
        <div class="card-header">
          <h3 class="card-title">三大法人台指期 ＆ 期權</h3>
          <span class="badge">${insti.date || "-"}</span>
        </div>
        <div class="kpi-grid">
          <div ${futClick("foreign_oi")}>
            <div class="kpi-label" style="display:flex;justify-content:space-between;align-items:center;gap:6px;"><span style="white-space:nowrap;">外資未平倉</span>${KPI_HIST_BADGE}</div>
            <div class="kpi-value ${clsOf(f.oi_net)}">${fmtSigned(f.oi_net, 0, " 口")}</div>
            ${kpiSubParts(`多 ${fmtNum(f.oi_long)}`, `空 ${fmtNum(f.oi_short)} 口`)}
          </div>
          <div ${futClick("foreign_trade")}>
            <div class="kpi-label" style="display:flex;justify-content:space-between;align-items:center;gap:6px;"><span style="white-space:nowrap;">外資當日</span>${KPI_HIST_BADGE}</div>
            <div class="kpi-value ${clsOf(f.trade_net)}">${fmtSigned(f.trade_net, 0, " 口")}</div>
            ${kpiSubParts(`多 ${fmtNum(f.trade_long)}`, `空 ${fmtNum(f.trade_short)} 口`)}
          </div>
          <div class="kpi">
            <div class="kpi-label">投信未平倉</div>
            <div class="kpi-value ${clsOf(t.oi_net)}">${fmtSigned(t.oi_net, 0, " 口")}</div>
            <div class="kpi-sub">當日交易 <span class="${clsOf(t.trade_net)}">${fmtSigned(t.trade_net, 0, " 口")}</span></div>
          </div>
          <div class="kpi">
            <div class="kpi-label">自營未平倉</div>
            <div class="kpi-value ${clsOf(dl.oi_net)}">${fmtSigned(dl.oi_net, 0, " 口")}</div>
            <div class="kpi-sub">當日交易 <span class="${clsOf(dl.trade_net)}">${fmtSigned(dl.trade_net, 0, " 口")}</span></div>
          </div>
        </div>
        ${sentimentHtml}
        <div class="status-note" style="margin-top:10px;">※ 期交所每日盤後合併前日夜盤＋當日日盤公布三大法人期貨口數</div>
      </div>`;
  }

  let quotesHtml = "";
  {
    const sBox = (label, s, which) => s
      ? `
        <div class="fut-sess kpi-clickable" onclick="openTxfSparkModal('${which}')" title="點擊展開台指期走勢圖">
          <div class="fut-sess-head" style="align-items:center;">
            <span style="white-space:nowrap;">${label}</span>
            <span style="display:inline-flex;align-items:center;gap:5px;white-space:nowrap;flex-shrink:0;">
              <span style="color:var(--muted);">${s.date ? s.date.slice(5).replace("-", "/") : "-"}</span>
              <span class="kpi-hist-hint">走勢</span>
            </span>
          </div>
          <div class="${clsOf(s.change)}" style="font-size:1.02rem;font-weight:700;">${fmtNum(s.last)} <span style="font-size:0.74rem;">${fmtSigned(s.change)} (${s.change_pct || "-"})</span></div>
          <div class="fut-sess-sub">開 ${fmtNum(s.open)}｜高 ${fmtNum(s.high)}｜低 ${fmtNum(s.low)}</div>
          <div class="fut-sess-sub">量 ${fmtNum(s.volume)}${s.open_interest ? `｜未平倉 ${fmtNum(s.open_interest)}` : ""}</div>
        </div>`
      : `<div class="fut-sess kpi-clickable" onclick="openTxfSparkModal('${which}')" title="點擊展開台指期走勢圖"><div class="fut-sess-head" style="align-items:center;"><span style="white-space:nowrap;">${label}</span><span class="kpi-hist-hint" style="flex-shrink:0;">走勢</span></div><div class="fut-sess-sub">尚未收盤公布</div></div>`;

    quotesHtml = `
      <div class="card fut-compact">
        <div class="card-header">
          <h3 class="card-title">台指期近月${quotes.available ? `（TX ${quotes.month}）` : ""}</h3>
        </div>
        ${quotes.available
          ? `<div class="fut-sess-grid">
              ${sBox("☀️ 日盤", quotes.day, "day")}
              ${sBox("🌙 夜盤", quotes.night, "night")}
            </div>`
          : `<div class="status-note">尚無期貨行情資料。</div>`}
        <div id="futuresAllSession" style="margin-top:10px;"></div>
      </div>`;
  }

  document.getElementById("futuresOverview").innerHTML = instiHtml + quotesHtml;
  futuresAllSessionData = data.all_session || null;
  renderFuturesAllSession();
  document.getElementById("futuresDateNote").textContent =
    `全日盤成交淨口數 14:20 後、未平倉 14:50 後更新${fromCache ? "（本機快取）" : ""}`;
}

let futuresAllSessionData = null;
let futuresAllMode = "trade";

function switchFuturesAllMode(mode) {
  futuresAllMode = mode;
  renderFuturesAllSession();
}

function renderFuturesAllSession() {
  const box = document.getElementById("futuresAllSession");
  if (!box) return;
  const d = futuresAllSessionData;
  if (!d || !d.available) {
    box.innerHTML = "";
    return;
  }
  const mode = futuresAllMode === "oi" && d.oi ? "oi" : "trade";
  const rows = mode === "oi" ? d.oi : d.trade;
  const dateStr = mode === "oi" ? d.oi_date : d.trade_date;
  const modeLabel = mode === "oi" ? "未平倉淨多空部位" : "當日成交淨多空部位";

  const fmtEq = (v) => {
    if (v === 0) return "0";
    const s = Number.isInteger(v) ? String(v) : Number(v).toFixed(2).replace(/\.?0+$/, "");
    return v > 0 ? `+${s}` : s;
  };
  const fmtInt = (v) => (v === 0 ? "0" : fmtSigned(v, 0));

  const roleRows = [
    ["foreign", "外資"],
    ["trust", "投信"],
    ["dealer", "自營"],
    ["total", "合計"],
  ].map(([k, lbl]) => {
    const r = rows[k] || { tx: 0, mtx: 0, tmf: 0, eq: 0 };
    const isTot = k === "total";
    const rowStyle = isTot ? 'style="background:rgba(56,189,248,0.08);font-weight:700;border-top:1px solid var(--border);"' : "";
    return `
      <tr ${rowStyle}>
        <td style="font-weight:700;text-align:left;">${lbl}</td>
        <td class="${clsOf(r.tx)}">${fmtInt(r.tx)}</td>
        <td class="${clsOf(r.mtx)}">${fmtInt(r.mtx)}</td>
        <td class="${clsOf(r.tmf)}">${fmtInt(r.tmf)}</td>
        <td class="${clsOf(r.eq)}" style="font-weight:700;">${fmtEq(r.eq)}</td>
      </tr>`;
  }).join("");

  box.innerHTML = `
      <div style="display:flex;align-items:center;justify-content:space-between;gap:6px;flex-wrap:wrap;margin-bottom:4px;">
        <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
          <span style="font-weight:700;font-size:0.84rem;">📊 全日盤三大法人</span>
          <span class="badge">${dateStr ? dateStr.slice(5).replace("-", "/") : "-"} ${modeLabel}</span>
        </div>
        <div class="tabs">
          <button class="tab ${mode === "trade" ? "active" : ""}" onclick="switchFuturesAllMode('trade')">當日成交</button>
          <button class="tab ${mode === "oi" ? "active" : ""}" ${d.oi ? "" : "disabled"} onclick="switchFuturesAllMode('oi')">未平倉</button>
        </div>
      </div>
      <div class="table-wrap" style="max-height:none;">
        <table>
          <thead>
            <tr>
              <th style="text-align:left;">身份別</th>
              <th>大台</th>
              <th>小台</th>
              <th>微台</th>
              <th>折合大台</th>
            </tr>
          </thead>
          <tbody>${roleRows}</tbody>
        </table>
      </div>
      <div class="status-note" style="margin-top:4px;font-size:0.7rem;">※ 折合大台 = 大台 + 小台/4 + 微台/20（單位：口）</div>`;
}

