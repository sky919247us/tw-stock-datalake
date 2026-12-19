// =====================================================================
// 📊 ETF 總覽：共用邏輯（index.html 與 etf.html 都會載入）
//   載入 universe、篩選條件（編碼／解析）、計數、卡片網格、自選星號、
//   以及首頁「ETF總覽」子分頁與「主動式持股進出」動態按鈕。
//   資料契約見 docs/ETF總覽規格.md §3（universe）§6（前端）§7（API）。
// =====================================================================

// ---- 資料來源：正式走 /api/etf/*；網址加 ?mock=1 改讀同目錄 _mock/（僅開發測試用，mock 檔不進 repo）
const ETFO_MOCK = (() => {
  try { return new URLSearchParams(location.search).get("mock") === "1"; } catch { return false; }
})();

function etfoApiUrl(kind, code = "") {
  if (ETFO_MOCK) return kind === "detail" ? `_mock/detail/${encodeURIComponent(code)}.json` : `_mock/${kind}.json`;
  return kind === "detail" ? `/api/etf/detail/${encodeURIComponent(code)}` : `/api/etf/${kind}`;
}
// etf.html 的網址（mock 模式自動帶上 mock=1）
function etfoPageUrl(query) {
  return `etf.html?${query}${ETFO_MOCK ? "&mock=1" : ""}`;
}
function etfoHomeUrl() {
  return ETFO_MOCK ? "./?mock=1" : "./";
}

// ---- 小工具
function etfoEsc(s) {
  return String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}
// 放進 onclick="fn(...)" 的字串參數：JSON 字串再做 HTML 跳脫
function etfoJs(s) {
  return etfoEsc(JSON.stringify(String(s ?? "")));
}
function etfoNum(v) {
  if (v === null || v === undefined || v === "" || typeof v === "boolean") return null;
  const n = Number(v);
  return Number.isFinite(n) ? n : null;
}
function etfoDate(s) {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(s || ""));
  return m ? `${m[1]}/${m[2]}/${m[3]}` : (s ? String(s) : "-");
}
function etfoFmt(v, d = 2, unit = "") {
  const n = etfoNum(v);
  return n === null ? "-" : `${fmtNum(n, d)}${unit}`;
}
function etfoSigned(v, d = 2, unit = "") {
  const n = etfoNum(v);
  return n === null ? "-" : fmtSigned(n, d, unit);
}
function etfoCls(v) {
  const n = etfoNum(v);
  return n === null ? "neutral" : clsOf(n);
}
// 台灣時間的今天（YYYY-MM-DD）
function etfoToday() {
  const t = typeof getTwNow === "function" ? getTwNow() : new Date();
  return `${t.getFullYear()}-${String(t.getMonth() + 1).padStart(2, "0")}-${String(t.getDate()).padStart(2, "0")}`;
}

// ---- 分類常數（判定規則在後端 etf_classify.py，前端只負責顯示順序）
const ETFO_KIND_ORDER = ["股票型", "債券型", "主動式", "槓桿反向", "期貨型", "平衡型", "海外成分"];
const ETFO_THEME_ORDER = ["AI", "半導體", "科技", "電力基建", "金融", "高股息", "ESG", "電動車", "醫療生技", "綠能",
  "航太衛星", "REITs", "黃金原物料", "各市場", "債券類", "特別股"];
const ETFO_FREQ_ORDER = ["月配", "雙月配", "季配", "半年配", "年配", "不配息", "未標示"];
const ETFO_FREQ_TIMES = { "月配": 12, "雙月配": 6, "季配": 4, "半年配": 2, "年配": 1 };
const ETFO_TYPE_PRIORITY = ["主動式", "槓桿反向", "期貨型", "債券型", "平衡型", "股票型", "海外成分"];
const ETFO_ACTIVE_DEFAULT = [["00981A", "統一增長"], ["00406A", "中信收益"], ["00403A", "統一升級50"],
  ["00991A", "復華未來50"], ["00982A", "群益強棒"], ["00980A", "野村優選"]];

