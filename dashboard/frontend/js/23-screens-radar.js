function selectChipFilter(k) {
  chipCond = k;
  renderChipScreens();
}

function isEtfOrPref(code) {
  const c = String(code || "").trim().toUpperCase();
  return /^(?:00|02)/.test(c) || /^[1-9]\d{3}[A-Z]/.test(c);
}

function renderChipScreens() {
  const box = document.getElementById("screensBox");
  const chips = document.getElementById("screensChips");
  const note = document.getElementById("screensNote");
  if (chips) {
    const bullBtns = CHIP_BULL_FILTERS.map(([k, lbl]) =>
      `<button class="tech-cond-btn bull${chipCond === k ? " active" : ""}" onclick="selectChipFilter('${k}')">${lbl}</button>`
    ).join("");
    const bearBtns = CHIP_BEAR_FILTERS.map(([k, lbl]) =>
      `<button class="tech-cond-btn bear${chipCond === k ? " active" : ""}" onclick="selectChipFilter('${k}')">${lbl}</button>`
    ).join("");
    chips.innerHTML = `
      <div class="tech-filter-card">
        <div class="tech-filter-row">
          <span class="tech-row-label up">🔴 偏多訊號</span>
          <div class="tech-btn-grid">${bullBtns}</div>
        </div>
        <div class="tech-filter-row">
          <span class="tech-row-label down">🟢 偏空訊號</span>
          <div class="tech-btn-grid">${bearBtns}</div>
        </div>
      </div>`;
  }
  const d = chipScreensData;
  if (!box || !d) return;
  const r = d.rules || {};
  if (note) {
    note.textContent = `※ 以最新法人盤後資料為準（${d.date || "-"}）`;
  }
  const nameCell = (x) => {
    const safeN = String(x.name || "").replace(/'/g, "");
    const lim = x.close ? limitCls(x.close, x.prev, x.code, x.limit_up, x.limit_down) : "";
    return `<td class="alert-stock" style="cursor:pointer;white-space:nowrap;" onclick="selectStockFromRanking('${x.code}','${safeN}','${x.market}')" title="${x.code} ${escapeHtml(x.name)}">${stockNameStackHtml(x.code, x.name, { nameCls: lim, subExtra: buildMiniStarHtml(x.code) })}</td>`;
  };
  const priceCells = (x) => x.close
    ? `<td class="num" style="line-height:1.25;">${fmtNum(x.close, 2)}<br><span class="${clsOf(x.pct)}" style="font-size:0.76rem;">${fmtSigned(x.pct, 2, "%")}</span></td>`
    : `<td class="num" style="color:var(--muted);">-</td>`;
  const lots = (v) => `<span class="${clsOf(v)}">${fmtSigned(v, 0)}</span>`;
  const excludeEtf = !!document.getElementById("chkIncludeEtfScreens")?.checked;
  const keepEtf = (x) => !excludeEtf || !isEtfOrPref(x.code);
  let rows = [], head = "";
  if (chipCond === "foreign_buy" || chipCond === "foreign_sell" || chipCond === "trust_buy" || chipCond === "trust_sell") {
    const [whoKey, sideKey] = chipCond.split("_");
    const list = tableSort("chip", (d.streaks || []).filter((x) => keepEtf(x) && x.who === whoKey && x.side === sideKey),
      // 連賣: lots are negative, so rank by size of the selling (most sold first)
      { days: (x) => x.days, cum: (x) => (sideKey === "sell" ? -1 : 1) * x.cum_lots,
        today: (x) => (sideKey === "sell" ? -1 : 1) * (whoKey === "foreign" ? x.foreign_lots : x.trust_lots), pct: (x) => x.close ? x.pct : null });
    head = `<th style="width:32%;">股票</th><th class="num" style="width:24%;">${tableSortHead("chip", "days", "連續", true)}／${tableSortHead("chip", "cum", "累計")}</th><th class="num" style="width:22%;">${tableSortHead("chip", "today", "今日")}</th><th class="num" style="width:22%;">${tableSortHead("chip", "pct", "漲跌")}</th>`;
    rows = list.map((x) => `<tr>${nameCell(x)}
      <td class="num" style="line-height:1.25;"><strong>${x.days}${x.capped ? "+" : ""}</strong> 日<br><span style="font-size:0.78rem;">${lots(x.cum_lots)}</span></td>
      <td class="num">${lots(whoKey === "foreign" ? x.foreign_lots : x.trust_lots)}</td>
      ${priceCells(x)}</tr>`);
  } else if (chipCond === "first") {
    const list = tableSort("chip", (d.trust_first || []).filter(keepEtf), { trust: (x) => x.trust_lots, foreign: (x) => x.foreign_lots, pct: (x) => x.close ? x.pct : null });
    head = `<th style="width:32%;">股票</th><th class="num" style="width:24%;">${tableSortHead("chip", "trust", "投信買超", true)}</th><th class="num" style="width:22%;">${tableSortHead("chip", "foreign", "外資")}</th><th class="num" style="width:22%;">${tableSortHead("chip", "pct", "漲跌")}</th>`;
    rows = list.map((x) => `<tr>${nameCell(x)}<td class="num">${lots(x.trust_lots)}</td><td class="num">${lots(x.foreign_lots)}</td>${priceCells(x)}</tr>`);
  } else {
    const list = tableSort("chip", (d.foreign_turn || []).filter(keepEtf), { foreign: (x) => x.foreign_lots, selldays: (x) => x.sell_days, pct: (x) => x.close ? x.pct : null });
    head = `<th style="width:32%;">股票</th><th class="num" style="width:24%;">${tableSortHead("chip", "foreign", "今日買超", true)}</th><th class="num" style="width:22%;">${tableSortHead("chip", "selldays", "前連賣")}</th><th class="num" style="width:22%;">${tableSortHead("chip", "pct", "漲跌")}</th>`;
    rows = list.map((x) => `<tr>${nameCell(x)}<td class="num">${lots(x.foreign_lots)}</td><td class="num" style="line-height:1.25;"><strong>${x.sell_days}</strong> 日<br><span style="font-size:0.78rem;">${lots(x.sell_lots)}</span></td>${priceCells(x)}</tr>`);
  }
  box.innerHTML = `
    <div class="card" style="margin:0;">
      <div class="status-note" style="margin:0 0 8px;">共 ${rows.length} 檔（點股票名稱看個股）${tableSortNote("chip")}</div>
      ${rows.length ? `<div class="table-wrap expanded" style="max-height:none;"><table class="screen-table" style="table-layout:fixed;width:100%;"><thead><tr>${head}</tr></thead><tbody>${rows.join("")}</tbody></table></div>`
        : `<div class="status-note">目前沒有符合條件的股票。</div>`}
    </div>`;
  appendSrcNote(box.firstElementChild, d.sources);
}

async function loadChipScreens(forceRefresh = false) {
  const box = document.getElementById("screensBox");
  const cacheKey = "chip_screens_v2";
  if (!forceRefresh) {
    const cached = readLocalCache(cacheKey);
    if (cached) {
      chipScreensData = cached.data;
      renderChipScreens();
      if (cached.fresh) return;
    }
  }
  if (box && !chipScreensData) box.innerHTML = `<div class="card"><div class="loading">計算籌碼篩選中（第一次可能需要十幾秒）...</div></div>`;
  try {
    const res = await fetch("/api/chip-screens");
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "載入籌碼篩選失敗");
    chipScreensData = data;
    writeLocalCache(cacheKey, data, Date.now() + 30 * 60 * 1000);
    renderChipScreens();
  } catch (err) {
    if (isNavAbortError(err)) return;
    if (box && !chipScreensData) box.innerHTML = `<div class="card"><div class="error-msg">${escapeHtml(err.message)}</div></div>`;
  }
}

