function clearSortableClickLock() {
  if (tickerUnlockTimer) clearTimeout(tickerUnlockTimer);
  // SortableJS may leave its internal document-level ignoreNextClick=true when a drag
  // ends without changing position (no trailing click fires), swallowing the next click
  // anywhere on the page (e.g. top nav tabs). Dispatching a harmless click directly on
  // document consumes only SortableJS's capture lock without triggering element onclicks.
  tickerUnlockTimer = setTimeout(() => {
    tickerUnlockTimer = null;
    document.dispatchEvent(new MouseEvent("click", { bubbles: true, cancelable: true }));
    tickerDragging = false;
    if (tickerRenderPending) {
      tickerRenderPending = false;
      renderGlobalTickerBar();
    }
  }, 60);
}

function getSavedTickerOrder() {
  try {
    const arr = JSON.parse(localStorage.getItem(TICKER_ORDER_KEY) || "[]");
    return Array.isArray(arr) ? arr.filter((x) => typeof x === "string" && x) : [];
  } catch {
    return [];
  }
}

function saveTickerOrder(visibleKeys) {
  const prev = getSavedTickerOrder();
  const visSet = new Set(visibleKeys);
  let merged = [];
  let vIdx = 0;
  for (const k of prev) {
    if (visSet.has(k)) {
      if (vIdx < visibleKeys.length) merged.push(visibleKeys[vIdx++]);
    } else {
      merged.push(k);
    }
  }
  while (vIdx < visibleKeys.length) {
    const k = visibleKeys[vIdx++];
    if (!merged.includes(k)) merged.push(k);
  }
  try { localStorage.setItem(TICKER_ORDER_KEY, JSON.stringify(merged)); } catch {}
}

function resetTickerOrder() {
  try { localStorage.removeItem(TICKER_ORDER_KEY); } catch {}
  renderGlobalTickerBar();
}

function onTickerCardClick(idx) {
  if (tickerDragging) return;
  openSparkModal(idx);
}

