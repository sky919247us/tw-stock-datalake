function readLocalCache(key, quiet = false) {
  try {
    const raw = localStorage.getItem(CACHE_PREFIX + key);
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    const fresh = Date.now() <= parsed.exp;
    if (fresh) noteTabExpiry(parsed.exp);
    // Only flag data that is long out of date (saved over 3 h ago); minutes-old data just refreshes quietly.
    if (!fresh && !quiet && Date.now() - (parsed.ts || 0) > 3 * 60 * 60 * 1000) staleMark(key);
    return { data: parsed.data, fresh };
  } catch {
    return null;
  }
}

const DYNAMIC_CACHE_PREFIXES = [
  "stock:", "stock_", "kline", "intraday_", "chips_hist_",
  "etf_holdings_", "etf_nav_", "active_etf_", "ptt_art_",
];
function isDynamicCacheKey(k) {
  return DYNAMIC_CACHE_PREFIXES.some((p) => k.startsWith(p));
}

function evictOldDynamicCache(keepCount) {
  const entries = [];
  for (let i = 0; i < localStorage.length; i++) {
    const fullK = localStorage.key(i);
    if (!fullK || !fullK.startsWith(CACHE_PREFIX)) continue;
    const shortK = fullK.slice(CACHE_PREFIX.length);
    if (!isDynamicCacheKey(shortK)) continue;
    try {
      const p = JSON.parse(localStorage.getItem(fullK));
      entries.push({ k: fullK, ts: p.ts || 0 });
    } catch {
      localStorage.removeItem(fullK);
    }
  }
  entries.sort((a, b) => a.ts - b.ts);
  while (entries.length >= keepCount) {
    const oldest = entries.shift();
    localStorage.removeItem(oldest.k);
  }
}

// Disabled bottom stale-updating pill per user preference
function staleMark() {}
function staleClear() {}

// Per-tab "data good until": the earliest expiry of the data the current tab showed.
// Coming back to (or staying on) a tab past that time reloads it (see checkTabExpiry).
const tabExpiry = {};
function noteTabExpiry(exp) {
  try {
    const t = currentMainTab;  // may not exist yet while the page script is still starting
    if (!t || !exp) return;
    // never schedule a reload sooner than 2 minutes (live quotes refresh on their own)
    const e = Math.max(exp, Date.now() + 2 * 60 * 1000);
    if (!tabExpiry[t] || e < tabExpiry[t]) tabExpiry[t] = e;
  } catch {}
}
function checkTabExpiry(tabId) {
  const exp = tabExpiry[tabId];
  if (!exp || Date.now() <= exp || !loadedMainTabs.has(tabId)) return false;
  delete tabExpiry[tabId];
  loadedMainTabs.delete(tabId);
  loadTabDataIfNeeded(tabId, false);  // caches are past their time, so this fetches fresh data
  return true;
}
setInterval(() => {
  // 首頁 has its own refresh (admin only); other tabs reload when their data runs out of date
  try { if (document.visibilityState === "visible" && currentMainTab !== "tabHome") checkTabExpiry(currentMainTab); } catch {}
}, 60 * 1000);
document.addEventListener("visibilitychange", () => {
  try { if (document.visibilityState === "visible") checkTabExpiry(currentMainTab); } catch {}
});

function writeLocalCache(key, data, expireAtMs) {
  noteTabExpiry(expireAtMs);
  staleClear(key);
  const payload = JSON.stringify({ ts: Date.now(), exp: expireAtMs, data });
  try {
    if (isDynamicCacheKey(key)) {
      evictOldDynamicCache(40);
    }
    localStorage.setItem(CACHE_PREFIX + key, payload);
  } catch {
    // QuotaExceededError fallback: purge half of dynamic cache and retry once
    try {
      evictOldDynamicCache(12);
      localStorage.setItem(CACHE_PREFIX + key, payload);
    } catch {
      // Ignore private mode / strict storage limits
    }
  }
}

function clearLocalCache() {
  try {
    const toDel = [];
    for (let i = 0; i < localStorage.length; i++) {
      const k = localStorage.key(i);
      if (k && k.startsWith(CACHE_PREFIX)) toDel.push(k);
    }
    toDel.forEach((k) => localStorage.removeItem(k));
  } catch {}
}

const fmtNum = (n, decimals = 0) => {
  if (n === null || n === undefined || Number.isNaN(n)) return "-";
  return Number(n).toLocaleString("zh-TW", {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  });
};

const fmtSigned = (n, decimals = 0, unit = "") => {
  if (n === null || n === undefined || Number.isNaN(n)) return "-";
  const sign = n > 0 ? "+" : "";
  return `${sign}${fmtNum(n, decimals)}${unit}`;
};

const clsOf = (n) => (n > 0 ? "up" : n < 0 ? "down" : "neutral");
const toYi = (yuan) => yuan / 1e8;          // 元 -> 億元
const kToYi = (kYuan) => kYuan / 1e5;       // 仟元 -> 億元
const sharesToLots = (s) => Math.round(s / 1000);

function showError(msg) {
  document.getElementById("globalError").innerHTML = msg
    ? `<div class="error-msg">${msg}</div>`
    : "";
}