let techData = null;
// one technical condition at a time (grouped by bull/bear); 投信/外資買超 are optional checkbox filters
const TECH_BULL_FILTERS = [
  ["high20", "創20日高"], ["high60", "創60日高"],
  ["ma20", "↑ 破月線"], ["ma60", "↑ 破季線"],
  ["kd_gold", "KD 金叉"], ["macd_up", "MACD 轉正"], ["bias5_up", "5日正乖離"],
  ["volx2", "爆量2倍"],
];
const TECH_BEAR_FILTERS = [
  ["low20", "創20日低"], ["low60", "創60日低"],
  ["ma20_down", "↓ 破月線"], ["ma60_down", "↓ 破季線"],
  ["kd_dead", "KD 死叉"], ["macd_down", "MACD 轉負"], ["bias5_down", "5日負乖離"],
];
const TECH_ADDONS = [["trust", "只看投信買超"], ["foreign", "只看外資買超"]];
const TECH_TAG = { high20: "20日高", high60: "60日高", low20: "20日低", low60: "60日低", volx2: "爆量", ma20: "↑ 破月線", ma60: "↑ 破季線", ma20_down: "↓ 破月線", ma60_down: "↓ 破季線", bias5_up: "正乖離", bias5_down: "負乖離", kd_gold: "KD金叉", kd_dead: "KD死叉", macd_up: "MACD轉正", macd_down: "MACD轉負" };
let techCond = "high20";
const techAddon = new Set();