// ---- 進階細分：每組單選、多組疊加。vals(item) 回傳該檔在這組屬於哪些選項 key（多值組如 kinds 可多個）
const etfoNN = (f) => (v) => v !== null && f(v);
function etfoBucketVals(field, defs) {
  return (it) => {
    const v = etfoNum(typeof field === "function" ? field(it) : it[field]);
    const d = defs.find((x) => x[2](v));
    return d ? [d[0]] : [];
  };
}
const ETFO_NA = ["na", "查無資料", (v) => v === null];
const ETFO_RET_DEFS = [
  ["up10", "漲10%以上", etfoNN((v) => v >= 10)], ["up0-10", "漲0–10%", etfoNN((v) => v >= 0 && v < 10)],
  ["dn0-10", "跌0–10%", etfoNN((v) => v < 0 && v > -10)], ["dn10", "跌10%以上", etfoNN((v) => v <= -10)], ETFO_NA,
];
function etfoBucketGroup(key, label, short, field, defs, optionalNa = false) {
  const all = optionalNa ? [...defs, { optional: true, def: ETFO_NA }] : defs;
  const plain = all.map((x) => (x.def ? x.def : x));
  return {
    key, label, short, bucket: true,
    defs: plain.map(([k, lab]) => ({ key: k, label: lab })),
    optionalKeys: new Set(all.filter((x) => x.optional).map((x) => x.def[0])),
    vals: etfoBucketVals(field, plain),
  };
}
const etfoSplitNames = (s) => String(s || "").split(/[、,，/]+/).map((x) => x.trim()).filter(Boolean);
const ETFO_GROUPS = [
  { key: "mkt", label: "上市櫃", vals: (it) => [it.market === "TPEX" ? "上櫃" : "上市"], order: ["上市", "上櫃"] },
  { key: "kind", label: "類型", vals: (it) => it.kinds, order: ETFO_KIND_ORDER },
  { key: "theme", label: "投資方向", vals: (it) => it.themes, order: ETFO_THEME_ORDER },
  { key: "freq", label: "配息頻率", vals: (it) => [it.div_freq || "未標示"], order: ETFO_FREQ_ORDER },
  etfoBucketGroup("yield", "整年殖利率", "殖利率", "yield_ttm", [
    ["5up", "5%以上", etfoNN((v) => v >= 5)], ["3-5", "3–5%", etfoNN((v) => v >= 3 && v < 5)],
    ["lt3", "3%以下", etfoNN((v) => v > 0 && v < 3)], ["none", "近一年無配息", (v) => v === null || v <= 0],
  ]),
  etfoBucketGroup("aum", "規模", "規模", "aum_b", [
    ["1000up", "1000億以上", etfoNN((v) => v >= 1000)], ["500-1000", "500–1000億", etfoNN((v) => v >= 500 && v < 1000)],
    ["100-500", "100–500億", etfoNN((v) => v >= 100 && v < 500)], ["50-100", "50–100億", etfoNN((v) => v >= 50 && v < 100)],
    ["lt50", "50億以下", etfoNN((v) => v < 50)],
  ], true),
  etfoBucketGroup("fee", "費用率", "費用率", (it) => (etfoNum(it.fee_total) !== null ? it.fee_total : it.fee_mgmt), [
    ["le0.3", "0.3%以下", etfoNN((v) => v <= 0.3)], ["0.3-0.6", "0.3–0.6%", etfoNN((v) => v > 0.3 && v <= 0.6)],
    ["0.6-1", "0.6–1%", etfoNN((v) => v > 0.6 && v < 1)], ["1up", "1%以上", etfoNN((v) => v >= 1)],
  ], true),
  etfoBucketGroup("age", "成立年限", "成立", "age_years", [
    ["lt1", "1年內", etfoNN((v) => v < 1)], ["1-3", "1–3年", etfoNN((v) => v >= 1 && v < 3)], ["3-5", "3–5年", etfoNN((v) => v >= 3 && v < 5)],
    ["5-10", "5–10年", etfoNN((v) => v >= 5 && v < 10)], ["10up", "10年以上", etfoNN((v) => v >= 10)],
  ], true),
  etfoBucketGroup("r1m", "近1月漲跌", "近1月", "ret_1m", ETFO_RET_DEFS),
  etfoBucketGroup("r3m", "近3月漲跌", "近3月", "ret_3m", ETFO_RET_DEFS),
  etfoBucketGroup("r1y", "近1年漲跌", "近1年", "ret_1y", ETFO_RET_DEFS),
  etfoBucketGroup("vol", "風險(年化標準差)", "風險", "vol_1y", [
    ["low", "低 10%以下", etfoNN((v) => v < 10)], ["mid", "中 10–20%", etfoNN((v) => v >= 10 && v < 20)],
    ["high", "高 20–35%", etfoNN((v) => v >= 20 && v < 35)], ["vhigh", "很高 35%以上", etfoNN((v) => v >= 35)], ETFO_NA,
  ]),
  etfoBucketGroup("prem", "折溢價", "折溢價", "premium_pct", [
    ["p1", "溢價1%以上", etfoNN((v) => v >= 1)], ["p0-1", "溢價0–1%", etfoNN((v) => v >= 0 && v < 1)],
    ["d0-1", "折價0–1%", etfoNN((v) => v < 0 && v > -1)], ["d1", "折價1%以上", etfoNN((v) => v <= -1)],
  ], true),
  etfoBucketGroup("volume", "成交量", "成交量", "volume_lots", [
    ["50000up", "5萬張以上", etfoNN((v) => v >= 50000)], ["10000-50000", "1–5萬張", etfoNN((v) => v >= 10000 && v < 50000)],
    ["1000-10000", "1千–1萬張", etfoNN((v) => v >= 1000 && v < 10000)], ["lt1000", "1千張以下", etfoNN((v) => v < 1000)], ETFO_NA,
  ]),
  etfoBucketGroup("tsmc", "台積電占比", "台積電", "tsmc_pct", [
    ["30up", "30%以上", etfoNN((v) => v >= 30)], ["10-30", "10–30%", etfoNN((v) => v >= 10 && v < 30)],
    ["1-10", "1–10%", etfoNN((v) => v >= 1 && v < 10)], ["none", "不在前十大或無", (v) => v === null || v < 1],
  ]),
  etfoBucketGroup("top10", "集中度(前十大)", "前十大", "top10_pct", [
    ["80up", "80%以上", etfoNN((v) => v >= 80)], ["50-80", "50–80%", etfoNN((v) => v >= 50 && v < 80)],
    ["30-50", "30–50%", etfoNN((v) => v >= 30 && v < 50)], ["lt30", "30%以下", etfoNN((v) => v < 30)], ETFO_NA,
  ]),
  { key: "market", label: "投資市場", vals: (it) => it.markets, byCount: true },
  { key: "bond", label: "債券類別", vals: (it) => it.bond_tags, byCount: true },
  { key: "tenor", label: "債券年期", title: (v) => `年期 ${v}`, vals: (it) => (it.bond_tenor ? [String(it.bond_tenor)] : []), byCount: true },
  { key: "credit", label: "債券信用", vals: (it) => (it.bond_credit ? [String(it.bond_credit)] : []), byCount: true },
  { key: "issuer", label: "發行公司", vals: (it) => (it.issuer ? [String(it.issuer)] : []), byCount: true },
  { key: "aissuer", label: "主動式發行", title: (v) => `主動式・${v}`, vals: (it) => (it.is_active && it.issuer ? [String(it.issuer)] : []), byCount: true },
  { key: "amgr", label: "主動式經理人", title: (v) => `經理人 ${v}`, vals: (it) => (it.is_active ? etfoSplitNames(it.manager) : []), byCount: true },
];
const ETFO_GROUP_BY_KEY = Object.fromEntries(ETFO_GROUPS.map((g) => [g.key, g]));
const ETFO_COND_ORDER = ["watch", ...ETFO_GROUPS.map((g) => g.key)];

