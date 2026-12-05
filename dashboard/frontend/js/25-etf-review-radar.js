// ===== ETF 換股分頁：0050・009816 成分股季審預測（資料來自 tw-stock-datalake 的 GitHub Pages） =====
const ETF_RADAR_BASE = "https://sky919247us.github.io/tw-stock-datalake/data/";
let etfRadarLoaded = false;
const etfRadarCharts = [];

function loadChartJs() {
  if (window.Chart) return Promise.resolve();
  return new Promise((ok, fail) => {
    const s = document.createElement("script");
    s.src = "https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.min.js";
    s.onload = ok; s.onerror = () => fail(new Error("圖表元件載入失敗"));
    document.head.appendChild(s);
  });
}

async function loadEtfRadar(force = false) {
  const box = document.getElementById("etfRadarContainer");
  if (!box || (etfRadarLoaded && !force)) return;
  box.innerHTML = `<div class="card"><div class="status-note">載入 0050・009816 季審資料中...</div></div>`;
  try {
    const get = async (f) => {
      const r = await fetch(ETF_RADAR_BASE + f, { cache: force ? "no-store" : "default" });
      if (!r.ok) throw new Error(`${f} 載入失敗（${r.status}）`);
      return r.json();
    };
    const [p, es, hist, tip] = await Promise.all([get("prediction.json"), get("event_study.json"), get("history.json"), get("tip.json")]);
    renderEtfRadar(box, p, es, hist, tip);
    etfRadarLoaded = true;
    loadChartJs().then(() => drawEtfRadarCharts(es, tip)).catch(() => {});
  } catch (err) {
    box.innerHTML = `<div class="card"><div class="error-msg">${escapeHtml(err.message)}</div></div>`;
  }
}

