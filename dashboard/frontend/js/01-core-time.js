let marketData = null;
let currentQueryDate = "";
let isPageHiding = false;
window.addEventListener("pagehide", () => { isPageHiding = true; });
window.addEventListener("pageshow", (e) => {
  isPageHiding = false;
  if (e.persisted && typeof activeKlineCode !== "undefined" && activeKlineCode) {
    searchStock(activeKlineCode, false);
  }
});
function isNavAbortError(err) {
  if (isPageHiding || document.visibilityState === "hidden") return true;
  return err?.name === "AbortError";
}

// Bounded localStorage cache: core dashboard keys are pinned; stock/kline capped at 20
const CACHE_PREFIX = "twstock_v5:";
const MAX_STOCK_CACHE = 20;

// Clean up any legacy cache keys from earlier versions
try {
  const legacy = [];
  for (let i = 0; i < localStorage.length; i++) {
    const k = localStorage.key(i);
    if (k && /^twstock_v[1-4]:/.test(k)) legacy.push(k);
  }
  legacy.forEach((k) => localStorage.removeItem(k));
} catch {}
const rankDataByMarket = {};
const rankSortByKey = {
  "twse:buy": "foreign",
  "twse:sell": "foreign",
  "tpex:buy": "foreign",
  "tpex:sell": "foreign",
};

function getTwNow() {
  const now = new Date();
  return new Date(now.getTime() + (now.getTimezoneOffset() + 480) * 60000);
}

function twTimestampFor(year, monthIdx, day, hour, minute) {
  // Convert Taiwan (UTC+8) wall-clock time back to UTC epoch ms
  return Date.UTC(year, monthIdx, day, hour - 8, minute, 0, 0);
}

// Heatmap / indices use live sector indices: short cache while the market is open,
// and never carry a cached copy past the next 09:00 open.
function pulseExpireAt(dateStr) {
  const tw = getTwNow();
  const hhmm = tw.getHours() * 100 + tw.getMinutes();
  const wd = tw.getDay();
  const nowMs = Date.now();
  if (wd >= 1 && wd <= 5 && hhmm >= 845 && hhmm <= 1340) return nowMs + 2 * 60 * 1000;
  const y = tw.getFullYear(), m = tw.getMonth(), d = tw.getDate();
  const next0900 = hhmm < 900 ? twTimestampFor(y, m, d, 9, 0) : twTimestampFor(y, m, d + 1, 9, 0);
  return Math.min(getSmartExpireAt("", dateStr, dateStr), next0900);
}

function getSmartExpireAt(queryDate, instiDate, marginDate) {
  const tw = getTwNow();
  const y = tw.getFullYear();
  const m = tw.getMonth();
  const d = tw.getDate();
  const todayStr = `${y}-${String(m + 1).padStart(2, "0")}-${String(d).padStart(2, "0")}`;
  const nowMs = Date.now();
  const hhmm = tw.getHours() * 100 + tw.getMinutes();
  const nextDay1500 = twTimestampFor(y, m, d + 1, 15, 0);
  const today1500 = twTimestampFor(y, m, d, 15, 0);
  const today2030 = twTimestampFor(y, m, d, 20, 30);

  // 1. Historical date: never changes
  if (queryDate && queryDate < todayStr) {
    return nowMs + 7 * 24 * 60 * 60 * 1000;
  }

  // 2. Both institutional and margin data are already today's -> finalized until tomorrow 15:00
  if (instiDate === todayStr && marginDate === todayStr) {
    return nextDay1500;
  }

  // 2.5 Margin is lagging behind insti (e.g. insti is 11/30 but margin still 11/27): never freeze until 15:00
  if (instiDate && (!marginDate || marginDate < instiDate)) {
    if (instiDate === todayStr && hhmm < 2030) return today2030;
    return nowMs + 5 * 60 * 1000;
  }

  // 3. Today's institutional data is ready, waiting for margin (around 20:30-21:30)
  if (instiDate === todayStr) {
    if (hhmm < 2030) return today2030;
    if (hhmm <= 2200) return nowMs + 15 * 60 * 1000;
    return nowMs + 15 * 60 * 1000;
  }

  // 4. Today's data not published yet (before 15:00, weekend, or holiday)
  const dow = tw.getDay(); // 0=Sun, 6=Sat
  if (dow === 0 || dow === 6) return nextDay1500;
  if (hhmm < 1500) {
    // Compute previous weekday (Mon -> Fri, Tue-Fri -> yesterday)
    const prevDt = new Date(tw.getTime() - (dow === 1 ? 3 : 1) * 86400000);
    const prevWdStr = `${prevDt.getFullYear()}-${String(prevDt.getMonth() + 1).padStart(2, "0")}-${String(prevDt.getDate()).padStart(2, "0")}`;
    if (!instiDate || instiDate < prevWdStr || !marginDate || marginDate < prevWdStr) return nowMs + 5 * 60 * 1000;
    return today1500;
  }
  if (hhmm <= 1645) return nowMs + 15 * 60 * 1000;
  return nowMs + 30 * 60 * 1000; // Recheck in 30m in case exchange published late
}

function getFuturesExpireAt() {
  const tw = getTwNow();
  const y = tw.getFullYear();
  const m = tw.getMonth();
  const d = tw.getDate();
  const nowMs = Date.now();
  const hhmm = tw.getHours() * 100 + tw.getMinutes();

  // Live TAIFEX trading sessions: Day 08:45-13:50, Night 15:00-05:05 -> short 60s cache!
  if (hhmm <= 505 || hhmm >= 1500) return nowMs + 60 * 1000;
  if (hhmm >= 845 && hhmm <= 1350) return nowMs + 60 * 1000;
  if (hhmm < 845) return twTimestampFor(y, m, d, 8, 45);
  if (hhmm <= 1459) return nowMs + 5 * 60 * 1000;
  return nowMs + 60 * 1000;
}