function toggleTechFilter(k) {
  if (TECH_ADDONS.some(([a]) => a === k)) {
    if (techAddon.has(k)) techAddon.delete(k); else techAddon.add(k);
  } else {
    techCond = k;
  }
  renderTechScreens();
}

function isTwIntradayOrPendingClose(closeDateStr) {
  const tw = getTwNow();
  const wd = tw.getDay();
  if (wd === 0 || wd === 6) return false;
  const hhmm = tw.getHours() * 100 + tw.getMinutes();
  if (hhmm >= 900 && hhmm <= 1350) return true;
  const todayStr = `${tw.getFullYear()}-${String(tw.getMonth() + 1).padStart(2, "0")}-${String(tw.getDate()).padStart(2, "0")}`;
  return hhmm >= 900 && !!closeDateStr && closeDateStr < todayStr;
}

function renderTechScreens(forceLive = false) {
  const box = document.getElementById("techBox");
  const chips = document.getElementById("techChips");
  const note = document.getElementById("techNote");
  if (chips) {
    const bullBtns = TECH_BULL_FILTERS.map(([k, lbl]) =>
      `<button class="tech-cond-btn bull${techCond === k ? " active" : ""}" onclick="toggleTechFilter('${k}')">${lbl}</button>`
    ).join("");
    const bearBtns = TECH_BEAR_FILTERS.map(([k, lbl]) =>
      `<button class="tech-cond-btn bear${techCond === k ? " active" : ""}" onclick="toggleTechFilter('${k}')">${lbl}</button>`
    ).join("");
    const addonChks = TECH_ADDONS.map(([k, lbl]) => {
      const on = techAddon.has(k);
      return `<label class="tech-addon-chk${on ? " on" : ""}"><input type="checkbox"${on ? " checked" : ""} onchange="toggleTechFilter('${k}')" />${lbl}</label>`;
    }).join("");
    chips.innerHTML = `
      <div class="tech-filter-card">
        <div class="tech-filter-row">
          <span class="tech-row-label up">🔴 偏多訊號</span>
          <div class="tech-btn-grid">${bullBtns}</div>
        </div>
        <div class="tech-filter-row">
          <span class="tech-row-label down">🟢 偏空／超跌</span>
          <div class="tech-btn-grid">${bearBtns}</div>
        </div>
        <div class="tech-addon-bar">
          <span style="font-size:0.76rem;font-weight:700;color:var(--muted);min-width:78px;">🏛️ 籌碼疊加</span>
          ${addonChks}
        </div>
      </div>`;
  }
  const d = techData;
  if (!box || !d) return;
  if (note) {
    note.textContent = `※ 以收盤日 K 為準（${d.date || "-"}）`;
  }
  const excludeEtf = !!document.getElementById("chkIncludeEtfTech")?.checked;
  const list = (d.items || []).filter((x) => (!excludeEtf || !isEtfOrPref(x.code))
    && (x.flags || []).includes(techCond)
    && (!techAddon.has("trust") || x.trust_lots > 0) && (!techAddon.has("foreign") || x.foreign_lots > 0));
  if (techCond === "bias5_up") list.sort((a, b) => (b.bias5 || 0) - (a.bias5 || 0));
  if (techCond === "bias5_down") list.sort((a, b) => (a.bias5 || 0) - (b.bias5 || 0));
  if (techCond === "kd_gold") list.sort((a, b) => (a.kd?.k ?? 99) - (b.kd?.k ?? 99));   // lowest K (低檔) first
  if (techCond === "kd_dead") list.sort((a, b) => (b.kd?.k ?? 0) - (a.kd?.k ?? 0));     // highest K (高檔) first
  const rows = tableSort("tech", list, { pct: (x) => x.pct, vol: (x) => x.vol_lots, foreign: (x) => x.foreign_lots, trust: (x) => x.trust_lots }).slice(0, 200).map((x) => {
    const safeN = String(x.name || "").replace(/'/g, "");
    const lim = limitCls(x.close, x.prev, x.code);
    const tags = (x.flags || []).map((f) => {
      let txt = (f === "bias5_up" || f === "bias5_down") && x.bias5 != null ? `${TECH_TAG[f]} ${fmtSigned(x.bias5, 1, "%")}` : (TECH_TAG[f] || f);
      if ((f === "kd_gold" || f === "kd_dead") && x.kd) {
        const zone = f === "kd_gold" && x.kd.k < 20 ? "低檔" : f === "kd_dead" && x.kd.k > 80 ? "高檔" : "";
        txt = `${zone}${TECH_TAG[f]} K${fmtNum(x.kd.k, 0)}/D${fmtNum(x.kd.d, 0)}`;
      }
      if ((f === "macd_up" || f === "macd_down") && x.macd) {
        txt = `${TECH_TAG[f]} DIF ${fmtNum(x.macd.dif, 2)}`;
      }
      const sty = (f === "low20" || f === "low60" || f === "ma20_down" || f === "ma60_down" || f === "bias5_down" || f === "kd_dead" || f === "macd_down")
        ? "background:rgba(16,185,129,0.16);border:1px solid rgba(16,185,129,0.5);color:#6ee7b7;"
        : "background:rgba(239,68,68,0.16);border:1px solid rgba(239,68,68,0.5);color:#fca5a5;";
      return `<span class="badge" style="font-size:0.66rem;padding:2px 5px 1px;line-height:1.15;margin:1px;${sty}">${txt}</span>`;
    }).join("");
    const lots = (v) => `<span class="${clsOf(v)}">${fmtSigned(v, 0)}</span>`;
    const volNum = Number(x.vol_lots || 0);
    const volTxt = volNum >= 10000 ? `${(volNum / 10000).toFixed(1)}萬` : `${fmtNum(volNum)}張`;
    return `<tr data-lq-code="${escapeHtml(x.code)}" data-lq-market="${escapeHtml(x.market || "TWSE")}">
      <td class="alert-stock" style="cursor:pointer;white-space:normal;overflow:visible;max-width:none;" onclick="selectStockFromRanking('${x.code}','${safeN}','${x.market}')" title="${x.code} ${escapeHtml(x.name)}">${stockNameStackHtml(x.code, x.name, { nameAttr: "data-lq-name", nameCls: lim, subExtra: buildMiniStarHtml(x.code), belowHtml: `<div style="display:flex;flex-wrap:wrap;gap:2px;margin-top:3px;">${tags}</div>` })}</td>
      <td class="num" style="line-height:1.25;white-space:nowrap;"><span data-lq-price>${fmtNum(x.close, 2)}</span><br><span data-lq-pct class="${clsOf(x.pct)}" style="font-size:0.75rem;">${fmtSigned(x.pct, 2, "%")}</span><br><span style="font-size:0.7rem;color:var(--muted);">量 ${volTxt}</span></td>
      <td class="num" style="line-height:1.3;font-size:0.8rem;white-space:nowrap;"><div class="tech-insti-cell"><span class="tech-insti-lbl">外</span><span>${lots(x.foreign_lots)}</span><span class="tech-insti-lbl">投</span><span>${lots(x.trust_lots)}</span></div></td>
    </tr>`;
  });
  box.innerHTML = `
    <div class="card" style="margin:0;">
      <div class="status-note" style="margin:0 0 8px;">共 ${list.length} 檔（依條件數、量排序）${tableSortNote("tech")}<span data-lq-note style="color:#7dd3fc;margin-left:4px;"></span></div>
      ${rows.length ? `<div class="table-wrap expanded" style="max-height:none;"><table class="screen-table" style="table-layout:fixed;width:100%;">
        <thead><tr><th style="width:48%;">股票</th><th class="num" style="width:26%;line-height:1.3;">${tableSortHead("tech", "pct", "漲跌", true)}／${tableSortHead("tech", "vol", "量")}</th><th class="num" style="width:26%;line-height:1.3;">法人(張)<br>${tableSortHead("tech", "foreign", "外")}／${tableSortHead("tech", "trust", "投")}</th></tr></thead>
        <tbody>${rows.join("")}</tbody></table></div>` : `<div class="status-note">${Object.values(d.history_days || {}).some((v) => v < 20) ? "歷史資料還不足 20 個交易日，暫時算不出技術條件（每天晚上自動累積，或等補抓完成）。" : "目前沒有符合條件的股票，可以換一個條件或取消「也買超」。"}</div>`}
    </div>`;
  appendSrcNote(box.firstElementChild, d.sources);
  if (rows.length && isTwIntradayOrPendingClose(d.date)) {
    applyLiveQuotesToTable(box, forceLive);
  }
}

async function loadTechScreens(forceRefresh = false) {
  const box = document.getElementById("techBox");
  const cacheKey = "tech_screens_v7";
  renderTechScreens();
  if (!forceRefresh) {
    const cached = readLocalCache(cacheKey);
    if (cached) {
      techData = cached.data;
      renderTechScreens();
      if (cached.fresh) return;
    }
  }
  if (box && !techData) box.innerHTML = `<div class="card"><div class="loading">計算技術面強勢股中...</div></div>`;
  try {
    const res = await fetch("/api/tech-screens");
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "載入技術面強勢股失敗");
    techData = data;
    writeLocalCache(cacheKey, data, Date.now() + 30 * 60 * 1000);
    renderTechScreens(forceRefresh);
  } catch (err) {
    if (isNavAbortError(err)) return;
    if (box && !techData) box.innerHTML = `<div class="card"><div class="error-msg">${escapeHtml(err.message)}</div></div>`;
  }
}

