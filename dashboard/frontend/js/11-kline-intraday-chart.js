function renderIntradayChart(data) {
  const box = document.getElementById("intradayChart");
  const legend = document.getElementById("intradayLegend");
  const dtBadge = document.getElementById("intradayDateBadge");
  const prevBadge = document.getElementById("intradayPrevBadge");
  if (!box) return;

  const pts = Array.isArray(data?.points) ? data.points : [];
  if (dtBadge) dtBadge.textContent = data?.date || "-";
  const prev = Number(data?.prev_close || 0);
  if (prevBadge) prevBadge.textContent = prev > 0 ? `昨收 ${fmtNum(prev, 2)}` : "";

  if (!pts.length) {
    box.innerHTML = `<div class="status-note" style="padding:28px 12px;text-align:center;">目前無當日分時走勢資料。</div>`;
    if (legend) legend.textContent = "目前無當日分時走勢資料。";
    return;
  }

  const W = 540, H = 340;
  const padL = 10, padR = 72, padT = 16;
  const priceTop = padT, priceBot = 232, priceH = priceBot - priceTop;
  const volTop = 264, volBot = 318, volH = volBot - volTop;
  const plotW = W - padL - padR;

  const high = Math.max(...pts.map((p) => p.p), prev || pts[0].p);
  const low = Math.min(...pts.map((p) => p.p), prev || pts[0].p);
  const refP = prev > 0 ? prev : pts[0].p;
  const isEtfCode = /^00/i.test(String(data?.code || ""));
  const twTick = (p) => {
    if (isEtfCode) return p < 50 ? 0.01 : 0.05;
    if (p < 10) return 0.01;
    if (p < 50) return 0.05;
    if (p < 100) return 0.1;
    if (p < 500) return 0.5;
    if (p < 1000) return 1;
    return 5;
  };
  const tick = twTick(refP);
  const priceDec = tick >= 1 ? 0 : (tick >= 0.1 ? 1 : 2);
  const rawHalf = Math.max(Math.abs(high - refP), Math.abs(refP - low));
  const minHalf = Math.max(refP * 0.012, tick * 2);
  const targetHalf = Math.max(rawHalf * 1.12, minHalf);
  const halfSpan = Number((Math.ceil(targetHalf / tick) * tick).toFixed(2));
  const maxP = Number((refP + halfSpan).toFixed(2));
  const minP = Number(Math.max(tick, refP - halfSpan).toFixed(2));
  const spanP = Math.max(maxP - minP, tick);

  const xOf = (m) => padL + (Math.max(0, Math.min(270, m)) / 270) * plotW;
  const yOf = (p) => priceTop + ((maxP - p) / spanP) * priceH;
  const yRef = yOf(refP);

  const maxVol = Math.max(...pts.map((p) => Number(p.v || 0)), 1);
  const coords = pts.map((pt) => ({ ...pt, x: xOf(pt.m), y: yOf(pt.p) }));
  const lineD = coords.map((c, i) => `${i === 0 ? "M" : "L"}${c.x.toFixed(1)},${c.y.toFixed(1)}`).join(" ");
  const firstC = coords[0];
  const lastC = coords[coords.length - 1];
  const areaD = `${lineD} L${lastC.x.toFixed(1)},${yRef.toFixed(1)} L${firstC.x.toFixed(1)},${yRef.toFixed(1)} Z`;

  // Vertical time gridlines (09:00, 10:00, 11:00, 12:00, 13:00 grid only, 13:30)
  const timeTicks = [[0, "09:00"], [60, "10:00"], [120, "11:00"], [180, "12:00"], [240, ""], [270, "13:30"]];
  const xGridSvg = timeTicks.map(([m, lbl], idx) => {
    const x = xOf(m);
    const anchor = idx === 0 ? "start" : idx === timeTicks.length - 1 ? "end" : "middle";
    return `
      <line x1="${x.toFixed(1)}" y1="${priceTop}" x2="${x.toFixed(1)}" y2="${volBot}" stroke="#334155" stroke-width="0.6" opacity="0.45" />
      ${lbl ? `<text x="${x.toFixed(1)}" y="${H - 5}" text-anchor="${anchor}" fill="#94a3b8" font-size="11" font-family="ui-monospace,Consolas,monospace">${lbl}</text>` : ""}`;
  }).join("");

  // Price Y ticks (max, ref, min)
  const pctOf = (p) => (refP > 0 ? ((p - refP) / refP) * 100 : 0);
  const yLevels = [
    { p: maxP, color: "#fca5a5", bold: false, pos: "top" },
    { p: refP, color: "#cbd5e1", bold: true, pos: "mid" },
    { p: minP, color: "#6ee7b7", bold: false, pos: "bot" },
  ];
  const yGridSvg = yLevels.map((lv) => {
    const y = yOf(lv.p);
    const pct = pctOf(lv.p);
    const pctStr = lv.bold ? "昨收" : `${pct >= 0 ? "+" : ""}${pct.toFixed(1)}%`;
    const yPrice = lv.pos === "bot" ? y - 5 : y + 4;
    const yPct = lv.pos === "bot" ? y + 7 : y + 16;
    return `
      <line x1="${padL}" y1="${y.toFixed(1)}" x2="${padL + plotW}" y2="${y.toFixed(1)}" stroke="${lv.bold ? "#94a3b8" : "#334155"}" stroke-width="${lv.bold ? "1" : "0.7"}" stroke-dasharray="${lv.bold ? "4,3" : "2,3"}" opacity="${lv.bold ? "0.75" : "0.55"}" />
      <text x="${(padL + plotW + 5).toFixed(1)}" y="${yPrice.toFixed(1)}" fill="${lv.color}" font-size="11.5" font-weight="${lv.bold ? "700" : "500"}" font-family="ui-monospace,Consolas,monospace">${fmtNum(lv.p, priceDec)}</text>
      <text x="${(padL + plotW + 5).toFixed(1)}" y="${yPct.toFixed(1)}" fill="${lv.color}" font-size="10" opacity="0.85" font-family="ui-monospace,Consolas,monospace">${pctStr}</text>`;
  }).join("");

  const volBarW = Math.max(1.4, Math.min(3.5, plotW / 270 * 0.72));
  const volBarsSvg = coords.map((c, idx) => {
    const v = Number(c.v || 0);
    if (v <= 0) return "";
    const h = Math.max(1.5, (v / maxVol) * volH);
    const y = volBot - h;
    const prevP = idx > 0 ? coords[idx - 1].p : refP;
    const col = c.p >= prevP ? "rgba(239,68,68,0.52)" : "rgba(16,185,129,0.52)";
    return `<rect x="${(c.x - volBarW / 2).toFixed(1)}" y="${y.toFixed(1)}" width="${volBarW.toFixed(1)}" height="${h.toFixed(1)}" fill="${col}" />`;
  }).join("");

  const lastColor = lastC.p > refP ? "#ef4444" : lastC.p < refP ? "#10b981" : "#e2e8f0";
  const uid = `id_${Date.now().toString(36)}`;
  box.style.display = "block";
  box.innerHTML = `
    <svg id="intradaySvg" viewBox="0 0 ${W} ${H}" style="width:100%;height:auto;display:block;touch-action:pan-y;user-select:none;">
      <defs>
        <linearGradient id="${uid}_up" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stop-color="#ef4444" stop-opacity="0.32" />
          <stop offset="100%" stop-color="#ef4444" stop-opacity="0.02" />
        </linearGradient>
        <linearGradient id="${uid}_dn" x1="0" y1="1" x2="0" y2="0">
          <stop offset="0%" stop-color="#10b981" stop-opacity="0.32" />
          <stop offset="100%" stop-color="#10b981" stop-opacity="0.02" />
        </linearGradient>
        <clipPath id="${uid}_clip_up"><rect x="${padL}" y="${priceTop}" width="${plotW}" height="${Math.max(0, yRef - priceTop).toFixed(1)}" /></clipPath>
        <clipPath id="${uid}_clip_dn"><rect x="${padL}" y="${yRef.toFixed(1)}" width="${plotW}" height="${Math.max(0, priceBot - yRef).toFixed(1)}" /></clipPath>
      </defs>
      ${xGridSvg}
      ${yGridSvg}
      <line x1="${padL}" y1="${volTop - 8}" x2="${padL + plotW}" y2="${volTop - 8}" stroke="#334155" stroke-width="0.7" opacity="0.6" />
      <text x="${(padL + plotW + 5).toFixed(1)}" y="${(volTop + 8).toFixed(1)}" fill="#94a3b8" font-size="9.5" font-family="ui-monospace,Consolas,monospace">${fmtNum(maxVol)}張</text>
      ${volBarsSvg}
      <path d="${areaD}" fill="url(#${uid}_up)" clip-path="url(#${uid}_clip_up)" />
      <path d="${areaD}" fill="url(#${uid}_dn)" clip-path="url(#${uid}_clip_dn)" />
      <path d="${lineD}" fill="none" stroke="#ef4444" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round" clip-path="url(#${uid}_clip_up)" />
      <path d="${lineD}" fill="none" stroke="#10b981" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round" clip-path="url(#${uid}_clip_dn)" />
      <circle cx="${lastC.x.toFixed(1)}" cy="${lastC.y.toFixed(1)}" r="3.2" fill="${lastColor}" stroke="#0f172a" stroke-width="1.2" />
      <line id="intradayCrossX" x1="0" y1="${priceTop}" x2="0" y2="${volBot}" stroke="#38bdf8" stroke-width="1" stroke-dasharray="3,2" style="display:none;" />
      <circle id="intradayCrossDot" cx="0" cy="0" r="3.6" fill="#38bdf8" stroke="#0f172a" stroke-width="1.2" style="display:none;" />
    </svg>`;

  const renderLegendPt = (pt) => {
    if (!legend || !pt) return;
    const diff = pt.p - refP;
    const pct = refP > 0 ? (diff / refP) * 100 : 0;
    const cls = diff > 0 ? "up" : diff < 0 ? "down" : "neutral";
    const sign = diff > 0 ? "+" : "";
    legend.innerHTML =
      `<div style="display:flex;flex-wrap:wrap;column-gap:10px;row-gap:2px;">` +
      `<span style="white-space:nowrap;color:#7dd3fc;font-weight:700;">${escapeHtml(pt.t)}</span>` +
      `<span style="white-space:nowrap;">成交 <strong class="${cls}">${fmtNum(pt.p, 2)}</strong></span>` +
      `<span style="white-space:nowrap;">漲跌 <strong class="${cls}">${sign}${fmtNum(diff, 2)} (${sign}${pct.toFixed(2)}%)</strong></span>` +
      `<span style="white-space:nowrap;">分時量 <strong>${fmtNum(pt.v)}</strong>張</span>` +
      `<span style="white-space:nowrap;">最高 <strong class="up">${fmtNum(high, 2)}</strong></span>` +
      `<span style="white-space:nowrap;">最低 <strong class="down">${fmtNum(low, 2)}</strong></span>` +
      `</div>`;
  };
  renderLegendPt(lastC);

  const svg = document.getElementById("intradaySvg");
  const crossX = document.getElementById("intradayCrossX");
  const crossDot = document.getElementById("intradayCrossDot");
  if (svg && crossX && crossDot) {
    const updateHover = (clientX) => {
      const rect = svg.getBoundingClientRect();
      const relX = ((clientX - rect.left) / rect.width) * W;
      let best = coords[0];
      let bestDist = Infinity;
      for (const c of coords) {
        const d = Math.abs(c.x - relX);
        if (d < bestDist) { bestDist = d; best = c; }
      }
      crossX.setAttribute("x1", best.x.toFixed(1));
      crossX.setAttribute("x2", best.x.toFixed(1));
      crossX.style.display = "block";
      crossDot.setAttribute("cx", best.x.toFixed(1));
      crossDot.setAttribute("cy", best.y.toFixed(1));
      crossDot.setAttribute("fill", best.p > refP ? "#ef4444" : best.p < refP ? "#10b981" : "#38bdf8");
      crossDot.style.display = "block";
      renderLegendPt(best);
    };
    svg.addEventListener("pointermove", (e) => updateHover(e.clientX));
    svg.addEventListener("pointerdown", (e) => updateHover(e.clientX));
    svg.addEventListener("pointerleave", () => {
      crossX.style.display = "none";
      crossDot.style.display = "none";
      renderLegendPt(lastC);
    });
  }
}

