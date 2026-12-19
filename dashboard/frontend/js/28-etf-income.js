// =====================================================================
// 💰 領息工具（首頁 tabActiveEtf 的子分頁，依賴 27-etf-overview.js）
//   即將除息／即將領息：讀 /api/etf/dividends；預估殖利率高：讀 universe。
//   公式見 docs/ETF總覽規格.md §6，並顯示在表格下方。
// =====================================================================
const ETFI_TABS = [["ex", "📅 即將除息"], ["pay", "💵 即將領息"], ["yield", "🏆 預估殖利率高"]];
const ETFI_FREQS = ["全部", "月配", "雙月配", "季配", "半年配", "年配"];
const ETFI_TARGETS = [[5000, "5千"], [10000, "1萬"], [20000, "2萬"], [50000, "5萬"]];
const ETFI = { tab: "ex", freq: "全部", target: 10000, sort: null, data: null, err: "", inflight: null, limit: 100 };

// 日期統一成 YYYY-MM-DD（容忍 2026/12/22、民國 115/12/22、20261222）
function etfiDate(s) {
  const t = String(s || "").trim();
  let m = /^(\d{4})[-/](\d{1,2})[-/](\d{1,2})/.exec(t);
  if (m) return `${m[1]}-${m[2].padStart(2, "0")}-${m[3].padStart(2, "0")}`;
  m = /^(\d{2,3})[-/](\d{1,2})[-/](\d{1,2})$/.exec(t);
  if (m) return `${Number(m[1]) + 1911}-${m[2].padStart(2, "0")}-${m[3].padStart(2, "0")}`;
  m = /^(\d{4})(\d{2})(\d{2})$/.exec(t);
  if (m) return `${m[1]}-${m[2]}-${m[3]}`;
  return "";
}
// /api/etf/dividends 規格未定欄位：預期 {date, items:[{code,name,ex_date,record_date,pay_date,amount,div_freq}]}；
// 也接受 rows/upcoming/paying 陣列，或 {code:{rows:[...]}}（同 etf/cache/divs.json）
function etfiNormDivs(raw) {
  let rows = [];
  if (Array.isArray(raw)) rows = raw;
  else if (raw && typeof raw === "object") {
    ["items", "rows", "data", "upcoming", "paying", "list"].forEach((k) => { if (Array.isArray(raw[k])) rows = rows.concat(raw[k]); });
    if (!rows.length) {
      Object.entries(raw).forEach(([code, v]) => {
        if (!/^[0-9]{4,6}[A-Z]{0,2}$/.test(code)) return;
        const arr = Array.isArray(v) ? v : (v && Array.isArray(v.rows) ? v.rows : []);
        arr.forEach((r) => rows.push({ code, ...r }));
      });
    }
  }
  const seen = new Set();
  return rows.map((r) => ({
    code: String(r.code || r.stock_code || "").trim().toUpperCase(),
    name: String(r.name || ""),
    ex_date: etfiDate(r.ex_date || r.exDate || r.ex_dividend_date),
    pay_date: etfiDate(r.pay_date || r.payDate || r.payment_date),
    amount: etfoNum(r.amount ?? r.cash ?? r.dividend),
    div_freq: String(r.div_freq || ""),
  })).filter((r) => {
    const k = `${r.code}|${r.ex_date}|${r.pay_date}`;
    if (!r.code || seen.has(k)) return false;
    seen.add(k);
    return true;
  });
}

async function etfiLoad(force = false) {
  etfiRender();
  const key = ETFO_MOCK ? "etf_dividends_mock_v1" : "etf_dividends_v1";
  if (!force && ETFI.data && ETFI.data.exp > Date.now()) return;
  if (!force) {
    const c = readLocalCache(key, true);
    if (c && c.data) {
      ETFI.data = { rows: etfiNormDivs(c.data), date: c.data.date || "", exp: c.fresh ? Date.now() + 5 * 60 * 1000 : 0 };
      etfiRender();
      if (c.fresh) return;
    }
  }
  if (ETFI.inflight) return ETFI.inflight;
  ETFI.inflight = (async () => {
    try {
      const res = await fetch(etfoApiUrl("dividends"), force ? { cache: "no-store" } : {});
      const data = await res.json().catch(() => null);
      if (!res.ok || !data) throw new Error((data && data.detail) || `配息資料載入失敗（HTTP ${res.status}）`);
      writeLocalCache(key, data, Date.now() + 30 * 60 * 1000);
      ETFI.data = { rows: etfiNormDivs(data), date: data.date || "", exp: Date.now() + 30 * 60 * 1000 };
      ETFI.err = "";
    } catch (e) {
      if (isNavAbortError(e)) return;
      ETFI.err = (e && e.message) || String(e);
    } finally {
      ETFI.inflight = null;
    }
    etfiRender();
  })();
  return ETFI.inflight;
}
function etfiOnUniverse() {
  if (typeof etfHubSub !== "undefined" && etfHubSub === "income") etfiRender();
}