function renderGlobalTickerBar() {
  if (tickerDragging) {
    tickerRenderPending = true;
    return;
  }
  const bar = document.getElementById("globalTickerBar");
  if (!bar) return;
  const entries = [];
  const addCard = (tkey, htmlFn, meta) => {
    entries.push({ tkey, htmlFn, meta });
  };
  const taiexSvg = (chg) => taiexSpark?.spark?.length >= 2 ? renderSparklineSvg(taiexSpark.spark, taiexSpark.prev, chg) : "";
  const tpexSvg = (chg) => tpexSpark?.spark?.length >= 2 ? renderSparklineSvg(tpexSpark.spark, tpexSpark.prev, chg) : "";
  if (realtimeData.taiex?.available) {
    const t = realtimeData.taiex;
    const title = `🇹🇼 加權即時 (${t.time || t.date})`;
    addCard("taiex", (idx) => `
      <div class="ticker-item" data-tkey="taiex" style="border-color:rgba(16,185,129,0.5);cursor:pointer;" onclick="onTickerCardClick(${idx})" title="點擊放大走勢圖；拖曳可排序">
        <div class="ticker-label">${title}</div>
        <div class="ticker-body">
          <div class="ticker-info">
            <div class="ticker-val">${fmtNum(t.price, 2)}</div>
            <div class="ticker-chg ${clsOf(t.change)}">${fmtSigned(t.change, 2)} (${fmtSigned(t.pct, 2, "%")})</div>
          </div>
          ${taiexSvg(t.change)}
        </div>
      </div>`, { title, price: t.price, change: t.change, pct: t.pct, prev: taiexSpark?.prev ?? (t.price - t.change), points: taiexSpark?.spark || [], times: taiexSpark?.spark_ts || [], dec: 2, unit: "" });
  } else if (pulseData?.taiex?.available) {
    const t = pulseData.taiex;
    const title = `🇹🇼 加權指數 (${t.date || "-"})`;
    addCard("taiex", (idx) => `
      <div class="ticker-item" data-tkey="taiex" style="cursor:pointer;" onclick="onTickerCardClick(${idx})" title="點擊放大走勢圖；拖曳可排序">
        <div class="ticker-label">${title}</div>
        <div class="ticker-body">
          <div class="ticker-info">
            <div class="ticker-val">${fmtNum(t.close, 2)}</div>
            <div class="ticker-chg ${clsOf(t.change)}">${fmtSigned(t.change, 2)} (${fmtSigned(t.pct, 2, "%")})</div>
          </div>
          ${taiexSvg(t.change)}
        </div>
      </div>`, { title, price: t.close, change: t.change, pct: t.pct, prev: taiexSpark?.prev ?? (t.close - t.change), points: taiexSpark?.spark || [], times: taiexSpark?.spark_ts || [], dec: 2, unit: "" });
  }
  if (realtimeData.tpex?.available) {
    const p = realtimeData.tpex;
    const title = `🇹🇼 櫃買即時 (${p.time || p.date})`;
    addCard("tpex", (idx) => `
      <div class="ticker-item" data-tkey="tpex" style="border-color:rgba(16,185,129,0.5);cursor:pointer;" onclick="onTickerCardClick(${idx})" title="點擊放大走勢圖；拖曳可排序">
        <div class="ticker-label">${title}</div>
        <div class="ticker-body">
          <div class="ticker-info">
            <div class="ticker-val">${fmtNum(p.price, 2)}</div>
            <div class="ticker-chg ${clsOf(p.change)}">${fmtSigned(p.change, 2)} (${fmtSigned(p.pct, 2, "%")})</div>
          </div>
          ${tpexSvg(p.change)}
        </div>
      </div>`, { title, price: p.price, change: p.change, pct: p.pct, prev: tpexSpark?.prev ?? (p.price - p.change), points: tpexSpark?.spark || [], times: tpexSpark?.spark_ts || [], dec: 2, unit: "" });
  } else if (pulseData?.tpex_index?.available) {
    const p = pulseData.tpex_index;
    const title = `🇹🇼 櫃買指數 (${p.date || "-"})`;
    addCard("tpex", (idx) => `
      <div class="ticker-item" data-tkey="tpex" style="cursor:pointer;" onclick="onTickerCardClick(${idx})" title="點擊放大走勢圖；拖曳可排序">
        <div class="ticker-label">${title}</div>
        <div class="ticker-body">
          <div class="ticker-info">
            <div class="ticker-val">${fmtNum(p.close, 2)}</div>
            <div class="ticker-chg ${clsOf(p.change)}">${fmtSigned(p.change, 2)} (${fmtSigned(p.pct, 2, "%")})</div>
          </div>
          ${tpexSvg(p.change)}
        </div>
      </div>`, { title, price: p.close, change: p.change, pct: p.pct, prev: tpexSpark?.prev ?? (p.close - p.change), points: tpexSpark?.spark || [], times: tpexSpark?.spark_ts || [], dec: 2, unit: "" });
  }
  const pushTxfCard = (x, icon, tkey) => {
    if (!x?.available) return;
    const title = `${icon} 台指期${x.session} (${x.closed && !x.pending ? "收盤 " : ""}${x.time || "-"})`;
    addCard(tkey, (idx) => `
      <div class="ticker-item" data-tkey="${tkey}" style="border-color:rgba(16,185,129,0.5);cursor:pointer;" onclick="onTickerCardClick(${idx})" title="點擊放大走勢圖；拖曳可排序">
        <div class="ticker-label">${title}</div>
        <div class="ticker-body">
          <div class="ticker-info">
            <div class="ticker-val">${fmtNum(x.price, 0)}</div>
            <div class="ticker-chg ${x.pending ? "neutral" : clsOf(x.change)}">${x.pending ? `參考價（${x.open_label || (x.session === "日盤" ? "08:45 開盤" : "15:00 開盤")}）` : `${fmtSigned(x.change, 0)} (${fmtSigned(x.pct, 2, "%")})`}</div>
          </div>
          ${renderSparklineSvg(x.spark, x.prev, x.change)}
        </div>
      </div>`, { title, price: x.price, change: x.change, pct: x.pct, prev: x.prev, points: x.spark || [], times: x.spark_ts || [], dec: 0, unit: "", pending: !!x.pending });
  };
  pushTxfCard(realtimeData.txf_day, "☀️", "txf_day");
  pushTxfCard(realtimeData.txf_night, "🌙", "txf_night");
  const CORE_GLOBAL_SYMS = new Set(["NQ=F", "ES=F", "YM=F", "^N225", "^KS11", "TWD=X"]);
  const isCompact = !!getSectionState()["tickerCompact"];
  const toggleBtn = document.getElementById("btnTickerToggle");
  if (toggleBtn) {
    toggleBtn.textContent = isCompact ? "展開全部指標 ▾" : "精簡顯示 ▴";
  }
  for (const g of globalItems) {
    if (!g.available) continue;
    if (isCompact && !CORE_GLOBAL_SYMS.has(g.symbol)) continue;
    const isYield = g.symbol === "^FVX" || g.symbol === "^TNX" || g.symbol === "^TYX";
    const dec = (g.symbol === "TWD=X" || isYield) ? 3 : (g.symbol === "BTC-USD" ? 0 : 2);
    const unit = isYield ? "%" : "";
    const svg = renderSparklineSvg(g.spark, g.prev, g.change);
    const title = `${g.label}${g.date ? ` (${g.date})` : ""}`;
    addCard(g.symbol, (idx) => `
      <div class="ticker-item" data-tkey="${escapeHtml(g.symbol)}" style="cursor:pointer;" onclick="onTickerCardClick(${idx})" title="點擊放大走勢圖；拖曳可排序">
        <div class="ticker-label">${title}</div>
        <div class="ticker-body">
          <div class="ticker-info">
            <div class="ticker-val">${fmtNum(g.price, dec)}${unit}</div>
            <div class="ticker-chg ${clsOf(g.change)}">${fmtSigned(g.change, dec)}${unit} (${fmtSigned(g.change_pct, 2, "%")})</div>
          </div>
          ${svg}
        </div>
      </div>`, { title, price: g.price, change: g.change, pct: g.change_pct, prev: g.prev, points: g.spark || [], times: g.spark_ts || [], dec, unit });
  }
  const savedOrder = getSavedTickerOrder();
  if (savedOrder.length && entries.length) {
    const rankMap = new Map(savedOrder.map((k, i) => [k, i]));
    entries.sort((a, b) => {
      const ra = rankMap.has(a.tkey) ? rankMap.get(a.tkey) : 9999;
      const rb = rankMap.has(b.tkey) ? rankMap.get(b.tkey) : 9999;
      return ra - rb;
    });
  }
  tickerChartList = [];
  const cards = entries.map((e) => {
    const idx = tickerChartList.length;
    tickerChartList.push(e.meta);
    return e.htmlFn(idx);
  });
  if (cards.length) {
    bar.innerHTML = cards.join("");
    if (typeof Sortable !== "undefined" && !bar._sortable) {
      bar._sortable = Sortable.create(bar, {
        animation: 150,
        delay: 300,
        delayOnTouchOnly: true,
        touchStartThreshold: 8,
        ghostClass: "ticker-ghost",
        chosenClass: "ticker-chosen",
        onStart: () => {
          if (tickerUnlockTimer) {
            clearTimeout(tickerUnlockTimer);
            tickerUnlockTimer = null;
          }
          tickerDragging = true;
        },
        onEnd: (evt) => {
          if (!evt || evt.oldIndex !== evt.newIndex) {
            const keys = [...bar.querySelectorAll(".ticker-item[data-tkey]")].map((el) => el.dataset.tkey);
            saveTickerOrder(keys);
          }
          clearSortableClickLock();
        },
        onUnchoose: () => {
          clearSortableClickLock();
        },
      });
    }
  }
}

