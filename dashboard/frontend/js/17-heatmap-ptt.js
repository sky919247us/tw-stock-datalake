function closeSectorStocksModal() {
  const m = document.getElementById("sectorStocksModal");
  if (m) m.classList.remove("open");
}

async function selectOfficialSectorTile(sectorName, sectorPct = 0) {
  const detBox = document.getElementById("officialSectorDetailBox");
  if (!detBox) return;
  if (selectedOfficialSector === sectorName) {
    selectedOfficialSector = "";
    detBox.innerHTML = "";
    if (pulseData) renderPulse();
    return;
  }
  selectedOfficialSector = sectorName;
  if (pulseData) renderPulse();

  const cacheKey = `official_sector_v1:${sectorName}`;
  const renderDetailCard = (d) => {
    const list = d.stocks || [];
    const safeSec = String(sectorName).replace(/'/g, "");
    if (!list.length) {
      detBox.innerHTML = `
        <div class="card" style="margin-top:12px;border:1px solid rgba(56,189,248,0.38);">
          <div class="card-header">
            <h3 class="card-title" style="margin:0;">🏛️ ${escapeHtml(sectorName)} 成分股</h3>
            <button class="btn-expand" onclick="selectOfficialSectorTile('${safeSec}', ${Number(sectorPct || 0)})">關閉 ✕</button>
          </div>
          <div class="status-note">此類股暫無上市個股成交明細。</div>
        </div>`;
      return;
    }
    const rows = list.map((r, i) => {
      const safeN = String(r.name || "").replace(/'/g, "");
      return `
        <tr data-lq-code="${escapeHtml(r.code)}" data-lq-market="${escapeHtml(r.market || "TWSE")}">
          <td class="alert-stock" style="cursor:pointer;white-space:nowrap;" onclick="selectStockFromRanking('${r.code}','${safeN}','${r.market}')" title="${r.code} ${escapeHtml(r.name)}">${stockNameStackHtml(r.code, r.name, { rank: i + 1, nameAttr: "data-lq-name", nameCls: limitCls(r.close, r.close - (r.change || 0), r.code, r.limit_up, r.limit_down) })}</td>
          <td class="num" data-lq-price>${fmtNum(r.close, 2)}</td>
          <td class="num ${clsOf(r.pct)}" data-lq-pct><strong>${fmtSigned(r.pct, 2, "%")}</strong></td>
          <td class="num" style="color:var(--muted);">${fmtNum(r.turnover_b, 1)} 億</td>
        </tr>`;
    }).join("");
    detBox.innerHTML = `
      <div class="card" style="margin-top:12px;border:1px solid rgba(56,189,248,0.38);">
        <div class="card-header">
          <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
            <h3 class="card-title" style="margin:0;">🏛️ ${escapeHtml(sectorName)} 成分股（前 ${list.length} / ${d.total_count || list.length} 檔）</h3>
            <span class="badge ${clsOf(sectorPct)}">${fmtSigned(sectorPct, 2, "%")}</span>
            <span class="status-note" style="margin:0;" data-lq-note></span>
          </div>
          <button class="btn-expand" onclick="selectOfficialSectorTile('${safeSec}', ${Number(sectorPct || 0)})">關閉 ✕</button>
        </div>
        <div class="table-wrap expanded" style="max-height:none;">
          <table style="table-layout:fixed;width:100%;">
            <thead><tr><th style="width:36%;">股票</th><th class="num" data-lq-head style="width:22%;">收盤</th><th class="num" style="width:22%;">漲跌幅</th><th class="num" style="width:20%;">成交額</th></tr></thead>
            <tbody>${rows}</tbody>
          </table>
        </div>
      </div>`;
    applyLiveQuotesToTable(detBox, false, !!(pulseData && pulseData.live_time));
  };

  const cached = readLocalCache(cacheKey);
  if (cached) {
    renderDetailCard(cached.data);
    scrollToDetailBox(detBox);
    if (cached.fresh) return;
  } else {
    detBox.innerHTML = `<div class="card" style="margin-top:12px;"><div class="loading">⏳ 載入 ${escapeHtml(sectorName)} 成分股中...</div></div>`;
    scrollToDetailBox(detBox);
  }

  try {
    const res = await fetch(`/api/sector-stocks/${encodeURIComponent(sectorName)}`);
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "載入類股成分股失敗");
    // Never keep an empty list or a backup-based list for long: retry soon so real data shows up
    if ((data.stocks || []).length) writeLocalCache(cacheKey, data, Date.now() + (data.stale ? 2 : 20) * 60 * 1000);
    if (selectedOfficialSector === sectorName) renderDetailCard(data);
    appendSrcNote(detBox.firstElementChild, data.sources);
  } catch (err) {
    if (!cached && selectedOfficialSector === sectorName) {
      detBox.innerHTML = `<div class="card" style="margin-top:12px;"><div class="error-msg">${escapeHtml(err.message)}</div></div>`;
    }
  }
}

let currentHeatmapSub = "official";
let subsectorsData = null;
let selectedSubsectorName = "";

function formatHeatmapBadge(sub, data) {
  if (!data) return "-";
  if (sub === "official") {
    const dt = data.live_date || data.taiex?.date || "";
    const tm = data.live_time || data.taiex?.live_time || "";
    if (dt && tm) return `更新 ${dt.slice(5).replace("-", "/")} ${tm}`;
    if (tm) return `更新 ${tm}`;
    return dt ? `收盤 ${dt.slice(5).replace("-", "/")}` : "-";
  }
  if (sub === "subsector") {
    const dt = data.date || "";
    const tm = data.live_time || "";
    if (dt && tm) return `更新 ${dt.slice(5).replace("-", "/")} ${tm}`;
    if (tm) return `更新 ${tm}`;
    return dt ? `收盤 ${dt.slice(5).replace("-", "/")}` : "-";
  }
  if (sub === "us") {
    // US time may carry a date (e.g. "2026-11-28 05:00"): show it as "11/28 05:00" like the other tabs
    return data.time ? `更新 ${String(data.time).replace(/^(?:\d{4}[-/])?(\d{2})[-/](\d{2})/, "$1/$2")}` : "-";
  }
  return "-";
}

function switchHeatmapSubTab(sub) {
  if (sub === "ptt") {
    switchMainTab("tabPtt");
    return;
  }
  currentHeatmapSub = sub;
  document.querySelectorAll("#heatmapSubTabs .sub-card-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.sub === sub);
  });
  const subBox = document.getElementById("subsectorContainer");
  const detBox = document.getElementById("subsectorDetailBox");
  const offBox = document.getElementById("heatmapContainer");
  const offDet = document.getElementById("officialSectorDetailBox");
  const usBox = document.getElementById("usHeatmapContainer");
  if (subBox) subBox.style.display = sub === "subsector" ? "block" : "none";
  if (detBox) detBox.style.display = sub === "subsector" ? "block" : "none";
  if (offBox) offBox.style.display = sub === "official" ? "block" : "none";
  if (offDet) offDet.style.display = sub === "official" ? "block" : "none";
  if (usBox) usBox.style.display = sub === "us" ? "block" : "none";
  const hmBadge = document.getElementById("heatmapDateBadge");
  if (sub === "subsector") {
    if (hmBadge && subsectorsData) hmBadge.textContent = formatHeatmapBadge("subsector", subsectorsData);
    loadSubsectors(false);
  } else if (sub === "us") {
    if (hmBadge && usHeatmapData) hmBadge.textContent = formatHeatmapBadge("us", usHeatmapData);
    loadUsHeatmap(false);
  } else {
    if (hmBadge && pulseData) hmBadge.textContent = formatHeatmapBadge("official", pulseData);
    loadPulse(false);  // live sector indices; browser cache keeps this to one request per 2 min intraday
  }
}

