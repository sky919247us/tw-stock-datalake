function renderSparklineSvg(points, prev, change) {
  if (!Array.isArray(points) || points.length < 2) return "";
  const w = 56;
  const h = 28;
  const pad = 2;
  const allVals = prev != null && isFinite(prev) ? [...points, prev] : points;
  let minV = Math.min(...allVals);
  let maxV = Math.max(...allVals);
  if (maxV - minV < 1e-9) {
    minV -= 1;
    maxV += 1;
  }
  const xOf = (i) => pad + (i / (points.length - 1)) * (w - pad * 2);
  const yOf = (v) => pad + (1 - (v - minV) / (maxV - minV)) * (h - pad * 2);
  const coords = points.map((v, i) => `${xOf(i).toFixed(1)},${yOf(v).toFixed(1)}`);
  const lastX = xOf(points.length - 1).toFixed(1);
  const lastY = yOf(points[points.length - 1]).toFixed(1);
  const stroke = change > 0 ? "#ef4444" : change < 0 ? "#10b981" : "#38bdf8";
  const fill = change > 0 ? "rgba(239,68,68,0.16)" : change < 0 ? "rgba(16,185,129,0.16)" : "rgba(56,189,248,0.15)";
  const areaPts = `${xOf(0).toFixed(1)},${h - pad} ${coords.join(" ")} ${lastX},${h - pad}`;
  const baseLine = prev != null && isFinite(prev)
    ? `<line x1="${pad}" y1="${yOf(prev).toFixed(1)}" x2="${w - pad}" y2="${yOf(prev).toFixed(1)}" stroke="#64748b" stroke-width="0.8" stroke-dasharray="2,2" opacity="0.65" />`
    : "";
  return `
    <svg class="ticker-spark" width="${w}" height="${h}" viewBox="0 0 ${w} ${h}" aria-hidden="true">
      ${baseLine}
      <polygon points="${areaPts}" fill="${fill}" />
      <polyline points="${coords.join(" ")}" fill="none" stroke="${stroke}" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" />
      <circle cx="${lastX}" cy="${lastY}" r="1.9" fill="${stroke}" />
    </svg>`;
}

let tickerChartList = [];

function closeSparkModal() {
  const m = document.getElementById("sparkModal");
  if (m) m.classList.remove("open");
}

function openSparkModal(idx) {
  const item = tickerChartList[idx];
  if (!item) return;
  openSparkModalItem(item);
}

async function openTxfSparkModal(which) {
  let x = which === "night" ? realtimeData.txf_night : realtimeData.txf_day;
  if (!x || !x.available) {
    await loadRealtime();
    x = which === "night" ? realtimeData.txf_night : realtimeData.txf_day;
  }
  if (!x || !x.available) return;
  const icon = which === "night" ? "🌙" : "☀️";
  const title = `${icon} 台指期${x.session || (which === "night" ? "夜盤" : "日盤")} (${x.closed && !x.pending ? "收盤 " : ""}${x.time || "-"})`;
  openSparkModalItem({
    title,
    price: x.price,
    change: x.change,
    pct: x.pct,
    prev: x.prev,
    points: x.spark || [],
    times: x.spark_ts || [],
    dec: 0,
    unit: "",
    pending: !!x.pending,
  });
}

