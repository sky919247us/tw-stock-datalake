// =====================================================================
// etf.html 專用（不要在 index.html 載入）：
//   ?f=<條件>   分類清單頁（同一套排序＋卡片網格）
//   ?code=XXXX 單檔明細頁（規格 §6：基本資料、淨值與折溢價走勢、產業分類、持股、成分股進出、三大法人、大股東、配息）
// 依賴：01-core-time.js、03-cache.js、20-watchlist.js、27-etf-overview.js
// =====================================================================

// ---- 首頁才有的共用函式，在 etf.html 補上同樣行為的版本（首頁由 08/09/19 號檔提供）
const WATCHLIST_KEY = "twstock_watchlist_v1";  // 同 19 號檔，20-watchlist.js 會用到
function escapeHtml(s) { return etfoEsc(s); }
function starButtonLabel(code) {
  const g = loadWatchGroups();
  const matched = g.groups.filter((x) => x.codes.includes(code));
  if (!matched.length) return { saved: false, text: "☆ 加入自選" };
  if (matched.length === 1) return { saved: true, text: `★ ${matched[0].name}` };
  return { saved: true, text: `★ ${matched.length} 組自選` };
}
let watchPickCode = "";
function closeWatchGroupPicker() {
  const m = document.getElementById("watchPickModal");
  if (m) m.classList.remove("open");
}
function openWatchGroupPicker(code) {
  const clean = String(code || "").trim().toUpperCase();
  if (!isValidTwCode(clean)) return;
  watchPickCode = clean;
  const m = document.getElementById("watchPickModal");
  if (!m) return;
  const it = ETFO.byCode.get(clean);
  document.getElementById("watchPickTitle").textContent = `⭐ ${it ? `${it.name} ${clean}` : clean}`;
  renderWatchGroupPicker();
  m.classList.add("open");
}
function renderWatchGroupPicker() {
  const box = document.getElementById("watchPickList");
  if (!box || !watchPickCode) return;
  const g = loadWatchGroups();
  box.innerHTML = g.groups.map((grp, i) => {
    const has = grp.codes.includes(watchPickCode);
    return `
      <button type="button" class="etfp-pick${has ? " on" : ""}" onclick="toggleWatchlistInGroup('${watchPickCode}', ${i})">
        <span>${has ? "★" : "☆"} ${etfoEsc(grp.name)}</span>
        <span style="font-size:0.75rem;color:var(--muted);">${grp.codes.length}/25</span>
      </button>`;
  }).join("");
}
function toggleWatchlistInGroup(code, groupIdx) {
  const c = String(code || "").trim().toUpperCase();
  if (!isValidTwCode(c)) return;
  const g = loadWatchGroups();
  const idx = Math.min(Math.max(Number(groupIdx) || 0, 0), g.groups.length - 1);
  const list = g.groups[idx].codes;
  if (!list.includes(c) && list.length >= 25) { alert(`「${g.groups[idx].name}」已滿 25 檔，請先移除或改加到其他清單。`); return; }
  g.groups[idx].codes = cleanCodes(list.includes(c) ? list.filter((x) => x !== c) : [...list, c]);
  storeWatchGroups(g);  // 雲端自選開啟時會自動上傳
  renderWatchGroupPicker();
  refreshStarButtons();
}

// ---- 頁面狀態
const ETFP = { mode: "", code: "", conds: {}, detail: null, detailErr: "", emptyPrefix: "", settled: false, navRows: [], holdAll: false, instiAll: false, navW: 0 };

function etfpRoot() { return document.getElementById("etfpRoot"); }
function etfpSetTitle(text, sub = "") {
  const h = document.getElementById("etfpTitle");
  if (h) h.innerHTML = `${etfoEsc(text)}${sub ? ` <span class="etfp-title-sub">${sub}</span>` : ""}`;
}

// =====================================================================
// 清單頁 ?f=
// =====================================================================
function etfpRenderList() {
  const root = etfpRoot();
  const title = etfoCondsTitle(ETFP.conds);
  if (!ETFO.uni) {
    root.innerHTML = ETFO.err
      ? `<div class="card"><div class="error-msg">${etfoEsc(ETFO.err)}</div></div>`
      : `<div class="card"><div class="loading">載入 ETF 清單中...</div></div>`;
    return;
  }
  const items = etfoFilter(ETFO.items, ETFP.conds);
  etfpSetTitle(title, `${items.length} 檔`);
  etfoListInit("etfpList", { newTab: false, pageSize: 90, emptyMsg: ETFP.conds.watch ? "自選清單裡還沒有 ETF，到首頁或卡片上點 ☆ 加入。" : "沒有符合這組條件的 ETF。" });
  root.innerHTML = `
    <div class="status-note etfp-list-note">
      條件：<strong>${etfoEsc(title)}</strong>・資料日期 ${etfoDate(ETFO.uni.date)}・⭐ 自選 <span data-etfo-watch-count>${etfoWatchCount()}</span> 檔
    </div>
    ${etfoListHtml("etfpList")}`;
  etfoListSetItems("etfpList", items);
}