// ---- 複合交集選股 (籌碼 × 技術自由交集) ----
const COMBO_CHIP_OPTS = [
  ["any", "不限"],
  ["insti_any", "外資或投信買"],
  ["both_buy", "土洋合買"],
  ["foreign_streak", "外資連買"],
  ["trust_streak", "投信連買"],
  ["trust_first", "投信首買"],
  ["foreign_turn", "外資轉買"],
];
let comboChipCond = "insti_any";
const comboTechSet = new Set(["ma20"]);

function setComboChip(k) {
  comboChipCond = k;
  renderComboScreens();
}
function toggleComboTech(k) {
  if (comboTechSet.has(k)) comboTechSet.delete(k);
  else comboTechSet.add(k);
  renderComboScreens();
}
function applyComboPreset(chipK, techArr) {
  comboChipCond = chipK;
  comboTechSet.clear();
  (techArr || []).forEach((t) => comboTechSet.add(t));
  renderComboScreens();
}

function renderComboScreens(forceLive = false) {
  const chips = document.getElementById("comboChips");
  const box = document.getElementById("comboBox");
  const note = document.getElementById("comboNote");
  if (chips) {
    const chipBtns = COMBO_CHIP_OPTS.map(([k, lbl]) =>
      `<button class="tech-cond-btn bull${comboChipCond === k ? " active" : ""}" onclick="setComboChip('${k}')">${lbl}</button>`
    ).join("");
    const techBtns = TECH_BULL_FILTERS.map(([k, lbl]) =>
      `<button class="tech-cond-btn bull${comboTechSet.has(k) ? " active" : ""}" onclick="toggleComboTech('${k}')">${lbl}</button>`
    ).join("");
    const presets = [
      ["both_buy", ["ma20"], "土洋合買＋破月線"],
      ["trust_streak", ["high20"], "投信連買＋創20高"],
      ["insti_any", ["kd_gold"], "法人買＋KD金叉"],
      ["insti_any", ["volx2"], "法人買＋爆量2倍"],
    ];
    const presetBtns = presets.map(([ck, ta, lbl]) => {
      const isAct = comboChipCond === ck && comboTechSet.size === ta.length && ta.every((t) => comboTechSet.has(t));
      return `<button class="tech-cond-btn bull${isAct ? " active" : ""}" onclick="applyComboPreset('${ck}',${JSON.stringify(ta).replace(/"/g, "'")})">${lbl}</button>`;
    }).join("");
    chips.innerHTML = `
      <div class="tech-filter-card">
        <div class="tech-filter-row">
          <span class="tech-row-label" style="color:#7dd3fc;">⚡ 快速組合</span>
          <div class="tech-btn-grid" style="grid-template-columns:repeat(2,minmax(0,1fr));">${presetBtns}</div>
        </div>
        <div class="tech-filter-row">
          <span class="tech-row-label" style="color:#fbbf24;">🏛️ 籌碼（單選）</span>
          <div class="tech-btn-grid">${chipBtns}</div>
        </div>
        <div class="tech-filter-row">
          <span class="tech-row-label up">🔴 技術（可複選）</span>
          <div class="tech-btn-grid">${techBtns}</div>
        </div>
      </div>`;
  }
  if (!box) return;
  if (!techData || !chipScreensData) return;
  if (note) {
    note.textContent = `※ 籌碼（${chipScreensData.date || "-"}）× 技術日K（${techData.date || "-"}）取交集`;
  }
  const foreignStreakMap = new Map();
  const trustStreakMap = new Map();
  (chipScreensData.streaks || []).forEach((s) => {
    if (s.side === "buy") {
      if (s.who === "foreign") foreignStreakMap.set(s.code, s);
      if (s.who === "trust") trustStreakMap.set(s.code, s);
    }
  });
  const trustFirstSet = new Set((chipScreensData.trust_first || []).map((x) => x.code));
  const foreignTurnSet = new Set((chipScreensData.foreign_turn || []).map((x) => x.code));
  const excludeEtf = !!document.getElementById("chkIncludeEtfCombo")?.checked;

  const list = (techData.items || []).filter((x) => {
    if (excludeEtf && isEtfOrPref(x.code)) return false;
    if (comboChipCond === "insti_any" && !(x.foreign_lots > 0 || x.trust_lots > 0)) return false;
    if (comboChipCond === "both_buy" && !(x.foreign_lots > 0 && x.trust_lots > 0)) return false;
    if (comboChipCond === "foreign_streak" && !foreignStreakMap.has(x.code)) return false;
    if (comboChipCond === "trust_streak" && !trustStreakMap.has(x.code)) return false;
    if (comboChipCond === "trust_first" && !trustFirstSet.has(x.code)) return false;
    if (comboChipCond === "foreign_turn" && !foreignTurnSet.has(x.code)) return false;
    for (const t of comboTechSet) {
      if (!(x.flags || []).includes(t)) return false;
    }
    return true;
  });
  list.sort((a, b) => ((b.foreign_lots + b.trust_lots) - (a.foreign_lots + a.trust_lots)) || ((b.vol_lots || 0) - (a.vol_lots || 0)));

  const lots = (v) => `<span class="${clsOf(v)}">${fmtSigned(v, 0)}</span>`;
  const rows = tableSort("combo", list, { pct: (x) => x.pct, vol: (x) => x.vol_lots, foreign: (x) => x.foreign_lots, trust: (x) => x.trust_lots }).slice(0, 150).map((x) => {
    const safeN = String(x.name || "").replace(/'/g, "");
    const lim = limitCls(x.close, x.prev, x.code);
    const chipTags = [];
    const fs = foreignStreakMap.get(x.code);
    const ts = trustStreakMap.get(x.code);
    if (fs) chipTags.push(`外連買${fs.days}日`);
    if (ts) chipTags.push(`投連買${ts.days}日`);
    if (trustFirstSet.has(x.code)) chipTags.push("投信首買");
    if (foreignTurnSet.has(x.code)) chipTags.push("外資轉買");
    if (!chipTags.length && x.foreign_lots > 0 && x.trust_lots > 0) chipTags.push("土洋合買");
    const chipHtml = chipTags.map((t) =>
      `<span class="badge" style="font-size:0.66rem;padding:2px 5px 1px;line-height:1.15;margin:1px;background:rgba(245,158,11,0.18);border:1px solid rgba(245,158,11,0.5);color:#fcd34d;">${t}</span>`
    ).join("");
    const techHtml = (x.flags || []).filter((f) => TECH_BULL_FILTERS.some(([k]) => k === f)).map((f) => {
      const txt = TECH_TAG[f] || f;
      return `<span class="badge" style="font-size:0.66rem;padding:2px 5px 1px;line-height:1.15;margin:1px;background:rgba(239,68,68,0.16);border:1px solid rgba(239,68,68,0.5);color:#fca5a5;">${txt}</span>`;
    }).join("");
    const volNum = Number(x.vol_lots || 0);
    const volTxt = volNum >= 10000 ? `${(volNum / 10000).toFixed(1)}萬` : `${fmtNum(volNum)}張`;
    return `<tr data-lq-code="${escapeHtml(x.code)}" data-lq-market="${escapeHtml(x.market || "TWSE")}">
      <td class="alert-stock" style="cursor:pointer;white-space:normal;overflow:visible;max-width:none;" onclick="selectStockFromRanking('${x.code}','${safeN}','${x.market}')" title="${x.code} ${escapeHtml(x.name)}">${stockNameStackHtml(x.code, x.name, { nameAttr: "data-lq-name", nameCls: lim, subExtra: buildMiniStarHtml(x.code), belowHtml: `<div style="display:flex;flex-wrap:wrap;gap:2px;margin-top:3px;">${chipHtml}${techHtml}</div>` })}</td>
      <td class="num" style="line-height:1.25;white-space:nowrap;"><span data-lq-price>${fmtNum(x.close, 2)}</span><br><span data-lq-pct class="${clsOf(x.pct)}" style="font-size:0.75rem;">${fmtSigned(x.pct, 2, "%")}</span><br><span style="font-size:0.7rem;color:var(--muted);">量 ${volTxt}</span></td>
      <td class="num" style="line-height:1.3;font-size:0.8rem;white-space:nowrap;"><div class="tech-insti-cell"><span class="tech-insti-lbl">外</span><span>${lots(x.foreign_lots)}</span><span class="tech-insti-lbl">投</span><span>${lots(x.trust_lots)}</span></div></td>
    </tr>`;
  });

  box.innerHTML = `
    <div class="card" style="margin:0;">
      <div class="status-note" style="margin:0 0 8px;">共 ${list.length} 檔符合交集條件（依法人買超排序）${tableSortNote("combo")}<span data-lq-note style="color:#7dd3fc;margin-left:4px;"></span></div>
      ${rows.length ? `<div class="table-wrap expanded" style="max-height:none;"><table class="screen-table" style="table-layout:fixed;width:100%;">
        <thead><tr><th style="width:48%;">股票</th><th class="num" style="width:26%;line-height:1.3;">${tableSortHead("combo", "pct", "漲跌", true)}／${tableSortHead("combo", "vol", "量")}</th><th class="num" style="width:26%;line-height:1.3;">法人(張)<br>${tableSortHead("combo", "foreign", "外")}／${tableSortHead("combo", "trust", "投")}</th></tr></thead>
        <tbody>${rows.join("")}</tbody></table></div>` : `<div class="status-note">目前沒有同時符合這些條件的股票，試著減少 1 個技術條件或放寬籌碼條件。</div>`}
    </div>`;
  appendSrcNote(box.firstElementChild, { ...(chipScreensData.sources || {}), ...(techData.sources || {}) });
  if (rows.length && isTwIntradayOrPendingClose(techData.date)) {
    applyLiveQuotesToTable(box, forceLive);
  }
}

async function loadComboScreens(forceRefresh = false) {
  const box = document.getElementById("comboBox");
  renderComboScreens();
  if (!forceRefresh && chipScreensData && techData) {
    renderComboScreens();
    return;
  }
  if (box && (!chipScreensData || !techData)) {
    box.innerHTML = `<div class="card"><div class="loading">載入籌碼與技術交集資料中...</div></div>`;
  }
  await Promise.all([loadChipScreens(forceRefresh), loadTechScreens(forceRefresh)]);
  renderComboScreens(forceRefresh);
}

// ---- 盤中即時強勢雷達 (漲停鎖死 / 盤中爆量 / 逼近漲停 / 跌停重挫) ----
let liveRadarData = null;
let liveRadarCond = "vol_surge";

function switchLiveRadarCond(k) {
  liveRadarCond = k;
  renderLiveRadar();
}

function renderLiveRadar() {
  const chips = document.getElementById("liveRadarChips");
  const box = document.getElementById("liveRadarBox");
  const note = document.getElementById("liveRadarNote");
  const d = liveRadarData;
  const excludeEtf = !!document.getElementById("chkIncludeEtfLive")?.checked;
  const filt = (arr) => (arr || []).filter((x) => !excludeEtf || !isEtfOrPref(x.code));
  const lists = d ? {
    vol_surge: filt(d.vol_surge),
    limit_up: filt(d.limit_up),
    near_limit: filt(d.near_limit),
    limit_down: filt(d.limit_down),
  } : { vol_surge: [], limit_up: [], near_limit: [], limit_down: [] };

  if (chips) {
    const opts = [
      ["vol_surge", `盤中爆量 (${lists.vol_surge.length})`, "bull"],
      ["limit_up", `漲停鎖死 (${lists.limit_up.length})`, "bull"],
      ["near_limit", `逼近漲停 ≥7% (${lists.near_limit.length})`, "bull"],
      ["limit_down", `跌停／重挫 (${lists.limit_down.length})`, "bear"],
    ];
    const btns = opts.map(([k, lbl, cls]) =>
      `<button class="tech-cond-btn ${cls}${liveRadarCond === k ? " active" : ""}" onclick="switchLiveRadarCond('${k}')">${lbl}</button>`
    ).join("");
    chips.innerHTML = `
      <div class="tech-filter-card">
        <div class="tech-btn-grid" style="grid-template-columns:repeat(2,minmax(0,1fr));">${btns}</div>
      </div>`;
  }
  if (!box || !d) return;
  if (note) {
    const base = d.is_intraday
      ? `※ 盤中即時掃描（${d.updated_at}）`
      : `※ 最新收盤掃描（${d.updated_at}）`;
    if (d.stale) {
      note.textContent = `⚠️ 資料來源暫時無法取得，以下是 ${d.updated_at} 的資料，請稍後按重新整理`;
    } else if (d.source_error && !(d.limit_up || []).length && !(d.near_limit || []).length && !(d.vol_surge || []).length && !(d.limit_down || []).length) {
      note.textContent = `⚠️ 資料來源暫時無法取得（不是沒有強勢股），請稍後按重新整理`;
    } else if (d.source_error) {
      note.textContent = `${base}　⚠️ 部分資料來源失敗，清單可能不完整`;
    } else {
      note.textContent = base;
    }
    note.style.color = d.source_error ? "#fbbf24" : "";
  }
  const list = sortLiveRadarList(lists[liveRadarCond] || []);
  const rows = list.map((x) => {
    const safeN = String(x.name || "").replace(/'/g, "");
    const lim = x.limit_up ? " lim-up" : x.limit_down ? " lim-down" : "";
    const volNum = Number(x.vol_lots || 0);
    const volTxt = volNum >= 10000 ? `${(volNum / 10000).toFixed(1)}萬` : `${fmtNum(volNum)}張`;
    const ratioBadge = x.vol_ratio != null
      ? `<br><span style="font-size:0.72rem;font-weight:700;color:${x.vol_ratio >= 3 ? "#fb923c" : x.vol_ratio >= 1.8 ? "#fbbf24" : "var(--muted)"};">${d.is_intraday ? "估" : "量"} ${fmtNum(x.vol_ratio, 1)}倍</span>`
      : "";
    const extraTag = x.touched_limit_up
      ? `<div style="margin-top:2px;"><span class="badge" style="font-size:0.64rem;padding:1px 5px;background:rgba(245,158,11,0.2);color:#fcd34d;border:1px solid rgba(245,158,11,0.45);">盤中曾漲停</span></div>`
      : "";
    return `<tr>
      <td class="alert-stock" style="cursor:pointer;white-space:normal;" onclick="selectStockFromRanking('${x.code}','${safeN}','${x.market}')" title="${x.code} ${escapeHtml(x.name)}">${stockNameStackHtml(x.code, x.name, { nameCls: lim, subExtra: buildMiniStarHtml(x.code), belowHtml: extraTag })}</td>
      <td class="num" style="line-height:1.25;white-space:nowrap;">${fmtNum(x.price, 2)}<br><span class="${clsOf(x.pct)}" style="font-size:0.75rem;font-weight:700;">${fmtSigned(x.pct, 2, "%")}</span></td>
      <td class="num" style="line-height:1.25;white-space:nowrap;">${volTxt}${ratioBadge}</td>
      <td class="num" style="white-space:nowrap;color:var(--muted);">${fmtNum(x.turnover_b, 1)}億</td>
    </tr>`;
  });

  const sortLbl = { pct: "漲跌幅", vol_lots: "成交量", vol_ratio: "量倍數", turnover_b: "成交額" }[liveRadarSort.key];
  box.innerHTML = `
    <div class="card" style="margin:0;">
      <div class="status-note" style="margin:0 0 8px;">共 ${list.length} 檔（點股票名稱看個股；點欄位標題排序）</div>
      ${rows.length ? `<div class="table-wrap expanded" style="max-height:none;"><table class="screen-table" style="table-layout:fixed;width:100%;">
        <thead><tr><th style="width:36%;">股票</th><th class="num" style="width:22%;">${radarSortHead("pct", "漲跌", true)}</th><th class="num" style="width:22%;">${radarSortHead("vol_lots", "量")}／${radarSortHead("vol_ratio", "倍數")}</th><th class="num" style="width:20%;">${radarSortHead("turnover_b", "成交額")}</th></tr></thead>
        <tbody>${rows.join("")}</tbody></table></div>` : `<div class="status-note">目前沒有符合此條件的股票。</div>`}
    </div>`;
}

// Manual sort for the live radar table: click a header for big→small, again for
// small→big, a third time back to the default order. Remembered in this browser.
// Sort choices are not remembered: every page load / main-tab switch starts from the default order.
var liveRadarSort = { key: "", dir: -1 };
try { localStorage.removeItem("twstock_live_radar_sort"); localStorage.removeItem("twstock_table_sort"); } catch {}
function setLiveRadarSort(key) {
  // big -> small only; the first column (股票) is the default order
  if ((liveRadarSort.key || "") === (key || "")) return;
  liveRadarSort = { key: key || "", dir: -1 };
  renderLiveRadar();
}
function sortLiveRadarList(arr) {
  const { key, dir } = liveRadarSort;
  if (!key) return arr;
  return arr.slice().sort((a, b) => {
    const va = a[key], vb = b[key];
    const na = va == null || isNaN(Number(va)), nb = vb == null || isNaN(Number(vb));
    if (na || nb) return na === nb ? 0 : na ? 1 : -1;  // no value always last
    return (Number(va) - Number(vb)) * dir;
  });
}
// isDefault: the column the list is already sorted by; it is highlighted by default and clicking it restores that order.
function radarSortHead(key, label, isDefault = false) {
  const on = liveRadarSort.key ? liveRadarSort.key === key : isDefault;
  const k = isDefault ? "" : key;
  return `<span role="button" tabindex="0" class="sort-chip${on ? " active" : ""}" onclick="setLiveRadarSort('${k}')" onkeydown="if(event.key==='Enter')setLiveRadarSort('${k}')" title="依${label}排序">${label}</span>`;
}

// ===== Generic click-to-sort for tables (big -> small; first column = default order) =====
// Kept while you stay on the same main tab (e.g. switching 買/賣 or 上市/上櫃), reset when you change tab.
var tableSortState = {};
