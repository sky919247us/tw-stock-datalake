// ===== 🌐 總經分頁：美債殖利率曲線、波動率儀表、EIA 能源庫存、台灣股權風險溢價（資料：/api/macro/*，盤後預算） =====
let macroLoaded = false;

function macroNum(v, d = 2) {
  return v == null || !isFinite(v) ? "—" : Number(v).toFixed(d);
}
function macroSigned(v, d = 2, unit = "") {
  if (v == null || !isFinite(v)) return "—";
  const cls = v > 0 ? "up" : v < 0 ? "down" : "";
  return `<span class="${cls}">${v > 0 ? "+" : ""}${Number(v).toFixed(d)}${unit}</span>`;
}

// 圖寬依容器實際寬度決定（文字不被拉伸）；小圖格約為一半
function macroChartW(mini) {
  const box = document.getElementById("macroContainer");
  const w = Math.max(280, Math.min(1100, ((box && box.clientWidth) || 600) - 30));
  return mini ? Math.max(240, Math.min(420, w / (w > 700 ? 3 : 1) - 20)) : w;
}

// 通用自繪折線圖：series=[{pts:[[x(數字或日期字串), y]], color, label, dash, width}]；回傳響應式 SVG
function macroLineSvg(series, opt = {}) {
  const W = opt.width || macroChartW(), H = opt.height || 200, L = 40, R = 8, T = 10, B = 22;
  const toX = (x) => (typeof x === "string" ? Date.parse(x) : x);
  const all = series.flatMap((s) => s.pts.filter((p) => p[1] != null && isFinite(p[1])));
  if (all.length < 2) return `<div class="status-note">資料不足</div>`;
  let xs = all.map((p) => toX(p[0])), ys = all.map((p) => p[1]);
  if (opt.refY != null) ys = ys.concat([opt.refY]);
  let x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys);
  if (x1 === x0) x1 = x0 + 1;
  const padY = (y1 - y0) * 0.08 || 1;
  y0 -= padY; y1 += padY;
  const sx = (x) => L + ((toX(x) - x0) / (x1 - x0)) * (W - L - R);
  const sy = (y) => T + (1 - (y - y0) / (y1 - y0)) * (H - T - B);
  const f = opt.yFmt || ((v) => v.toFixed(Math.abs(y1 - y0) < 5 ? 2 : 0));
  let g = "";
  for (let i = 0; i <= 4; i++) {
    const v = y0 + ((y1 - y0) * i) / 4, y = sy(v).toFixed(1);
    g += `<line x1="${L}" x2="${W - R}" y1="${y}" y2="${y}" stroke="#334155" stroke-width="0.6"/><text x="${L - 4}" y="${y}" fill="#94a3b8" font-size="10" text-anchor="end" dominant-baseline="middle">${f(v)}</text>`;
  }
  if (opt.bands) {  // [[x起, x迄]] 區段底色（例如倒掛期間）
    for (const [a, b] of opt.bands) {
      const xa = sx(a), xb = Math.max(sx(b), xa + 1.5);
      g += `<rect x="${xa.toFixed(1)}" y="${T}" width="${(xb - xa).toFixed(1)}" height="${H - T - B}" fill="rgba(248,113,113,0.16)"/>`;
    }
  }
  if (opt.refY != null) {
    const y = sy(opt.refY).toFixed(1);
    g += `<line x1="${L}" x2="${W - R}" y1="${y}" y2="${y}" stroke="${opt.refColor || "#fbbf24"}" stroke-width="1" stroke-dasharray="4,3"/>`;
  }
  if (opt.xLabels) {
    for (const [x, t] of opt.xLabels) g += `<text x="${sx(x).toFixed(1)}" y="${H - 6}" fill="#94a3b8" font-size="10" text-anchor="middle">${t}</text>`;
  } else if (typeof series[0].pts[0][0] === "string") {
    const n = 5;
    for (let i = 0; i < n; i++) {
      const t = x0 + ((x1 - x0) * i) / (n - 1);
      const d = new Date(t).toISOString().slice(0, 7);
      g += `<text x="${sx(t).toFixed(1)}" y="${H - 6}" fill="#94a3b8" font-size="10" text-anchor="${i === 0 ? "start" : i === n - 1 ? "end" : "middle"}">${d}</text>`;
    }
  }
  for (const s of series) {
    const pts = s.pts.filter((p) => p[1] != null && isFinite(p[1]));
    if (pts.length < 2) continue;
    const d = pts.map((p, i) => `${i ? "L" : "M"}${sx(p[0]).toFixed(1)},${sy(p[1]).toFixed(1)}`).join("");
    g += `<path d="${d}" fill="none" stroke="${s.color}" stroke-width="${s.width || 1.6}" ${s.dash ? `stroke-dasharray="${s.dash}"` : ""} stroke-linejoin="round"/>`;
    if (s.dots) for (const p of pts) g += `<circle cx="${sx(p[0]).toFixed(1)}" cy="${sy(p[1]).toFixed(1)}" r="2.4" fill="${s.color}"/>`;
  }
  const legend = series.filter((s) => s.label).map((s) =>
    `<span class="mc-leg"><i style="background:${s.color}"></i>${escapeHtml(s.label)}</span>`).join("");
  return `${legend ? `<div class="mc-legend">${legend}</div>` : ""}<svg class="mc-svg" viewBox="0 0 ${W} ${H}">${g}</svg>`;
}

