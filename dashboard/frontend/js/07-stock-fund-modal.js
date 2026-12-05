function selectMarginQuarter(idx) {
  fundHistState.marginIdx = Math.max(0, Number(idx) || 0);
  renderFundHistModal();
}

function closeFundHistModal() {
  const m = document.getElementById("fundHistModal");
  if (m) m.classList.remove("open");
}

function switchFundHistTab(tab) {
  fundHistState.tab = ["pe", "rev", "eps", "margin"].includes(tab) ? tab : "pe";
  ensureFundHistDataAndRender();
}

function openFundHistModal(code, tab = "pe") {
  const m = document.getElementById("fundHistModal");
  if (!m) return;
  const clean = String(code || "").trim().toUpperCase();
  const changed = fundHistState.code !== clean;
  fundHistState.code = clean;
  fundHistState.tab = ["pe", "rev", "eps", "margin"].includes(tab) ? tab : "pe";
  if (changed) {
    fundHistState.peData = null;
    fundHistState.fundData = null;
    fundHistState.marginIdx = 0;
  }
  document.getElementById("fundHistTitle").textContent = chipsHistTitleText(clean, "");
  m.classList.add("open");
  ensureFundHistDataAndRender();
}

async function ensureFundHistDataAndRender() {
  const { code, tab } = fundHistState;
  document.getElementById("fundHistTitle").textContent = chipsHistTitleText(code, "");
  document.querySelectorAll("#fundHistTabs .tab").forEach((b) => b.classList.toggle("active", b.dataset.ftab === tab));
  const bodyEl = document.getElementById("fundHistBody");

  if (tab === "pe") {
    if (fundHistState.peData) {
      renderFundHistModal();
      return;
    }
    const peKey = `pe_hist_v1:${code}`;
    const cached = readLocalCache(peKey);
    if (cached && cached.data) {
      fundHistState.peData = cached.data;
      renderFundHistModal();
      if (cached.fresh) return;
    } else {
      bodyEl.innerHTML = `<div class="loading" style="text-align:center;padding:28px 0;">⏳ 計算近 1 年每月本益比中...</div>`;
    }
    try {
      const res = await fetch(`/api/stock-pe-history/${encodeURIComponent(code)}`);
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "載入歷史本益比失敗");
      writeLocalCache(peKey, data, Date.now() + 12 * 60 * 60 * 1000);
      if (fundHistState.code === code) {
        fundHistState.peData = data;
        if (fundHistState.tab === "pe") renderFundHistModal();
      }
    } catch (err) {
      if (fundHistState.code === code && fundHistState.tab === "pe" && !fundHistState.peData) {
        bodyEl.innerHTML = `<div class="error-msg">${escapeHtml(err.message)}</div>`;
      }
    }
    return;
  }

  // rev or eps
  if (fundHistState.fundData) {
    renderFundHistModal();
    return;
  }
  const fKey = `stock_fund_hist_v6:${code}`;
  const cached = readLocalCache(fKey);
  if (cached && cached.data) {
    fundHistState.fundData = cached.data;
    renderFundHistModal();
    if (cached.fresh) return;
  } else {
    bodyEl.innerHTML = `<div class="loading" style="text-align:center;padding:28px 0;">⏳ 載入近 12 月營收與近 8 季 EPS 中...</div>`;
  }
  try {
    const res = await fetch(`/api/stock-fundamentals/${encodeURIComponent(code)}`);
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "載入歷史營收與 EPS 失敗");
    const hasBoth = Array.isArray(data.revenues) && data.revenues.length > 0 && Array.isArray(data.quarters) && data.quarters.length > 0;
    writeLocalCache(fKey, data, Date.now() + (hasBoth ? 12 * 60 * 60 * 1000 : 2 * 60 * 1000));
    if (fundHistState.code === code) {
      fundHistState.fundData = data;
      if (fundHistState.tab === "rev" || fundHistState.tab === "eps" || fundHistState.tab === "margin") renderFundHistModal();
    }
  } catch (err) {
    if (fundHistState.code === code && !fundHistState.fundData) {
      bodyEl.innerHTML = `<div class="error-msg">${escapeHtml(err.message)}</div>`;
    }
  }
}