let pttHotItems = [];

function openPttPushes(i) {
  const r = pttHotItems[i];
  if (!r) return;
  const pushes = Array.isArray(r.pushes) && r.pushes.length ? r.pushes : (r.samples || []).slice().reverse();
  const body = pushes.map((t, k) => `${k + 1}. ${t}`).join("\n");
  openReasonModal(`💬 ${r.name} ${r.market === "US" ? "" : r.code}｜最近 ${pushes.length} 則推文（新→舊）`, body);
}

function openUsHeatmapFromPtt() {
  switchMainTab("tabHeatmap");
  switchHeatmapSubTab("us");
}

function renderPttHot(data) {
  const box = document.getElementById("pttHotContainer");
  if (!box) return;
  const pttBadge = document.getElementById("pttDateBadge");
  if (pttBadge) pttBadge.textContent = data.updated_at || "-";
  const items = data.items || [];
  pttHotItems = items;
  const keywords = data.keywords || [];
  if (!items.length && !keywords.length) {
    box.innerHTML = `<div class="card"><div class="status-note">目前「${escapeHtml(data.title || "PTT 股版閒聊")}」（${fmtNum(data.total_pushes || 0)} 則推文）尚未統計到熱門關鍵詞或股票。</div></div>`;
    return;
  }
  const maxCnt = Math.max(...items.map((x) => x.count || 1), 1);
  const barsHtml = items.map((r, i) => {
    const pctW = Math.max(8, Math.round((r.count / maxCnt) * 100));
    const barColor = r.pct > 0 ? "linear-gradient(90deg, rgba(239,68,68,0.85), rgba(248,113,113,0.55))"
      : r.pct < 0 ? "linear-gradient(90deg, rgba(16,185,129,0.85), rgba(52,211,153,0.55))"
      : "linear-gradient(90deg, rgba(56,189,248,0.8), rgba(125,211,252,0.5))";
    const safeName = String(r.name || "").replace(/'/g, "");
    const pushes = Array.isArray(r.pushes) && r.pushes.length ? r.pushes : (r.samples || []).slice().reverse();
    const sampleHtml = pushes.length
      ? `<div style="font-size:0.72rem;color:var(--muted);margin-top:3px;display:flex;gap:6px;align-items:center;cursor:pointer;"
             onclick="openPttPushes(${i})" title="點擊查看最近 ${pushes.length} 則推文">
           <span style="flex:1;min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">💬 ${escapeHtml(pushes[0])}</span>
           <span style="white-space:nowrap;color:#7dd3fc;">看 ${pushes.length} 則 ›</span>
         </div>`
      : "";
    const clickAttr = r.market === "US"
      ? `onclick="openUsHeatmapFromPtt()"`
      : `onclick="selectStockFromRanking('${r.code}','${safeName}','${r.market}')"`;
    const clickTitle = r.market === "US"
      ? `點此切換到美股熱力圖查看 ${r.code}`
      : `點此查詢 ${r.code} ${escapeHtml(r.name)} 籌碼與 K 線`;
    return `
      <div style="padding:8px 0;border-bottom:1px solid rgba(51,65,85,0.6);">
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:4px;">
          <div style="display:flex;align-items:center;gap:6px;cursor:pointer;min-width:0;" ${clickAttr} title="${clickTitle}">
            <span class="rank-num" style="min-width:20px;">${i + 1}.</span>
            <strong class="${r.market === "US" ? "" : limitCls(r.close, r.prev || (r.close - (r.change || 0)), r.code, r.limit_up, r.limit_down)}" style="color:var(--text);font-size:0.9rem;white-space:nowrap;">${escapeHtml(r.name)}</strong>
            <span style="font-size:0.74rem;color:var(--muted);">${escapeHtml(r.code)}</span>
            ${r.close ? `<span class="${clsOf(r.pct)}" style="font-size:0.76rem;font-weight:700;">${fmtSigned(r.pct, 2, "%")}</span>` : ""}
          </div>
          <span style="font-weight:800;font-size:0.88rem;color:#fbbf24;white-space:nowrap;">${fmtNum(r.count)} 次</span>
        </div>
        <div style="width:100%;height:10px;background:rgba(15,23,42,0.75);border-radius:999px;overflow:hidden;">
          <div style="width:${pctW}%;height:100%;background:${barColor};border-radius:999px;"></div>
        </div>
        ${sampleHtml}
      </div>`;
  }).join("");

  const bullTotal = Number(data.bull_total || 0);
  const bearTotal = Number(data.bear_total || 0);
  const sentSum = bullTotal + bearTotal;
  const bullPct = sentSum > 0 ? Math.round((bullTotal / sentSum) * 100) : 50;
  const bearPct = 100 - bullPct;

  let kwCardHtml = "";
  if (keywords.length) {
    const maxKw = Math.max(...keywords.map((k) => k.count || 1), 1);
    const kwBars = keywords.map((k, i) => {
      const wPct = Math.max(8, Math.round((k.count / maxKw) * 100));
      const barBg = k.sentiment === "bull"
        ? "linear-gradient(90deg, rgba(239,68,68,0.85), rgba(248,113,113,0.55))"
        : k.sentiment === "bear"
          ? "linear-gradient(90deg, rgba(16,185,129,0.85), rgba(52,211,153,0.55))"
          : "linear-gradient(90deg, rgba(56,189,248,0.85), rgba(125,211,252,0.55))";
      const tagTxt = k.sentiment === "bull" ? "偏多" : k.sentiment === "bear" ? "偏空" : "話題";
      const tagStyle = k.sentiment === "bull"
        ? "background:rgba(239,68,68,0.2);color:#fca5a5;"
        : k.sentiment === "bear"
          ? "background:rgba(16,185,129,0.2);color:#6ee7b7;"
          : "background:rgba(56,189,248,0.18);color:#7dd3fc;";
      return `
        <div style="display:grid;grid-template-columns:108px 1fr 48px;align-items:center;gap:8px;padding:4px 0;">
          <div style="display:flex;align-items:center;gap:4px;white-space:nowrap;overflow:hidden;">
            <span class="badge" style="font-size:0.62rem;padding:2px 5px 1px;line-height:1.1;${tagStyle}">${tagTxt}</span>
            <span style="font-size:0.8rem;font-weight:700;color:var(--text);overflow:hidden;text-overflow:ellipsis;">${escapeHtml(k.word)}</span>
          </div>
          <div style="width:100%;height:10px;background:rgba(15,23,42,0.75);border-radius:999px;overflow:hidden;">
            <div style="width:${wPct}%;height:100%;background:${barBg};border-radius:999px;"></div>
          </div>
          <span style="text-align:right;font-size:0.8rem;font-weight:700;color:#e2e8f0;white-space:nowrap;">${fmtNum(k.count)}次</span>
        </div>`;
    }).join("");

    kwCardHtml = `
      <div style="margin-bottom:14px;">
        ${sentSum > 0 ? `
        <div style="margin-bottom:12px;">
          <div style="display:flex;justify-content:space-between;font-size:0.78rem;font-weight:700;margin-bottom:4px;">
            <span class="up">🔴 偏多詞 ${bullTotal} 次 (${bullPct}%)</span>
            <span class="down">🟢 偏空詞 ${bearTotal} 次 (${bearPct}%)</span>
          </div>
          <div style="display:flex;height:8px;border-radius:999px;overflow:hidden;background:#1e293b;">
            <div style="width:${bullPct}%;background:#ef4444;"></div>
            <div style="width:${bearPct}%;background:#10b981;"></div>
          </div>
        </div>` : ""}
        <div>${kwBars}</div>
      </div>`;
  }

  const boomPosts = Array.isArray(data.boom_posts) ? data.boom_posts : [];
  pttBoomPosts = boomPosts;
  const boomCardHtml = boomPosts.length
    ? `
      <div class="card" style="margin-bottom:14px;">
        <div class="card-header" style="margin-bottom:8px;">
          <h3 class="card-title" style="margin:0;">🔥 最新爆文</h3>
        </div>
        <div style="display:flex;flex-direction:column;gap:6px;">
          ${boomPosts.map((p) => `
            <a href="${escapeHtml(p.url)}" target="_blank" rel="noopener noreferrer"
               style="display:flex;align-items:center;justify-content:space-between;gap:8px;padding:7px 10px;border-radius:8px;background:rgba(15,23,42,0.65);border:1px solid var(--border);text-decoration:none;color:var(--text);transition:border-color 0.14s;"
               onmouseover="this.style.borderColor='#ef4444'" onmouseout="this.style.borderColor='var(--border)'">
              <span style="display:flex;align-items:center;gap:7px;min-width:0;flex:1;">
                <span style="flex:0 0 auto;background:#dc2626;color:#fff;font-size:0.7rem;font-weight:800;padding:1px 5px;line-height:1.25;">爆</span>
                <span style="font-size:0.86rem;font-weight:600;line-height:1.35;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${escapeHtml(p.title)}</span>
              </span>
              <span style="font-size:0.74rem;color:var(--muted);white-space:nowrap;flex-shrink:0;">${escapeHtml(p.date || "")} ↗</span>
            </a>`).join("")}
        </div>
      </div>`
    : "";

  const fallbackHtml = data.fallback_note
    ? `<div style="margin-bottom:10px;padding:7px 12px;border-radius:8px;background:rgba(245,158,11,0.12);border:1px solid rgba(245,158,11,0.35);color:#fcd34d;font-size:0.8rem;">ℹ️ ${escapeHtml(data.fallback_note)}</div>`
    : "";
  const stocksBodyHtml = items.length
    ? `<div>${barsHtml}</div>`
    : `<div class="status-note">目前這篇閒聊文尚未統計到熱門股票。</div>`;

  box.innerHTML = boomCardHtml + fallbackHtml + `
    <div class="card">
      <div class="card-header" style="flex-wrap:wrap;gap:6px;margin-bottom:10px;">
        <div style="display:flex;flex-direction:column;gap:2px;">
          <a href="${escapeHtml(data.url || "https://www.ptt.cc/bbs/Stock/index.html")}" target="_blank" rel="noopener noreferrer" style="color:#7dd3fc;font-weight:700;font-size:0.94rem;text-decoration:none;">💬 ${escapeHtml(data.title || "PTT 股版閒聊")} ↗</a>
          <span class="status-note" style="margin:0;">已統計 ${fmtNum(data.total_pushes)} 則推文</span>
        </div>
      </div>
      ${kwCardHtml}
      <div style="${kwCardHtml ? "border-top:1px solid var(--border);padding-top:12px;" : ""}">
        <div style="display:flex;align-items:baseline;justify-content:space-between;flex-wrap:wrap;gap:6px;margin-bottom:8px;">
          <h3 class="card-title" style="margin:0;">📈 熱門股票提及排行</h3>
          <span class="status-note" style="margin:0;">點台股查個股｜點美股看熱力圖</span>
        </div>
        ${stocksBodyHtml}
      </div>
    </div>`;
}

let pttBoomPosts = [];

async function openPttBoomPost(idx) {
  const p = pttBoomPosts[idx];
  if (!p) return;
  const path = p.path || (String(p.url || "").replace(/^https?:\/\/www\.ptt\.cc/, ""));
  openReasonModal(p.title || "PTT 股版爆文", "⏳ 載入文章本文中...", p.url || "");
  const cacheKey = `ptt_art_v1:${path}`;
  const cached = readLocalCache(cacheKey);
  const showArt = (art) => {
    const meta = [art.author ? `作者：${art.author}` : "", art.time || ""].filter(Boolean).join(" ｜ ");
    const full = `${meta ? `${meta}\n\n` : ""}${art.body || ""}`.trim();
    openReasonModal(art.title || p.title || "PTT 股版爆文", full, art.url || p.url || "");
  };
  if (cached && cached.data) {
    showArt(cached.data);
    if (cached.fresh) return;
  }
  try {
    const res = await fetch(`/api/ptt-article?path=${encodeURIComponent(path)}`);
    const art = await res.json();
    if (!res.ok) throw new Error(art.detail || "載入文章失敗");
    writeLocalCache(cacheKey, art, Date.now() + 30 * 60 * 1000);
    showArt(art);
  } catch (err) {
    if (!cached) {
      openReasonModal(p.title || "PTT 股版爆文", `無法載入本文（${err.message}），請點擊下方前往原文閱讀。`, p.url || "");
    }
  }
}

async function loadPttHot(forceRefresh = false) {
  const box = document.getElementById("pttHotContainer");
  if (!box) return;
  const cacheKey = "ptt_stock_hot_v8";
  let shownStale = false;
  if (!forceRefresh) {
    const cached = readLocalCache(cacheKey);
    if (cached) {
      renderPttHot(cached.data);
      if (cached.fresh) return;
      shownStale = true;
    }
  }
  if (!shownStale) {
    box.innerHTML = `<div class="card"><div class="loading">⏳ 統計 PTT 股版最新閒聊推文中...</div></div>`;
  }
  try {
    const res = await fetch(`/api/ptt-hot${forceRefresh ? "?refresh=true" : ""}`);
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "載入 PTT 股版熱度失敗");
    writeLocalCache(cacheKey, data, Date.now() + 5 * 60 * 1000);
    renderPttHot(data);
  } catch (err) {
    if (!shownStale && !isNavAbortError(err)) {
      box.innerHTML = `<div class="card"><div class="error-msg">${escapeHtml(err.message)}</div></div>`;
    }
  }
}