async function loadIntraday(code, market, forceRefresh = false) {
  const clean = String(code || "").trim().toUpperCase();
  if (!clean) return;
  activeIntradayCode = clean;
  if (market) activeKlineMarket = market;
  const box = document.getElementById("intradayChart");
  const legend = document.getElementById("intradayLegend");
  if (!box) return;

  const cacheKey = `intraday_v1:${clean}`;
  let shownStale = false;
  if (!forceRefresh) {
    const cached = readLocalCache(cacheKey);
    if (cached) {
      renderIntradayChart(cached.data);
      intradaySourceState = { code: clean, chart: cached.data.source || "" };
      updateIntradaySourceNote();
      if (cached.fresh) return;
      shownStale = true;
    }
  }
  if (!shownStale) {
    if (legend) legend.textContent = "載入當日走勢圖中...";
    box.innerHTML = `<div class="loading">⏳ 載入當日走勢圖中...</div>`;
  }

  const qs = new URLSearchParams({ market: activeKlineMarket || "" });
  if (forceRefresh) qs.set("refresh", "true");
  try {
    const res = await fetch(`/api/intraday/${encodeURIComponent(clean)}?${qs.toString()}`);
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "無法載入當日走勢圖");
    const now = new Date();
    const hm = now.getHours() * 100 + now.getMinutes();
    const isTradeHours = now.getDay() >= 1 && now.getDay() <= 5 && hm >= 855 && hm <= 1340;
    const expAt = isTradeHours ? Date.now() + 45 * 1000 : Date.now() + 60 * 60 * 1000;
    writeLocalCache(cacheKey, data, expAt);
    if (activeIntradayCode === clean) {
      renderIntradayChart(data);
      intradaySourceState = { code: clean, chart: data.source || "" };
      updateIntradaySourceNote();
    }
  } catch (err) {
    if (isNavAbortError(err)) return;
    if (!shownStale) {
      if (legend) legend.innerHTML = `<span style="color:#fca5a5;">${escapeHtml(err.message)}</span>`;
      box.innerHTML = `<div class="status-note" style="padding:24px;text-align:center;color:#fca5a5;">${escapeHtml(err.message)}</div>`;
    }
  }
}