function macroBands(rows, idx) {
  const out = [];
  let st = null, prev = null;
  for (const r of rows) {
    const neg = r[idx] != null && r[idx] < 0;
    if (neg && !st) st = r[0];
    if (!neg && st) { out.push([st, prev]); st = null; }
    prev = r[0];
  }
  if (st) out.push([st, prev]);
  return out;
}

async function loadMacro(force = false) {
  const box = document.getElementById("macroContainer");
  if (!box || (macroLoaded && !force)) return;
  box.innerHTML = `<div class="card"><div class="status-note">載入總經資料中...</div></div>`;
  const get = async (p) => {
    try {
      const r = await fetch(`/api/macro/${p}${force ? "?force_refresh=1" : ""}`);
      if (!r.ok) throw new Error(`HTTP ${r.status}`);
      return await r.json();
    } catch (e) {
      return { available: false, error: e.message };
    }
  };
  const [y, v, e, erp] = await Promise.all([get("yields"), get("vol"), get("energy"), get("erp")]);
  const sec = (fn, d, title) => {
    if (!d || d.available === false) return `<div class="card mc-card"><h3>${title}</h3><div class="status-note">${escapeHtml((d && d.error) || "暫無資料")}</div></div>`;
    try { return fn(d); } catch (err) { return `<div class="card mc-card"><h3>${title}</h3><div class="error-msg">${escapeHtml(err.message)}</div></div>`; }
  };
  box.innerHTML = sec(renderMacroErp, erp, "🇹🇼 台灣股權風險溢價") + sec(renderMacroYields, y, "🇺🇸 美債殖利率曲線")
    + sec(renderMacroVol, v, "🌡️ 波動率儀表") + sec(renderMacroEnergy, e, "🛢️ EIA 能源庫存週報");
  macroLoaded = true;
}

function renderMacroYields(d) {
  const c = d.curves, lab = c.today.points.map((p, i) => [i, p[0]]);
  const curve = (cv, color, label, dash) => cv ? { pts: cv.points.map((p, i) => [i, p[1]]), color, label: `${label} ${cv.date}`, dash, dots: !dash } : null;
  const curveSvg = macroLineSvg([curve(c.y1, "#64748b", "1 年前", "4,3"), curve(c.m1, "#a78bfa", "1 個月前", "2,2"), curve(c.today, "#38bdf8", "最新")].filter(Boolean),
    { height: 200, xLabels: lab, yFmt: (v) => v.toFixed(2) + "%" });
  const sp = d.spreads, L = sp.latest || [];
  const spSvg = macroLineSvg([
    { pts: sp.rows.map((r) => [r[0], r[1]]), color: "#38bdf8", label: "2s10s（10Y−2Y）" },
    { pts: sp.rows.map((r) => [r[0], r[2]]), color: "#fbbf24", label: "3M-10Y（10Y−3M）" },
  ], { height: 180, refY: 0, refColor: "#f87171", bands: macroBands(sp.rows, 1), yFmt: (v) => v.toFixed(0) + "bp" });
  const be = d.breakeven, bl = be.latest;
  const beSvg = macroLineSvg([{ pts: be.rows.map((r) => [r[0], r[1]]), color: "#f472b6", label: "10Y 盈虧平衡通膨" },
    { pts: be.rows.map((r) => [r[0], r[2]]), color: "#34d399", label: "10Y 實質利率" }], { height: 160, yFmt: (v) => v.toFixed(2) + "%" });
  const rows = d.table.map((t) => `<tr><td>${t.tenor}</td><td>${macroNum(t.yield)}%</td><td>${macroSigned(t.chg_1d_bp, 0)}</td><td>${macroSigned(t.chg_1m_bp, 0)}</td><td>${macroSigned(t.chg_1y_bp, 0)}</td></tr>`).join("");
  const inv = (x) => x != null && x < 0 ? `<span class="mc-tag warn">倒掛</span>` : "";
  return `<div class="card mc-card"><h3>🇺🇸 美債殖利率曲線 <span class="mc-sub">${d.date}${d.live ? "（即時抓取）" : ""}</span></h3>
    <div class="mc-kpis">
      <div><small>10Y</small><b>${macroNum((d.table.find((t) => t.tenor === "10Y") || {}).yield)}%</b></div>
      <div><small>2s10s</small><b>${macroSigned(L[1], 0, "bp")}</b>${inv(L[1])}</div>
      <div><small>3M-10Y</small><b>${macroSigned(L[2], 0, "bp")}</b>${inv(L[2])}</div>
      <div><small>10Y 盈虧平衡通膨</small><b>${bl ? macroNum(bl[1]) + "%" : "—"}</b></div>
    </div>
    <div class="mc-chart">${curveSvg}</div>
    <h4>利差近 1 年（紅底＝2s10s 倒掛；近 1 年倒掛 ${sp.inverted_days_2s10s_1y} 日）</h4><div class="mc-chart">${spSvg}</div>
    <h4>盈虧平衡通膨（名目 10Y − TIPS 10Y）</h4><div class="mc-chart">${beSvg}</div>
    <div class="table-wrap"><table class="mc-table"><thead><tr><th>天期</th><th>殖利率</th><th>日變動</th><th>1 個月</th><th>1 年</th></tr></thead><tbody>${rows}</tbody></table></div>
    <div class="mc-src">變動單位 bp。來源：${escapeHtml(d.source)}</div></div>`;
}

