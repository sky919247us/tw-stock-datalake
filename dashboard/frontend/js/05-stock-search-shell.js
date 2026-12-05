async function searchStock(queryText, forceRefresh = false, marketHint = "", nameHint = "") {
  const q = (queryText ?? document.getElementById("stockInput").value).trim();
  if (!q) return;
  const sampleChips = document.getElementById("stockSampleChips");
  if (sampleChips) sampleChips.style.display = "none";
  // A newer search makes this one stale: its late response must not redraw the page.
  const mySeq = ++stockSearchSeq;
  const isStale = () => mySeq !== stockSearchSeq;
  document.getElementById("stockInput").value = q;
  const box = document.getElementById("stockResult");

  const cacheKey = `stock:${q}:${currentQueryDate || "latest"}`;
  let shownStale = false;
  if (!forceRefresh) {
    const cached = readLocalCache(cacheKey);
    if (cached) {
      renderStockResult(cached.data, true);
      if (cached.fresh) return;
      shownStale = true;
    }
  }

  // If we know the stock code (e.g. clicked from ranking or quick chip), render K-line shell immediately in parallel!
  const isCodeLike = /^[0-9A-Za-z]{4,6}$/.test(q);
  if (!shownStale) {
    if (isCodeLike) {
      const mLabel = marketHint === "TWSE" ? "上市" : marketHint === "TPEX" ? "上櫃" : "";
      const mCls = marketHint === "TWSE" ? "twse" : "tpex";
      box.innerHTML = `
        <div style="display:flex;align-items:center;gap:10px;margin-bottom:12px;">
          <span style="font-size:1.2rem;font-weight:700;">${q} ${nameHint || ""}</span>
          ${mLabel ? `<span class="badge ${mCls}">${mLabel}</span>` : ""}
          <span class="status-note" style="margin:0;">正在載入三大法人與融資資料...</span>
        </div>
        ${buildStockSubTabsAndPanesHtml(q, nameHint || "", marketHint, `<div class="loading">⏳ 載入三大法人與融資融券明細中...</div>`)}`;
      // Switch the "current stock" right away so sub-tabs don't act on the previous stock
      // while the (sometimes slow) chips request is still running.
      const qCode = q.toUpperCase();
      const qIsEtf = /^00/i.test(qCode);
      currentStockMeta = { code: qCode, name: nameHint || "", market: marketHint || "", isEtf: qIsEtf };
      activeBrokerState = { code: qCode, name: nameHint || "", period: "1", open: false };
      activeEtfHoldingsState = { code: qCode, name: nameHint || "", open: false };
      activeReportsState = { code: qCode, name: nameHint || "", open: false };
      activeFundHistCode = "";
  activeDivHistCode = "";
      activeDivHistCode = "";
      activeEventsCode = "";
      activeStockPttCode = "";
      activeKlineCode = "";
      activeIntradayCode = "";
      activeKlineMarket = marketHint || "";
      loadRealtime(q);
      loadStockExtra(qCode, marketHint, false);
      if (qIsEtf) loadStockEtfNav(qCode);
      triggerActiveStockSubLoad();
    } else {
      box.innerHTML = `<div class="loading">⏳ 正在查詢「${q}」的上市／上櫃籌碼與 K 線資料...</div>`;
    }
  }

  const params = new URLSearchParams();
  if (currentQueryDate) params.set("date", currentQueryDate);
  if (marketHint) params.set("market", marketHint);
  if (forceRefresh) params.set("refresh", "true");
  const qs = params.toString() ? `?${params.toString()}` : "";
  const apiUrl = `/api/stock/${encodeURIComponent(q)}${qs}`;
  try {
    let res;
    try {
      res = await fetch(apiUrl);
    } catch (firstErr) {
      if (isNavAbortError(firstErr)) return;
      await new Promise((r) => setTimeout(r, 350));
      res = await fetch(apiUrl);
    }
    const data = await res.json();
    if (isStale()) {
      if (res.ok) {
        writeLocalCache(cacheKey, data, ((data.errors && Object.keys(data.errors).length) || data.fallback ? Date.now() + 2 * 60 * 1000 : getSmartExpireAt(currentQueryDate, data.insti?.date || "", data.margin?.date || "")));
      }
      return;
    }
    if (!res.ok) {
      const suggestions = Array.isArray(data.suggestions) ? data.suggestions : [];
      const hint = data.hint || "";
      const detail = data.detail || "查無資料";
      const chipsHtml = suggestions.length
        ? `<div style="display:flex;flex-wrap:wrap;gap:8px;margin-top:10px;">
            ${suggestions.map((s) => {
              const sName = String(s.name || "").replace(/'/g, "");
              const mCls = s.market === "TWSE" ? "twse" : "tpex";
              return `<button class="chip" style="display:inline-flex;align-items:center;gap:6px;padding:6px 11px;font-size:0.86rem;" onclick="searchStock('${s.code}', false, '${s.market}', '${sName}')">
                <strong>${escapeHtml(s.code)}</strong> ${escapeHtml(s.name)}
                <span class="badge ${mCls}" style="font-size:0.68rem;padding:1px 5px;">${escapeHtml(s.market_label || "")}</span>
              </button>`;
            }).join("")}
          </div>`
        : "";
      activeKlineCode = "";
      // Server/exchange trouble (5xx): say which stock failed and offer a retry
      const isServerErr = res.status >= 500;
      const retryHtml = isServerErr
        ? `<div style="margin-top:8px;"><button class="secondary" onclick="searchStock('${escapeHtml(q).replace(/'/g, "")}', true)">🔄 重試</button></div>` : "";
      box.innerHTML = `
        <div class="error-msg" data-stock-error style="text-align:left;line-height:1.6;">
          <div style="font-weight:700;">${isServerErr ? `查詢「${escapeHtml(q)}」失敗：` : ""}${escapeHtml(detail)}</div>
          ${retryHtml}
          ${hint ? `<div style="margin-top:6px;color:#fde68a;font-size:0.88rem;">${escapeHtml(hint)}</div>` : ""}
          ${chipsHtml}
        </div>`;
      return;
    }
    writeLocalCache(
      cacheKey,
      data,
      ((data.errors && Object.keys(data.errors).length) || data.fallback ? Date.now() + 2 * 60 * 1000 : getSmartExpireAt(currentQueryDate, data.insti?.date || "", data.margin?.date || ""))
    );
    // Only update chip cards if stock shell for the same code is already mounted!
    const chipContainer = document.getElementById("stockChipCards");
    if (chipContainer && currentStockMeta.code === data.code) {
      renderStockChipsOnly(data, false);
    } else {
      renderStockResult(data, false);
    }
  } catch (err) {
    if (isNavAbortError(err) || isStale()) return;
    const safeQ = escapeHtml(q).replace(/'/g, "");
    const safeN = String(nameHint || "").replace(/'/g, "");
    const errHtml = `<div class="error-msg">${escapeHtml(err.message || "連線逾時，請重試")} <button class="btn-expand" style="margin-left:8px;" onclick="searchStock('${safeQ}', true, '${marketHint || ""}', '${safeN}')">重試</button></div>`;
    const chipContainer = document.getElementById("stockChipCards");
    if (chipContainer) {
      chipContainer.innerHTML = errHtml;
    } else if (!shownStale) {
      box.innerHTML = errHtml;
    }
  }
}

const MA_CONFIGS = [
  { period: 5, label: "5日", color: "#facc15" },
  { period: 10, label: "10日", color: "#22d3ee" },
  { period: 20, label: "20日", color: "#c084fc" },
  { period: 60, label: "60日", color: "#2dd4bf" },
];
const LONG_MA_CONFIGS = [
  { period: 120, label: "120", color: "#ec4899" },
  { period: 240, label: "240", color: "#f97316" },
];
let showKlineLongMa = (() => {
  try { return localStorage.getItem("twstock_kline_long_ma") === "1"; } catch { return false; }
})();
let showKlineKd = (() => {
  try { return localStorage.getItem("twstock_kline_kd") === "1"; } catch { return false; }
})();
let showKlineMacd = (() => {
  try { return localStorage.getItem("twstock_kline_macd") === "1"; } catch { return false; }
})();
let activeKlineData = null;
let activeKdChart = null;
let activeMacdChart = null;

function getActiveMaConfigs() {
  return showKlineLongMa ? [...MA_CONFIGS, ...LONG_MA_CONFIGS] : MA_CONFIGS;
}

function toggleKlineLongMa(checked) {
  showKlineLongMa = typeof checked === "boolean" ? checked : !showKlineLongMa;
  try { localStorage.setItem("twstock_kline_long_ma", showKlineLongMa ? "1" : "0"); } catch {}
  if (activeKlineData) drawKlineChart(activeKlineData);
}

function toggleKlineSubInd(which, checked) {
  if (which === "kd") {
    showKlineKd = !!checked;
    try { localStorage.setItem("twstock_kline_kd", showKlineKd ? "1" : "0"); } catch {}
  } else if (which === "macd") {
    showKlineMacd = !!checked;
    try { localStorage.setItem("twstock_kline_macd", showKlineMacd ? "1" : "0"); } catch {}
  }
  if (activeKlineData) drawKlineChart(activeKlineData);
}

const KLINE_MODES = {
  "1d": {
    label: "日K",
    unit: "日",
    fetchRange: "2y",
    defaultRange: "1mo",
    ranges: [["1mo", "1個月", 24], ["3mo", "3個月", 65], ["6mo", "6個月", 130], ["1y", "1年", 250]],
  },
  "1wk": {
    label: "週K",
    unit: "週",
    fetchRange: "10y",
    defaultRange: "6mo",
    ranges: [["6mo", "6個月", 26], ["1y", "1年", 52], ["3y", "3年", 156], ["5y", "5年", 260]],
  },
  "1mo": {
    label: "月K",
    unit: "月",
    fetchRange: "max",
    defaultRange: "2y",
    ranges: [["2y", "2年", 24], ["5y", "5年", 60], ["10y", "10年", 120]],
  },
};

function buildKlineMaBadgesHtml(iv) {
  const unit = (KLINE_MODES[iv] || KLINE_MODES["1d"]).unit;
  return getActiveMaConfigs().map(
    (m) => `<span style="font-size:0.78rem;color:${m.color};font-weight:600;white-space:nowrap;">● ${m.period}${unit}</span>`
  ).join(" ");
}

function buildKlineRangeTabsHtml(iv, activeRange) {
  const mode = KLINE_MODES[iv] || KLINE_MODES["1d"];
  return mode.ranges.map(([k, lbl]) =>
    `<button class="tab ${activeRange === k ? "active" : ""}" data-range="${k}" onclick="switchKlineRange('${k}')">${lbl}</button>`
  ).join("");
}

function buildKlineShellHtml(code, name, market) {
  const iv = currentKlineInterval || "1d";
  const mode = KLINE_MODES[iv] || KLINE_MODES["1d"];
  if (!mode.ranges.some(([k]) => k === currentKlineRange)) currentKlineRange = mode.defaultRange;
  return `
    <div class="kline-wrap">
      <div class="kline-header">
        <div class="kline-header-left">
          <div class="tabs" id="klineIntervalTabs">
            <button class="tab ${iv === "1d" ? "active" : ""}" data-iv="1d" onclick="switchKlineInterval('1d')">日K</button>
            <button class="tab ${iv === "1wk" ? "active" : ""}" data-iv="1wk" onclick="switchKlineInterval('1wk')">週K</button>
            <button class="tab ${iv === "1mo" ? "active" : ""}" data-iv="1mo" onclick="switchKlineInterval('1mo')">月K</button>
          </div>
        </div>
        <div class="tabs" id="klineRangeTabs">${buildKlineRangeTabsHtml(iv, currentKlineRange)}</div>
      </div>
      <div style="display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin:-2px 0 8px;">
        <span style="font-size:0.78rem;color:var(--muted);font-weight:600;">指標</span>
        <label style="font-size:0.8rem;color:var(--muted);display:inline-flex;align-items:center;gap:4px;cursor:pointer;white-space:nowrap;user-select:none;">
          <input type="checkbox" id="chkKlineLongMa" ${showKlineLongMa ? "checked" : ""} onchange="toggleKlineLongMa(this.checked)" />
          120/240均線
        </label>
        <label style="font-size:0.8rem;color:var(--muted);display:inline-flex;align-items:center;gap:4px;cursor:pointer;white-space:nowrap;user-select:none;">
          <input type="checkbox" id="chkKlineKd" ${showKlineKd ? "checked" : ""} onchange="toggleKlineSubInd('kd', this.checked)" />
          KD
        </label>
        <label style="font-size:0.8rem;color:var(--muted);display:inline-flex;align-items:center;gap:4px;cursor:pointer;white-space:nowrap;user-select:none;">
          <input type="checkbox" id="chkKlineMacd" ${showKlineMacd ? "checked" : ""} onchange="toggleKlineSubInd('macd', this.checked)" />
          MACD
        </label>
      </div>
      <div class="kline-legend" id="klineLegend">載入 K 線資料中...</div>
      <div class="kline-canvas" id="klineChart"></div>
      <div id="klineKdWrap" style="display:none;margin-top:8px;">
        <div id="klineKdLegend" style="font-size:0.75rem;color:var(--muted);margin-bottom:3px;font-variant-numeric:tabular-nums;"></div>
        <div class="kline-canvas" id="klineKdChart" style="height:120px;"></div>
      </div>
      <div id="klineMacdWrap" style="display:none;margin-top:8px;">
        <div id="klineMacdLegend" style="font-size:0.75rem;color:var(--muted);margin-bottom:3px;font-variant-numeric:tabular-nums;"></div>
        <div class="kline-canvas" id="klineMacdChart" style="height:120px;"></div>
      </div>
      <div style="text-align:right;font-size:0.7rem;color:var(--muted);margin-top:4px;opacity:0.75;">圖表引擎：<a href="https://www.tradingview.com/" target="_blank" rel="noopener noreferrer" style="color:inherit;">TradingView Lightweight Charts</a></div>
    </div>`;
}

function buildIntradayShellHtml(code) {
  return `
    <div class="kline-wrap" style="margin-top:0;padding-top:0;border-top:none;">
      <div class="kline-header" style="margin-bottom:6px;">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
          <span style="font-weight:700;font-size:0.9rem;">當日分時走勢</span>
          <span class="badge" id="intradayDateBadge">-</span>
          <span id="intradayPrevBadge" style="font-size:0.78rem;color:var(--muted);"></span>
        </div>
        <button class="btn-expand" onclick="loadIntraday('${code}', activeKlineMarket, true)" title="重新整理走勢圖">↻ 更新</button>
      </div>
      <div class="kline-legend" id="intradayLegend">載入當日走勢圖中...</div>
      <div class="kline-five-grid">
        <div class="kline-canvas" id="intradayChart" style="height:auto;">
          <div class="loading" style="padding:60px 12px;text-align:center;">⏳ 載入當日走勢圖中...</div>
        </div>
        <div data-rt-code="${code}" data-rt-mode="five"></div>
      </div>
      <div class="status-note" id="intradaySourceNote" style="margin:6px 0 0;font-size:0.72rem;">走勢圖：載入中｜即時價與五檔：載入中</div>
    </div>`;
}

let chipsHistState = { code: "", name: "", market: "", who: "foreign", days: 20, data: null, names: {} };
const CHIPS_HIST_LABELS = {
  foreign: "外資及陸資",
  trust: "投信",
  dealer: "自營商",
  total: "三大法人合計",
  margin: "融資增減",
  short: "融券增減",
  day_trading: "現股當沖張數",
  tdcc: "千張大戶持股比例",
};