async function loadKline(code, market, forceRefresh = false) {
  activeKlineCode = code;
  if (market) activeKlineMarket = market;
  const iv = currentKlineInterval || "1d";
  const mode = KLINE_MODES[iv] || KLINE_MODES["1d"];
  const legend = document.getElementById("klineLegend");
  const container = document.getElementById("klineChart");
  if (!container) return;

  const cacheKey = `kline_v3:${code}:${iv}:${mode.fetchRange}`;
  let shownStale = false;
  if (!forceRefresh) {
    const cached = readLocalCache(cacheKey);
    if (cached) {
      drawKlineChart(cached.data);
      if (cached.fresh) return;
      shownStale = true;
    }
  }

  if (!shownStale && legend) {
    legend.textContent = `載入${mode.label}線圖中...`;
  }

  const qs = new URLSearchParams({ market: activeKlineMarket || "", range: mode.fetchRange, interval: iv });
  if (forceRefresh) qs.set("refresh", "true");
  try {
    const res = await fetch(`/api/kline/${encodeURIComponent(code)}?${qs.toString()}`);
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "無法載入 K 線資料");
    const lastDate = data.bars?.length ? data.bars[data.bars.length - 1].time : "";
    const expAt = iv === "1d"
      ? pulseExpireAt(lastDate)
      : Date.now() + (iv === "1wk" ? 12 : 24) * 60 * 60 * 1000;
    writeLocalCache(cacheKey, data, expAt);
    if (activeKlineCode === code && currentKlineInterval === iv) {
      drawKlineChart(data);
      appendSrcNote(document.getElementById("klineChart")?.parentElement,
        { kline: "Yahoo Finance（約延遲 20 分鐘）", today: data.live_today ? "Yahoo 台股即時分時重算" : "" });
    }
  } catch (err) {
    if (isNavAbortError(err)) return;
    if (!shownStale && legend) {
      legend.innerHTML = `<span style="color:#fca5a5;">${err.message}</span>`;
    }
  }
}

