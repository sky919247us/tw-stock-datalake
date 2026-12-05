async function loadGlobal(forceRefresh = false) {
  const cacheKey = "global_v14:latest";
  let shownStale = false;
  if (!forceRefresh) {
    const cached = readLocalCache(cacheKey);
    if (cached) {
      globalItems = cached.data.items || [];
      taiexSpark = cached.data.taiex_spark || null;
      tpexSpark = cached.data.tpex_spark || null;
      renderGlobalTickerBar();
      if (cached.fresh) return;
      shownStale = true;
    }
  }
  try {
    const res = await fetch(`/api/global${forceRefresh ? "?refresh=true" : ""}`);
    const data = await res.json();
    if (!res.ok) return;
    globalItems = data.items || [];
    taiexSpark = data.taiex_spark || null;
    tpexSpark = data.tpex_spark || null;
    // Futures (e.g. Nasdaq futures) trade almost around the clock: keep this short on weekdays
    const wdG = getTwNow().getDay();
    writeLocalCache(cacheKey, data, Date.now() + (wdG === 0 || wdG === 6 ? 30 : 2) * 60 * 1000);
    renderGlobalTickerBar();
  } catch {}
}

async function loadPulse(forceRefresh = false) {
  const cacheKey = "pulse_v8:latest";
  let shownStale = false;
  if (!forceRefresh) {
    const cached = readLocalCache(cacheKey);
    if (cached) {
      pulseData = cached.data;
      renderGlobalTickerBar();
      renderPulse();
      if (cached.fresh) return;
      shownStale = true;
    }
  }
  try {
    const res = await fetch(`/api/pulse${forceRefresh ? "?refresh=true" : ""}`);
    const data = await res.json();
    if (!res.ok) return;
    pulseData = data;
    const dStr = data.taiex?.date || "";
    writeLocalCache(cacheKey, data, pulseExpireAt(dStr));
    renderGlobalTickerBar();
    renderPulse();
  } catch (err) {
    if (!shownStale) {
      const hm = document.getElementById("heatmapContainer");
      const ex = document.getElementById("exdivContainer");
      if (hm) hm.innerHTML = `<div class="error-msg">載入強弱類股熱力圖失敗</div>`;
      if (ex) ex.innerHTML = `<div class="error-msg">載入近期除權息預告失敗</div>`;
    }
  }
}

function heatColor(pct) {
  if (pct >= 4) return "#b91c1c";
  if (pct >= 2.5) return "#dc2626";
  if (pct >= 1.2) return "rgba(220, 38, 38, 0.65)";
  if (pct > 0) return "rgba(239, 68, 68, 0.34)";
  if (pct === 0) return "#334155";
  if (pct > -1.2) return "rgba(16, 185, 129, 0.34)";
  if (pct > -2.5) return "rgba(5, 150, 105, 0.65)";
  if (pct > -4) return "#059669";
  return "#047857";
}