async function loadRealtime(extraCode = "", showBtnStatus = false) {
  const btn = showBtnStatus ? document.getElementById("btnRealtime") : null;
  if (btn) btn.textContent = "更新中...";
  try {
    const codes = [...getWatchlist()];
    if (activeKlineCode) codes.push(activeKlineCode);
    if (extraCode) codes.push(extraCode);
    const uniq = [...new Set(codes.filter(Boolean))];
    const qs = uniq.length ? `?codes=${encodeURIComponent(uniq.join(","))}` : "";
    const res = await fetch(`/api/realtime${qs}`);
    const data = await res.json();
    if (!res.ok) return;
    realtimeData = {
      taiex: data.taiex || realtimeData.taiex,
      tpex: data.tpex || realtimeData.tpex,
      txf_day: data.txf_day?.available ? data.txf_day : realtimeData.txf_day,
      txf_night: data.txf_night?.available ? data.txf_night : realtimeData.txf_night,
      stocks: { ...realtimeData.stocks, ...(data.stocks || {}) },
    };
    if (realtimeData.txf_day || realtimeData.txf_night) {
      writeLocalCache("txf_last_v1", { day: realtimeData.txf_day, night: realtimeData.txf_night }, Date.now() + 20 * 60 * 60 * 1000);
    }
    renderGlobalTickerBar();
    updateRealtimeSlots();
  } catch {} finally {
    if (btn) btn.textContent = "更新即時資料";
  }
}

