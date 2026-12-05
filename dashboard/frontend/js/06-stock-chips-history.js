function closeChipsHistModal() {
  const m = document.getElementById("chipsHistModal");
  if (m) m.classList.remove("open");
}

function switchChipsHistWho(who) {
  chipsHistState.who = who;
  renderChipsHistModal();
}

function switchChipsHistRange(days) {
  chipsHistState.days = days;
  renderChipsHistModal();
}

function chipsHistTitleText(code, name) {
  const nm = name || chipsHistState.names[code] || "";
  return nm ? `${nm} ${code}` : code;
}

async function openChipsHistModal(code, name = "", market = "", who = "foreign") {
  const m = document.getElementById("chipsHistModal");
  if (!m) return;
  const clean = String(code || "").trim().toUpperCase();
  chipsHistState.who = CHIPS_HIST_LABELS[who] ? who : "foreign";
  if (name) {
    chipsHistState.name = name;
    chipsHistState.names[clean] = name;
  } else if (chipsHistState.names[clean]) {
    chipsHistState.name = chipsHistState.names[clean];
  } else if (chipsHistState.code !== clean) {
    chipsHistState.name = "";
  }
  if (market) chipsHistState.market = market;
  else if (chipsHistState.code !== clean) chipsHistState.market = "";
  m.classList.add("open");

  if (chipsHistState.code === clean && chipsHistState.data) {
    renderChipsHistModal();
    return;
  }
  chipsHistState.code = clean;
  chipsHistState.data = null;
  document.getElementById("chipsHistTitle").textContent = chipsHistTitleText(clean, chipsHistState.name);
  document.getElementById("chipsHistStats").innerHTML = "";
  document.getElementById("chipsHistHover").textContent = "";
  document.getElementById("chipsHistChart").innerHTML = `<div class="loading" style="text-align:center;padding:28px 0;">⏳ 載入近 60 日籌碼歷史資料中...</div>`;

  const cacheKey = `chips_hist_v4:${clean}`;
  const cached = readLocalCache(cacheKey);
  if (cached && cached.data) {
    chipsHistState.data = cached.data;
    renderChipsHistModal();
    if (cached.fresh) return;
  }
  try {
    const qs = new URLSearchParams({ days: "60" });
    if (chipsHistState.market) qs.set("market", chipsHistState.market);
    const res = await fetch(`/api/stock-chips-history/${encodeURIComponent(clean)}?${qs.toString()}`);
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "載入籌碼歷史失敗");
    writeLocalCache(cacheKey, data, Date.now() + 30 * 60 * 1000);
    if (chipsHistState.code === clean) {
      chipsHistState.data = data;
      renderChipsHistModal();
    }
  } catch (err) {
    if (chipsHistState.code === clean && !chipsHistState.data) {
      document.getElementById("chipsHistChart").innerHTML = `<div class="error-msg">${escapeHtml(err.message)}</div>`;
    }
  }
}