function renderEtfRadar(box, p, es, hist, tip) {
  const esc = escapeHtml;
  const pct = (v) => (v == null ? "—" : (v * 100).toFixed(1) + "%");
  const fmt = (n) => (n == null ? "—" : Number(n).toLocaleString("zh-TW"));
  const md = (d) => (d ? d.slice(5).replace("-", "/") : "");
  const today = new Date(Date.now() + 8 * 3600e3).toISOString().slice(0, 10);
  const actCls = { buy: "add", sell: "delete", watch: "reserve", avoid: "" };

  const list = (items, cls) => items && items.length
    ? items.map((x) => `<div class="er-item"><span class="er-pill ${cls}">${esc(x.name)} ${esc(x.code)}</span><div class="er-reason">${esc(x.reason || "")}</div></div>`).join("")
    : `<div class="er-sub">（無）</div>`;
  const steps = (dates, defs) => {
    let nextSet = false;
    return defs.map(([k, t, d]) => {
      const v = dates[k]; if (!v) return "";
      let c = "";
      if (v < today) c = "done"; else if (!nextSet) { c = "next"; nextSet = true; }
      const days = Math.round((new Date(v) - new Date(today)) / 864e5);
      return `<div class="er-step ${c}"><small>${t}</small><b>${md(v)}</b><small>${d}${days > 0 ? `・${days} 天後` : days === 0 ? "・今天" : ""}</small></div>`;
    }).join("");
  };
  const timing = (ts) => (ts || []).map((t) => {
    const active = t.start <= today && today <= (t.end || "9999");
    return `<div class="er-step ${t.action} ${active ? "next" : ""}"><small>${esc(t.phase)}${active ? `<span class="er-now">目前</span>` : ""}</small>
      <b>${md(t.start)}${t.end ? " – " + md(t.end) : " 起"}</b>
      <span class="er-pill ${actCls[t.action] || ""}">${esc(t.label)}</span><span class="er-note">${esc(t.note)}</span></div>`;
  }).join("");
  const flowTable = (f) => {
    if (!f || f.error || !f.rows || !f.rows.length) return "";
    const z = (n) => (n == null || isNaN(n) ? "—" : Math.round(n / 1000).toLocaleString("zh-TW"));
    return `<div class="er-sub" style="margin:10px 0 4px">被動資金估算（${esc(f.etfs.join(" + "))}；納入股以現有成分股持股比例中位數 ${(f.ownership_median * 100).toFixed(2)}% 推估，刪除股為實際持股）</div>
      <div class="table-wrap"><table><thead><tr><th>股票</th><th>方向</th><th class="num">估計張數</th><th class="num">區間（張）</th><th class="num">金額(億)</th><th class="num">20日均量</th><th class="num">相當天數</th></tr></thead><tbody>` +
      f.rows.map((r) => `<tr><td>${esc(r.name)} ${esc(r.code)}</td><td><span class="er-pill ${r.side === "buy" ? "add" : "delete"}">${r.side === "buy" ? "買進" : "賣出"}</span></td>
        <td class="num">${z(r.shares)}</td><td class="num">${r.side === "buy" ? z(r.low) + "–" + z(r.high) : "—"}</td>
        <td class="num">${r.amount ? (r.amount / 1e8).toFixed(1) : "—"}</td><td class="num">${z(r.avg_vol20)}</td>
        <td class="num">${r.days == null ? "—" : r.days.toFixed(2)}</td></tr>`).join("") + `</tbody></table></div>`;
  };
  const stat = (t, main, sub) => `<div class="er-step"><small>${t}</small><div class="er-big">${main}</div><small>${sub}</small></div>`;

  const status = (final) => final ? `<span class="er-pill add">截止日資料・定案</span>` : `<span class="er-pill reserve">截止日前・暫定</span>`;
  const stale = (p.stale || []).length ? `　⚠️ 本次未更新：${esc(p.stale.join("、"))}（沿用上次資料）` : "";

  // 0050 排名表
  const tagTxt = { add: "納入", delete: "刪除", reserve: "候補" };
  const rows = [...p.table].sort((a, b) => (a.rank ?? 999) - (b.rank ?? 999));
  const rankTable = `<div class="table-wrap"><table><thead><tr><th class="num">排名</th><th>股票</th><th class="num">收盤</th><th class="num">總市值(億)</th><th>成分股</th><th>預測</th><th>上季候補</th><th>009816</th><th>狀態</th></tr></thead><tbody>` +
    rows.map((r) => `<tr class="${r.rank === 41 || r.rank === 61 ? "er-cut" : ""}"><td class="num">${r.rank ?? "—"}</td>
      <td><a href="#" onclick="openStockFromEtfRadar('${esc(r.code)}');return false;">${esc(r.name)} <span class="er-sub">${esc(r.code)}</span></a></td>
      <td class="num">${r.close == null ? "—" : r.close.toFixed(2)}</td><td class="num">${fmt(r.mcap)}</td><td>${r.member ? "●" : ""}</td>
      <td>${r.tag ? `<span class="er-pill ${r.tag}">${tagTxt[r.tag]}</span>` : ""}</td><td>${r.prev_reserve ? "●" : ""}</td>
      <td class="er-lead">${r.lead_009816 ? "●" : ""}</td><td class="er-reason">${esc(r.flag || "")}</td></tr>`).join("") + `</tbody></table></div>`;

  const tagT = { add: "納入", delete: "刪除" };
  const tipRank = `<div class="table-wrap"><table><thead><tr><th class="num">排名</th><th>股票</th><th class="num">發行市值(億)</th><th>成分股</th><th>預測</th></tr></thead><tbody>` +
    (tip.table || []).map((r) => `<tr class="${r.rank === 51 ? "er-cut" : ""}"><td class="num">${r.rank}</td><td>${esc(r.name)} <span class="er-sub">${esc(r.code)}</span></td>
      <td class="num">${fmt(r.mcap)}</td><td>${r.member ? "●" : ""}</td><td>${r.tag ? `<span class="er-pill ${r.tag}">${tagT[r.tag]}</span>` : ""}</td></tr>`).join("") + `</tbody></table></div>`;

  const rankOf = Object.fromEntries(p.table.map((r) => [r.code, r.rank]));
  const lead = (p.lead_009816 || []).map((g) =>
    `<div style="margin:4px 0"><span class="er-sub">${esc(g.date)} 新納入：</span>${g.stocks.map((s) => `<span class="er-pill lead">${esc(s.name)}（0050 排名 ${rankOf[s.code] ?? "—"}）</span>`).join(" ")}</div>`).join("");

  const s = es.summary;
  const esBox = (t, o) => stat(`${t}（${o.n} 檔）`, pct(o.exec), `中位數 ${pct(o.exec_median)}・勝率 ${pct(o.win)}<br>次日開盤買進 ${pct(o.from_next_open)}・跳空 ${pct(o.gap)}`);
  const ts = tip.event.summary;
  const tipBox = (t, o) => stat(t, pct(o.mean), `中位數 ${pct(o.median)}・勝率 ${pct(o.win)}`);

  const firstLead = hist.filter((h) => h.lead).map((h) => h.quarter).sort()[0] || "9999";
  const codes = (xs) => new Set(xs.map((x) => x.code));
  const chips = (xs, cls, other) => xs.length ? xs.map((x) => `<span class="er-pill ${cls} ${other.has(x.code) ? "er-hit" : ""}">${esc(x.name)}</span>`).join("") : `<span class="er-sub">—</span>`;
  const cmp = `<div class="table-wrap"><table class="er-cmp"><thead><tr><th>0050 季別</th><th>0050 納入</th><th>0050 刪除</th><th>009816（換股日）</th><th>009816 納入</th><th>009816 刪除</th></tr></thead><tbody>` +
    hist.filter((h) => h.quarter >= firstLead).map((h) => {
      const L = h.lead || { adds: [], deletes: [] };
      const st = h.official ? `<div class="er-sub">公告 ${md(h.announce)}</div>` : `<div class="er-sub">預測・${md(h.announce)} 公告</div>`;
      return `<tr><td><b>${esc(h.quarter)}</b>${st}</td><td>${chips(h.adds, "add", codes(L.adds))}</td><td>${chips(h.deletes, "delete", codes(L.deletes))}</td>
        <td>${h.lead ? md(h.lead.date) : "—"}</td><td>${chips(L.adds, "add", codes(h.adds))}</td><td>${chips(L.deletes, "delete", codes(h.deletes))}</td></tr>`;
    }).join("") + `</tbody></table></div>`;
  const older = hist.filter((h) => h.quarter < firstLead && h.official).map((h) =>
    `<li><b>${esc(h.quarter)}</b>　<span class="up">＋${h.adds.map((x) => esc(x.name)).join("、")}</span>　<span class="down">－${h.deletes.map((x) => esc(x.name)).join("、")}</span></li>`).join("");

  box.innerHTML = `
  <div class="er-sub" style="margin-bottom:10px">${esc(p.quarter)}・資料日 ${esc(p.data_date)}・更新 ${esc(p.generated_at.replace("T", " ").slice(0, 16))}${stale}</div>
  <div class="card er-card"><h3>0050 本季時程</h3>
    <div class="er-timeline">${steps(p.dates, [["cutoff", "資料截止", "收盤價定排名"], ["announce", "公告（開獎）", "盤後公布"], ["execution", "執行", "尾盤集合競價調倉"], ["effective", "生效", "正式計入指數"]])}</div></div>
  <div class="card er-card"><h3>0050 預測結果 ${status(p.final)}</h3>
    <div class="er-grid"><div><div class="er-sub">納入</div>${list(p.adds, "add")}</div><div><div class="er-sub">刪除</div>${list(p.deletes, "delete")}</div><div><div class="er-sub">候補</div>${list(p.reserve, "reserve")}</div></div>
    ${flowTable(p.flows)}
    <p class="er-warn">依富時臺灣指數規則以「收盤價 × 最新發行股數」重建；流通率、流動性、處置股尚未納入。非投資建議。</p></div>
  <div class="card er-card"><h3>0050 買賣時機參考（納入股）</h3><div class="er-timeline">${timing(p.timing)}</div>
    <p class="er-warn">依歷史統計（2013–2026 納入股，相對 0050、含息還原）推算本季日期，只是平均值，個股差異很大，非投資建議。</p></div>
  <div class="card er-card"><h3>009816 季審 <span class="er-sub">${esc(tip.review)} 審核・資料日 ${esc(tip.data_date)}</span> ${status(tip.final)}</h3>
    <div class="er-sub">追蹤「臺灣指數公司特選臺灣TOP 50指數」：上市非創新板、近四季獲利 &gt; 0、流動性合格，依發行市值取前 50，<b>無緩衝區</b>。</div>
    <div class="er-timeline" style="margin-top:10px">${steps(tip.dates, [["cutoff", "資料截止", "前月最後交易日收盤"], ["base", "審核基準日", "第 7 個交易日"], ["effective", "生效（換股）", "ETF 當日收盤換股"]])}</div>
    <div class="er-grid" style="margin-top:12px"><div><div class="er-sub">預測納入</div>${list(tip.adds, "add")}</div><div><div class="er-sub">預測刪除</div>${list(tip.deletes, "delete")}</div>
      <div><div class="er-sub">回測命中（官方 vs 規則）</div>${(tip.backtest || []).map((b) => b.error ? `<div class="er-sub">${esc(b.review)}：資料不足</div>` :
        `<div style="margin:4px 0"><b>${esc(b.review)}</b>　納入 ${b.add_hit}/${b.add_n}・刪除 ${b.del_hit}/${b.del_n}` + (b.miss.length ? `<div class="er-reason">漏判 ${b.miss.map(esc).join("、")}；誤判 ${b.wrong.map(esc).join("、")}</div>` : "") + `</div>`).join("")}</div></div>
    ${flowTable(tip.flows)}
    <h3 style="margin-top:16px">買賣時機參考（009816 納入股）</h3><div class="er-timeline">${timing(tip.timing)}</div>
    <div class="er-timeline" style="margin-top:10px">${tipBox(`截止日收盤 → 生效日（${tip.event.n} 檔）`, ts.cutoff_to_eff)}${tipBox("審核基準日 → 生效日", ts.base_to_eff)}${tipBox("生效後 10 日", ts.eff_to_post)}</div>
    <div class="er-chart"><canvas id="erTipChart"></canvas></div>
    <details style="margin-top:10px"><summary>排名關鍵區（第 40–62 名）</summary>${tipRank}</details>
    <p class="er-warn">樣本只有 2026 年 4 次審核、15 檔納入股，統計參考價值有限。非投資建議。</p></div>
  <div class="card er-card"><h3>009816 領先指標</h3>${lead}<div class="er-sub" style="margin-top:8px">009816 換股比 0050 早約一個月，但兩者規則不同，納入 009816 不代表會進 0050。</div></div>
  <div class="card er-card"><h3>0050 排名關鍵區（第 25–75 名）</h3><div class="er-sub">虛線：第 40 名（非成分股納入門檻）、第 60 名（成分股刪除門檻 ≥ 61）；點股名可查個股</div>${rankTable}</div>
  <div class="card er-card"><h3>0050 歷史統計：納入股 公告 → 執行日</h3>
    <div class="er-timeline">${esBox("全部", s.all)}${esBox("2013–2019", s.pre2020)}${esBox("2020–2026", s.post2020)}</div>
    <div class="er-chart"><canvas id="erEsChart"></canvas></div>
    <p class="er-warn">相對 0050 的超額報酬（含息還原）。T = 執行日。樣本為 2013–2026 歷次納入股。</p></div>
  <div class="card er-card"><h3>歷次成分股異動：0050 vs 009816</h3>
    <div class="er-sub">009816 約早一個月換股，並列在對應的 0050 季別。<span class="er-pill er-hit">粗框</span>＝同一季兩邊都納入（或都刪除）。</div>
    ${cmp}<details style="margin-top:10px"><summary>更早的 0050 異動（009816 成立前）</summary><ul class="er-hist">${older}</ul></details></div>`;
}