function formatRtInline(code) {
  const q = realtimeData.stocks[code];
  if (!q || !q.available) return "-";
  return `<strong class="${clsOf(q.change)}">${fmtNum(q.price, 2)}</strong> <span class="${clsOf(q.change)}" style="font-size:0.78rem;">(${fmtSigned(q.pct, 2, "%")})</span>`;
}

function renderFiveLevelHtml(q) {
  const bids = q.bids || [];
  const asks = q.asks || [];
  if (!bids.length && !asks.length) return "";
  const totalBidVol = bids.reduce((s, x) => s + (x.vol || 0), 0);
  const totalAskVol = asks.reduce((s, x) => s + (x.vol || 0), 0);
  const bidPct = totalBidVol + totalAskVol > 0 ? Math.round((totalBidVol / (totalBidVol + totalAskVol)) * 100) : 50;
  const askPct = 100 - bidPct;
  const maxVol = Math.max(
    1,
    ...bids.map((x) => x.vol || 0),
    ...asks.map((x) => x.vol || 0)
  );
  const pCls = (p) => (q.prev > 0 ? clsOf(p - q.prev) : "neutral");
  const bidRows = [0, 1, 2, 3, 4].map((i) => {
    const b = bids[i];
    if (!b) return `<div class="five-row"><span style="color:var(--muted);">-</span><span>-</span></div>`;
    const w = Math.round((b.vol / maxVol) * 100);
    return `
      <div class="five-row">
        <div class="five-bar bid" style="width:${w}%;"></div>
        <span style="color:var(--muted);">${fmtNum(b.vol)}</span>
        <strong class="${pCls(b.price)}">${fmtNum(b.price, 2)}</strong>
      </div>`;
  }).join("");

  const askRows = [0, 1, 2, 3, 4].map((i) => {
    const a = asks[i];
    if (!a) return `<div class="five-row"><span>-</span><span style="color:var(--muted);">-</span></div>`;
    const w = Math.round((a.vol / maxVol) * 100);
    return `
      <div class="five-row">
        <div class="five-bar ask" style="width:${w}%;"></div>
        <strong class="${pCls(a.price)}">${fmtNum(a.price, 2)}</strong>
        <span style="color:var(--muted);">${fmtNum(a.vol)}</span>
      </div>`;
  }).join("");

  const miniItem = (lbl, val, cls = "neutral") =>
    `<div style="display:flex;justify-content:space-between;font-size:0.75rem;padding:2px 4px;">
      <span style="color:var(--muted);">${lbl}</span>
      <strong class="${cls}">${val}</strong>
    </div>`;

  const bestBid = bids[0]?.price || 0;
  const bestAsk = asks[0]?.price || 0;
  const tickSide = bestAsk > 0 && q.price >= bestAsk
    ? `<span style="padding:0 5px;border-radius:4px;font-size:0.68rem;font-weight:700;background:rgba(239,68,68,0.18);color:#fca5a5;">外盤</span>`
    : bestBid > 0 && q.price <= bestBid
      ? `<span style="padding:0 5px;border-radius:4px;font-size:0.68rem;font-weight:700;background:rgba(16,185,129,0.18);color:#6ee7b7;">內盤</span>`
      : "";
  const lastTickBar = `
    <div style="margin-top:8px;padding:6px 8px;border-radius:6px;background:rgba(15,23,42,0.68);border:1px solid var(--border);display:flex;align-items:center;justify-content:space-between;gap:6px;font-size:0.75rem;font-variant-numeric:tabular-nums;">
      <span style="color:var(--muted);white-space:nowrap;">最後成交 <span style="color:#cbd5e1;">${escapeHtml(q.time_sec || q.time || "-")}</span></span>
      <span style="display:flex;align-items:center;gap:6px;white-space:nowrap;">
        <strong class="${clsOf(q.change)}">${fmtNum(q.price, 2)}</strong>
        <span style="color:var(--text);font-weight:600;">${q.last_vol ? `${fmtNum(q.last_vol)} 張` : "-"}</span>
        ${tickSide}
      </span>
    </div>`;

  return `
    <div class="five-box">
      <div>
        <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:6px;gap:6px;">
          <span style="font-weight:700;font-size:0.82rem;">即時盤口明細 (${q.time})</span>
          <button class="btn-expand" style="padding:1px 7px;font-size:0.7rem;" onclick="loadRealtime('${q.code}')">🔄 更新</button>
        </div>
        <div style="display:flex;align-items:baseline;justify-content:space-between;padding:4px 6px;background:var(--surface);border-radius:6px;margin-bottom:6px;">
          <strong class="${clsOf(q.change)}" style="font-size:1.18rem;">${fmtNum(q.price, 2)}</strong>
          <span class="${clsOf(q.change)}" style="font-size:0.8rem;font-weight:600;">${fmtSigned(q.change, 2)} (${fmtSigned(q.pct, 2, "%")})</span>
        </div>
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:2px 8px;margin-bottom:8px;padding:4px;background:rgba(30,41,59,0.6);border-radius:6px;">
          ${miniItem("開盤", q.open ? fmtNum(q.open, 2) : "-", pCls(q.open))}
          ${miniItem("昨收", fmtNum(q.prev, 2))}
          ${miniItem("最高", q.high ? fmtNum(q.high, 2) : "-", pCls(q.high))}
          ${miniItem("最低", q.low ? fmtNum(q.low, 2) : "-", pCls(q.low))}
          ${miniItem("總量", `${fmtNum(q.volume)} 張`)}
          ${miniItem("單量", q.last_vol ? `${fmtNum(q.last_vol)} 張` : "-")}
          ${miniItem("漲停", q.limit_up ? fmtNum(q.limit_up, 2) : "-", "up")}
          ${miniItem("跌停", q.limit_down ? fmtNum(q.limit_down, 2) : "-", "down")}
        </div>
        <div style="margin-bottom:8px;">
          <div style="display:flex;justify-content:space-between;font-size:0.72rem;margin-bottom:3px;">
            <span class="up">委買 ${fmtNum(totalBidVol)} 張 (${bidPct}%)</span>
            <span class="down">委賣 ${fmtNum(totalAskVol)} 張 (${askPct}%)</span>
          </div>
          <div style="display:flex;height:6px;border-radius:999px;overflow:hidden;background:#1e293b;">
            <div style="width:${bidPct}%;background:#ef4444;"></div>
            <div style="width:${askPct}%;background:#10b981;"></div>
          </div>
        </div>
      </div>
      <div class="five-grid">
        <div><div class="five-col-head"><span>委買量</span><span>買價</span></div>${bidRows}</div>
        <div><div class="five-col-head"><span>賣價</span><span>委賣量</span></div>${askRows}</div>
      </div>
      ${lastTickBar}
    </div>`;
}

