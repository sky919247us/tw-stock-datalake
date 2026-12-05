function computeTreemapRects(items, totalW, totalH) {
  const rawWeights = items.map((it) => Math.pow(Math.max(Number(it.turnover_b) || 1, 1), 0.42));
  const maxRaw = Math.max(...rawWeights, 1);
  // Guarantee smallest tile is at least 24% of largest tile so labels are never clipped on mobile
  const floorW = maxRaw * 0.24;
  const weights = rawWeights.map((w) => Math.max(w, floorW));
  const sumW = weights.reduce((a, b) => a + b, 0) || 1;
  const totalArea = totalW * totalH;
  const nodes = items.map((item, i) => ({ item, area: (weights[i] / sumW) * totalArea }));

  const rects = [];
  let x = 0, y = 0, w = totalW, h = totalH;

  const worstAspect = (row, sideLen) => {
    if (!row.length || sideLen <= 0) return Infinity;
    const s = row.reduce((a, b) => a + b.area, 0);
    const rMax = Math.max(...row.map((r) => r.area));
    const rMin = Math.min(...row.map((r) => r.area));
    if (rMin <= 0) return Infinity;
    const s2 = s * s;
    const side2 = sideLen * sideLen;
    return Math.max((side2 * rMax) / s2, s2 / (side2 * rMin));
  };

  const layoutRow = (row) => {
    const rowArea = row.reduce((a, b) => a + b.area, 0);
    if (w >= h) {
      const rw = rowArea / (h || 1);
      let cy = y;
      for (const n of row) {
        const rh = n.area / (rw || 1);
        rects.push({ item: n.item, x, y: cy, w: rw, h: rh });
        cy += rh;
      }
      x += rw;
      w = Math.max(0, w - rw);
    } else {
      const rh = rowArea / (w || 1);
      let cx = x;
      for (const n of row) {
        const rw = n.area / (rh || 1);
        rects.push({ item: n.item, x: cx, y, w: rw, h: rh });
        cx += rw;
      }
      y += rh;
      h = Math.max(0, h - rh);
    }
  };

  let row = [];
  for (const n of nodes) {
    const side = Math.min(w, h);
    if (!row.length) {
      row.push(n);
    } else {
      const curWorst = worstAspect(row, side);
      const nextWorst = worstAspect([...row, n], side);
      if (nextWorst <= curWorst) {
        row.push(n);
      } else {
        layoutRow(row);
        row = [n];
      }
    }
  }
  if (row.length) layoutRow(row);
  return rects;
}

function scrollToDetailBox(el) {
  if (!el) return;
  requestAnimationFrame(() => {
    const nav = document.getElementById("mainNavTabs");
    const navH = nav ? nav.getBoundingClientRect().height : 0;
    const targetY = Math.max(0, el.getBoundingClientRect().top + window.scrollY - navH - 10);
    window.scrollTo({ top: targetY, behavior: "smooth" });
  });
}

function selectSubsectorTile(name) {
  selectedSubsectorName = (selectedSubsectorName === name) ? "" : name;
  if (subsectorsData) renderSubsectors(subsectorsData);
  if (selectedSubsectorName) {
    scrollToDetailBox(document.getElementById("subsectorDetailBox"));
  }
}