function renderPulse() {
  if (!pulseData) return;
  const brBox = document.getElementById("homeBreadthBar");
  const br = pulseData.breadth;
  if (brBox) {
    if (br && br.available) {
      const udTot = Math.max(1, (br.up || 0) + (br.down || 0));
      const upPct = ((br.up || 0) / udTot) * 100;
      const dnPct = Math.max(0, 100 - upPct);
      brBox.innerHTML = `
        <div style="background:var(--surface);border:1px solid var(--border);border-radius:10px;padding:8px 12px;">
          <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;font-size:0.78rem;margin-bottom:6px;font-variant-numeric:tabular-nums;">
            <span style="color:var(--muted);font-weight:600;">上市漲跌家數${br.live ? `<span style="color:#7dd3fc;">（即時 ${escapeHtml(br.live_time || "")}｜Yahoo，含ETF）</span>` : (br.date ? `（${escapeHtml(br.date.slice(5).replace("-", "/"))} 收盤｜證交所，股票）` : "")}</span>
            <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;">
              <span class="up" style="display:inline-flex;align-items:center;gap:4px;"><strong>漲 ${fmtNum(br.up)}</strong>${br.up_limit ? `<span class="lim-up" style="font-size:0.68rem;padding:1.5px 4px;line-height:1;">停 ${br.up_limit}</span>` : ""}</span>
              <span style="color:var(--muted);">平 ${fmtNum(br.flat)}</span>
              <span class="down" style="display:inline-flex;align-items:center;gap:4px;"><strong>跌 ${fmtNum(br.down)}</strong>${br.down_limit ? `<span class="lim-down" style="font-size:0.68rem;padding:1.5px 4px;line-height:1;">停 ${br.down_limit}</span>` : ""}</span>
            </div>
          </div>
          <div style="display:flex;height:6px;border-radius:999px;overflow:hidden;background:#1e293b;">
            <div style="width:${upPct.toFixed(1)}%;background:#ef4444;"></div>
            <div style="width:${dnPct.toFixed(1)}%;background:#10b981;"></div>
          </div>
        </div>`;
    } else {
      brBox.innerHTML = "";
    }
    appendSrcNote(brBox, { breadth: pulseData.sources?.breadth, quotes: realtimeData?.sources?.quotes });
  }
  const hmBox = document.getElementById("heatmapContainer");
  const exBox = document.getElementById("exdivContainer");
  const allSectors = pulseData.all_sectors && pulseData.all_sectors.length
    ? pulseData.all_sectors
    : [...(pulseData.top_sectors || []), ...(pulseData.weak_sectors || [])];

  const tiles = allSectors.map((s) => {
    const safeSec = String(s.name || "").replace(/'/g, "");
    const isSel = selectedOfficialSector === s.name;
    // While other tiles are live, a tile without live data is the previous close (TWSE has no intraday index for it).
    const isOld = !!pulseData.live_time && !s.live_time;
    return `
    <div class="hm-tile" style="background:${heatColor(s.pct)};cursor:pointer;${isOld ? "opacity:0.5;border:1px dashed #94a3b8;" : ""}${isSel ? "outline:2px solid #f8fafc;outline-offset:-2px;" : ""}" onclick="selectOfficialSectorTile('${safeSec}', ${Number(s.pct || 0)})" title="${s.name}：指數 ${fmtNum(s.close, 2)}（${fmtSigned(s.pct, 2, "%")}）${isOld ? `｜證交所盤中沒有這個指數，顯示 ${escapeHtml((s.date || "").slice(5).replace("-", "/"))} 收盤` : ""}｜點擊在下方展開成分股">
      <div class="hm-name">${s.name}${isOld ? `<span style="font-size:0.6rem;margin-left:2px;">(前日)</span>` : ""}</div>
      <div class="hm-pct">${fmtSigned(s.pct, 2, "%")}</div>
    </div>`;
  }).join("");

  const hmBadge = document.getElementById("heatmapDateBadge");
  if (hmBadge && currentHeatmapSub === "official") hmBadge.textContent = formatHeatmapBadge("official", pulseData);
  const exBadge = document.getElementById("exdivCountBadge");
  if (exBadge && currentExdivSub === "exdiv") exBadge.textContent = `共 ${(pulseData.exdiv || []).length} 檔`;

  const sectorsHtml = `
    <div class="card">
      <div class="card-header">
        <span class="status-note" style="margin:0;">點任一方塊在下方展開成分股</span>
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
      <div class="heatmap-grid">
        ${tiles || "<span class='status-note'>尚無類股資料</span>"}
      </div>
      ${srcHtml({ sectors: pulseData.sources?.sectors, taiex: pulseData.sources?.taiex })}
      ${(() => {
        // Legend for dimmed (previous-day) tiles
        if (!pulseData.live_time) return "";
        const oldN = allSectors.filter((x) => !x.live_time).length;
        if (!oldN) return "";
        const swatch = `<span style="display:inline-block;width:14px;height:10px;border:1px dashed #94a3b8;opacity:0.6;background:#334155;vertical-align:middle;margin-right:4px;border-radius:2px;"></span>`;
        const why = oldN >= allSectors.length
          ? "證交所盤中即時指數暫時抓不到，類股先顯示前一交易日；加權指數與個股報價仍為即時"
          : "證交所盤中沒有這幾個類股的即時指數";
        return `<div class="status-note" style="margin:8px 0 0;font-size:0.74rem;">${swatch}暗色虛線框（標「前日」）＝前一交易日收盤資料（${why}）</div>`;
      })()}
    </div>`;

  const exRows = (pulseData.exdiv || []).map((r) => {
    const dtShort = String(r.date || "").replace(/^\d{4}[-/]/, "").replace("-", "/");
    const detailTxt = r.detail || (r.cash > 0 ? `配息 ${fmtNum(r.cash, 2)} 元` : (r.type || "-"));
    return `
    <tr>
      <td class="alert-stock" style="cursor:pointer;white-space:nowrap;text-align:left;" onclick="selectStockFromRanking('${r.code}','${String(r.name || "").replace(/'/g, "")}','${r.market}')" title="${r.code} ${r.name}（${r.market_label || ""}）">${stockNameStackHtml(r.code, r.name)}</td>
      <td style="white-space:nowrap;text-align:center;">${dtShort}</td>
      <td class="up" style="font-size:0.82rem;white-space:normal;word-break:break-word;text-align:left;"><strong>${detailTxt}</strong></td>
    </tr>`;
  }).join("");

  const exdivHtml = `
    <div class="card">
      ${exRows ? `
      <div class="table-wrap expanded" style="max-height:none;">
        <table>
          <thead>
            <tr><th style="text-align:left;">股票</th><th style="text-align:center;">日期</th><th style="text-align:left;">配息／除權</th></tr>
          </thead>
          <tbody>${exRows}</tbody>
        </table>
      </div>` : `<div class="status-note">近期尚無除權息預告資料。</div>`}
    </div>`;

  if (hmBox) hmBox.innerHTML = sectorsHtml;
  if (exBox) {
    exBox.innerHTML = exdivHtml;
    exBox.querySelectorAll(".table-wrap").forEach((el) => {
      el.addEventListener("wheel", (e) => {
        if (!el.classList.contains("expanded")) {
          e.preventDefault();
          window.scrollBy(0, e.deltaY);
        }
      }, { passive: false });
    });
  }
}

let selectedOfficialSector = "";