// TWSE tick size by price level (stocks / ETFs)
function twTick(p, isEtf) {
  if (isEtf) return p < 50 ? 0.01 : 0.05;
  if (p < 10) return 0.01;
  if (p < 50) return 0.05;
  if (p < 100) return 0.1;
  if (p < 500) return 0.5;
  if (p < 1000) return 1;
  return 5;
}

// Limit-up = prev × 1.1 rounded DOWN to the tick; limit-down = prev × 0.9 rounded UP to the tick
function calcLimitPrices(prev, isEtf) {
  if (!(prev > 0)) return { up: 0, down: 0 };
  const rawUp = prev * 1.1, rawDn = prev * 0.9;
  const tu = twTick(rawUp, isEtf), td = twTick(rawDn, isEtf);
  const up = Math.floor(+(rawUp / tu).toFixed(6)) * tu;
  const down = Math.ceil(+(rawDn / td).toFixed(6)) * td;
  return { up: +up.toFixed(2), down: +down.toFixed(2) };
}

// " lim-up" / " lim-down" / "" — uses exchange-provided limit prices when available
function limitCls(price, prev, code, upHint = 0, downHint = 0) {
  const p = Number(price) || 0;
  if (!(p > 0)) return "";
  const calc = calcLimitPrices(Number(prev) || 0, /^00/.test(String(code || "")));
  const up = Number(upHint) > 0 ? Number(upHint) : calc.up;
  const down = Number(downHint) > 0 ? Number(downHint) : calc.down;
  if (up > 0 && Math.abs(p - up) < 0.005) return " lim-up";
  if (down > 0 && Math.abs(p - down) < 0.005) return " lim-down";
  return "";
}