// =====================================================================
// 單檔頁 ?code=
// =====================================================================
async function etfpLoadDetail(code) {
  try {
    const res = await fetch(etfoApiUrl("detail", code));
    const data = await res.json().catch(() => null);
    if (!res.ok || !data || typeof data !== "object") {
      throw new Error(res.status === 404 ? "這檔 ETF 的明細尚未產出" : ((data && data.detail) || `明細載入失敗（HTTP ${res.status}）`));
    }
    ETFP.detail = data;
  } catch (e) {
    ETFP.detailErr = (e && e.message) || String(e);
  }
  ETFP.settled = true;
  etfpRenderDetail();
}

function etfpMergeBasics(u, b) {
  const out = { ...(u || {}) };
  Object.entries(b || {}).forEach(([k, v]) => {
    if (v !== null && v !== undefined && !(Array.isArray(v) && !v.length && Array.isArray(out[k]) && out[k].length)) out[k] = v;
  });
  return out;
}
function etfpSec(id, title, inner, right = "") {
  return `
    <section class="card etfp-sec" id="${id}">
      <div class="card-header" style="flex-wrap:wrap;">
        <h3 class="card-title">${title}</h3>
        ${right}
      </div>
      ${inner}
    </section>`;
}
function etfpEmpty(msg, notes = []) {
  msg = (ETFP.emptyPrefix || "") + msg;
  const extra = notes.length ? `<ul class="etfp-notes">${notes.map((n) => `<li>${etfoEsc(n)}</li>`).join("")}</ul>` : "";
  return `<div class="etfp-empty">${etfoEsc(msg)}${extra}</div>`;
}
function etfpNotesFor(notes, kws) {
  return (notes || []).filter((n) => kws.some((k) => String(n).includes(k)));
}
const etfpLots = (v) => (etfoNum(v) === null ? "-" : fmtNum(v));
const etfpPct = (v, d = 2) => (etfoNum(v) === null ? "-" : `${fmtNum(v, d)}%`);