let usHeatmapData = null;

function renderUsHeatmap(data) {
  const box = document.getElementById("usHeatmapContainer");
  if (!box) return;
  usHeatmapData = data;
  const groups = data.groups || [];
  if (currentHeatmapSub === "us") {
    const hmBadge = document.getElementById("heatmapDateBadge");
    if (hmBadge) hmBadge.textContent = formatHeatmapBadge("us", data);
  }
  if (!groups.length) {
    box.innerHTML = `<div class="card"><div class="status-note">暫無美股熱力圖資料。</div></div>`;
    return;
  }

  const isMobile = window.innerWidth <= 640;
  const cardsHtml = groups.map((grp) => {
    const items = (grp.stocks || []).map((s) => ({ ...s, turnover_b: s.weight }));
    const mapW = 100;
    const mapH = isMobile ? (items.length > 10 ? 96 : 68) : (items.length > 10 ? 52 : 42);
    const boxH = isMobile ? (items.length > 10 ? "320px" : "225px") : (items.length > 10 ? "270px" : "220px");
    const rects = computeTreemapRects(items, mapW, mapH);
    const tilesHtml = rects.map((rc) => {
      const s = rc.item;
      const leftPct = (rc.x / mapW) * 100;
      const topPct = (rc.y / mapH) * 100;
      const wPct = (rc.w / mapW) * 100;
      const hPct = (rc.h / mapH) * 100;
      const minDim = Math.min(wPct, hPct);
      const symSize = minDim > 26 ? "1.02rem" : minDim > 18 ? "0.88rem" : "0.76rem";
      const pctSize = minDim > 26 ? "0.9rem" : minDim > 18 ? "0.78rem" : "0.68rem";
      const showZh = hPct > 18 && wPct > 18;
      const modalTitle = encodeURIComponent(`${s.symbol} ${s.name}`);
      const modalBody = encodeURIComponent(
        `現價：$${fmtNum(s.price, 2)}\n昨收：$${fmtNum(s.prev, 2)}\n漲跌：${fmtSigned(s.change, 2)} (${fmtSigned(s.pct, 2, "%")})\n更新時間（台灣）：${s.time || "-"}`
      );
      return `
        <div onclick="openReasonModal(decodeURIComponent('${modalTitle}'), decodeURIComponent('${modalBody}'))"
          title="${s.symbol} ${escapeHtml(s.name)}：$${fmtNum(s.price, 2)} (${fmtSigned(s.pct, 2, "%")})"
          style="position:absolute;left:${leftPct.toFixed(3)}%;top:${topPct.toFixed(3)}%;width:${wPct.toFixed(3)}%;height:${hPct.toFixed(3)}%;background:${heatColor(s.pct)};border:1.5px solid #0f172a;box-sizing:border-box;display:flex;flex-direction:column;align-items:center;justify-content:center;padding:2px;text-align:center;cursor:pointer;overflow:hidden;border-radius:4px;">
          <div style="font-weight:800;color:#fff;font-size:${symSize};line-height:1.08;text-shadow:0 1px 2px rgba(0,0,0,0.45);">${escapeHtml(s.symbol)}</div>
          <div style="font-weight:700;color:#f8fafc;font-size:${pctSize};line-height:1.1;margin-top:1px;text-shadow:0 1px 2px rgba(0,0,0,0.45);">${fmtSigned(s.pct, 2, "%")}</div>
          ${showZh ? `<div style="font-size:0.65rem;line-height:1.05;color:rgba(241,245,249,0.88);margin-top:1px;">${escapeHtml(s.name)}</div>` : ""}
        </div>`;
    }).join("");

    return `
      <div class="card" style="margin-bottom:14px;">
        <div class="card-header" style="margin-bottom:8px;">
          <h3 class="card-title" style="margin:0;font-size:0.96rem;">🇺🇸 ${escapeHtml(grp.name)}</h3>
          <span class="badge ${clsOf(grp.avg_pct)}">均 ${fmtSigned(grp.avg_pct, 2, "%")}</span>
        </div>
        <div style="position:relative;width:100%;height:${boxH};background:#0f172a;border-radius:8px;overflow:hidden;">
          ${tilesHtml}
        </div>
      </div>`;
  }).join("");

  box.innerHTML = `
    <div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:6px;margin:0 0 10px;">
      <span class="status-note" style="margin:0;">大小＝市值權重｜點方塊看報價</span>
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
    ${cardsHtml}`;
}

async function loadUsHeatmap(forceRefresh = false) {
  const box = document.getElementById("usHeatmapContainer");
  if (!box) return;
  const cacheKey = "us_heatmap_v2";
  let shownStale = false;
  if (!forceRefresh) {
    const cached = readLocalCache(cacheKey);
    if (cached) {
      renderUsHeatmap(cached.data);
      if (cached.fresh) return;
      shownStale = true;
    }
  }
  if (!shownStale) {
    box.innerHTML = `<div class="card"><div class="loading">⏳ 載入美股那斯達克 ＆ 費半熱力圖中...</div></div>`;
  }
  try {
    const res = await fetch(`/api/us-heatmap${forceRefresh ? "?refresh=true" : ""}`);
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "載入美股熱力圖失敗");
    writeLocalCache(cacheKey, data, Date.now() + 10 * 60 * 1000);
    renderUsHeatmap(data);
  } catch (err) {
    if (!shownStale && !isNavAbortError(err)) {
      box.innerHTML = `<div class="card"><div class="error-msg">${escapeHtml(err.message)}</div></div>`;
    }
  }
}

// Squarified Treemap layout (returns [{item, x, y, w, h}] in percentage 0..100)