function fmtEpsChg(cur, prev) {
  if (prev === null || prev === undefined) return { txt: "-", cls: "" };
  const diff = cur - prev;
  if (prev > 0) {
    const pct = (diff / prev) * 100;
    return { txt: fmtSigned(pct, 1, "%"), cls: clsOf(pct) };
  }
  if (cur > 0 && prev <= 0) return { txt: `轉盈 (${fmtSigned(diff, 2)})`, cls: "up" };
  if (cur < 0 && prev >= 0) return { txt: `轉虧 (${fmtSigned(diff, 2)})`, cls: "down" };
  return { txt: `${fmtSigned(diff, 2)} 元`, cls: clsOf(diff) };
}

function renderFundHistModal() {
  const { tab, peData, fundData } = fundHistState;
  const bodyEl = document.getElementById("fundHistBody");
  const statBox = (lbl, val, cls = "") => `
    <div style="background:rgba(15,23,42,0.7);border:1px solid var(--border);border-radius:7px;padding:6px 8px;">
      <div style="color:var(--muted);font-size:0.7rem;">${lbl}</div>
      <div class="${cls}" style="font-weight:700;font-size:0.86rem;margin-top:2px;font-variant-numeric:tabular-nums;">${val}</div>
    </div>`;

  if (tab === "pe") {
    const rows = (peData && Array.isArray(peData.months) ? peData.months : []).filter((r) => r.pe !== null && r.pe !== undefined && r.pe > 0);
    if (!rows.length) {
      bodyEl.innerHTML = `<div class="status-note" style="text-align:center;padding:24px 0;">查無此標的近 1 年正值本益比資料（可能近 4 季 EPS 為負或資料不足）。</div>`;
      return;
    }
    const vals = rows.map((r) => Number(r.pe));
    const latest = vals[vals.length - 1];
    const minV = Math.min(...vals);
    const maxV = Math.max(...vals);
    const avgV = vals.reduce((a, b) => a + b, 0) / vals.length;
    const hintTxt = `💡 移動滑鼠或手指滑動查看各月收盤價與近 4 季 EPS（橘虛線為近 1 年平均）`;

    const W = 520, H = 215, padL = 8, padR = 46, padT = 22, padB = 26;
    const plotW = W - padL - padR, plotH = H - padT - padB;
    const yMax = Math.max(maxV * 1.12, 1);
    const step = plotW / rows.length;
    const barW = Math.max(14, Math.min(28, step * 0.62));
    const avgY = padT + ((yMax - avgV) / yMax) * plotH;

    const yTicks = [yMax, yMax / 2, 0].map((v) => {
      const y = padT + ((yMax - v) / yMax) * plotH;
      return `
        <line x1="${padL}" y1="${y.toFixed(1)}" x2="${padL + plotW}" y2="${y.toFixed(1)}" stroke="${v === 0 ? "#64748b" : "#334155"}" stroke-width="${v === 0 ? 1.1 : 0.7}" ${v === 0 ? "" : 'stroke-dasharray="3,3"'} opacity="${v === 0 ? 0.9 : 0.55}" />
        <text x="${(padL + plotW + 5).toFixed(1)}" y="${(y + 3.5).toFixed(1)}" fill="#94a3b8" font-size="10" font-family="ui-monospace,Consolas,monospace">${v === 0 ? "0" : v.toFixed(0) + "x"}</text>`;
    }).join("");

    const avgLine = `<line x1="${padL}" y1="${avgY.toFixed(1)}" x2="${padL + plotW}" y2="${avgY.toFixed(1)}" stroke="#f59e0b" stroke-width="1.2" stroke-dasharray="4,3" opacity="0.85" />`;
    const barsSvg = rows.map((r, i) => {
      const v = vals[i];
      const h = Math.max(4, (v / yMax) * plotH);
      const x = padL + i * step + (step - barW) / 2;
      const y = padT + plotH - h;
      const cx = x + barW / 2;
      const [yy, mm] = String(r.ym || "").split("/");
      const xLbl = (i === 0 || mm === "01") ? `${yy.slice(-2)}/${mm}` : `${mm}月`;
      return `
        <rect x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${barW.toFixed(1)}" height="${h.toFixed(1)}" rx="3.5" fill="rgba(56,189,248,0.82)" />
        <text x="${cx.toFixed(1)}" y="${(y - 5).toFixed(1)}" text-anchor="middle" fill="#e2e8f0" font-size="10.5" font-weight="700">${v.toFixed(1)}</text>
        <text x="${cx.toFixed(1)}" y="${(H - 6).toFixed(1)}" text-anchor="middle" fill="#94a3b8" font-size="10" font-family="ui-monospace,Consolas,monospace">${escapeHtml(xLbl)}</text>`;
    }).join("");

    const peTableRows = [...rows].reverse().map((r) => `
      <tr>
        <td style="white-space:nowrap;">${escapeHtml(r.ym)}</td>
        <td class="num">${fmtNum(r.close, 2)}</td>
        <td class="num">${fmtNum(r.ttm_eps, 2)}</td>
        <td class="num ${r.pe > avgV ? "up" : "down"}"><strong>${fmtNum(r.pe, 2)} 倍</strong></td>
      </tr>`).join("");

    bodyEl.innerHTML = `
      <div style="display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:6px;margin-bottom:10px;font-size:0.76rem;">
        ${statBox("最新本益比", `${fmtNum(latest, 2)} 倍`, latest > avgV ? "up" : "down")}
        ${statBox("近 1 年均線", `${fmtNum(avgV, 2)} 倍`, "neutral")}
        ${statBox("1 年區間", `${fmtNum(minV, 1)} ～ ${fmtNum(maxV, 1)} 倍`, "neutral")}
      </div>
      <div id="peHistHover" style="font-size:0.78rem;color:var(--muted);min-height:20px;margin-bottom:4px;">${hintTxt}</div>
      <svg id="peHistSvg" viewBox="0 0 ${W} ${H}" style="width:100%;height:auto;display:block;background:rgba(15,23,42,0.55);border:1px solid var(--border);border-radius:10px;user-select:none;touch-action:none;">
        ${yTicks}${barsSvg}${avgLine}
        <line id="peHistCross" x1="0" y1="${padT}" x2="0" y2="${padT + plotH}" stroke="#38bdf8" stroke-width="1" stroke-dasharray="3,2" style="display:none;" />
      </svg>
      <div class="table-wrap" style="margin-top:10px;">
        <table>
          <thead><tr><th>月份</th><th class="num">月收盤(元)</th><th class="num">近4季EPS</th><th class="num">本益比</th></tr></thead>
          <tbody>${peTableRows}</tbody>
        </table>
      </div>`;

    const svg = document.getElementById("peHistSvg");
    const cross = document.getElementById("peHistCross");
    const hoverEl = document.getElementById("peHistHover");
    const updateHover = (clientX) => {
      const rect = svg.getBoundingClientRect();
      const relX = ((clientX - rect.left) / rect.width) * W;
      const idx = Math.max(0, Math.min(rows.length - 1, Math.floor((relX - padL) / step)));
      const r = rows[idx];
      const cx = padL + idx * step + step / 2;
      cross.setAttribute("x1", cx.toFixed(1));
      cross.setAttribute("x2", cx.toFixed(1));
      cross.style.display = "block";
      hoverEl.innerHTML = `<span style="color:#7dd3fc;font-weight:700;">${escapeHtml(r.ym)}</span> ｜ 本益比：<strong style="color:#38bdf8;">${fmtNum(r.pe, 2)} 倍</strong> ｜ 月收盤 ${fmtNum(r.close, 2)} ｜ 近4季EPS ${fmtNum(r.ttm_eps, 2)} 元`;
    };
    svg.addEventListener("pointermove", (e) => updateHover(e.clientX));
    svg.addEventListener("pointerdown", (e) => updateHover(e.clientX));
    svg.addEventListener("pointerleave", () => { cross.style.display = "none"; hoverEl.innerHTML = hintTxt; });
    return;
  }

  if (tab === "rev") {
    const revs = (fundData && Array.isArray(fundData.revenues)) ? fundData.revenues : [];
    if (!revs.length) {
      bodyEl.innerHTML = `<div class="status-note" style="text-align:center;padding:24px 0;">查無此標的近 12 個月營收資料。</div>`;
      return;
    }
    const latest = revs[0];
    bodyEl.innerHTML = `
      <div style="display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:6px;margin-bottom:10px;font-size:0.76rem;">
        ${statBox(`最新（${escapeHtml(latest.ym)}）`, `${fmtNum(latest.rev_yi, 2)} 億`, "neutral")}
        ${statBox("月增 MoM", latest.mom_pct !== null && latest.mom_pct !== undefined ? fmtSigned(latest.mom_pct, 1, "%") : "-", latest.mom_pct !== null && latest.mom_pct !== undefined ? clsOf(latest.mom_pct) : "")}
        ${statBox("年增 YoY", latest.yoy_pct !== null && latest.yoy_pct !== undefined ? fmtSigned(latest.yoy_pct, 1, "%") : "-", latest.yoy_pct !== null && latest.yoy_pct !== undefined ? clsOf(latest.yoy_pct) : "")}
      </div>
      <div style="background:rgba(15,23,42,0.55);border:1px solid var(--border);border-radius:10px;padding:8px 8px 4px;">
        ${buildRevBarSvg(revs)}
      </div>
      <div class="table-wrap" style="margin-top:10px;">
        <table style="table-layout:fixed;width:100%;">
          <thead>
            <tr>
              <th style="width:22%;min-width:0;max-width:none;box-shadow:none;">月份</th>
              <th class="num" style="width:24%;white-space:normal;">單月營收(億)</th>
              <th class="num" style="width:17%;white-space:normal;">月增 MoM</th>
              <th class="num" style="width:18%;white-space:normal;">年增 YoY</th>
              <th class="num" style="width:19%;white-space:normal;">累計年增</th>
            </tr>
          </thead>
          <tbody>
            ${revs.map((r) => `
              <tr>
                <td style="white-space:nowrap;min-width:0;max-width:none;box-shadow:none;">${escapeHtml(r.ym)}</td>
                <td class="num"><strong>${fmtNum(r.rev_yi, 2)}</strong></td>
                <td class="num ${r.mom_pct !== null && r.mom_pct !== undefined ? clsOf(r.mom_pct) : ""}">${r.mom_pct !== null && r.mom_pct !== undefined ? fmtSigned(r.mom_pct, 1, "%") : "-"}</td>
                <td class="num ${r.yoy_pct !== null && r.yoy_pct !== undefined ? clsOf(r.yoy_pct) : ""}"><strong>${r.yoy_pct !== null && r.yoy_pct !== undefined ? fmtSigned(r.yoy_pct, 1, "%") : "-"}</strong></td>
                <td class="num ${r.cum_yoy_pct !== null && r.cum_yoy_pct !== undefined ? clsOf(r.cum_yoy_pct) : ""}">${r.cum_yoy_pct !== null && r.cum_yoy_pct !== undefined ? fmtSigned(r.cum_yoy_pct, 1, "%") : "-"}</td>
              </tr>`).join("")}
          </tbody>
        </table>
      </div>`;
    return;
  }

  if (tab === "margin") {
    const ms = (fundData && Array.isArray(fundData.margins)) ? fundData.margins : [];
    if (!ms.length) {
      bodyEl.innerHTML = `<div class="status-note" style="text-align:center;padding:24px 0;">查無此標的近 8 季三率與損益資料。</div>`;
      return;
    }
    const chartMs = ms.slice(0, 8);
    const pillCount = Math.min(6, chartMs.length > 2 ? chartMs.length - 2 : chartMs.length);
    const pillMs = chartMs.slice(0, pillCount);
    const selIdx = Math.min(Math.max(0, fundHistState.marginIdx || 0), pillCount - 1);
    const selM = ms[selIdx];
    const prevM = selIdx + 1 < ms.length ? ms[selIdx + 1] : null;
    const yoyM = selIdx + 4 < ms.length ? ms[selIdx + 4] : null;
    const epsMap = {};
    ((fundData && Array.isArray(fundData.quarters)) ? fundData.quarters : []).forEach((q) => {
      if (q.quarter) epsMap[q.quarter] = q.eps;
      if (q.short_q) epsMap[q.short_q] = q.eps;
    });
    const epsOf = (m) => {
      if (!m) return null;
      const v = epsMap[m.quarter] ?? epsMap[m.short_q];
      return v !== undefined && v !== null ? Number(v) : null;
    };

    const chron = chartMs.slice().reverse();
    const selChronIdx = chron.length - 1 - selIdx;
    const allVals = [];
    chron.forEach((x) => {
      if (x.gross_pct != null) allVals.push(Number(x.gross_pct));
      if (x.op_pct != null) allVals.push(Number(x.op_pct));
      if (x.net_pct != null) allVals.push(Number(x.net_pct));
    });
    const minV = allVals.length ? Math.min(...allVals) : 0;
    const maxV = allVals.length ? Math.max(...allVals) : 100;
    const padV = Math.max((maxV - minV) * 0.16, 2);
    const yMin = minV - padV, yMax = maxV + padV, ySpan = Math.max(yMax - yMin, 1);
    const W = 520, H = 188, pL = 14, pR = 46, pT = 14, pB = 24;
    const plotW = W - pL - pR, plotH = H - pT - pB;
    const xOf = (i) => chron.length === 1 ? pL + plotW / 2 : pL + (i / (chron.length - 1)) * plotW;
    const yOf = (v) => pT + ((yMax - v) / ySpan) * plotH;
    const selX = xOf(selChronIdx);
    const selGuide = `<line x1="${selX.toFixed(1)}" y1="${pT}" x2="${selX.toFixed(1)}" y2="${pT + plotH}" stroke="#38bdf8" stroke-width="1.2" stroke-dasharray="3,2" opacity="0.7" />`;
    const buildLine = (key, color) => {
      const pts = chron.map((x, i) => x[key] != null ? { i, x: xOf(i), y: yOf(Number(x[key])) } : null).filter(Boolean);
      if (!pts.length) return "";
      const d = pts.map((pt, idx) => `${idx === 0 ? "M" : "L"}${pt.x.toFixed(1)},${pt.y.toFixed(1)}`).join(" ");
      const dots = pts.map((pt) => {
        const isSel = pt.i === selChronIdx;
        const origIdx = chron.length - 1 - pt.i;
        const clickable = origIdx < pillCount;
        return `<circle cx="${pt.x.toFixed(1)}" cy="${pt.y.toFixed(1)}" r="${isSel ? "4.3" : "2.7"}" fill="${color}"${isSel ? ` stroke="#0f172a" stroke-width="1.4"` : ""}${clickable ? ` style="cursor:pointer;" onclick="selectMarginQuarter(${origIdx})"` : ""} />`;
      }).join("");
      return `<path d="${d}" fill="none" stroke="${color}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" />${dots}`;
    };
    const yTicks = [yMax, (yMax + yMin) / 2, yMin].map((v) => {
      const y = yOf(v);
      return `<line x1="${pL}" y1="${y.toFixed(1)}" x2="${pL + plotW}" y2="${y.toFixed(1)}" stroke="#334155" stroke-width="0.6" stroke-dasharray="3,3" opacity="0.6" />
              <text x="${(pL + plotW + 5).toFixed(1)}" y="${(y + 3.5).toFixed(1)}" fill="#94a3b8" font-size="9.5" font-family="ui-monospace,Consolas,monospace">${v.toFixed(1)}%</text>`;
    }).join("");
    const xTicks = chron.map((x, i) => {
      const isSel = i === selChronIdx;
      const origIdx = chron.length - 1 - i;
      const clickable = origIdx < pillCount;
      return `<text x="${xOf(i).toFixed(1)}" y="${H - 6}" text-anchor="middle" fill="${isSel ? "#38bdf8" : "#94a3b8"}" font-weight="${isSel ? "700" : "400"}" font-size="9.5" font-family="ui-monospace,Consolas,monospace"${clickable ? ` style="cursor:pointer;" onclick="selectMarginQuarter(${origIdx})"` : ""}>${escapeHtml(x.short_q || x.quarter)}</text>`;
    }).join("");
    const svg = `<svg viewBox="0 0 ${W} ${H}" style="width:100%;height:auto;display:block;">${yTicks}${selGuide}${xTicks}${buildLine("gross_pct", "#facc15")}${buildLine("op_pct", "#38bdf8")}${buildLine("net_pct", "#22c55e")}</svg>`;

    const qPillsHtml = pillMs.map((x, idx) => {
      const act = idx === selIdx;
      return `<button type="button" onclick="selectMarginQuarter(${idx})" style="padding:5px 2px;border-radius:8px;font-size:0.74rem;font-weight:${act ? "700" : "500"};cursor:pointer;border:1px solid ${act ? "#38bdf8" : "var(--border)"};background:${act ? "rgba(56,189,248,0.18)" : "rgba(15,23,42,0.55)"};color:${act ? "#7dd3fc" : "var(--muted)"};white-space:nowrap;text-align:center;">${escapeHtml(x.short_q || x.quarter)}</button>`;
    }).join("");

    const colsM = [selM, prevM, yoyM];
    const fmtYi = (v, { signed = false, color = false, bold = false } = {}) => {
      if (v === null || v === undefined) return `<span style="color:var(--muted);">-</span>`;
      const txt = signed ? fmtSigned(v, 1) : fmtNum(v, 1);
      const cls = color ? clsOf(v) : "";
      const inner = bold ? `<strong>${txt}</strong>` : txt;
      return cls ? `<span class="${cls}">${inner}</span>` : inner;
    };
    const fmtPctCell = (v, colHex) => v != null
      ? `<span style="color:${colHex};font-weight:700;">${fmtNum(v, 2)}%</span>`
      : `<span style="color:var(--muted);">-</span>`;
    const fmtTaxCell = (m) => {
      if (!m || m.tax_yi == null) return `<span style="color:var(--muted);">-</span>`;
      return `${fmtNum(m.tax_yi, 1)}${m.tax_rate != null ? `<br><span style="font-size:0.68rem;color:var(--muted);">${fmtNum(m.tax_rate, 1)}%</span>` : ""}`;
    };
    const fmtEpsCell = (m) => {
      const e = epsOf(m);
      if (e === null) return `<span style="color:var(--muted);">-</span>`;
      return `<strong class="${clsOf(e)}">${fmtNum(e, 2)}</strong>`;
    };
    const plRow = (label, cells, { sub = false, boldLabel = false, divider = false } = {}) => `
      <tr${divider ? ` style="border-top:1px solid rgba(148,163,184,0.28);"` : ""}>
        <td style="white-space:nowrap;${sub ? "padding-left:14px;color:var(--muted);font-size:0.76rem;" : ""}${boldLabel ? "font-weight:700;color:var(--text);" : ""}">${label}</td>
        ${cells.map((c, ci) => `<td class="num" style="line-height:1.2;${ci === 0 ? "background:rgba(56,189,248,0.06);" : ""}">${c}</td>`).join("")}
      </tr>`;

    const plBodyHtml = [
      plRow("營業收入", colsM.map((m) => fmtYi(m?.rev_yi, { bold: true })), { boldLabel: true }),
      plRow("營業成本", colsM.map((m) => fmtYi(m?.cost_yi))),
      plRow("營業毛利", colsM.map((m) => fmtYi(m?.gross_yi, { bold: true })), { boldLabel: true }),
      plRow("毛利率", colsM.map((m) => fmtPctCell(m?.gross_pct, "#facc15")), { sub: true }),
      plRow("營業費用", colsM.map((m) => fmtYi(m?.opex_yi))),
      plRow("營業利益", colsM.map((m) => fmtYi(m?.op_yi, { color: true, bold: true })), { boldLabel: true }),
      plRow("營益率", colsM.map((m) => fmtPctCell(m?.op_pct, "#38bdf8")), { sub: true }),
      plRow("業外收支", colsM.map((m) => fmtYi(m?.non_op_yi, { signed: true, color: true })), { divider: true }),
      plRow("稅前淨利", colsM.map((m) => fmtYi(m?.pretax_yi, { color: true }))),
      plRow("所得稅(率)", colsM.map((m) => fmtTaxCell(m))),
      plRow("稅後淨利", colsM.map((m) => fmtYi(m?.net_yi, { color: true, bold: true })), { boldLabel: true, divider: true }),
      plRow("淨利率", colsM.map((m) => fmtPctCell(m?.net_pct, "#22c55e")), { sub: true }),
      plRow("EPS (元)", colsM.map((m) => fmtEpsCell(m)), { boldLabel: true, divider: true }),
    ].join("");

    const colHead = (m, subLbl, hi = false) => m
      ? `<th class="num" style="width:24%;line-height:1.2;${hi ? "color:#7dd3fc;background:rgba(56,189,248,0.08);" : ""}">${escapeHtml(m.short_q || m.quarter)}<br><span style="font-size:0.66rem;font-weight:400;color:var(--muted);">${subLbl}</span></th>`
      : `<th class="num" style="width:24%;color:var(--muted);">-<br><span style="font-size:0.66rem;font-weight:400;">${subLbl}</span></th>`;

    bodyEl.innerHTML = `
      <div style="display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:6px;margin-bottom:10px;font-size:0.76rem;">
        ${statBox(`${selM.short_q || ""} 毛利率`, selM.gross_pct != null ? `${fmtNum(selM.gross_pct, 2)}%` : "-", "")}
        ${statBox(`${selM.short_q || ""} 營益率`, selM.op_pct != null ? `${fmtNum(selM.op_pct, 2)}%` : "-", "")}
        ${statBox(`${selM.short_q || ""} 淨利率`, selM.net_pct != null ? `${fmtNum(selM.net_pct, 2)}%` : "-", "")}
      </div>
      <div style="display:flex;gap:12px;font-size:0.74rem;margin-bottom:6px;">
        <span style="color:#facc15;font-weight:700;">● 毛利率</span>
        <span style="color:#38bdf8;font-weight:700;">● 營益率</span>
        <span style="color:#22c55e;font-weight:700;">● 淨利率</span>
      </div>
      <div style="background:rgba(15,23,42,0.55);border:1px solid var(--border);border-radius:10px;padding:8px 8px 4px;">${svg}</div>
      <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;margin:12px 0 6px;">
        <span style="font-size:0.82rem;font-weight:700;color:var(--text);">📋 單季損益表（億）</span>
        <span style="font-size:0.7rem;color:var(--muted);">點季度切換比較</span>
      </div>
      <div style="display:grid;grid-template-columns:repeat(${pillMs.length},minmax(0,1fr));gap:4px;margin-bottom:8px;">${qPillsHtml}</div>
      <div class="table-wrap expanded" style="max-height:none;">
        <table style="table-layout:fixed;width:100%;">
          <thead>
            <tr>
              <th style="width:28%;text-align:left;">科目</th>
              ${colHead(selM, "選中季", true)}
              ${colHead(prevM, "上季", false)}
              ${colHead(yoyM, "去年同期", false)}
            </tr>
          </thead>
          <tbody>${plBodyHtml}</tbody>
        </table>
      </div>`;
    return;
  }

  // tab === "eps"
  const qs = (fundData && Array.isArray(fundData.quarters)) ? fundData.quarters : [];
  if (!qs.length) {
    bodyEl.innerHTML = `<div class="status-note" style="text-align:center;padding:24px 0;">查無此標的近 8 季單季 EPS 資料。</div>`;
    return;
  }
  const latest = qs[0];
  const prevQ = qs.length > 1 ? Number(qs[1].eps) : null;
  const qoqTop = fmtEpsChg(Number(latest.eps || 0), prevQ);
  const epsRowsHtml = qs.slice(0, 8).map((q, idx) => {
    const cur = Number(q.eps || 0);
    const pq = idx + 1 < qs.length ? Number(qs[idx + 1].eps) : null;
    const py = idx + 4 < qs.length ? Number(qs[idx + 4].eps) : null;
    const qoq = fmtEpsChg(cur, pq);
    const yoy = fmtEpsChg(cur, py);
    return `
      <tr>
        <td style="white-space:nowrap;min-width:0;max-width:none;box-shadow:none;">${escapeHtml(q.quarter || q.short_q || "-")}</td>
        <td class="num ${clsOf(cur)}"><strong>${fmtNum(cur, 2)}</strong></td>
        <td class="num ${qoq.cls}">${qoq.txt}</td>
        <td class="num ${yoy.cls}"><strong>${yoy.txt}</strong></td>
      </tr>`;
  }).join("");

  bodyEl.innerHTML = `
    <div style="display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:6px;margin-bottom:10px;font-size:0.76rem;">
      ${statBox(`最新（${escapeHtml(latest.quarter || latest.short_q)}）`, `${fmtNum(latest.eps, 2)} 元`, clsOf(latest.eps))}
      ${statBox("近 4 季合計", fundData.ttm_eps !== null && fundData.ttm_eps !== undefined ? `${fmtNum(fundData.ttm_eps, 2)} 元` : "-", fundData.ttm_eps !== null && fundData.ttm_eps !== undefined ? clsOf(fundData.ttm_eps) : "")}
      ${statBox("季增 QoQ", qoqTop.txt, qoqTop.cls)}
    </div>
    <div style="background:rgba(15,23,42,0.55);border:1px solid var(--border);border-radius:10px;padding:8px 8px 4px;">
      ${buildEpsBarSvg(qs.slice(0, 8))}
    </div>
    <div class="table-wrap" style="margin-top:10px;">
      <table style="table-layout:fixed;width:100%;">
        <thead>
          <tr>
            <th style="width:22%;min-width:0;max-width:none;box-shadow:none;">季度</th>
            <th class="num">單季 EPS(元)</th>
            <th class="num">季增 QoQ</th>
            <th class="num">年增 YoY</th>
          </tr>
        </thead>
        <tbody>${epsRowsHtml}</tbody>
      </table>
    </div>`;
}

const kpiSubParts = (...parts) => `<div class="kpi-sub kpi-sub-row">${parts.filter(Boolean).map((p) => `<span>${p}</span>`).join("")}</div>`;

const KPI_HIST_BADGE = `<span class="kpi-hist-hint"><svg width="10" height="10" viewBox="0 0 12 12" fill="currentColor" aria-hidden="true"><rect x="1" y="6" width="2.4" height="5" rx="0.6"/><rect x="4.8" y="3" width="2.4" height="8" rx="0.6"/><rect x="8.6" y="1" width="2.4" height="10" rx="0.6"/></svg>歷史</span>`;