function etfpRenderDetail() {
  const root = etfpRoot();
  const code = ETFP.code;
  const u = ETFO.byCode.get(code);
  const d = ETFP.detail;
  if (!d && !u) {
    if (!ETFP.settled || (!ETFO.uni && !ETFO.err)) {
      root.innerHTML = `<div class="card"><div class="loading">載入 ${etfoEsc(code)} 明細中...</div></div>`;
      return;
    }
    etfpSetTitle(code);
    root.innerHTML = `<div class="card"><div class="error-msg">查無 ETF「${etfoEsc(code)}」${ETFP.detailErr ? `：${etfoEsc(ETFP.detailErr)}` : ""}</div>
      <div class="status-note">可能是代號錯誤、已下市，或今日清單尚未更新。<a href="${etfoHomeUrl()}">回首頁</a></div></div>`;
    return;
  }
  const b = etfoNorm(etfpMergeBasics(u, { ...(d && d.basics), code, name: (d && d.name) || (d && d.basics && d.basics.name) }));
  const notes = (d && Array.isArray(d.notes)) ? d.notes.map(String) : [];
  const uni = ETFO.uni || {};
  document.title = `${b.name} ${b.code}｜ETF 總覽`;
  const h1 = document.getElementById("etfpTitle");
  if (h1) h1.style.display = "none";  // 單檔頁名稱已在摘要卡，頂端只留返回鈕
  // 明細檔取不到時，各區塊統一說明「明細尚未產出」，不誤導成「查無資料」
  ETFP.emptyPrefix = !d ? `此檔明細尚未產出（${ETFP.detailErr || "明細載入失敗"}）；` : "";

  // ---- 頂部摘要
  const cls = etfoCls(b.chg);
  const kpi = (label, val, c = "", sub = "") => `<div class="kpi"><div class="kpi-label">${label}</div><div class="kpi-value ${c}">${val}</div>${sub ? `<div class="kpi-sub">${sub}</div>` : ""}</div>`;
  const tags = etfoTagsHtml(b, 10);
  const hero = `
    <div class="card etfp-hero">
      <div class="etfp-hero-top">
        <div style="min-width:0;">
          <div class="etfp-hero-name">${etfoEsc(b.name)} <span class="etfp-hero-code">${etfoEsc(b.code)}</span></div>
          <div class="etfo-card-meta">${etfoMetaLine(b)}</div>
          ${tags ? `<div class="etfo-tags" style="margin-top:6px;">${tags}</div>` : ""}
        </div>
        <div class="etfp-hero-star">${etfoStarHtml(b.code)}</div>
      </div>
      <div class="etfo-price-row" style="margin:8px 0 10px;">
        <span class="etfo-price ${cls}" style="font-size:1.9rem;">${etfoFmt(b.close, 2)}</span>
        <span class="etfo-chg ${cls}" style="font-size:0.95rem;">${etfoSigned(b.chg, 2)}（${etfoSigned(b.chg_pct, 2, "%")}）</span>
        <span class="status-note" style="margin:0;">收盤・${etfoDate(uni.date || (d && d.holdings && d.holdings.date))}</span>
      </div>
      ${ETFP.detailErr ? `<div class="error-msg" style="margin:0 0 10px;">⚠️ ${etfoEsc(ETFP.detailErr)}；以下僅顯示清單中的摘要資料。</div>` : ""}
      <div class="etfp-kpis">
        ${kpi("預估淨值", etfoFmt(b.est_nav !== null ? b.est_nav : b.nav, 2), "", b.nav !== null ? `淨值 ${etfoFmt(b.nav, 2)}` : "")}
        ${kpi("折溢價", etfoSigned(b.premium_pct, 2, "%"), etfoCls(b.premium_pct), b.premium_pct === null ? "" : b.premium_pct >= 0 ? "溢價（市價高於淨值）" : "折價（市價低於淨值）")}
        ${kpi("成交量", b.volume_lots === null ? "-" : `${fmtNum(b.volume_lots)} 張`)}
        ${kpi("整年殖利率", etfpPct(b.yield_ttm), "", b.div_ttm !== null ? `近一年配 ${fmtNum(b.div_ttm, 3)} 元` : "近一年無配息")}
        ${kpi("近1年漲跌", etfoSigned(b.ret_1y, 2, "%"), etfoCls(b.ret_1y), `近1月 ${etfoSigned(b.ret_1m, 2, "%")}・近3月 ${etfoSigned(b.ret_3m, 2, "%")}`)}
        ${kpi("規模", b.aum_b === null ? "-" : `${fmtNum(b.aum_b, 1)} 億`, "", b.holders !== null ? `受益人 ${fmtNum(b.holders)}` : "")}
        ${kpi("總費用率", etfpPct(b.fee_total), "", b.fee_mgmt !== null ? `經理費 ${etfpPct(b.fee_mgmt)}` : "")}
        ${kpi("年化波動", etfpPct(b.vol_1y, 1), "", "近1年日報酬標準差")}
      </div>
    </div>`;
  const jumps = [["etfpBasics", "基本資料"], ["etfpNav", "淨值走勢"], ["etfpIndustry", "產業分類"], ["etfpHold", "持股"],
    ["etfpChanges", "成分股進出"], ["etfpInsti", "三大法人"], ["etfpTdcc", "大股東"], ["etfpDivs", "配息"]];
  const jumpHtml = `<nav class="etfp-jump etfo-chips">${jumps.map(([id, lab]) => `<a class="etfo-chip" href="#${id}">${lab}</a>`).join("")}</nav>`;

  // ---- 基本資料
  const join = (a) => (Array.isArray(a) && a.length ? a.map(etfoEsc).join("、") : "-");
  const isBond = b.kinds.includes("債券型");
  const dl = [
    ["代號", etfoEsc(b.code)], ["名稱", etfoEsc(b.name)], ["上市櫃", b.market === "TPEX" ? "上櫃" : "上市"],
    ["類型", join(b.kinds)], ["投資方向", join(b.themes)], ["投資市場", join(b.markets)],
    ...(b.bond_tags.length ? [["債券類別", join(b.bond_tags)]] : []),
    ["發行公司", etfoEsc(b.issuer || "-")], ["經理人", etfoEsc(b.manager || "-")],
    ["追蹤指數", etfoEsc(b.index || (b.is_active ? "無（主動式）" : "-"))], ["基金類型", etfoEsc(b.fund_type || "-")],
    ["投資標的", etfoEsc(b.target || "-")], ...(b.custodian ? [["保管機構", etfoEsc(b.custodian)]] : []),
    ["成立日", etfoDate(b.inception)], ["上市日", etfoDate(b.listing_date)],
    ["成立年限", b.age_years === null ? "-" : `${fmtNum(b.age_years, 1)} 年`],
    ["規模", b.aum_b === null ? "-" : `${fmtNum(b.aum_b, 1)} 億`], ["受益人數", b.holders === null ? "-" : fmtNum(b.holders)],
    ["經理費", etfpPct(b.fee_mgmt)], ["總費用率", etfpPct(b.fee_total)],
    ["配息頻率", etfoEsc(b.div_freq || "-")], ["最近一次配息", b.last_div === null ? "-" : `${fmtNum(b.last_div, 3)} 元`],
    ["預估年化殖利率", etfpPct(b.est_yield)], ["整年殖利率", etfpPct(b.yield_ttm)],
    ["近1月／3月／1年", `<span class="${etfoCls(b.ret_1m)}">${etfoSigned(b.ret_1m, 2, "%")}</span>／<span class="${etfoCls(b.ret_3m)}">${etfoSigned(b.ret_3m, 2, "%")}</span>／<span class="${etfoCls(b.ret_1y)}">${etfoSigned(b.ret_1y, 2, "%")}</span>`],
    ["年化標準差", etfpPct(b.vol_1y, 1)],
    ["持股檔數", b.n_holdings === null ? "-" : fmtNum(b.n_holdings)], ["前十大占比", etfpPct(b.top10_pct, 1)],
    ...(isBond ? [["債券年期", etfoEsc(b.bond_tenor || "-")], ["債券信用", etfoEsc(b.bond_credit || "-")]] : [["台積電占比", etfpPct(b.tsmc_pct, 1)]]),
  ];
  const basicsHtml = `<div class="etfp-dl">${dl.map(([k, v]) => `<div class="etfp-dl-item"><span>${k}</span><b>${v}</b></div>`).join("")}</div>`;

  // ---- 淨值與折溢價
  const navRows = ((d && d.nav) || []).map((r) => ({ date: String(r.date || ""), nav: etfoNum(r.nav), close: etfoNum(r.close), premium_pct: etfoNum(r.premium_pct) }))
    .filter((r) => r.date).sort((a, z) => a.date.localeCompare(z.date));
  ETFP.navRows = navRows;
  const navSince = uni.nav_since ? `每日淨值自 ${etfoDate(uni.nav_since)} 起累積` : "每日淨值自上線日起累積";
  let navHtml;
  if (navRows.length >= 2) {
    navHtml = `
      <div class="etfp-legend"><span class="lg-nav">━ 淨值</span><span class="lg-close">━ 市價</span><span class="lg-prem">▮ 折溢價%</span></div>
      <div class="etfp-readout" id="etfpNavReadout"></div>
      <div id="etfpNavChart" class="etfp-chart"></div>
      <div class="status-note">${navSince}，目前 ${navRows.length} 筆。上圖為淨值與市價，下圖為折溢價（紅＝溢價、綠＝折價）。</div>`;
  } else if (navRows.length === 1) {
    const r = navRows[0];
    navHtml = etfpEmpty(`${navSince}，目前只有 1 筆（${etfoDate(r.date)}：淨值 ${etfoFmt(r.nav, 2)}、市價 ${etfoFmt(r.close, 2)}、折溢價 ${etfoSigned(r.premium_pct, 2, "%")}），累積 2 筆以上後顯示走勢圖。`, etfpNotesFor(notes, ["淨值"]));
  } else {
    navHtml = etfpEmpty(`${navSince}，目前尚無資料。`, etfpNotesFor(notes, ["淨值"]));
  }

  // ---- 產業分類
  const ind = ((d && d.industry) || []).filter((r) => etfoNum(r.weight) !== null).sort((a, z) => z.weight - a.weight);
  const maxW = Math.max(...ind.map((r) => r.weight), 0.0001);
  const indHtml = ind.length
    ? `<div class="etfp-bars">${ind.map((r) => `
        <div class="etfp-bar-row">
          <div class="etfp-bar-name" title="${etfoEsc(r.name)}">${etfoEsc(r.name || "其他／海外")}</div>
          <div class="etfp-bar-track"><div class="etfp-bar-fill" style="width:${Math.max(1, (r.weight / maxW) * 100).toFixed(1)}%;"></div></div>
          <div class="etfp-bar-val">${fmtNum(r.weight, 2)}%${etfoNum(r.count) !== null ? `<span>（${fmtNum(r.count)} 檔）</span>` : ""}</div>
        </div>`).join("")}</div>
       <div class="status-note">依持股權重加總；非台股或查不到產業者歸「其他／海外」。</div>`
    : etfpEmpty(isBond ? "債券型 ETF 無股票產業分類。" : "查無產業分類資料（持股尚未取得或成分皆為海外標的）。", etfpNotesFor(notes, ["產業", "持股"]));

  // ---- 持股
  const hold = (d && d.holdings && Array.isArray(d.holdings.rows)) ? d.holdings.rows : [];
  const holdShown = ETFP.holdAll ? hold : hold.slice(0, 15);
  const holdHtml = hold.length
    ? `<div class="table-wrap expanded" style="max-height:none;"><table>
        <thead><tr><th>成分</th><th>產業</th><th>權重</th><th>持有張數</th></tr></thead>
        <tbody>${holdShown.map((r, i) => `
          <tr><td><div class="etfi-name"><span class="rank-num">${i + 1}.</span>${etfoEsc(r.name || r.code)}</div><div class="etfi-code">${etfoEsc(r.code || "")}</div></td>
          <td style="white-space:normal;">${etfoEsc(r.industry || "-")}</td><td><strong>${etfpPct(r.weight)}</strong></td><td>${etfpLots(r.lots)}</td></tr>`).join("")}
        </tbody></table></div>
       ${hold.length > 15 ? `<div class="etfo-more"><button type="button" class="secondary" onclick="ETFP.holdAll=!ETFP.holdAll;etfpRenderDetail()">${ETFP.holdAll ? "收合" : `顯示全部 ${hold.length} 檔`}</button></div>` : ""}`
    : etfpEmpty("查無持股資料。", etfpNotesFor(notes, ["持股"]));
  const holdRight = d && d.holdings && d.holdings.date ? `<span class="badge">${etfoDate(d.holdings.date)}・${hold.length} 檔</span>` : "";

  // ---- 成分股進出（依日期折疊）
  const changes = ((d && d.changes) || []).slice().sort((a, z) => String(z.date).localeCompare(String(a.date)));
  const chgList = (title, arr, kind) => {
    if (!arr || !arr.length) return "";
    return `<div class="etfp-chg-col ${kind}"><div class="etfp-chg-h">${title}（${arr.length}）</div>
      ${arr.map((r) => `<div class="etfp-chg-item"><span>${etfoEsc(r.name || r.code)} <small>${etfoEsc(r.code || "")}</small></span>
        <span>${etfoNum(r.delta_lots) !== null ? `<b class="${etfoCls(r.delta_lots)}">${fmtSigned(r.delta_lots)} 張</b>・` : ""}${etfoNum(r.lots) !== null ? `${fmtNum(r.lots)} 張` : ""}${etfoNum(r.weight) !== null ? `・${fmtNum(r.weight, 2)}%` : ""}</span></div>`).join("")}</div>`;
  };
  const chgHtml = changes.length
    ? changes.map((c, i) => {
      const n = (k) => (c[k] || []).length;
      return `<details class="etfp-chg"${i === 0 ? " open" : ""}>
        <summary><span class="etfp-chg-date">${etfoDate(c.date)}</span>${c.prev_date ? `<span class="etfp-chg-prev">較 ${etfoDate(c.prev_date).slice(5)}</span>` : ""}
          <span class="etfp-chg-cnt"><b class="up">新增 ${n("added")}</b>・<b class="down">剔除 ${n("removed")}</b>・加碼 ${n("increased")}・減碼 ${n("decreased")}</span></summary>
        <div class="etfp-chg-body">
          ${chgList("🆕 新增", c.added, "add")}${chgList("❌ 剔除", c.removed, "rm")}${chgList("🔺 加碼", c.increased, "inc")}${chgList("🔻 減碼", c.decreased, "dec")}
          ${n("added") + n("removed") + n("increased") + n("decreased") === 0 ? `<div class="status-note">這天無變動。</div>` : ""}
        </div>
      </details>`;
    }).join("") + `<div class="status-note">近 60 個持股快照日中有變動的日子（點日期展開）。</div>`
    : etfpEmpty("近 60 個快照日查無成分股變動（或持股快照尚不足兩日）。", etfpNotesFor(notes, ["持股", "快照", "成分"]));

  // ---- 三大法人（表格＋累計）
  const insti = ((d && d.insti) || []).map((r) => ({ date: String(r.date || ""), foreign: etfoNum(r.foreign), trust: etfoNum(r.trust), dealer: etfoNum(r.dealer), total: etfoNum(r.total) }))
    .filter((r) => r.date).sort((a, z) => a.date.localeCompare(z.date));
  let instiHtml;
  if (insti.length) {
    let run = 0;
    const withCum = insti.map((r) => {
      const tot = r.total !== null ? r.total : (r.foreign || 0) + (r.trust || 0) + (r.dealer || 0);
      run += tot;
      return { ...r, total: tot, cum: run };
    }).reverse();
    const periods = [5, 20, 60, 120].filter((p) => p < insti.length);
    periods.push(insti.length);
    const sumOf = (k, p) => withCum.slice(0, p).reduce((s, r) => s + (r[k] || 0), 0);
    const who = [["foreign", "外資"], ["trust", "投信"], ["dealer", "自營商"], ["total", "合計"]];
    const cumTable = `<div class="table-wrap expanded" style="max-height:none;margin-bottom:12px;"><table>
      <thead><tr><th>累計買賣超(張)</th>${periods.map((p) => `<th>${p === insti.length ? `全部 ${p} 日` : `近${p}日`}</th>`).join("")}</tr></thead>
      <tbody>${who.map(([k, lab]) => `<tr><td><strong>${lab}</strong></td>${periods.map((p) => { const v = sumOf(k, p); return `<td class="${clsOf(v)}">${fmtSigned(v)}</td>`; }).join("")}</tr>`).join("")}</tbody>
    </table></div>`;
    const dayRows = ETFP.instiAll ? withCum : withCum.slice(0, 20);
    const dayTable = `<div class="table-wrap expanded" style="max-height:none;"><table>
      <thead><tr><th>日期</th><th>外資</th><th>投信</th><th>自營商</th><th>合計</th><th>累計合計</th></tr></thead>
      <tbody>${dayRows.map((r) => `<tr><td>${etfoDate(r.date)}</td>
        ${["foreign", "trust", "dealer", "total"].map((k) => `<td class="${etfoCls(r[k])}">${r[k] === null ? "-" : fmtSigned(r[k])}</td>`).join("")}
        <td class="${clsOf(r.cum)}"><strong>${fmtSigned(r.cum)}</strong></td></tr>`).join("")}</tbody>
    </table></div>
    ${withCum.length > 20 ? `<div class="etfo-more"><button type="button" class="secondary" onclick="ETFP.instiAll=!ETFP.instiAll;etfpRenderDetail()">${ETFP.instiAll ? "只看近 20 日" : `顯示全部 ${withCum.length} 日`}</button></div>` : ""}
    <div class="status-note">單位：張；「累計合計」＝自 ${etfoDate(insti[0].date)} 起三大法人合計買賣超逐日累加。</div>`;
    instiHtml = cumTable + dayTable;
  } else {
    instiHtml = etfpEmpty("查無三大法人買賣資料。", etfpNotesFor(notes, ["法人"]));
  }

  // ---- 大股東動向（集保，每週）
  const tdcc = ((d && d.tdcc) || []).slice().sort((a, z) => String(z.date).localeCompare(String(a.date)));
  const tdccSince = uni.tdcc_since ? `集保股權分散自 ${etfoDate(uni.tdcc_since)} 起每週累積` : "集保股權分散自上線日起每週累積";
  const dpp = (a, z) => (etfoNum(a) === null || etfoNum(z) === null ? "" : `<div class="etfi-sub ${clsOf(a - z)}">${fmtSigned(a - z, 2)}</div>`);
  const tdccHtml = tdcc.length
    ? `<div class="table-wrap expanded" style="max-height:none;"><table>
        <thead><tr><th>週（資料日）</th><th>股東人數</th><th>400張以上%</th><th>1000張以上%</th><th>散戶%</th></tr></thead>
        <tbody>${tdcc.map((r, i) => {
          const p = tdcc[i + 1];
          const dh = p && etfoNum(r.holders) !== null && etfoNum(p.holders) !== null ? r.holders - p.holders : null;
          return `<tr><td>${etfoDate(r.date)}</td>
            <td>${etfpLots(r.holders)}${dh !== null ? `<div class="etfi-sub ${clsOf(dh)}">${fmtSigned(dh)}</div>` : ""}</td>
            <td>${etfpPct(r.big400_pct)}${p ? dpp(r.big400_pct, p.big400_pct) : ""}</td>
            <td>${etfpPct(r.big1000_pct)}${p ? dpp(r.big1000_pct, p.big1000_pct) : ""}</td>
            <td>${etfpPct(r.retail_pct)}${p ? dpp(r.retail_pct, p.retail_pct) : ""}</td></tr>`;
        }).join("")}</tbody></table></div>
       <div class="status-note">${tdccSince}；小字為與前一週相比（百分點）。</div>`
    : etfpEmpty(`${tdccSince}，目前尚無資料。`, etfpNotesFor(notes, ["集保", "大股東", "股權"]));

  // ---- 配息紀錄＋整年殖利率
  const divs = ((d && d.dividends) || []).map((r) => ({ ex: String(r.ex_date || ""), pay: String(r.pay_date || ""), amount: etfoNum(r.amount), y: etfoNum(r.yield_ann) }))
    .sort((a, z) => z.ex.localeCompare(a.ex));
  const yTtm = etfoNum(d && d.yield_ttm) !== null ? d.yield_ttm : b.yield_ttm;
  const freq = (d && d.div_freq) || b.div_freq || "-";
  const refDate = uni.date || etfoToday();
  const yearAgo = (() => { const [yy, mm, dd] = refDate.split("-").map(Number); return new Date(Date.UTC(yy, mm - 1, dd - 365)).toISOString().slice(0, 10); })();
  const sum365 = divs.filter((r) => r.ex && r.ex > yearAgo && r.ex <= refDate && r.amount !== null).reduce((s, r) => s + r.amount, 0);
  const divKpis = `<div class="etfp-kpis" style="margin-bottom:12px;">
      ${kpi("整年殖利率", etfpPct(yTtm), "", "近 365 天除息合計 ÷ 現價")}
      ${kpi("配息頻率", etfoEsc(freq))}
      ${kpi("近一年配息合計", divs.length ? `${fmtNum(sum365, 3)} 元` : (b.div_ttm !== null ? `${fmtNum(b.div_ttm, 3)} 元` : "-"))}
      ${kpi("最近一次", divs.length && divs[0].amount !== null ? `${fmtNum(divs[0].amount, 3)} 元` : (b.last_div !== null ? `${fmtNum(b.last_div, 3)} 元` : "-"), "", divs.length ? `除息 ${etfoDate(divs[0].ex)}` : "")}
    </div>`;
  const today = etfoToday();
  const divHtml = divKpis + (divs.length
    ? `<div class="table-wrap expanded" style="max-height:none;"><table>
        <thead><tr><th>除息日</th><th>發放日</th><th>每單位配息(元)</th><th>年化殖利率</th></tr></thead>
        <tbody>${divs.map((r) => `<tr><td>${etfoDate(r.ex)}${r.ex > today ? ` <span class="etfo-tag new">即將除息</span>` : ""}</td><td>${etfoDate(r.pay)}${r.pay && r.pay >= today && r.ex <= today ? ` <span class="etfo-tag theme">待發放</span>` : ""}</td>
          <td><strong>${r.amount === null ? "-" : fmtNum(r.amount, 3)}</strong></td><td>${etfpPct(r.y)}</td></tr>`).join("")}</tbody></table></div>`
    : etfpEmpty(b.div_freq === "不配息" ? "此 ETF 不配息。" : "查無配息紀錄（可能為不配息或上市未滿一個配息週期）。", etfpNotesFor(notes, ["配息", "除息"])));

  // ---- 說明與來源
  const src = (d && d.sources) || {};
  const srcLabels = { holdings: "持股", nav: "淨值", tdcc: "集保", dividends: "配息", insti: "法人", basics: "基本資料" };
  const notesHtml = (notes.length || Object.keys(src).length)
    ? `${notes.length ? `<ul class="etfp-notes">${notes.map((n) => `<li>${etfoEsc(n)}</li>`).join("")}</ul>` : ""}
       ${Object.keys(src).length ? `<div class="etfp-src">${Object.entries(src).filter(([, v]) => v).map(([k, v]) => `<div><span>${etfoEsc(srcLabels[k] || k)}</span>${etfoEsc(v)}</div>`).join("")}</div>` : ""}`
    : etfpEmpty("無補充說明。");

  root.innerHTML = hero + jumpHtml
    + etfpSec("etfpBasics", "📋 基本資料", basicsHtml)
    + etfpSec("etfpNav", "📈 淨值與折溢價走勢", navHtml)
    + etfpSec("etfpIndustry", "🏭 持股產業分類", indHtml)
    + etfpSec("etfpHold", "📦 持股明細", holdHtml, holdRight)
    + etfpSec("etfpChanges", "🔄 成分股進出紀錄", chgHtml)
    + etfpSec("etfpInsti", "🏛️ 三大法人買賣超", instiHtml, insti.length ? `<span class="badge">近 ${insti.length} 交易日</span>` : "")
    + etfpSec("etfpTdcc", "👥 大股東動向（集保每週）", tdccHtml)
    + etfpSec("etfpDivs", "💰 配息紀錄與整年殖利率", divHtml)
    + etfpSec("etfpNotes", "ℹ️ 資料說明", notesHtml);
  if (navRows.length >= 2) etfpDrawNav();
}