function drawEtfRadarCharts(es, tip) {
  etfRadarCharts.splice(0).forEach((c) => c.destroy());
  const css = (k) => getComputedStyle(document.documentElement).getPropertyValue(k).trim();
  const opts = { maintainAspectRatio: false, plugins: { legend: { display: false }, tooltip: { callbacks: { label: (c) => c.parsed.y + "%" } } },
    scales: { y: { ticks: { callback: (v) => v + "%", color: css("--muted") }, grid: { color: css("--border") } }, x: { ticks: { color: css("--muted") }, grid: { display: false } } } };
  const mk = (id, labels, data, color) => {
    const el = document.getElementById(id); if (!el) return;
    etfRadarCharts.push(new Chart(el, { type: "line", data: { labels, datasets: [{ data, borderColor: color, backgroundColor: color, tension: 0.25, pointRadius: 3 }] }, options: opts }));
  };
  mk("erTipChart", tip.event.path.map((x) => (x.t === 0 ? "T" : (x.t > 0 ? "T+" : "T") + x.t)), tip.event.path.map((x) => +(x.v * 100).toFixed(2)), "#a78bfa");
  mk("erEsChart", es.avg_path.map((x) => (x.t === 0 ? "T" : "T" + x.t)), es.avg_path.map((x) => +(x.v * 100).toFixed(2)), css("--accent"));
}

function openStockFromEtfRadar(code) {
  selectStockFromRanking(code);
}