function etfiSetTab(t) { ETFI.tab = t; ETFI.sort = null; ETFI.limit = 100; etfiRender(); }
function etfiSetFreq(f) { ETFI.freq = f; ETFI.limit = 100; etfiRender(); }
function etfiSetTarget(v) { ETFI.target = Number(v) || 10000; etfiRender(); }
function etfiSort(key) {
  const defDir = key === "ex" || key === "pay" || key === "name" ? 1 : -1;  // 日期、名稱預設由小到大，數字由大到小
  if (ETFI.sort && ETFI.sort.key === key) ETFI.sort = { key, dir: -ETFI.sort.dir };
  else ETFI.sort = { key, dir: defDir };
  etfiRender();
}
function etfiMore() { ETFI.limit += 100; etfiRender(); }

function etfiMakeRow(it, r, today) {
  const freq = (it && it.div_freq) || (r && r.div_freq) || "未標示";
  const n = ETFO_FREQ_TIMES[freq] || null;
  const close = it ? it.close : null;
  const amount = r ? r.amount : null;
  const div = amount !== null && amount !== undefined ? amount : (it ? it.last_div : null);
  const prevDiv = !!r && (amount === null || amount === undefined) && div !== null;
  const ly = div !== null && close ? (div / close) * 100 : null;
  const ey = div !== null && close && n ? (div * n / close) * 100 : (it ? it.est_yield : null);
  // 要買幾張 = ceil(目標 × 12 ÷ (股利 × 每年次數 × 1000))；減 1e-9 避免浮點誤差多算一張
  const lots = div > 0 && n ? Math.ceil((ETFI.target * 12) / (div * n * 1000) - 1e-9) : null;
  const cost = lots !== null && close ? (lots * 1000 * close) / 10000 : null;
  return {
    code: (it && it.code) || (r && r.code), name: (it && it.name) || (r && r.name) || (r && r.code) || "",
    ex: r ? r.ex_date : "", pay: r ? r.pay_date : "", exPassed: !!(r && r.ex_date && r.ex_date < today),
    div, prevDiv, ly, ey, lots, cost, freq, close,
  };
}
function etfiRows() {
  const today = etfoToday();
  let rows;
  if (ETFI.tab === "yield") {
    rows = ETFO.items.filter((x) => x.last_div !== null && ETFO_FREQ_TIMES[x.div_freq]).map((x) => etfiMakeRow(x, null, today));
  } else {
    const divs = (ETFI.data && ETFI.data.rows) || [];
    const pick = ETFI.tab === "ex"
      ? divs.filter((r) => r.ex_date && r.ex_date >= today)
      : divs.filter((r) => r.pay_date && r.pay_date >= today);
    rows = pick.map((r) => etfiMakeRow(ETFO.byCode.get(r.code), r, today));
  }
  if (ETFI.freq !== "全部") rows = rows.filter((r) => r.freq === ETFI.freq);
  const sort = ETFI.sort || (ETFI.tab === "ex" ? { key: "ex", dir: 1 } : ETFI.tab === "pay" ? { key: "pay", dir: 1 } : { key: "ey", dir: -1 });
  const get = (r) => (sort.key === "name" ? r.code : r[sort.key]);
  rows.sort((a, b) => {
    const va = get(a), vb = get(b);
    const na = va === null || va === undefined || va === "", nb = vb === null || vb === undefined || vb === "";
    if (na || nb) return na === nb ? 0 : na ? 1 : -1;  // 無資料排最後
    if (typeof va === "number" && typeof vb === "number") return (va - vb) * sort.dir;
    return String(va).localeCompare(String(vb)) * sort.dir;
  });
  return { rows, sort };
}