function openSparkModalItem(item) {
  if (!item) return;
  const modal = document.getElementById("sparkModal");
  const titleEl = document.getElementById("sparkModalTitle");
  const priceEl = document.getElementById("sparkModalPrice");
  const statsEl = document.getElementById("sparkModalStats");
  const hoverEl = document.getElementById("sparkModalHover");
  const chartEl = document.getElementById("sparkModalChart");
  if (!modal || !chartEl) return;

  const dec = item.dec ?? 2;
  const unit = item.unit || "";
  const pts = Array.isArray(item.points) ? item.points.filter((v) => v != null && isFinite(v)) : [];
  const prev = item.prev != null && isFinite(item.prev) ? Number(item.prev) : null;
  const chg = Number(item.change || 0);
  const pct = Number(item.pct || 0);

  titleEl.textContent = item.title;
  priceEl.innerHTML = `
    <span style="font-size:1.5rem;font-weight:800;">${fmtNum(item.price, dec)}${unit}</span>
    <span class="${item.pending ? "neutral" : clsOf(chg)}" style="font-size:0.95rem;font-weight:700;">
      ${item.pending ? "參考價（15:00 開盤）" : `${fmtSigned(chg, dec)}${unit} (${fmtSigned(pct, 2, "%")})`}
    </span>`;

  if (pts.length < 2) {
    statsEl.innerHTML = "";
    hoverEl.textContent = "";
    chartEl.innerHTML = `<div class="status-note" style="padding:20px 0;text-align:center;">此指標目前暫無分時走勢資料。</div>`;
    modal.classList.add("open");
    return;
  }

  const hi = Math.max(...pts);
  const lo = Math.min(...pts);
  const hiIdx = pts.indexOf(hi);
  const loIdx = pts.indexOf(lo);
  const amp = prev && prev > 0 ? ((hi - lo) / prev) * 100 : (lo > 0 ? ((hi - lo) / lo) * 100 : 0);

  const statBox = (lbl, val, cls = "") => `
    <div style="background:rgba(15,23,42,0.7);border:1px solid var(--border);border-radius:7px;padding:6px 8px;">
      <div style="color:var(--muted);font-size:0.7rem;">${lbl}</div>
      <div class="${cls}" style="font-weight:700;font-size:0.84rem;margin-top:2px;">${val}</div>
    </div>`;

  statsEl.innerHTML =
    statBox("昨收／參考", prev != null ? `${fmtNum(prev, dec)}${unit}` : "-") +
    statBox("區間高點", `${fmtNum(hi, dec)}${unit}`, "up") +
    statBox("區間低點", `${fmtNum(lo, dec)}${unit}`, "down") +
    statBox("區間震幅", `${fmtNum(amp, 2)}%`);

  hoverEl.innerHTML = `💡 在圖表上移動滑鼠或手指拖動，可查看各點精確數值`;

  const W = 520, H = 236;
  const padL = 10, padR = 64, padT = 22, padB = 28;
  const plotW = W - padL - padR;
  const plotH = H - padT - padB;
  const times = Array.isArray(item.times) ? item.times : [];
  const allVals = prev != null ? [...pts, prev] : pts;
  let minV = Math.min(...allVals);
  let maxV = Math.max(...allVals);
  if (maxV - minV < 1e-9) { minV -= 1; maxV += 1; }
  const marginV = (maxV - minV) * 0.08;
  minV -= marginV;
  maxV += marginV;

  const xOf = (i) => padL + (i / (pts.length - 1)) * plotW;
  const yOf = (v) => padT + (1 - (v - minV) / (maxV - minV)) * plotH;

  const stroke = chg > 0 ? "#ef4444" : chg < 0 ? "#10b981" : "#38bdf8";
  const fill = chg > 0 ? "rgba(239,68,68,0.16)" : chg < 0 ? "rgba(16,185,129,0.16)" : "rgba(56,189,248,0.15)";
  const coords = pts.map((v, i) => `${xOf(i).toFixed(1)},${yOf(v).toFixed(1)}`);
  const areaPts = `${xOf(0).toFixed(1)},${(padT + plotH).toFixed(1)} ${coords.join(" ")} ${xOf(pts.length - 1).toFixed(1)},${(padT + plotH).toFixed(1)}`;

  // Horizontal Y-axis grid ticks (4 levels)
  const ticks = [0, 0.333, 0.667, 1].map((t) => {
    const val = maxV - t * (maxV - minV);
    const y = padT + t * plotH;
    return `
      <line x1="${padL}" y1="${y.toFixed(1)}" x2="${padL + plotW}" y2="${y.toFixed(1)}" stroke="#334155" stroke-width="0.8" opacity="0.55" />
      <text x="${(padL + plotW + 6).toFixed(1)}" y="${(y + 3.5).toFixed(1)}" fill="#94a3b8" font-size="10.5" font-family="ui-monospace,Consolas,monospace">${fmtNum(val, dec)}${unit}</text>`;
  }).join("");

  // X-axis time labels (start, mid, end)
  let xTicks = "";
  if (times.length === pts.length) {
    const midIdx = Math.floor((pts.length - 1) / 2);
    const xSpots = [
      { i: 0, anchor: "start" },
      { i: midIdx, anchor: "middle" },
      { i: pts.length - 1, anchor: "end" },
    ];
    xTicks = xSpots.map((s) => times[s.i]
      ? `<text x="${xOf(s.i).toFixed(1)}" y="${(H - 6).toFixed(1)}" text-anchor="${s.anchor}" fill="#94a3b8" font-size="10" font-family="ui-monospace,Consolas,monospace">${escapeHtml(times[s.i])}</text>`
      : ""
    ).join("");
  }

  const prevLine = prev != null
    ? `<line x1="${padL}" y1="${yOf(prev).toFixed(1)}" x2="${padL + plotW}" y2="${yOf(prev).toFixed(1)}" stroke="#94a3b8" stroke-width="1.1" stroke-dasharray="4,3" opacity="0.85" />
       <text x="${padL + 4}" y="${Math.max(padT + 10, yOf(prev) - 4).toFixed(1)}" fill="#cbd5e1" font-size="10">昨收 ${fmtNum(prev, dec)}${unit}</text>`
    : "";

  const hiX = xOf(hiIdx), hiY = yOf(hi);
  const loX = xOf(loIdx), loY = yOf(lo);
  const hiAnchor = hiX > padL + plotW * 0.72 ? "end" : (hiX < padL + plotW * 0.2 ? "start" : "middle");
  const loAnchor = loX > padL + plotW * 0.72 ? "end" : (loX < padL + plotW * 0.2 ? "start" : "middle");

  chartEl.innerHTML = `
    <svg id="sparkBigSvg" viewBox="0 0 ${W} ${H}" style="width:100%;height:auto;display:block;background:rgba(15,23,42,0.55);border:1px solid var(--border);border-radius:10px;">
      ${ticks}
      ${xTicks}
      ${prevLine}
      <polygon points="${areaPts}" fill="${fill}" />
      <polyline points="${coords.join(" ")}" fill="none" stroke="${stroke}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" />
      <circle cx="${hiX.toFixed(1)}" cy="${hiY.toFixed(1)}" r="3.2" fill="#ef4444" stroke="#0f172a" stroke-width="1" />
      <text x="${hiX.toFixed(1)}" y="${Math.max(13, hiY - 6).toFixed(1)}" text-anchor="${hiAnchor}" fill="#fca5a5" font-size="10.5" font-weight="700">高 ${fmtNum(hi, dec)}${unit}</text>
      <circle cx="${loX.toFixed(1)}" cy="${loY.toFixed(1)}" r="3.2" fill="#10b981" stroke="#0f172a" stroke-width="1" />
      <text x="${loX.toFixed(1)}" y="${Math.min(padT + plotH + 12, loY + 13).toFixed(1)}" text-anchor="${loAnchor}" fill="#6ee7b7" font-size="10.5" font-weight="700">低 ${fmtNum(lo, dec)}${unit}</text>
      <circle cx="${xOf(pts.length - 1).toFixed(1)}" cy="${yOf(pts[pts.length - 1]).toFixed(1)}" r="3.5" fill="${stroke}" />
      <line id="sparkCrossV" x1="0" y1="${padT}" x2="0" y2="${padT + plotH}" stroke="#38bdf8" stroke-width="1" stroke-dasharray="3,2" style="display:none;" />
      <circle id="sparkCrossDot" cx="0" cy="0" r="4.5" fill="#38bdf8" stroke="#0f172a" stroke-width="1.5" style="display:none;" />
    </svg>`;

  const svg = document.getElementById("sparkBigSvg");
  const crossV = document.getElementById("sparkCrossV");
  const crossDot = document.getElementById("sparkCrossDot");
  const updateHover = (clientX) => {
    const rect = svg.getBoundingClientRect();
    const relX = ((clientX - rect.left) / rect.width) * W;
    const clamped = Math.max(padL, Math.min(padL + plotW, relX));
    const ratio = (clamped - padL) / plotW;
    const pIdx = Math.max(0, Math.min(pts.length - 1, Math.round(ratio * (pts.length - 1))));
    const val = pts[pIdx];
    const tStr = times[pIdx] || "";
    const px = xOf(pIdx);
    const py = yOf(val);
    crossV.setAttribute("x1", px.toFixed(1));
    crossV.setAttribute("x2", px.toFixed(1));
    crossV.style.display = "block";
    crossDot.setAttribute("cx", px.toFixed(1));
    crossDot.setAttribute("cy", py.toFixed(1));
    crossDot.style.display = "block";
    let diffHtml = "";
    if (prev != null && prev !== 0) {
      const d = val - prev;
      const dp = (d / prev) * 100;
      diffHtml = ` ｜ 較昨收 <strong class="${clsOf(d)}">${fmtSigned(d, dec)}${unit} (${fmtSigned(dp, 2, "%")})</strong>`;
    }
    const timePrefix = tStr ? `<span style="color:#7dd3fc;font-weight:700;">${escapeHtml(tStr)}</span> ｜ ` : "";
    hoverEl.innerHTML = `${timePrefix}點位：<strong>${fmtNum(val, dec)}${unit}</strong>${diffHtml}`;
  };
  const clearHover = () => {
    crossV.style.display = "none";
    crossDot.style.display = "none";
    hoverEl.innerHTML = `💡 在圖表上移動滑鼠或手指拖動，可查看各點精確數值`;
  };
  svg.addEventListener("pointermove", (e) => updateHover(e.clientX));
  svg.addEventListener("pointerdown", (e) => updateHover(e.clientX));
  svg.addEventListener("pointerleave", clearHover);

  modal.classList.add("open");
}

const TICKER_ORDER_KEY = "twstock_ticker_order_v1";
let tickerDragging = false;
let tickerRenderPending = false;
let tickerUnlockTimer = null;