function calcMA(bars, period) {
  const out = [];
  let sum = 0;
  for (let i = 0; i < bars.length; i++) {
    sum += bars[i].close;
    if (i >= period) sum -= bars[i - period].close;
    if (i >= period - 1) {
      out.push({ time: bars[i].time, value: Number((sum / period).toFixed(2)) });
    }
  }
  return out;
}

function calcKD(bars, period = 9) {
  const kArr = [], dArr = [];
  let prevK = 50, prevD = 50;
  for (let i = 0; i < bars.length; i++) {
    const start = Math.max(0, i - period + 1);
    let hi = -Infinity, lo = Infinity;
    for (let j = start; j <= i; j++) {
      if (bars[j].high > hi) hi = bars[j].high;
      if (bars[j].low < lo) lo = bars[j].low;
    }
    const rsv = hi > lo ? ((bars[i].close - lo) / (hi - lo)) * 100 : 50;
    const k = (2 / 3) * prevK + (1 / 3) * rsv;
    const d = (2 / 3) * prevD + (1 / 3) * k;
    prevK = k; prevD = d;
    kArr.push({ time: bars[i].time, value: Number(k.toFixed(2)) });
    dArr.push({ time: bars[i].time, value: Number(d.toFixed(2)) });
  }
  return { kArr, dArr };
}