function applyLimitClass(el, cls) {
  if (!el) return;
  el.classList.remove("lim-up", "lim-down");
  if (cls) el.classList.add(cls.trim());
}

// "資料來源" line under the stock's intraday chart: shows what each part is actually using now
var intradaySourceState = { code: "", chart: "" };
function updateIntradaySourceNote() {
  const sn = document.getElementById("intradaySourceNote");
  if (!sn) return;
  const chart = intradaySourceState.chart === "yahoo_finance"
    ? "Yahoo Finance（約延遲 20 分鐘，即時來源暫時抓不到）"
    : intradaySourceState.chart === "yahoo_tw" ? "Yahoo 台股（即時，約延遲 1 秒）" : "載入中";
  const q = (typeof realtimeData !== "undefined" && realtimeData.stocks) ? realtimeData.stocks[intradaySourceState.code] : null;
  const quote = !q || !q.available ? "載入中"
    : q.source === "yahoo" ? "Yahoo 台股（證交所即時系統暫時連不到，無五檔）" : "證交所盤中即時系統";
  sn.textContent = `走勢圖：${chart}｜即時價與五檔：${quote}`;
}

function updateRealtimeSlots() {
  try { updateIntradaySourceNote(); } catch {}
  document.querySelectorAll("[data-lim-code]").forEach((el) => {
    const q = realtimeData.stocks[el.getAttribute("data-lim-code")];
    if (q && q.available) applyLimitClass(el, limitCls(q.price, q.prev, q.code, q.limit_up, q.limit_down));
    // Watchlist placeholder showing only the code: fill in the name from the live quote
    if (q && q.name && el.textContent.trim() === el.getAttribute("data-lim-code")) el.textContent = q.name;
  });
  document.querySelectorAll("[data-rt-code]").forEach((el) => {
    const c = el.getAttribute("data-rt-code");
    const q = realtimeData.stocks[c];
    if (!q || !q.available) return;
    const mode = el.getAttribute("data-rt-mode");
    if (mode === "pill") {
      el.innerHTML = `即時 <strong class="${clsOf(q.change)}">${fmtNum(q.price, 2)}</strong> <span class="${clsOf(q.change)}">(${fmtSigned(q.change, 2)} / ${fmtSigned(q.pct, 2, "%")})</span> <span style="color:var(--muted);font-size:0.75rem;">量 ${fmtNum(q.volume)} 張 @${q.time}</span>`;
    } else if (mode === "five") {
      el.innerHTML = renderFiveLevelHtml(q);
    } else {
      el.innerHTML = formatRtInline(c);
    }
  });
}