// ---- universe 狀態
const ETFO = { uni: null, items: [], byCode: new Map(), inflight: null, memExp: 0, err: "", listeners: new Set(), opts: {} };

const ETFO_NUM_FIELDS = ["close", "chg", "chg_pct", "volume_lots", "est_nav", "nav", "premium_pct", "aum_b", "holders",
  "fee_mgmt", "fee_total", "div_ttm", "yield_ttm", "last_div", "est_yield", "ret_1m", "ret_3m", "ret_1y", "vol_1y",
  "tsmc_pct", "top10_pct", "n_holdings", "age_years"];
function etfoNorm(x) {
  if (!x || !x.code) return null;
  const it = { ...x };
  it.code = String(x.code).trim().toUpperCase();
  it.name = String(x.name || it.code);
  const m = String(x.market || "").toUpperCase();
  it.market = (m === "TPEX" || x.market === "上櫃") ? "TPEX" : "TWSE";
  ["kinds", "themes", "markets", "bond_tags"].forEach((k) => { it[k] = Array.isArray(x[k]) ? x[k].map(String) : []; });
  ETFO_NUM_FIELDS.forEach((k) => { it[k] = etfoNum(x[k]); });
  it.is_active = !!x.is_active;
  it.new_listing = !!x.new_listing;
  return it;
}
function etfoSetUniverse(data) {
  const items = (Array.isArray(data && data.items) ? data.items : []).map(etfoNorm).filter(Boolean);
  items.forEach((it) => {
    it._v = {};
    ETFO_GROUPS.forEach((g) => { it._v[g.key] = (g.vals(it) || []).map(String); });
  });
  ETFO.uni = { ...data, items };
  ETFO.items = items;
  ETFO.byCode = new Map(items.map((x) => [x.code, x]));
  ETFO.opts = {};
}
function etfoSubscribe(fn) { ETFO.listeners.add(fn); }
function etfoEmit() {
  ETFO.listeners.forEach((fn) => { try { fn(ETFO.uni); } catch (e) { console.error(e); } });
}

// 讀 universe：先用 localStorage 快取（過期也先顯示），再背景向伺服器更新；每次有新資料就通知訂閱者
async function etfoLoadUniverse(force = false) {
  const key = ETFO_MOCK ? "etf_universe_mock_v1" : "etf_universe_v1";
  if (!force && ETFO.uni && ETFO.memExp > Date.now()) return ETFO.uni;
  if (!force) {
    const c = readLocalCache(key, true);
    if (c && c.data && Array.isArray(c.data.items)) {
      const changed = !ETFO.uni || ETFO.uni.generated_at !== c.data.generated_at || ETFO.uni.date !== c.data.date;
      if (changed) { etfoSetUniverse(c.data); etfoEmit(); }
      if (c.fresh) { ETFO.memExp = Date.now() + 5 * 60 * 1000; return ETFO.uni; }
    }
  }
  if (ETFO.inflight) return ETFO.inflight;
  ETFO.inflight = (async () => {
    try {
      const res = await fetch(etfoApiUrl("universe"), force ? { cache: "no-store" } : {});
      const data = await res.json().catch(() => ({}));
      if (!res.ok || !Array.isArray(data.items)) throw new Error(data.detail || `ETF 清單載入失敗（HTTP ${res.status}）`);
      writeLocalCache(key, data, Date.now() + 30 * 60 * 1000);
      etfoSetUniverse(data);
      ETFO.err = "";
      ETFO.memExp = Date.now() + 30 * 60 * 1000;
      etfoEmit();
    } catch (e) {
      if (isNavAbortError(e)) return ETFO.uni;
      ETFO.err = (e && e.message) || String(e);
      if (!ETFO.uni) etfoEmit();  // 沒有任何資料可顯示：讓訂閱者畫錯誤訊息
    } finally {
      ETFO.inflight = null;
    }
    return ETFO.uni;
  })();
  return ETFO.inflight;
}

// ---- 自選（沿用 20-watchlist.js 的 4 組清單；任一組有就算自選）
function etfoWatchSet() {
  try {
    const g = loadWatchGroups();
    return new Set(g.groups.flatMap((x) => x.codes));
  } catch {
    return new Set();
  }
}
function etfoWatchCount() {
  const ws = etfoWatchSet();
  return ETFO.items.filter((x) => ws.has(x.code)).length;
}
function etfoStarHtml(code) {
  const ws = etfoWatchSet();
  const saved = ws.has(code);
  return `<button type="button" class="mini-star etfo-star${saved ? " saved" : ""}" data-mini-star="${etfoEsc(code)}" onclick="event.stopPropagation();etfoStar(${etfoJs(code)})" title="${saved ? "已加入自選（點擊管理）" : "加入自選"}" aria-label="自選">${saved ? "★" : "☆"}</button>`;
}
function etfoStar(code) {
  const it = ETFO.byCode.get(code);
  if (it) {
    // 讓自選清單與選擇視窗先知道名稱
    try { if (typeof chipsHistState !== "undefined") chipsHistState.names[code] = it.name; } catch {}
    try { if (typeof saveWatchNames === "function") saveWatchNames([{ code, name: it.name }]); } catch {}
  }
  if (typeof openWatchGroupPicker === "function") openWatchGroupPicker(code);
}
// 20-watchlist.js 的 refreshStarButtons() 會呼叫這裡：自選變動後更新各處「自選 N 檔」
function etfoOnWatchChanged() {
  const n = etfoWatchCount();
  document.querySelectorAll("[data-etfo-watch-count]").forEach((el) => { el.textContent = String(n); });
}