// ---- 淨值與折溢價走勢（手寫 SVG）：上半淨值／市價折線，下半折溢價柱狀
function etfpDrawNav() {
  const host = document.getElementById("etfpNavChart");
  const rows = ETFP.navRows;
  if (!host || rows.length < 2) return;
  const W = Math.max(280, Math.round(host.clientWidth || 600));
  ETFP.navW = W;
  const small = W < 480;
  const H = small ? 240 : 280;
  const padL = 46, padR = 12, padT = 10, gap = 26, axisH = 18;
  const botH = small ? 54 : 66;
  const topH = H - padT - gap - botH - axisH;
  const n = rows.length;
  const plotW = W - padL - padR;
  const x = (i) => padL + (i * plotW) / (n - 1);
  const vals = rows.flatMap((r) => [r.nav, r.close]).filter((v) => v !== null);
  let lo = Math.min(...vals), hi = Math.max(...vals);
  if (!(hi > lo)) { hi += 0.5; lo -= 0.5; }
  const pad = (hi - lo) * 0.08; lo -= pad; hi += pad;
  const y = (v) => padT + ((hi - v) / (hi - lo)) * topH;
  const line = (key) => {
    let dstr = "", pen = false;
    rows.forEach((r, i) => {
      if (r[key] === null) { pen = false; return; }
      dstr += `${pen ? "L" : "M"}${x(i).toFixed(1)},${y(r[key]).toFixed(1)}`;
      pen = true;
    });
    return dstr;
  };
  const grid = [0, 1, 2, 3].map((k) => {
    const v = lo + ((hi - lo) * k) / 3;
    const yy = y(v).toFixed(1);
    return `<line x1="${padL}" x2="${W - padR}" y1="${yy}" y2="${yy}" stroke="rgba(148,163,184,0.16)"/>
      <text x="${padL - 6}" y="${yy}" fill="#94a3b8" font-size="11" text-anchor="end" dominant-baseline="middle">${v.toFixed(2)}</text>`;
  }).join("");
  const pv = rows.map((r) => r.premium_pct).filter((v) => v !== null);
  const pm = Math.max(0.2, ...pv.map((v) => Math.abs(v)));
  const y0 = padT + topH + gap + botH / 2;
  const bw = Math.max(1.5, Math.min(12, (plotW / n) * 0.7));
  const bars = rows.map((r, i) => {
    if (r.premium_pct === null) return "";
    const h = (Math.abs(r.premium_pct) / pm) * (botH / 2);
    const yy = r.premium_pct >= 0 ? y0 - h : y0;
    return `<rect x="${(x(i) - bw / 2).toFixed(1)}" y="${yy.toFixed(1)}" width="${bw.toFixed(1)}" height="${Math.max(0.8, h).toFixed(1)}" fill="${r.premium_pct >= 0 ? "#f87171" : "#34d399"}" opacity="0.85"/>`;
  }).join("");
  const xl = [0, Math.floor((n - 1) / 2), n - 1].filter((v, i, a) => a.indexOf(v) === i).map((i) => {
    const anchor = i === 0 ? "start" : i === n - 1 ? "end" : "middle";
    return `<text x="${x(i).toFixed(1)}" y="${H - 4}" fill="#94a3b8" font-size="11" text-anchor="${anchor}">${etfoDate(rows[i].date).slice(5)}</text>`;
  }).join("");
  host.innerHTML = `
    <svg width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" role="img" aria-label="淨值與折溢價走勢" style="display:block;touch-action:pan-y;">
      ${grid}
      <path d="${line("close")}" fill="none" stroke="#fbbf24" stroke-width="1.6" stroke-linejoin="round" opacity="0.9"/>
      <path d="${line("nav")}" fill="none" stroke="#38bdf8" stroke-width="2" stroke-linejoin="round"/>
      <text x="${padL}" y="${padT + topH + gap - 8}" fill="#94a3b8" font-size="11">折溢價 %</text>
      <line x1="${padL}" x2="${W - padR}" y1="${y0}" y2="${y0}" stroke="rgba(148,163,184,0.35)"/>
      <text x="${padL - 6}" y="${y0 - botH / 2 + 4}" fill="#94a3b8" font-size="10" text-anchor="end">+${pm.toFixed(2)}</text>
      <text x="${padL - 6}" y="${y0}" fill="#94a3b8" font-size="10" text-anchor="end" dominant-baseline="middle">0</text>
      <text x="${padL - 6}" y="${y0 + botH / 2}" fill="#94a3b8" font-size="10" text-anchor="end">-${pm.toFixed(2)}</text>
      ${bars}
      ${xl}
      <line id="etfpNavHover" x1="0" x2="0" y1="${padT}" y2="${y0 + botH / 2}" stroke="rgba(226,232,240,0.55)" stroke-dasharray="3 3" visibility="hidden"/>
    </svg>`;
  const svg = host.querySelector("svg");
  const hover = svg.querySelector("#etfpNavHover");
  const readout = document.getElementById("etfpNavReadout");
  const show = (i) => {
    const r = rows[i];
    if (readout) readout.innerHTML = `${etfoDate(r.date)}　淨值 <b style="color:#38bdf8;">${etfoFmt(r.nav, 2)}</b>　市價 <b style="color:#fbbf24;">${etfoFmt(r.close, 2)}</b>　折溢價 <b class="${etfoCls(r.premium_pct)}">${etfoSigned(r.premium_pct, 2, "%")}</b>`;
  };
  show(n - 1);
  const onMove = (e) => {
    const rect = svg.getBoundingClientRect();
    const px = ((e.clientX - rect.left) * W) / rect.width;
    const i = Math.min(n - 1, Math.max(0, Math.round(((px - padL) * (n - 1)) / plotW)));
    hover.setAttribute("x1", x(i));
    hover.setAttribute("x2", x(i));
    hover.setAttribute("visibility", "visible");
    show(i);
  };
  svg.addEventListener("pointermove", onMove);
  svg.addEventListener("pointerdown", onMove);
  svg.addEventListener("pointerleave", () => { hover.setAttribute("visibility", "hidden"); show(n - 1); });
}
let etfpResizeTimer = null;
window.addEventListener("resize", () => {
  clearTimeout(etfpResizeTimer);
  etfpResizeTimer = setTimeout(() => {
    const host = document.getElementById("etfpNavChart");
    if (host && ETFP.navRows.length >= 2 && Math.abs((host.clientWidth || 0) - ETFP.navW) > 4) etfpDrawNav();
  }, 150);
});