function renderMacroVol(d) {
  const cards = d.items.map((i) => {
    if (!i.available) return `<div class="mc-tile"><small>${i.symbol}</small><div class="status-note">抓取失敗</div></div>`;
    const svg = macroLineSvg([{ pts: i.spark, color: "#38bdf8", width: 1.3 }], { height: 70, width: macroChartW(true), yFmt: (v) => v.toFixed(0) });
    const p = i.pct_1y;
    return `<div class="mc-tile"><small><b>${i.symbol}</b> ${escapeHtml(i.label)}</small>
      <div class="mc-big">${macroNum(i.value)} <span style="font-size:0.85rem">${macroSigned(i.chg)}（${macroSigned(i.chg_pct, 1, "%")}）</span></div>
      <div class="mc-pct" title="近 1 年分位"><i style="width:${p || 0}%"></i></div>
      <small>近 1 年分位 ${macroNum(p, 0)}%（${macroNum(i.min_1y, 1)}–${macroNum(i.max_1y, 1)}）・${i.date}</small>
      <div class="mc-chart mini">${svg}</div></div>`;
  }).join("");
  const r = d.ratio_9d_30d, rl = r.latest;
  const rsvg = macroLineSvg([{ pts: r.rows, color: "#fbbf24", label: "VIX9D / VIX" }], { height: 150, refY: 1, refColor: "#f87171", yFmt: (v) => v.toFixed(2) });
  return `<div class="card mc-card"><h3>🌡️ 波動率儀表</h3>
    <div class="mc-grid">${cards}</div>
    <h4>VIX9D / VIX 比值 ${rl ? `<b class="${rl[1] > 1 ? "up" : ""}">${rl[1]}</b>${rl[1] > 1 ? `<span class="mc-tag warn">短期壓力</span>` : ""}` : ""} <span class="mc-sub">&gt;1 表示 9 天波動高於 30 天（短期壓力）；近 1 年 ${r.days_above_1_1y} 日 &gt;1</span></h4>
    <div class="mc-chart">${rsvg}</div>
    <div class="mc-src">來源：${escapeHtml(d.source)}${d.errors && d.errors.length ? `；失敗：${escapeHtml(d.errors.join("；"))}` : ""}</div></div>`;
}

function renderMacroEnergy(d) {
  const cards = d.series.map((s) => {
    if (!s.available) return `<div class="mc-tile"><small>${escapeHtml(s.name)}</small><div class="status-note">無資料</div></div>`;
    const pct = s.unit === "%";
    const fmt = (v) => (pct ? macroNum(v, 1) + "%" : (v / 1000).toFixed(1) + " 百萬桶");
    const chg = pct ? macroSigned(s.chg, 1, " 個百分點") : macroSigned(s.chg / 1000, 2, " 百萬桶");
    const svg = macroLineSvg([{ pts: s.rows.slice(-52), color: "#fb923c", width: 1.4 }], { height: 90, width: macroChartW(true), yFmt: (v) => (pct ? v.toFixed(0) : (v / 1000).toFixed(0)) });
    return `<div class="mc-tile"><small><b>${escapeHtml(s.name)}</b>・週 ${s.date}</small>
      <div class="mc-big">${fmt(s.value)}</div><small>週變化 ${chg}${s.yoy != null ? `・年增 ${pct ? macroSigned(s.yoy, 1) : macroSigned(s.yoy / 1000, 1)}` : ""}</small>
      <div class="mc-chart mini">${svg}</div><small>近 52 週 ${fmt(s.min_52w)}–${fmt(s.max_52w)}</small></div>`;
  }).join("");
  return `<div class="card mc-card"><h3>🛢️ EIA 能源庫存週報 <span class="mc-sub">截至 ${d.week} 當週</span></h3>
    <div class="mc-grid">${cards}</div>
    <div class="mc-src">庫存減少通常偏多油價、增加偏空（需對照市場預期）。來源：${escapeHtml(d.source)}；每週三 10:30 美東發布（見行事曆）</div></div>`;
}