function calcMACD(bars, fast = 12, slow = 26, sig = 9) {
  const difArr = [], deaArr = [], oscArr = [];
  const kf = 2 / (fast + 1), ks = 2 / (slow + 1), kg = 2 / (sig + 1);
  let emaF = null, emaS = null, dea = null;
  for (let i = 0; i < bars.length; i++) {
    const c = bars[i].close;
    emaF = emaF === null ? c : c * kf + emaF * (1 - kf);
    emaS = emaS === null ? c : c * ks + emaS * (1 - ks);
    const dif = emaF - emaS;
    dea = dea === null ? dif : dif * kg + dea * (1 - kg);
    const osc = dif - dea;
    difArr.push({ time: bars[i].time, value: Number(dif.toFixed(2)) });
    deaArr.push({ time: bars[i].time, value: Number(dea.toFixed(2)) });
    oscArr.push({
      time: bars[i].time,
      value: Number(osc.toFixed(2)),
      color: osc >= 0 ? "rgba(239, 68, 68, 0.65)" : "rgba(16, 185, 129, 0.65)",
    });
  }
  return { difArr, deaArr, oscArr };
}

function drawKlineChart(data) {
  const container = document.getElementById("klineChart");
  const legend = document.getElementById("klineLegend");
  if (!container || typeof LightweightCharts === "undefined") {
    if (legend) legend.textContent = "圖表元件載入失敗，請重新整理頁面。";
    return;
  }

  if (activeKlineResizeObserver) {
    activeKlineResizeObserver.disconnect();
    activeKlineResizeObserver = null;
  }
  if (activeKlineChart) {
    activeKlineChart.remove();
    activeKlineChart = null;
  }
  if (activeKdChart) {
    activeKdChart.remove();
    activeKdChart = null;
  }
  if (activeMacdChart) {
    activeMacdChart.remove();
    activeMacdChart = null;
  }
  container.innerHTML = "";

  const bars = data.bars || [];
  activeKlineData = data;
  activeKlineBars = bars;
  if (!bars.length) {
    if (legend) legend.textContent = "目前無 K 線資料。";
    return;
  }

  const chart = LightweightCharts.createChart(container, {
    width: container.clientWidth,
    height: 360,
    layout: {
      background: { color: "#0f172a" },
      textColor: "#94a3b8",
      attributionLogo: false,
    },
    grid: {
      vertLines: { color: "rgba(51, 65, 85, 0.45)" },
      horzLines: { color: "rgba(51, 65, 85, 0.45)" },
    },
    crosshair: { mode: LightweightCharts.CrosshairMode.Normal },
    rightPriceScale: {
      borderColor: "#334155",
      autoScale: true,
    },
    handleScroll: {
      mouseWheel: false,
      pressedMouseMove: true,
      horzTouchDrag: true,
      vertTouchDrag: false,
    },
    handleScale: {
      mouseWheel: false,
      pinch: false,
      axisPressedMouseMove: { time: false, price: false },
      axisDoubleClickReset: { time: false, price: false },
    },
    timeScale: {
      borderColor: "#334155",
      timeVisible: false,
      fixRightEdge: true,
      fixLeftEdge: true,
      rightOffset: 0,
      lockVisibleTimeRangeOnResize: true,
    },
  });
  activeKlineChart = chart;

  const candleSeries = chart.addCandlestickSeries({
    upColor: "#ef4444",
    downColor: "#10b981",
    borderUpColor: "#ef4444",
    borderDownColor: "#10b981",
    wickUpColor: "#ef4444",
    wickDownColor: "#10b981",
  });
  candleSeries.setData(bars);

  // MA deduction markers (20日 月線扣抵 & 60日 季線扣抵) — sorted oldest -> newest as required by LightweightCharts
  const deductMarkers = [];
  const deductItems = [];
  const lastClose = Number(bars[bars.length - 1]?.close || 0);
  for (const [period, tag, color] of [[60, "60扣", "#2dd4bf"], [20, "20扣", "#c084fc"]]) {
    if (bars.length >= period) {
      const db = bars[bars.length - period];
      deductMarkers.push({
        time: db.time,
        position: "belowBar",
        color,
        shape: "arrowUp",
        size: 2,
        text: `${tag} ${fmtNum(db.close, 1)}`,
      });
      const diff = lastClose - Number(db.close || 0);
      deductItems.push({ period, tag, color, close: db.close, date: db.time, up: diff >= 0 });
    }
  }
  if (deductMarkers.length) candleSeries.setMarkers(deductMarkers);

  const activeMaConfigs = getActiveMaConfigs();
  const maMaps = {};
  for (const cfg of activeMaConfigs) {
    const maData = calcMA(bars, cfg.period);
    maMaps[cfg.period] = new Map(maData.map((d) => [d.time, d.value]));
    if (maData.length) {
      const lineSeries = chart.addLineSeries({
        color: cfg.color,
        lineWidth: 1.5,
        priceLineVisible: false,
        lastValueVisible: false,
      });
      lineSeries.setData(maData);
    }
  }

  const volSeries = chart.addHistogramSeries({
    priceFormat: { type: "volume" },
    priceScaleId: "",
  });
  volSeries.priceScale().applyOptions({
    scaleMargins: { top: 0.78, bottom: 0 },
  });
  volSeries.setData(
    bars.map((b) => ({
      time: b.time,
      value: Math.round((b.volume || 0) / 1000),
      color: b.close >= b.open ? "rgba(239, 68, 68, 0.38)" : "rgba(16, 185, 129, 0.38)",
    }))
  );

  // Optional KD & MACD synchronized sub-charts
  const kdWrap = document.getElementById("klineKdWrap");
  const kdEl = document.getElementById("klineKdChart");
  const kdLeg = document.getElementById("klineKdLegend");
  const macdWrap = document.getElementById("klineMacdWrap");
  const macdEl = document.getElementById("klineMacdChart");
  const macdLeg = document.getElementById("klineMacdLegend");
  const subOpts = (w) => ({
    width: w,
    height: 120,
    layout: { background: { color: "#0f172a" }, textColor: "#94a3b8", attributionLogo: false },
    grid: { vertLines: { color: "rgba(51, 65, 85, 0.35)" }, horzLines: { color: "rgba(51, 65, 85, 0.35)" } },
    crosshair: { mode: LightweightCharts.CrosshairMode.Normal },
    rightPriceScale: { borderColor: "#334155", autoScale: true },
    handleScroll: { mouseWheel: false, pressedMouseMove: true, horzTouchDrag: true, vertTouchDrag: false },
    handleScale: { mouseWheel: false, pinch: false, axisPressedMouseMove: { time: false, price: false }, axisDoubleClickReset: { time: false, price: false } },
    timeScale: { borderColor: "#334155", timeVisible: false, fixRightEdge: true, fixLeftEdge: true, rightOffset: 0, lockVisibleTimeRangeOnResize: true },
  });

  let kdMap = null, macdMap = null;
  if (kdWrap && kdEl) {
    kdEl.innerHTML = "";
    if (showKlineKd && bars.length >= 9) {
      kdWrap.style.display = "block";
      const { kArr, dArr } = calcKD(bars, 9);
      kdMap = new Map(kArr.map((x, idx) => [x.time, { k: x.value, d: dArr[idx].value }]));
      const kdChart = LightweightCharts.createChart(kdEl, subOpts(container.clientWidth));
      activeKdChart = kdChart;
      const kSer = kdChart.addLineSeries({ color: "#facc15", lineWidth: 1.5, priceLineVisible: false, lastValueVisible: false });
      const dSer = kdChart.addLineSeries({ color: "#22d3ee", lineWidth: 1.5, priceLineVisible: false, lastValueVisible: false });
      kSer.setData(kArr);
      dSer.setData(dArr);
      kSer.createPriceLine({ price: 80, color: "rgba(239,68,68,0.4)", lineWidth: 1, lineStyle: 2, axisLabelVisible: false });
      kSer.createPriceLine({ price: 20, color: "rgba(16,185,129,0.4)", lineWidth: 1, lineStyle: 2, axisLabelVisible: false });
    } else {
      kdWrap.style.display = "none";
    }
  }
  if (macdWrap && macdEl) {
    macdEl.innerHTML = "";
    if (showKlineMacd && bars.length >= 26) {
      macdWrap.style.display = "block";
      const { difArr, deaArr, oscArr } = calcMACD(bars, 12, 26, 9);
      macdMap = new Map(difArr.map((x, idx) => [x.time, { dif: x.value, dea: deaArr[idx].value, osc: oscArr[idx].value }]));
      const macdChart = LightweightCharts.createChart(macdEl, subOpts(container.clientWidth));
      activeMacdChart = macdChart;
      const oSer = macdChart.addHistogramSeries({ priceLineVisible: false, lastValueVisible: false });
      const difSer = macdChart.addLineSeries({ color: "#facc15", lineWidth: 1.5, priceLineVisible: false, lastValueVisible: false });
      const deaSer = macdChart.addLineSeries({ color: "#22d3ee", lineWidth: 1.5, priceLineVisible: false, lastValueVisible: false });
      oSer.setData(oscArr);
      difSer.setData(difArr);
      deaSer.setData(deaArr);
    } else {
      macdWrap.style.display = "none";
    }
  }

  const syncSubRange = (range) => {
    if (!range) return;
    if (activeKdChart) try { activeKdChart.timeScale().setVisibleLogicalRange(range); } catch {}
    if (activeMacdChart) try { activeMacdChart.timeScale().setVisibleLogicalRange(range); } catch {}
  };
  chart.timeScale().subscribeVisibleLogicalRangeChange(syncSubRange);

  applyKlineVisibleRange();
  syncSubRange(chart.timeScale().getVisibleLogicalRange());

  const updateSubLegends = (t) => {
    if (kdLeg && kdMap) {
      const v = kdMap.get(t);
      if (v) kdLeg.innerHTML = `<strong style="color:var(--text);">KD(9,3,3)</strong> <span style="color:#facc15;">K ${fmtNum(v.k, 2)}</span> <span style="color:#22d3ee;">D ${fmtNum(v.d, 2)}</span>`;
    }
    if (macdLeg && macdMap) {
      const v = macdMap.get(t);
      if (v) macdLeg.innerHTML = `<strong style="color:var(--text);">MACD(12,26,9)</strong> <span style="color:#facc15;">DIF ${fmtNum(v.dif, 2)}</span> <span style="color:#22d3ee;">MACD ${fmtNum(v.dea, 2)}</span> <span class="${clsOf(v.osc)}">OSC ${fmtSigned(v.osc, 2)}</span>`;
    }
  };

  const barMap = new Map(bars.map((b) => [b.time, b]));
  const deductSummaryHtml = deductItems.length
    ? `<div style="display:flex;flex-wrap:wrap;column-gap:10px;row-gap:2px;margin-top:3px;font-size:0.74rem;">${deductItems.slice().reverse().map((d) =>
        `<span style="white-space:nowrap;"><span style="color:${d.color};font-weight:700;">▲${d.tag}</span> <strong style="color:var(--text);">${fmtNum(d.close, 2)}</strong> <span class="${d.up ? "up" : "down"}">(${d.up ? "助漲↑" : "壓力↓"})</span></span>`
      ).join("")}</div>`
    : "";
  const maUnit = (KLINE_MODES[data.interval || currentKlineInterval] || KLINE_MODES["1d"]).unit;
  const updateLegend = (b) => {
    if (!legend || !b) return;
    updateSubLegends(b.time);
    const cCls = b.close >= b.open ? "up" : "down";
    const maParts = activeMaConfigs.map((cfg) => {
      const val = maMaps[cfg.period].get(b.time);
      return val !== undefined
        ? `<span style="color:${cfg.color};white-space:nowrap;">${cfg.period}${maUnit} ${fmtNum(val, 2)}</span>`
        : "";
    }).filter(Boolean);

    const parts = [
      `<span style="white-space:nowrap;">${b.time}</span>`,
      `<span style="white-space:nowrap;">開 <strong>${fmtNum(b.open, 2)}</strong></span>`,
      `<span style="white-space:nowrap;">高 <strong>${fmtNum(b.high, 2)}</strong></span>`,
      `<span style="white-space:nowrap;">低 <strong>${fmtNum(b.low, 2)}</strong></span>`,
      `<span style="white-space:nowrap;">收 <strong class="${cCls}">${fmtNum(b.close, 2)}</strong></span>`,
      `<span style="white-space:nowrap;">量 <strong>${fmtNum(Math.round((b.volume || 0) / 1000))}</strong>張</span>`,
      ...maParts,
    ];
    legend.innerHTML =
      `<div style="display:flex;flex-wrap:wrap;column-gap:8px;row-gap:2px;">${parts.join("")}</div>` +
      deductSummaryHtml;
  };

  updateLegend(bars[bars.length - 1]);
  chart.subscribeCrosshairMove((param) => {
    if (!param || !param.time) {
      updateLegend(bars[bars.length - 1]);
      return;
    }
    const b = barMap.get(param.time);
    if (b) updateLegend(b);
  });

  if (typeof ResizeObserver !== "undefined") {
    activeKlineResizeObserver = new ResizeObserver(() => {
      if (container.clientWidth > 0) {
        if (activeKlineChart) activeKlineChart.applyOptions({ width: container.clientWidth });
        if (activeKdChart) activeKdChart.applyOptions({ width: container.clientWidth });
        if (activeMacdChart) activeMacdChart.applyOptions({ width: container.clientWidth });
      }
    });
    activeKlineResizeObserver.observe(container);
  }
}