function renderSubsectors(data) {
  const box = document.getElementById("subsectorContainer");
  const detBox = document.getElementById("subsectorDetailBox");
  if (!box) return;
  subsectorsData = data;
  const sectors = data.sectors || [];
  if (currentHeatmapSub === "subsector") {
    const hmBadge = document.getElementById("heatmapDateBadge");
    if (hmBadge) hmBadge.textContent = formatHeatmapBadge("subsector", data);
  }
  if (!sectors.length) {
    box.innerHTML = `<div class="card"><div class="status-note">尚無電子細分族群資料。</div></div>`;
    if (detBox) detBox.innerHTML = "";
    return;
  }

  const isMobile = window.innerWidth <= 640;
  const mapW = 100;
  const mapH = isMobile ? 148 : 66;
  const rects = computeTreemapRects(sectors, mapW, mapH);

  const tilesHtml = rects.map((rc) => {
    const s = rc.item;
    const leftPct = (rc.x / mapW) * 100;
    const topPct = (rc.y / mapH) * 100;
    const wPct = (rc.w / mapW) * 100;
    const hPct = (rc.h / mapH) * 100;
    const minDim = Math.min(wPct, hPct);
    const isSel = selectedSubsectorName === s.name;
    const nameSize = minDim > 26 ? "1rem" : minDim > 18 ? "0.84rem" : minDim > 13 ? "0.75rem" : "0.68rem";
    const pctSize = minDim > 26 ? "0.92rem" : minDim > 18 ? "0.78rem" : minDim > 13 ? "0.7rem" : "0.64rem";
    const amtSize = minDim > 18 ? "0.68rem" : "0.62rem";
    const showAmt = hPct > 7 && wPct > 9;
    const safeName = String(s.name).replace(/'/g, "");
    return `
      <div onclick="selectSubsectorTile('${safeName}')" title="${escapeHtml(s.name)}：均漲跌 ${fmtSigned(s.pct, 2, "%")}｜成交額 ${fmtNum(s.turnover_b, 1)} 億（點擊看成分股）"
        style="position:absolute;left:${leftPct.toFixed(3)}%;top:${topPct.toFixed(3)}%;width:${wPct.toFixed(3)}%;height:${hPct.toFixed(3)}%;background:${heatColor(s.pct)};border:${isSel ? "2px solid #f8fafc" : "1.5px solid #0f172a"};box-sizing:border-box;display:flex;flex-direction:column;align-items:center;justify-content:center;padding:2px;text-align:center;cursor:pointer;overflow:hidden;border-radius:4px;z-index:${isSel ? 5 : 1};">
        <div style="font-weight:800;color:#fff;font-size:${nameSize};line-height:1.08;text-shadow:0 1px 2px rgba(0,0,0,0.45);word-break:break-word;">${escapeHtml(s.name)}</div>
        <div style="font-weight:700;color:#f8fafc;font-size:${pctSize};line-height:1.1;margin-top:1px;text-shadow:0 1px 2px rgba(0,0,0,0.45);">${fmtSigned(s.pct, 2, "%")}</div>
        ${showAmt ? `<div style="font-size:${amtSize};line-height:1.05;color:rgba(241,245,249,0.88);margin-top:1px;">${fmtNum(s.turnover_b, 0)}億</div>` : ""}
      </div>`;
  }).join("");

  const boxHeight = isMobile ? "560px" : "440px";
  box.innerHTML = `
    <div class="card">
      <div class="card-header" style="margin-bottom:10px;flex-wrap:wrap;gap:6px;">
        <span class="status-note" style="margin:0;">方塊面積＝族群成交金額｜點任一方塊展開成分股</span>
        <div class="hm-legend">
          <span>跌</span>
          <span class="hm-swatch" style="background:#047857;"></span>
          <span class="hm-swatch" style="background:rgba(16,185,129,0.34);"></span>
          <span class="hm-swatch" style="background:#334155;"></span>
          <span class="hm-swatch" style="background:rgba(239,68,68,0.34);"></span>
          <span class="hm-swatch" style="background:#b91c1c;"></span>
          <span>漲</span>
        </div>
      </div>
      <div style="position:relative;width:100%;height:${boxHeight};background:#0f172a;border-radius:8px;overflow:hidden;">
        ${tilesHtml}
      </div>
    </div>`;

  if (detBox) {
    const chosen = sectors.find((s) => s.name === selectedSubsectorName);
    if (!chosen) {
      detBox.innerHTML = "";
    } else {
      const rows = (chosen.stocks || []).map((r) => {
        const safeN = String(r.name || "").replace(/'/g, "");
        return `
          <tr data-lq-code="${escapeHtml(r.code)}" data-lq-market="${escapeHtml(r.market || "TWSE")}">
            <td class="alert-stock" style="cursor:pointer;white-space:nowrap;" onclick="selectStockFromRanking('${r.code}','${safeN}','${r.market}')" title="${r.code} ${escapeHtml(r.name)}">${stockNameStackHtml(r.code, r.name, { nameAttr: "data-lq-name", nameCls: limitCls(r.close, r.close - (r.change || 0), r.code, r.limit_up, r.limit_down) })}</td>
            <td class="num" data-lq-price>${fmtNum(r.close, 2)}</td>
            <td class="num ${clsOf(r.pct)}" data-lq-pct><strong>${fmtSigned(r.pct, 2, "%")}</strong></td>
            <td class="num" style="color:var(--muted);">${fmtNum(r.turnover_b, 1)} 億</td>
          </tr>`;
      }).join("");
      detBox.innerHTML = `
        <div class="card" style="margin-top:12px;border:1px solid rgba(56,189,248,0.38);">
          <div class="card-header">
            <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
              <h3 class="card-title" style="margin:0;">⚡ ${escapeHtml(chosen.name)} 成分股（${chosen.count} 檔）</h3>
              <span class="badge ${clsOf(chosen.pct)}">均 ${fmtSigned(chosen.pct, 2, "%")}｜總額 ${fmtNum(chosen.turnover_b, 1)} 億</span>
              <span class="status-note" style="margin:0;" data-lq-note></span>
            </div>
            <button class="btn-expand" onclick="selectSubsectorTile('${String(chosen.name).replace(/'/g, "")}')">關閉 ✕</button>
          </div>
          <div class="table-wrap expanded" style="max-height:none;">
            <table style="table-layout:fixed;width:100%;">
              <thead><tr><th style="width:36%;">股票</th><th class="num" data-lq-head style="width:22%;">收盤</th><th class="num" style="width:22%;">漲跌幅</th><th class="num" style="width:20%;">成交額</th></tr></thead>
              <tbody>${rows}</tbody>
            </table>
          </div>
        </div>`;
      applyLiveQuotesToTable(detBox, false, !!(data && data.live_time));
    }
  }
}

const liveQuoteMem = { key: "", at: 0, data: null };

async function applyLiveQuotesToTable(container, forceRefresh = false, hideStale = false) {
  if (!container) return;
  const rows = [...container.querySelectorAll("tr[data-lq-code]")];
  if (!rows.length) return;
  const targetRows = rows.slice(0, 40);
  // hideStale: blank the old closing price/pct while live quotes load, so stale numbers don't flash.
  const saved = [];
  if (hideStale) {
    targetRows.forEach((r) => ["[data-lq-price]", "[data-lq-pct]"].forEach((sel) => {
      const el = r.querySelector(sel);
      if (el) { saved.push([el, el.innerHTML]); el.innerHTML = `<span style="color:var(--muted);">…</span>`; }
    }));
  }
  const restore = () => saved.forEach(([el, html]) => { if (el.isConnected && el.textContent === "…") el.innerHTML = html; });
  try { await applyLiveQuotesInner(container, rows, targetRows, forceRefresh); } finally { restore(); }
}
async function applyLiveQuotesInner(container, rows, targetRows, forceRefresh) {
  const items = targetRows.map((r) => `${r.dataset.lqCode}.${r.dataset.lqMarket || "TWSE"}`).join(",");
  let data = null;
  if (!forceRefresh && liveQuoteMem.key === items && Date.now() - liveQuoteMem.at < 60 * 1000) {
    data = liveQuoteMem.data;  // same list within a minute: no new request
  } else {
    try {
      const res = await fetch(`/api/live-quotes?items=${encodeURIComponent(items)}`);
      if (!res.ok) return;
      data = await res.json();
      Object.assign(liveQuoteMem, { key: items, at: Date.now(), data });
    } catch { return; }
  }
  if (!container.isConnected) return;
  const quotes = (data && data.quotes) || {};
  let n = 0;
  targetRows.forEach((r) => {
    const q = quotes[r.dataset.lqCode];
    if (!q) return;
    const pc = r.querySelector("[data-lq-price]");
    const pp = r.querySelector("[data-lq-pct]");
    if (pc) pc.textContent = fmtNum(q.close, 2);
    applyLimitClass(r.querySelector("[data-lq-name]"), limitCls(q.close, q.prev, r.dataset.lqCode, q.limit_up, q.limit_down));
    if (pp) {
      pp.classList.remove("up", "down", "neutral");
      pp.classList.add(clsOf(q.pct));
      pp.innerHTML = `<strong>${fmtSigned(q.pct, 2, "%")}</strong>`;
    }
    n += 1;
  });
  if (n) {
    const th = container.querySelector("th[data-lq-head]");
    if (th) th.textContent = "現價";
    const note = container.querySelector("[data-lq-note]");
    if (note) note.textContent = `即時 ${data.time || ""}${rows.length > 40 ? "（前40檔）" : ""}`;
  }
}

async function loadSubsectors(forceRefresh = false) {
  const box = document.getElementById("subsectorContainer");
  if (!box) return;
  const cacheKey = "tech_subsectors_v1";
  let shownStale = false;
  if (!forceRefresh) {
    const cached = readLocalCache(cacheKey);
    if (cached) {
      renderSubsectors(cached.data);
      if (cached.fresh) return;
      shownStale = true;
    }
  }
  if (!shownStale) {
    box.innerHTML = `<div class="card"><div class="loading">⏳ 載入電子細分族群熱力圖中...</div></div>`;
  }
  try {
    const res = await fetch(`/api/subsectors${forceRefresh ? "?refresh=true" : ""}`);
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "載入電子細分族群失敗");
    writeLocalCache(cacheKey, data, pulseExpireAt(data.date || ""));
    renderSubsectors(data);
  } catch (err) {
    if (!shownStale && !isNavAbortError(err)) {
      box.innerHTML = `<div class="card"><div class="error-msg">${escapeHtml(err.message)}</div></div>`;
    }
  }
}

let currentExdivSub = "cal";
let conferencesData = null;
let confFilterWeek = "this";
let confFilterCat = "all";
let confFilterQuery = "";