function renderMacroErp(d) {
  const L = d.latest, s = d.stats, dm = d.damodaran || null;
  const rows = d.rows;
  const mean = s.mean;
  const erpSvg = macroLineSvg([{ pts: rows.map((r) => [r[0], r[4]]), color: "#38bdf8", label: "台股隱含 ERP" }],
    { height: 190, refY: mean, refColor: "#94a3b8", yFmt: (v) => v.toFixed(1) + "%" });
  const rateSvg = macroLineSvg([
    { pts: rows.map((r) => [r[0], r[1]]), color: "#f87171", label: "台股盈餘殖利率" },
    { pts: rows.map((r) => [r[0], r[3]]), color: "#34d399", label: "台灣 10Y" },
    { pts: rows.map((r) => [r[0], r[5]]), color: "#a78bfa", label: "美國 10Y", dash: "4,3" },
  ], { height: 170, yFmt: (v) => v.toFixed(1) + "%" });
  const pc = (v) => (v == null ? "—" : (v * 100).toFixed(2) + "%");
  const gapUs = L.us10y != null ? L.earnings_yield - L.us10y : null;
  const damo = dm && dm.tw ? `<div class="mc-tile"><small><b>Damodaran 年度基準</b>（${escapeHtml(dm.update_date || "")}）</small>
      <div>台灣總 ERP <b>${pc(dm.tw.total_erp)}</b>・國家風險溢價 <b>${pc(dm.tw.crp)}</b>（${escapeHtml(dm.tw.rating || "")}）</div>
      <div>成熟市場 ERP ${pc(dm.mature_erp)}・美國 ERP ${pc(dm.us_erp)}</div>
      <small>今日隱含 ERP ${macroNum(L.erp)}% 與基準差 ${macroSigned(L.erp - dm.tw.total_erp * 100, 2, " 個百分點")}；檔案最後修改 ${escapeHtml(dm.last_modified || "—")}</small></div>`
    : `<div class="mc-tile"><small>Damodaran 基準暫無</small></div>`;
  return `<div class="card mc-card"><h3>🇹🇼 台灣股權風險溢價 <span class="mc-sub">${d.date}</span></h3>
    <div class="mc-kpis">
      <div><small>今日隱含 ERP</small><b class="mc-hl">${macroNum(L.erp)}%</b></div>
      <div><small>${s.days >= 250 ? `近 ${Math.round(s.days / 250)} 年` : `近 ${s.days} 日`}分位</small><b>${macroNum(s.pct, 0)}%</b></div>
      <div><small>盈餘殖利率（PE ${macroNum(L.pe, 1)}）</small><b>${macroNum(L.earnings_yield)}%</b></div>
      <div><small>台灣 10Y</small><b>${macroNum(L.tw10y, 3)}%</b></div>
    </div>
    <div class="mc-formula">ERP ${macroNum(L.erp)}% = 盈餘殖利率 ${macroNum(L.earnings_yield)}% − 台灣 10Y ${macroNum(L.tw10y, 3)}%（${L.tw10y_date}）。
      對照美國 10Y ${macroNum(L.us10y)}%：台股盈餘殖利率 − 美 10Y = ${macroSigned(gapUs)}%。</div>
    <div class="mc-chart">${erpSvg}</div>
    <div class="mc-sub">灰虛線＝期間平均 ${macroNum(mean)}%；區間 ${macroNum(s.min)}%～${macroNum(s.max)}%（${s.from} 起 ${s.days} 日）。ERP 越高＝股票相對公債越便宜。</div>
    <h4>盈餘殖利率與公債殖利率</h4><div class="mc-chart">${rateSvg}</div>
    <div class="mc-grid">${damo}</div>
    <div class="mc-src">算法：${escapeHtml(d.method)}；本益比 &gt; 0 個股市值覆蓋 ${macroNum(L.coverage_pct, 1)}%（${L.n} 檔）。來源：${escapeHtml(d.source)}</div></div>`;
}