// ---- 啟動
(function etfpBoot() {
  const params = new URLSearchParams(location.search);
  const back = document.getElementById("etfpBack");
  if (back) back.href = etfoHomeUrl();
  ETFP.code = String(params.get("code") || "").trim().toUpperCase();
  ETFP.mode = ETFP.code ? "detail" : "list";
  // 從本站清單頁點進這一檔時才顯示「回列表」
  try {
    const prev = JSON.parse(sessionStorage.getItem("etfp_back") || "null");
    const backList = document.getElementById("etfpBackList");
    if (ETFP.mode === "detail" && prev && prev.to === location.href && /etf\.html\?/.test(prev.from) && backList) {
      backList.href = prev.from;
      backList.style.display = "";
    }
  } catch {}
  if (ETFP.mode === "detail") {
    etfoSubscribe(() => etfpRenderDetail());
    etfpRenderDetail();
    etfoLoadUniverse(false);
    etfpLoadDetail(ETFP.code);
  } else {
    try { sessionStorage.removeItem("etfp_back"); } catch {}
    ETFP.conds = etfoParseConds(location.search);
    const title = etfoCondsTitle(ETFP.conds);
    document.title = `${title}｜ETF 總覽`;
    etfpSetTitle(title);
    etfoSubscribe(() => etfpRenderList());
    etfpRenderList();
    etfoLoadUniverse(false);
  }
  // 雲端自選（管理員、開啟雲端自選的個人分享連結）：同首頁 initAuthUI 的判斷
  if (!ETFO_MOCK) {
    fetch("/api/me").then((r) => (r.ok ? r.json() : null)).then((me) => {
      if (me && me.cloud_watch && typeof initCloudWatchlist === "function") initCloudWatchlist();
    }).catch(() => {});
  }
})();