function etfiRender() {
  const box = document.getElementById("etfIncomeBox");
  if (!box) return;
  const tgtLabel = (ETFI_TARGETS.find((x) => x[0] === ETFI.target) || [0, `${ETFI.target}`])[1];
  const needDivs = ETFI.tab !== "yield";
  const head = `
    <div class="tabs etfi-tabs">
      ${ETFI_TABS.map(([k, lab]) => `<button type="button" class="tab${ETFI.tab === k ? " active" : ""}" onclick="etfiSetTab('${k}')">${lab}</button>`).join("")}
    </div>
    <div class="card etfi-ctrl">
      <div class="etfo-chiprow">
        <div class="etfo-rowlabel">配息頻率</div>
        <div class="etfo-chips">${ETFI_FREQS.map((f) => `<button type="button" class="etfo-chip${ETFI.freq === f ? " on" : ""}" onclick="etfiSetFreq('${f}')">${f}</button>`).join("")}</div>
      </div>
      <div class="etfo-chiprow" style="margin-bottom:0;">
        <div class="etfo-rowlabel">月領目標</div>
        <div class="etfo-chips">${ETFI_TARGETS.map(([v, lab]) => `<button type="button" class="etfo-chip${ETFI.target === v ? " on" : ""}" onclick="etfiSetTarget(${v})">${lab}</button>`).join("")}</div>
      </div>
    </div>`;
  if (!ETFO.uni) {
    box.innerHTML = head + (ETFO.err
      ? `<div class="card"><div class="error-msg">${etfoEsc(ETFO.err)}</div></div>`
      : `<div class="card"><div class="loading">載入 ETF 清單中...</div></div>`);
    return;
  }
  if (needDivs && !ETFI.data) {
    box.innerHTML = head + (ETFI.err
      ? `<div class="card"><div class="error-msg">${etfoEsc(ETFI.err)}</div><div class="status-note">配息資料暫時無法取得；「預估殖利率高」仍可使用。</div></div>`
      : `<div class="card"><div class="loading">載入配息資料中...</div></div>`);
    return;
  }
  const { rows, sort } = etfiRows();
  const shown = rows.slice(0, ETFI.limit);
  const th = (key, label, cls = "") => {
    const on = sort.key === key;
    return `<th class="${cls}"><span role="button" tabindex="0" class="sort-chip${on ? " active" : ""}" onclick="etfiSort('${key}')" onkeydown="if(event.key==='Enter')etfiSort('${key}')" title="依${label}排序">${label}${on ? (sort.dir === 1 ? " ▲" : " ▼") : ""}</span></th>`;
  };
  const pct = (v) => (v === null || v === undefined ? "-" : `${fmtNum(v, 2)}%`);
  const body = shown.map((r) => `
    <tr onclick="etfoOpenCode(${etfoJs(r.code)}, true)" title="開新頁看 ${etfoEsc(r.code)} 明細">
      <td><div class="etfi-name">${etfoEsc(r.name)}</div><div class="etfi-code">${etfoEsc(r.code)}${r.close !== null && r.close !== undefined ? `・${fmtNum(r.close, 2)}` : ""}</div></td>
      ${needDivs ? `<td>${etfoDate(r.ex)}${r.exPassed ? `<div class="etfi-sub">已除息</div>` : ""}</td><td>${etfoDate(r.pay)}</td>` : ""}
      <td>${r.div === null ? "-" : fmtNum(r.div, r.div < 0.1 ? 4 : 3)}${r.prevDiv ? `<div class="etfi-sub">前次</div>` : ""}</td>
      <td>${pct(r.ly)}</td>
      <td><strong>${pct(r.ey)}</strong></td>
      <td>${r.lots === null ? "-" : `${fmtNum(r.lots)} 張`}</td>
      <td>${r.cost === null ? "-" : fmtNum(r.cost, r.cost >= 100 ? 0 : 1)}</td>
      <td>${etfoEsc(r.freq)}</td>
    </tr>`).join("");
  const emptyMsg = ETFI.tab === "ex" ? "近期沒有已公告、今天以後除息的 ETF。" : ETFI.tab === "pay" ? "近期沒有今天以後發放的配息。" : "沒有可估算殖利率的 ETF。";
  const dataDate = needDivs ? (ETFI.data && ETFI.data.date) : ETFO.uni.date;
  box.innerHTML = head + `
    <div class="card">
      <div class="card-header" style="flex-wrap:wrap;">
        <h3 class="card-title">${ETFI_TABS.find((x) => x[0] === ETFI.tab)[1]}（${rows.length} 檔${ETFI.freq !== "全部" ? `・${ETFI.freq}` : ""}）</h3>
        <span class="badge">資料日期 ${etfoDate(dataDate)}</span>
      </div>
      ${rows.length ? `
      <div class="table-wrap expanded etfi-table" style="max-height:none;">
        <table>
          <thead><tr>
            ${th("name", "股票名稱/代號")}
            ${needDivs ? th("ex", "除息日") + th("pay", "發放日") : ""}
            ${th("div", "最新股利(元)")}
            ${th("ly", "最新殖利率%")}
            ${th("ey", "預估年化殖利率%")}
            ${th("lots", `月領${tgtLabel}要買幾張`)}
            ${th("cost", "投入成本(萬)")}
            ${th("freq", "配息方式")}
          </tr></thead>
          <tbody>${body}</tbody>
        </table>
      </div>
      ${rows.length > shown.length ? `<div class="etfo-more"><button type="button" class="secondary" onclick="etfiMore()">顯示更多（剩 ${rows.length - shown.length} 檔）</button></div>` : ""}
      ` : `<div class="status-note">${emptyMsg}</div>`}
      <div class="etfi-formula">
        <div><strong>計算方式</strong>（月領目標＝${tgtLabel}元）</div>
        <div>・要買幾張 ＝ 無條件進位〔 月領目標 × 12 ÷（最新股利 × 每年配息次數 × 1000）〕</div>
        <div>・投入成本(萬) ＝ 張數 × 1000 × 收盤價 ÷ 10000</div>
        <div>・最新殖利率 ＝ 最新股利 ÷ 收盤價；預估年化殖利率 ＝ 最新股利 × 每年配息次數 ÷ 收盤價</div>
        <div>・每年配息次數：月配 12、雙月配 6、季配 4、半年配 2、年配 1；不配息／未標示者無法估算。</div>
        <div>・「最新股利」：即將除息／領息用該次公告金額，尚未公告者以前次金額代替（標「前次」）。</div>
        <div>・以最近一次配息推估，未計二代健保補充保費、所得稅與交易成本；每次配息金額不同，僅供參考。</div>
      </div>
    </div>`;
}