function renderChipsHistModal() {
  const { code, name, who, days, data } = chipsHistState;
  const isDt = who === "day_trading";
  const isTdcc = who === "tdcc";
  const isCredit = who === "margin" || who === "short";
  document.getElementById("chipsHistTitle").textContent = chipsHistTitleText(code, name);
  document.querySelectorAll("#chipsHistWhoTabs .tab").forEach((b) => b.classList.toggle("active", b.dataset.who === who));
  const rangeTabs = document.getElementById("chipsHistRangeTabs");
  if (rangeTabs) rangeTabs.style.display = isTdcc ? "none" : "";
  const pxWrap = document.getElementById("chipsHistPriceToggleWrap");
  if (pxWrap) pxWrap.style.display = isTdcc ? "none" : "inline-flex";
  const showPriceLine = document.getElementById("chkChipsHistPrice")?.checked !== false;
  const buildPriceOverlay = (arr, pL, pT, pH, stp) => {
    if (!showPriceLine) return "";
    const pts = [];
    arr.forEach((r, i) => {
      const c = Number(r.close);
      if (c > 0 && isFinite(c)) pts.push({ i, c });
    });
    if (pts.length < 2) return "";
    const minC = Math.min(...pts.map((p) => p.c));
    const maxC = Math.max(...pts.map((p) => p.c));
    const spanC = Math.max(maxC - minC, maxC * 0.01, 0.01);
    const topY = pT + 8;
    const usableH = Math.max(20, pH - 16);
    const coords = pts.map((p) => {
      const x = pL + p.i * stp + stp / 2;
      const y = topY + ((maxC - p.c) / spanC) * usableH;
      return { x, y };
    });
    const dPath = coords.map((pt, idx) => `${idx === 0 ? "M" : "L"}${pt.x.toFixed(1)},${pt.y.toFixed(1)}`).join(" ");
    const lastPt = coords[coords.length - 1];
    return `<path d="${dPath}" fill="none" stroke="#fbbf24" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round" opacity="0.92" /><circle cx="${lastPt.x.toFixed(1)}" cy="${lastPt.y.toFixed(1)}" r="2.6" fill="#fbbf24" />`;
  };
  document.querySelectorAll("#chipsHistRangeTabs .tab").forEach((b) => b.classList.toggle("active", Number(b.dataset.days) === days));

  const statsEl = document.getElementById("chipsHistStats");
  const hoverEl = document.getElementById("chipsHistHover");
  const chartEl = document.getElementById("chipsHistChart");
  const statBox = (lbl, val, cls = "") => `
    <div style="background:rgba(15,23,42,0.7);border:1px solid var(--border);border-radius:7px;padding:6px 8px;">
      <div style="color:var(--muted);font-size:0.7rem;">${lbl}</div>
      <div class="${cls}" style="font-weight:700;font-size:0.86rem;margin-top:2px;font-variant-numeric:tabular-nums;">${val}</div>
    </div>`;

  // --- Mode A: Weekly TDCC Major Shareholders (%) ---
  if (isTdcc) {
    const weeks = (data && Array.isArray(data.tdcc)) ? data.tdcc : [];
    if (!weeks.length) {
      statsEl.innerHTML = "";
      hoverEl.textContent = "";
      chartEl.innerHTML = `<div class="status-note" style="text-align:center;padding:24px 0;">查無此標的的集保大戶持股紀錄。</div>`;
      return;
    }
    const vals = weeks.map((w) => Number(w.gt1000_pct || 0));
    const latest = weeks[weeks.length - 1];
    const first = weeks[0];
    const diffPct = Number((latest.gt1000_pct - first.gt1000_pct).toFixed(2));
    statsEl.innerHTML =
      statBox("最新千張大戶", `${fmtNum(latest.gt1000_pct, 2)}% <span style="font-size:0.72rem;color:var(--muted);">(${fmtNum(latest.gt1000_holders)}人)</span>`, "up") +
      statBox(`近 ${weeks.length} 週變化`, weeks.length > 1 ? `${fmtSigned(diffPct, 2, "%")}` : "累計第 1 週", weeks.length > 1 ? clsOf(diffPct) : "neutral") +
      statBox("最新散戶 (<10張)", `${fmtNum(latest.lt10_pct, 2)}%`, "down");

    const hintTxt = weeks.length < 3
      ? `📅 集保大戶每週自動存檔一次，目前已累積 ${weeks.length} 週紀錄`
      : `💡 移動滑鼠或手指滑動查看各週大戶／散戶持股明細`;
    hoverEl.innerHTML = hintTxt;

    const W = 540, H = 230, padL = 8, padR = 54, padT = 18, padB = 26;
    const plotW = W - padL - padR, plotH = H - padT - padB;
    const rawMin = Math.min(...vals), rawMax = Math.max(...vals);
    const padVal = Math.max((rawMax - rawMin) * 0.25, 1.5);
    const minV = Math.max(0, rawMin - padVal);
    const maxV = Math.min(100, rawMax + padVal);
    const span = Math.max(maxV - minV, 1);
    const step = plotW / weeks.length;
    const barW = Math.max(8, Math.min(34, step * 0.58));

    const yTicks = [maxV, (maxV + minV) / 2, minV].map((v) => {
      const y = padT + ((maxV - v) / span) * plotH;
      return `
        <line x1="${padL}" y1="${y.toFixed(1)}" x2="${padL + plotW}" y2="${y.toFixed(1)}" stroke="#334155" stroke-width="0.7" stroke-dasharray="3,3" opacity="0.6" />
        <text x="${(padL + plotW + 5).toFixed(1)}" y="${(y + 3.5).toFixed(1)}" fill="#94a3b8" font-size="10" font-family="ui-monospace,Consolas,monospace">${v.toFixed(1)}%</text>`;
    }).join("");

    const barsSvg = weeks.map((w, i) => {
      const v = vals[i];
      const y = padT + ((maxV - v) / span) * plotH;
      const h = Math.max(4, padT + plotH - y);
      const x = padL + i * step + (step - barW) / 2;
      return `<rect x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${barW.toFixed(1)}" height="${h.toFixed(1)}" rx="2" fill="rgba(245,158,11,0.86)" />`;
    }).join("");

    const xSpots = weeks.length === 1
      ? [{ i: 0, anchor: "middle" }]
      : [{ i: 0, anchor: "start" }, { i: Math.floor((weeks.length - 1) / 2), anchor: "middle" }, { i: weeks.length - 1, anchor: "end" }];
    const xTicks = xSpots.map((s) => {
      const dt = String(weeks[s.i]?.date || "").slice(5).replace("-", "/");
      const cx = padL + s.i * step + step / 2;
      return dt ? `<text x="${cx.toFixed(1)}" y="${(H - 6).toFixed(1)}" text-anchor="${s.anchor}" fill="#94a3b8" font-size="10" font-family="ui-monospace,Consolas,monospace">${escapeHtml(dt)}</text>` : "";
    }).join("");

    chartEl.innerHTML = `
      <svg id="chipsHistSvg" viewBox="0 0 ${W} ${H}" style="width:100%;height:auto;display:block;background:rgba(15,23,42,0.55);border:1px solid var(--border);border-radius:10px;">
        ${yTicks}${xTicks}${barsSvg}
        <line id="chipsHistCross" x1="0" y1="${padT}" x2="0" y2="${padT + plotH}" stroke="#38bdf8" stroke-width="1" stroke-dasharray="3,2" style="display:none;" />
      </svg>`;
    const svg = document.getElementById("chipsHistSvg");
    const cross = document.getElementById("chipsHistCross");
    const updateHover = (clientX) => {
      const rect = svg.getBoundingClientRect();
      const relX = ((clientX - rect.left) / rect.width) * W;
      const idx = Math.max(0, Math.min(weeks.length - 1, Math.floor((relX - padL) / step)));
      const w = weeks[idx];
      const cx = padL + idx * step + step / 2;
      cross.setAttribute("x1", cx.toFixed(1));
      cross.setAttribute("x2", cx.toFixed(1));
      cross.style.display = "block";
      hoverEl.innerHTML = `<span style="color:#7dd3fc;font-weight:700;">${escapeHtml(w.date)}</span> ｜ 千張大戶：<strong class="up">${fmtNum(w.gt1000_pct, 2)}%</strong> (${fmtNum(w.gt1000_holders)}人) ｜ 散戶：<strong class="down">${fmtNum(w.lt10_pct, 2)}%</strong> ｜ 總股東 ${fmtNum(w.total_holders)}人`;
    };
    svg.addEventListener("pointermove", (e) => updateHover(e.clientX));
    svg.addEventListener("pointerdown", (e) => updateHover(e.clientX));
    svg.addEventListener("pointerleave", () => { cross.style.display = "none"; hoverEl.innerHTML = hintTxt; });
    return;
  }

  const allDays = (data && Array.isArray(data.days)) ? data.days : [];
  if (!allDays.length) {
    statsEl.innerHTML = "";
    hoverEl.textContent = "";
    chartEl.innerHTML = `<div class="status-note" style="text-align:center;padding:24px 0;">查無此標的的籌碼歷史紀錄。</div>`;
    return;
  }

  // --- Mode B: Daily Day-Trading Lots (non-negative) ---
  if (isDt) {
    const dtRows = allDays.filter((r) => r.day_trading != null).slice(-days);
    if (!dtRows.length) {
      statsEl.innerHTML = "";
      hoverEl.textContent = "";
      chartEl.innerHTML = `<div class="status-note" style="text-align:center;padding:24px 0;">此標的尚無現股當沖歷史紀錄（每日盤後自動累積）。</div>`;
      return;
    }
    const vals = dtRows.map((r) => Number(r.day_trading || 0));
    const avgVal = Math.round(vals.reduce((a, b) => a + b, 0) / vals.length);
    const maxVal = Math.max(...vals, 1);
    const lastVal = vals[vals.length - 1];
    statsEl.innerHTML =
      statBox(`近 ${dtRows.length} 日日均`, `${fmtNum(avgVal)} 張`, "neutral") +
      statBox("區間最高", `${fmtNum(maxVal)} 張`, "up") +
      statBox("最新一日", `${fmtNum(lastVal)} 張`, "neutral");
    const hintTxt = dtRows.length < 3
      ? `📅 當沖歷史每日盤後自動存檔，目前已累積 ${dtRows.length} 個交易日`
      : `💡 在柱狀圖上移動滑鼠或手指滑動，可查看各日當沖張數`;
    hoverEl.innerHTML = hintTxt;

    const W = 540, H = 230, padL = 8, padR = 54, padT = 18, padB = 26;
    const plotW = W - padL - padR, plotH = H - padT - padB;
    const step = plotW / dtRows.length;
    const barW = Math.max(4, Math.min(28, step * 0.68));
    const yTicks = [maxVal, Math.round(maxVal / 2), 0].map((v) => {
      const y = padT + ((maxVal - v) / maxVal) * plotH;
      return `
        <line x1="${padL}" y1="${y.toFixed(1)}" x2="${padL + plotW}" y2="${y.toFixed(1)}" stroke="${v === 0 ? "#64748b" : "#334155"}" stroke-width="${v === 0 ? 1.1 : 0.7}" ${v === 0 ? "" : 'stroke-dasharray="3,3"'} opacity="${v === 0 ? 0.9 : 0.55}" />
        <text x="${(padL + plotW + 5).toFixed(1)}" y="${(y + 3.5).toFixed(1)}" fill="#94a3b8" font-size="10" font-family="ui-monospace,Consolas,monospace">${fmtNum(v)}</text>`;
    }).join("");
    const barsSvg = dtRows.map((r, i) => {
      const v = vals[i];
      const h = v === 0 ? 1 : Math.max(3, (v / maxVal) * plotH);
      const x = padL + i * step + (step - barW) / 2;
      const y = padT + plotH - h;
      return `<rect x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${barW.toFixed(1)}" height="${h.toFixed(1)}" rx="1.5" fill="rgba(56,189,248,0.85)" />`;
    }).join("");
    const xSpots = dtRows.length === 1
      ? [{ i: 0, anchor: "middle" }]
      : [{ i: 0, anchor: "start" }, { i: Math.floor((dtRows.length - 1) / 2), anchor: "middle" }, { i: dtRows.length - 1, anchor: "end" }];
    const xTicks = xSpots.map((s) => {
      const dt = String(dtRows[s.i]?.date || "").slice(5).replace("-", "/");
      const cx = padL + s.i * step + step / 2;
      return dt ? `<text x="${cx.toFixed(1)}" y="${(H - 6).toFixed(1)}" text-anchor="${s.anchor}" fill="#94a3b8" font-size="10" font-family="ui-monospace,Consolas,monospace">${escapeHtml(dt)}</text>` : "";
    }).join("");

    const dtPriceSvg = buildPriceOverlay(dtRows, padL, padT, plotH, step);
    chartEl.innerHTML = `
      <svg id="chipsHistSvg" viewBox="0 0 ${W} ${H}" style="width:100%;height:auto;display:block;background:rgba(15,23,42,0.55);border:1px solid var(--border);border-radius:10px;">
        ${yTicks}${xTicks}${barsSvg}${dtPriceSvg}
        <line id="chipsHistCross" x1="0" y1="${padT}" x2="0" y2="${padT + plotH}" stroke="#38bdf8" stroke-width="1" stroke-dasharray="3,2" style="display:none;" />
      </svg>`;
    const svg = document.getElementById("chipsHistSvg");
    const cross = document.getElementById("chipsHistCross");
    const updateHover = (clientX) => {
      const rect = svg.getBoundingClientRect();
      const relX = ((clientX - rect.left) / rect.width) * W;
      const idx = Math.max(0, Math.min(dtRows.length - 1, Math.floor((relX - padL) / step)));
      const r = dtRows[idx];
      const cx = padL + idx * step + step / 2;
      cross.setAttribute("x1", cx.toFixed(1));
      cross.setAttribute("x2", cx.toFixed(1));
      cross.style.display = "block";
      const pxTxt = r.close > 0 ? ` ｜ 收盤 <strong style="color:#fbbf24;">${fmtNum(r.close, 2)}</strong>` : "";
      hoverEl.innerHTML = `<span style="color:#7dd3fc;font-weight:700;">${escapeHtml(r.date)}</span> ｜ 現股當沖：<strong style="color:#38bdf8;">${fmtNum(vals[idx])} 張</strong>${pxTxt}`;
    };
    svg.addEventListener("pointermove", (e) => updateHover(e.clientX));
    svg.addEventListener("pointerdown", (e) => updateHover(e.clientX));
    svg.addEventListener("pointerleave", () => { cross.style.display = "none"; hoverEl.innerHTML = hintTxt; });
    return;
  }

  // --- Mode C: Institutional & Margin/Short Signed Bar Chart ---
  const rows = allDays.slice(-days);
  const vals = rows.map((r) => Number(r[who] || 0));
  const sumVal = vals.reduce((a, b) => a + b, 0);
  const buyDays = vals.filter((v) => v > 0).length;
  const sellDays = vals.filter((v) => v < 0).length;
  // Compute latest streak from the newest day backwards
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
  const verbUp = isCredit ? "連增" : "連買";
  const verbDn = isCredit ? "連減" : "連賣";
  const streakTxt = streak ? `${streakSign > 0 ? verbUp : verbDn} ${streak} 日` : "無連續";
  const streakCls = streakSign > 0 ? "up" : streakSign < 0 ? "down" : "neutral";
  statsEl.innerHTML =
    statBox(`近 ${rows.length} 日累計`, `${fmtSigned(sumVal, 0, " 張")}`, clsOf(sumVal)) +
    statBox("目前連續", streakTxt, streakCls) +
    statBox(isCredit ? "增加 / 減少" : "買超 / 賣超", `<span class="up">${buyDays}</span> / <span class="down">${sellDays}</span> 日`);

  hoverEl.innerHTML = `💡 在柱狀圖上移動滑鼠或手指滑動，可查看各交易日明細（單位：張）`;

  const W = 540, H = 230;
  const padL = 8, padR = 54, padT = 18, padB = 26;
  const plotW = W - padL - padR;
  const plotH = H - padT - padB;
  const maxPos = Math.max(...vals, 0);
  const minNeg = Math.min(...vals, 0);
  const span = Math.max(maxPos - minNeg, 1);
  const zeroY = padT + (maxPos / span) * plotH;
  const step = plotW / rows.length;
  const barW = Math.max(3, Math.min(20, step * 0.72));

  const yTicks = [maxPos, 0, minNeg].filter((v, idx, arr) => idx === 1 || v !== 0).map((v) => {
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
    return `<rect data-ci="${i}" x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${barW.toFixed(1)}" height="${h.toFixed(1)}" rx="1.5" fill="${fill}" />`;
  }).join("");

  const midIdx = Math.floor((rows.length - 1) / 2);
  const xSpots = [
    { i: 0, anchor: "start" },
    { i: midIdx, anchor: "middle" },
    { i: rows.length - 1, anchor: "end" },
  ];
  const xTicks = xSpots.map((s) => {
    const dt = String(rows[s.i]?.date || "").slice(5).replace("-", "/");
    const cx = padL + s.i * step + step / 2;
    return dt ? `<text x="${cx.toFixed(1)}" y="${(H - 6).toFixed(1)}" text-anchor="${s.anchor}" fill="#94a3b8" font-size="10" font-family="ui-monospace,Consolas,monospace">${escapeHtml(dt)}</text>` : "";
  }).join("");

  const priceOverlaySvg = buildPriceOverlay(rows, padL, padT, plotH, step);
  chartEl.innerHTML = `
    <svg id="chipsHistSvg" viewBox="0 0 ${W} ${H}" style="width:100%;height:auto;display:block;background:rgba(15,23,42,0.55);border:1px solid var(--border);border-radius:10px;">
      ${yTicks}
      ${xTicks}
      ${barsSvg}
      ${priceOverlaySvg}
      <line id="chipsHistCross" x1="0" y1="${padT}" x2="0" y2="${padT + plotH}" stroke="#38bdf8" stroke-width="1" stroke-dasharray="3,2" style="display:none;" />
    </svg>`;

  const svg = document.getElementById("chipsHistSvg");
  const cross = document.getElementById("chipsHistCross");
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
    const pxTxt = r.close > 0 ? ` ｜ 收盤 <strong style="color:#fbbf24;">${fmtNum(r.close, 2)}</strong>` : "";
    hoverEl.innerHTML = `<span style="color:#7dd3fc;font-weight:700;">${escapeHtml(r.date)}</span> ｜ ${CHIPS_HIST_LABELS[who]}：<strong class="${clsOf(v)}">${fmtSigned(v, 0, " 張")}</strong>${pxTxt}`;
  };
  const clearHover = () => {
    cross.style.display = "none";
    hoverEl.innerHTML = `💡 在柱狀圖上移動滑鼠或手指滑動，可查看各交易日明細（單位：張）`;
  };
  svg.addEventListener("pointermove", (e) => updateHover(e.clientX));
  svg.addEventListener("pointerdown", (e) => updateHover(e.clientX));
  svg.addEventListener("pointerleave", clearHover);
}

let fundHistState = { code: "", tab: "pe", peData: null, fundData: null, marginIdx: 0 };