// ---- 篩選條件：物件 {kind:"債券型", freq:"月配", aum:"100-500", watch:"1"}
function etfoMatch(it, conds, skipKey = "", ws = null) {
  for (const k in conds) {
    if (k === skipKey) continue;
    const v = conds[k];
    if (v === undefined || v === null || v === "") continue;
    if (k === "watch") {
      if (!(ws || etfoWatchSet()).has(it.code)) return false;
      continue;
    }
    const vals = it._v && it._v[k];
    if (!vals) continue;  // 不認得的條件鍵：忽略
    if (!vals.includes(String(v))) return false;
  }
  return true;
}
function etfoFilter(items, conds) {
  const ws = conds && conds.watch ? etfoWatchSet() : null;
  return items.filter((it) => etfoMatch(it, conds || {}, "", ws));
}
function etfoCountBy(gkey, conds) {
  const counts = new Map();
  const ws = conds && conds.watch ? etfoWatchSet() : null;
  for (const it of ETFO.items) {
    if (!etfoMatch(it, conds || {}, gkey, ws)) continue;
    for (const v of it._v[gkey]) counts.set(v, (counts.get(v) || 0) + 1);
  }
  return counts;
}
// 一組的選項清單（依全體資料；計數另算）
function etfoGroupOptions(gkey) {
  if (ETFO.opts[gkey]) return ETFO.opts[gkey];
  const g = ETFO_GROUP_BY_KEY[gkey];
  const total = etfoCountBy(gkey, {});
  let opts;
  if (g.bucket) {
    opts = g.defs.filter((d) => !g.optionalKeys.has(d.key) || (total.get(d.key) || 0) > 0);
  } else {
    const order = g.order || [];
    const vals = [...total.keys()];
    const known = order.filter((v) => total.has(v));
    const rest = vals.filter((v) => !order.includes(v)).sort((a, b) => (total.get(b) - total.get(a)) || a.localeCompare(b, "zh-Hant"));
    opts = [...known, ...rest].map((v) => ({ key: v, label: v }));
  }
  ETFO.opts[gkey] = opts;
  return opts;
}
function etfoOptLabel(gkey, v) {
  const g = ETFO_GROUP_BY_KEY[gkey];
  if (!g) return String(v);
  if (g.bucket) {
    const d = g.defs.find((x) => x.key === v);
    return d ? d.label : String(v);
  }
  return String(v);
}
function etfoCondsTitle(conds) {
  const parts = [];
  ETFO_COND_ORDER.forEach((k) => {
    const v = conds[k];
    if (v === undefined || v === "") return;
    if (k === "watch") { parts.push("⭐ 自選"); return; }
    const g = ETFO_GROUP_BY_KEY[k];
    if (!g) return;
    if (g.bucket) parts.push(`${g.short} ${etfoOptLabel(k, v)}`);
    else parts.push(g.title ? g.title(v) : String(v));
  });
  return parts.length ? parts.join("・") : "全部 ETF";
}
// 編碼成 etf.html?f=kind=債券型;theme=AI;freq=月配;aum=100-500（可讀優先，只跳脫會衝突的字元）
function etfoEncodeConds(conds) {
  const enc = (s) => String(s).replace(/[;&=#%+?\s]/g, (c) => encodeURIComponent(c));
  const keys = ETFO_COND_ORDER.filter((k) => conds[k] !== undefined && conds[k] !== null && conds[k] !== "");
  if (!keys.length) return "all";
  return keys.map((k) => `${k}=${enc(conds[k])}`).join(";");
}
function etfoSafeDecode(s) {
  try { return decodeURIComponent(String(s).replace(/\+/g, " ")); } catch { return String(s); }
}
// 解析 location.search：支援 f=kind=債券型;theme=AI、整段編碼的 f=kind%3D債券型%26theme%3DAI、以及直接寫在網址的 kind=…&theme=…
function etfoParseConds(search) {
  const conds = {};
  const put = (k, v) => {
    if (!ETFO_COND_ORDER.includes(k) || v === "") return;
    const g = ETFO_GROUP_BY_KEY[k];
    if (g && g.bucket && !g.defs.some((d) => d.key === v)) return;  // 不認得的區間 key 就略過
    conds[k] = k === "watch" ? "1" : v;
  };
  String(search || "").replace(/^\?/, "").split("&").forEach((part) => {
    if (!part) return;
    const eq = part.indexOf("=");
    const k = etfoSafeDecode(eq < 0 ? part : part.slice(0, eq));
    const raw = eq < 0 ? "" : part.slice(eq + 1);
    if (k === "f") {
      const literal = /[=;]/.test(raw);
      const body = literal ? raw : etfoSafeDecode(raw);
      body.split(literal ? ";" : /[;&]/).forEach((seg) => {
        const e2 = seg.indexOf("=");
        if (e2 < 0) return;  // "all" 或空
        const kk = literal ? etfoSafeDecode(seg.slice(0, e2)) : seg.slice(0, e2);
        const vv = literal ? etfoSafeDecode(seg.slice(e2 + 1)) : seg.slice(e2 + 1);
        put(kk.trim(), vv.trim());
      });
    } else if (k !== "code" && k !== "mock") {
      put(k, etfoSafeDecode(raw).trim());
    }
  });
  return conds;
}
function etfoOpenFilter(conds) {
  window.open(etfoPageUrl(`f=${etfoEncodeConds(conds)}`), "_blank");
}
function etfoOpenCode(code, newTab = true) {
  const url = etfoPageUrl(`code=${encodeURIComponent(code)}`);
  if (newTab) { window.open(url, "_blank"); return; }
  // 單檔頁顯示「回列表」：記下從哪個清單點進哪一檔
  try { sessionStorage.setItem("etfp_back", JSON.stringify({ from: location.href, to: new URL(url, location.href).href })); } catch {}
  location.href = url;
}

// ---- 卡片
function etfoTypeLabel(it) {
  return ETFO_TYPE_PRIORITY.find((k) => it.kinds.includes(k)) || "ETF";
}
function etfoTagsHtml(it, max = 4) {
  const tags = [];
  if (it.new_listing) tags.push(`<span class="etfo-tag new">新上市</span>`);
  it.themes.filter((t) => t !== "各市場" && t !== "債券類").forEach((t) => tags.push(`<span class="etfo-tag theme">${etfoEsc(t)}</span>`));
  it.markets.filter((m) => m !== "台灣").forEach((m) => tags.push(`<span class="etfo-tag mkt">${etfoEsc(m)}</span>`));
  it.bond_tags.forEach((b) => tags.push(`<span class="etfo-tag bond">${etfoEsc(b)}</span>`));
  return tags.slice(0, max).join("");
}
function etfoMetaLine(it) {
  return [it.code, it.market === "TPEX" ? "上櫃" : "上市", etfoTypeLabel(it), it.issuer, it.div_freq].filter(Boolean).map(etfoEsc).join("・");
}
function etfoCardHtml(it, newTab) {
  const cls = etfoCls(it.chg);
  const stat = (label, val, c = "") => `<div class="etfo-stat"><span>${label}</span><b class="${c}">${val}</b></div>`;
  return `
    <div class="etfo-card" role="link" tabindex="0" data-etfo-code="${etfoEsc(it.code)}"
      onclick="etfoOpenCode(${etfoJs(it.code)}, ${newTab ? "true" : "false"})"
      onkeydown="if(event.key==='Enter')etfoOpenCode(${etfoJs(it.code)}, ${newTab ? "true" : "false"})">
      <div class="etfo-card-top">
        <div class="etfo-card-name" title="${etfoEsc(it.name)}">${etfoEsc(it.name)}</div>
        ${etfoStarHtml(it.code)}
      </div>
      <div class="etfo-card-meta" title="${etfoEsc(etfoMetaLine(it))}">${etfoMetaLine(it)}</div>
      <div class="etfo-tags">${etfoTagsHtml(it)}</div>
      <div class="etfo-price-row">
        <span class="etfo-price ${cls}">${etfoFmt(it.close, 2)}</span>
        <span class="etfo-chg ${cls}">${etfoSigned(it.chg, 2)}（${etfoSigned(it.chg_pct, 2, "%")}）</span>
      </div>
      <div class="etfo-stats">
        ${stat("預估淨值", etfoFmt(it.est_nav !== null ? it.est_nav : it.nav, 2))}
        ${stat("折溢價", etfoSigned(it.premium_pct, 2, "%"), etfoCls(it.premium_pct))}
        ${stat("成交量", it.volume_lots === null ? "-" : `${fmtNum(it.volume_lots)}張`)}
        ${stat("整年殖利率", it.yield_ttm === null ? "-" : `${fmtNum(it.yield_ttm, 2)}%`)}
        ${stat("近1年", etfoSigned(it.ret_1y, 2, "%"), etfoCls(it.ret_1y))}
        ${stat("規模", it.aum_b === null ? "-" : `${fmtNum(it.aum_b, it.aum_b >= 100 ? 0 : 1)}億`)}
      </div>
    </div>`;
}

// ---- 清單控制（搜尋＋排序＋卡片網格＋顯示更多），首頁與 etf.html 共用
const ETFO_SORTS = [["watch", "自選優先"], ["aum", "規模"], ["volume", "成交量"], ["yield", "殖利率"], ["ret_1y", "近1年漲跌"], ["premium", "折溢價"]];
const ETFO_SORT_GET = {
  aum: (x) => x.aum_b, volume: (x) => x.volume_lots, yield: (x) => x.yield_ttm,
  ret_1y: (x) => x.ret_1y, premium: (x) => x.premium_pct,
};
const ETFO_LISTS = {};
function etfoListInit(id, opts = {}) {
  const prev = ETFO_LISTS[id];
  ETFO_LISTS[id] = {
    items: prev ? prev.items : [],
    q: prev ? prev.q : "",
    sort: prev ? prev.sort : (opts.sort || "watch"),
    dir: prev ? prev.dir : -1,
    pageSize: opts.pageSize || 60,
    limit: prev ? prev.limit : (opts.pageSize || 60),
    newTab: !!opts.newTab,
    emptyMsg: opts.emptyMsg || "沒有符合條件的 ETF。",
  };
  return ETFO_LISTS[id];
}
function etfoListHtml(id) {
  const L = ETFO_LISTS[id];
  return `
    <div class="etfo-toolbar">
      <input type="search" class="etfo-search" placeholder="🔍 搜尋代號／名稱" value="${etfoEsc(L.q)}" oninput="etfoListSearch('${id}', this.value)" aria-label="搜尋 ETF" />
      <div class="etfo-sorts" id="${id}Sorts"></div>
    </div>
    <div class="etfo-list-info" id="${id}Info"></div>
    <div class="etfo-grid" id="${id}Grid"></div>
    <div class="etfo-more" id="${id}More"></div>`;
}
function etfoListSetItems(id, items) {
  const L = ETFO_LISTS[id];
  if (!L) return;
  L.items = items || [];
  etfoListRender(id);
}
function etfoListSorted(L) {
  const q = L.q.trim().toUpperCase();
  let arr = q ? L.items.filter((x) => x.code.includes(q) || x.name.toUpperCase().includes(q)) : L.items.slice();
  const byAum = (a, b) => (etfoNum(b.aum_b) ?? -1) - (etfoNum(a.aum_b) ?? -1);
  if (L.sort === "watch") {
    const ws = etfoWatchSet();
    arr.sort((a, b) => (ws.has(b.code) - ws.has(a.code)) || byAum(a, b));
  } else {
    const g = ETFO_SORT_GET[L.sort] || ETFO_SORT_GET.aum;
    arr.sort((a, b) => {
      const va = etfoNum(g(a)), vb = etfoNum(g(b));
      if (va === null || vb === null) return va === vb ? byAum(a, b) : va === null ? 1 : -1;  // 無資料排最後
      return ((vb - va) * (L.dir === -1 ? 1 : -1)) || byAum(a, b);
    });
  }
  return arr;
}
function etfoListRender(id) {
  const L = ETFO_LISTS[id];
  const grid = document.getElementById(`${id}Grid`);
  if (!L || !grid) return;
  const sortsEl = document.getElementById(`${id}Sorts`);
  if (sortsEl) {
    sortsEl.innerHTML = `<span class="etfo-sort-lbl">排序</span>` + ETFO_SORTS.map(([k, lab]) => {
      const on = L.sort === k;
      const arrow = on && k !== "watch" ? (L.dir === -1 ? " ↓" : " ↑") : "";
      return `<button type="button" class="etfo-sort${on ? " on" : ""}" onclick="etfoListSort('${id}','${k}')">${lab}${arrow}</button>`;
    }).join("");
  }
  const arr = etfoListSorted(L);
  const shown = arr.slice(0, L.limit);
  grid.innerHTML = shown.length
    ? shown.map((it) => etfoCardHtml(it, L.newTab)).join("")
    : `<div class="status-note etfo-empty">${etfoEsc(L.q ? `找不到符合「${L.q}」的 ETF。` : L.emptyMsg)}</div>`;
  const info = document.getElementById(`${id}Info`);
  if (info) info.innerHTML = `共 <strong data-etfo-list-count="${id}">${arr.length}</strong> 檔${L.q ? `（搜尋「${etfoEsc(L.q)}」）` : ""}${arr.length > shown.length ? `，顯示前 ${shown.length} 檔` : ""}`;
  const more = document.getElementById(`${id}More`);
  if (more) {
    const left = arr.length - shown.length;
    more.innerHTML = left > 0
      ? `<button type="button" class="secondary" onclick="etfoListMore('${id}', false)">顯示更多（+${Math.min(left, L.pageSize)}）</button>
         <button type="button" class="secondary" onclick="etfoListMore('${id}', true)">全部顯示（剩 ${left} 檔）</button>`
      : "";
  }
}
function etfoListSort(id, key) {
  const L = ETFO_LISTS[id];
  if (!L) return;
  if (L.sort === key && key !== "watch") L.dir = -L.dir;
  else { L.sort = key; L.dir = -1; }
  etfoListRender(id);
}
let etfoSearchTimer = null;
function etfoListSearch(id, val) {
  const L = ETFO_LISTS[id];
  if (!L) return;
  L.q = String(val || "");
  L.limit = L.pageSize;
  clearTimeout(etfoSearchTimer);
  etfoSearchTimer = setTimeout(() => etfoListRender(id), 120);
}
function etfoListMore(id, all) {
  const L = ETFO_LISTS[id];
  if (!L) return;
  L.limit = all ? Infinity : L.limit + L.pageSize;
  etfoListRender(id);
}

// =====================================================================
// 首頁 tabActiveEtf：子分頁（ETF總覽／領息工具／主動式持股進出）
// =====================================================================
let etfHubSub = "overview";
const ETFO_HOME = { adv: {}, advOpen: false, activeExpanded: false };

function switchEtfHubSub(sub) {
  etfHubSub = ["overview", "income", "active"].includes(sub) ? sub : "overview";
  document.querySelectorAll("#etfHubTabs .sub-card-btn").forEach((b) => b.classList.toggle("active", b.dataset.sub === etfHubSub));
  const panes = { overview: "etfPaneOverview", income: "etfPaneIncome", active: "etfPaneActive" };
  Object.entries(panes).forEach(([k, id]) => {
    const el = document.getElementById(id);
    if (el) el.style.display = k === etfHubSub ? "block" : "none";
  });
  etfHubLoadSub(false);
}
// 24 號檔 loadTabDataIfNeeded('tabActiveEtf') 呼叫
function etfHubLoad(force = false) {
  etfoLoadUniverse(force);
  etfHubLoadSub(force);
}
function etfHubLoadSub(force = false) {
  if (etfHubSub === "active") {
    etfoRenderActiveButtons();
    loadActiveEtf(currentActiveEtf, force);
  } else if (etfHubSub === "income") {
    if (typeof etfiLoad === "function") etfiLoad(force);
  } else {
    etfoRenderOverview();
  }
}
// 20 號檔「更新即時資料」按鈕
function etfHubRefresh() {
  if (etfHubSub === "active") {
    loadActiveEtf(currentActiveEtf, true);
    return;
  }
  etfoLoadUniverse(true);
  if (etfHubSub === "income" && typeof etfiLoad === "function") etfiLoad(true);
}

etfoSubscribe(() => {
  if (!document.getElementById("etfHubTabs")) return;  // 不在首頁
  etfoRenderOverview();
  etfoRenderActiveButtons();
  if (typeof etfiOnUniverse === "function") etfiOnUniverse();
});

function etfoRenderOverview() {
  const box = document.getElementById("etfOverviewBox");
  if (!box) return;
  if (!ETFO.uni) {
    box.innerHTML = ETFO.err
      ? `<div class="card"><div class="error-msg">${etfoEsc(ETFO.err)}</div><div class="status-note">ETF 清單暫時無法取得，「主動式持股進出」仍可使用。</div></div>`
      : `<div class="card"><div class="loading">載入 ETF 清單中...</div></div>`;
    return;
  }
  const u = ETFO.uni;
  const items = ETFO.items;
  const nTwse = items.filter((x) => x.market === "TWSE").length;
  const nTpex = items.length - nTwse;
  const kindCnt = etfoCountBy("kind", {});
  const themeCnt = etfoCountBy("theme", {});
  const chip = (label, n, conds, extra = "") => `<button type="button" class="etfo-chip${n ? "" : " zero"}"${n ? ` onclick='etfoOpenFilter(${etfoEsc(JSON.stringify(conds))})'` : " disabled"} title="開新頁顯示">${label} <span class="etfo-n"${extra}>${n}</span></button>`;
  const catChips = [
    chip("全部", items.length, {}),
    chip("⭐ 自選", etfoWatchCount(), { watch: "1" }, " data-etfo-watch-count"),
    chip("上市", nTwse, { mkt: "上市" }),
    chip("上櫃", nTpex, { mkt: "上櫃" }),
    ...ETFO_KIND_ORDER.map((k) => chip(etfoEsc(k), kindCnt.get(k) || 0, { kind: k })),
  ].join("");
  const extraThemes = [...themeCnt.keys()].filter((t) => !ETFO_THEME_ORDER.includes(t));
  const themeChips = [...ETFO_THEME_ORDER, ...extraThemes].map((t) => chip(etfoEsc(t), themeCnt.get(t) || 0, { theme: t })).join("");
  const advN = Object.keys(ETFO_HOME.adv).length;
  etfoListInit("etfoHome", { newTab: true, pageSize: 60 });
  box.innerHTML = `
    <div class="card etfo-head">
      <div class="etfo-head-row">
        <div class="etfo-head-info">
          <span>共 <strong>${items.length}</strong> 檔（上市 ${nTwse}／上櫃 ${nTpex}）</span>
          <span>資料日期 <strong>${etfoDate(u.date)}</strong></span>
          <span>⭐ 自選 <strong data-etfo-watch-count>${etfoWatchCount()}</strong> 檔</span>
        </div>
        <button type="button" class="btn-sec-toggle" onclick="etfoRefreshHome()" title="略過快取重新載入 ETF 清單">↻ 更新資料</button>
      </div>
      <div class="etfo-chiprow">
        <div class="etfo-rowlabel">分類</div>
        <div class="etfo-chips">${catChips}</div>
      </div>
      <div class="etfo-chiprow">
        <div class="etfo-rowlabel">投資方向</div>
        <div class="etfo-chips">${themeChips}</div>
      </div>
      <div class="status-note" style="margin-top:2px;">💡 點分類或投資方向會開新頁列出該類 ETF；數字為檔數。</div>
      <div class="etfo-adv">
        <button type="button" class="etfo-adv-toggle${ETFO_HOME.advOpen ? " open" : ""}" onclick="etfoToggleAdv()">
          進階細分 ${ETFO_HOME.advOpen ? "▲" : "▼"}<span id="etfoAdvBadge">${advN ? `（已選 ${advN} 組）` : ""}</span>
        </button>
        <div class="etfo-adv-panel" id="etfoAdvPanel" style="display:${ETFO_HOME.advOpen ? "block" : "none"};"></div>
      </div>
    </div>
    ${etfoListHtml("etfoHome")}`;
  if (ETFO_HOME.advOpen) etfoRenderAdv();
  etfoListSetItems("etfoHome", items);
}
function etfoRefreshHome() {
  const box = document.getElementById("etfOverviewBox");
  const btn = box && box.querySelector(".etfo-head .btn-sec-toggle");
  if (btn) { btn.disabled = true; btn.textContent = "更新中…"; }
  etfoLoadUniverse(true).finally(() => {
    const b2 = box && box.querySelector(".etfo-head .btn-sec-toggle");
    if (b2) { b2.disabled = false; b2.textContent = "↻ 更新資料"; }
  });
}
function etfoToggleAdv() {
  ETFO_HOME.advOpen = !ETFO_HOME.advOpen;
  const panel = document.getElementById("etfoAdvPanel");
  const btn = document.querySelector(".etfo-adv-toggle");
  if (panel) panel.style.display = ETFO_HOME.advOpen ? "block" : "none";
  if (btn) {
    btn.classList.toggle("open", ETFO_HOME.advOpen);
    btn.firstChild.textContent = `進階細分 ${ETFO_HOME.advOpen ? "▲" : "▼"}`;
  }
  if (ETFO_HOME.advOpen) etfoRenderAdv();
}
function etfoAdvPick(gkey, val) {
  if (ETFO_HOME.adv[gkey] === val) delete ETFO_HOME.adv[gkey];
  else ETFO_HOME.adv[gkey] = val;
  etfoRenderAdv();
}
function etfoAdvClear() {
  ETFO_HOME.adv = {};
  etfoRenderAdv();
}
function etfoAdvOpenPage() {
  etfoOpenFilter(ETFO_HOME.adv);
}
// 進階細分面板：每個選項的數字＝「其他組已選條件」下符合該選項的檔數
function etfoRenderAdv() {
  const panel = document.getElementById("etfoAdvPanel");
  if (!panel || !ETFO.uni) return;
  const adv = ETFO_HOME.adv;
  const rows = ETFO_GROUPS.map((g) => {
    const opts = etfoGroupOptions(g.key);
    if (!opts.length) return "";
    const cnt = etfoCountBy(g.key, adv);
    const chips = opts.map((o) => {
      const n = cnt.get(o.key) || 0;
      const on = adv[g.key] === o.key;
      const dis = !n && !on;
      return `<button type="button" class="etfo-chip${on ? " on" : ""}${dis ? " zero" : ""}"${dis ? " disabled" : ""} data-g="${etfoEsc(g.key)}" data-v="${etfoEsc(o.key)}" onclick="etfoAdvPick(${etfoJs(g.key)}, ${etfoJs(o.key)})">${etfoEsc(o.label)} <span class="etfo-n">${n}</span></button>`;
    }).join("");
    return `<div class="etfo-chiprow"><div class="etfo-rowlabel" title="${etfoEsc(g.label)}">${etfoEsc(g.label)}</div><div class="etfo-chips">${chips}</div></div>`;
  }).join("");
  const n = etfoFilter(ETFO.items, adv).length;
  const nSel = Object.keys(adv).length;
  panel.innerHTML = `
    <div class="status-note" style="margin:0 0 8px;">每組單選、可多組疊加；選項旁數字＝在其他已選條件下符合的檔數。再點一次已選選項可取消。</div>
    ${rows}
    <div class="etfo-adv-foot">
      <span class="etfo-adv-sum">${nSel ? etfoEsc(etfoCondsTitle(adv)) : "尚未選擇條件"}</span>
      <div style="display:flex;gap:8px;flex-wrap:wrap;">
        <button type="button" class="secondary" onclick="etfoAdvClear()"${nSel ? "" : " disabled"}>清除條件</button>
        <button type="button" id="etfoAdvGo" onclick="etfoAdvOpenPage()"${n ? "" : " disabled"}>開新頁顯示（${n} 檔）</button>
      </div>
    </div>`;
  const badge = document.getElementById("etfoAdvBadge");
  if (badge) badge.textContent = nSel ? `（已選 ${nSel} 組）` : "";
}

// ---- 主動式持股進出：按鈕改由 universe 的 is_active 動態產生（原 6 檔排最前；取不到 universe 時保留原 6 檔）
const ETFO_ACTIVE_VISIBLE = 9;
function etfoActiveList() {
  const base = ETFO_ACTIVE_DEFAULT.map(([code, name]) => {
    const u = ETFO.byCode.get(code);
    return { code, name, aum_b: u ? u.aum_b : null, orig: true };
  });
  if (!ETFO.uni) return base;
  const seen = new Set(base.map((x) => x.code));
  const short = (s) => String(s || "").replace(/^主動/, "");
  const extra = ETFO.items.filter((x) => x.is_active && !seen.has(x.code))
    .sort((a, b) => (etfoNum(b.aum_b) ?? -1) - (etfoNum(a.aum_b) ?? -1))
    .map((x) => ({ code: x.code, name: short(x.name), aum_b: x.aum_b, orig: false }));
  return [...base, ...extra];
}
function etfoRenderActiveButtons() {
  const box = document.getElementById("activeEtfTabs");
  if (!box || !ETFO.uni) return;  // 沒有 universe：維持 index.html 內寫死的 6 檔
  const list = etfoActiveList();
  const curIdx = list.findIndex((x) => x.code === currentActiveEtf);
  if (curIdx >= ETFO_ACTIVE_VISIBLE) ETFO_HOME.activeExpanded = true;
  const shown = ETFO_HOME.activeExpanded ? list : list.slice(0, ETFO_ACTIVE_VISIBLE);
  box.innerHTML = shown.map((x) => {
    // 原 6 檔保留 data-etf-aum，讓 22 號檔用 /api/active-etf 的 all_aum 更新；其他檔用 universe 的規模
    const aumAttr = x.orig ? `data-etf-aum="${etfoEsc(x.code)}"` : `data-etfo-aum="${etfoEsc(x.code)}"`;
    const aum = etfoNum(x.aum_b);
    const aumHtml = aum ? `市值 <strong style="color:${aum >= 1000 ? "#fbbf24" : "#cbd5e1"};">${fmtNum(aum, 1)} 億</strong>` : "市值 -";
    return `
      <button class="etf-tab-btn${x.code === currentActiveEtf ? " active" : ""}" data-etf="${etfoEsc(x.code)}" onclick="selectActiveEtf(${etfoJs(x.code)})">
        <div class="etf-tab-top"><span class="etf-tab-code">${etfoEsc(x.code)}</span><span class="etf-tab-name">${etfoEsc(x.name)}</span></div>
        <div class="etf-tab-aum" ${aumAttr}>${aumHtml}</div>
      </button>`;
  }).join("");
  const more = document.getElementById("etfoActiveMore");
  if (more) {
    more.innerHTML = list.length > ETFO_ACTIVE_VISIBLE
      ? `<button type="button" class="btn-sec-toggle" style="margin:-6px 0 12px;" onclick="etfoToggleActiveMore()">${ETFO_HOME.activeExpanded ? "收合 ▴" : `展開全部 ${list.length} 檔主動式 ETF ▾`}</button>`
      : "";
  }
  if (lastActiveEtfData && lastActiveEtfData.all_aum) updateActiveEtfAumLabels(lastActiveEtfData.all_aum);
}
function etfoToggleActiveMore() {
  ETFO_HOME.activeExpanded = !ETFO_HOME.activeExpanded;
  etfoRenderActiveButtons();
}
