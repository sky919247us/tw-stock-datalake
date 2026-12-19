function isValidTwCode(c) {
  return /^[0-9]{4,6}[A-Z]{0,2}$/.test(String(c || "").trim().toUpperCase());
}

// 4 watchlist groups (each up to 25 codes), names editable; stored in this browser only.
const WATCH_GROUPS_KEY = "twstock_watch_groups_v1";
const WATCH_GROUP_COUNT = 4;

function cleanCodes(arr) {
  return [...new Set((Array.isArray(arr) ? arr : []).map((c) => String(c || "").trim().toUpperCase()).filter(isValidTwCode))].slice(0, 25);
}

function loadWatchGroups() {
  let g = null;
  try { g = JSON.parse(localStorage.getItem(WATCH_GROUPS_KEY) || "null"); } catch {}
  if (!g || !Array.isArray(g.groups)) {
    let legacy = [];
    try { legacy = JSON.parse(localStorage.getItem(WATCHLIST_KEY) || "[]"); } catch {}
    g = { active: 0, groups: [] };
    for (let i = 0; i < WATCH_GROUP_COUNT; i++) g.groups.push({ name: `自選 ${i + 1}`, codes: i === 0 ? cleanCodes(legacy) : [] });
  }
  while (g.groups.length < WATCH_GROUP_COUNT) g.groups.push({ name: `自選 ${g.groups.length + 1}`, codes: [] });
  g.groups = g.groups.slice(0, WATCH_GROUP_COUNT).map((x, i) => ({ name: String(x.name || `自選 ${i + 1}`).slice(0, 6), codes: cleanCodes(x.codes) }));
  g.active = Math.min(Math.max(Number(g.active) || 0, 0), WATCH_GROUP_COUNT - 1);
  return g;
}

function storeWatchGroups(g, fromCloud = false) {
  try {
    localStorage.setItem(WATCH_GROUPS_KEY, JSON.stringify(g));
    localStorage.setItem(WATCHLIST_KEY, JSON.stringify(g.groups[g.active].codes));  // keep the old key in sync
  } catch {}
  if (cloudWatchOn && !fromCloud) scheduleCloudWatchSave();
}

// 雲端自選: admin, and personal share links with cloud watchlist on. The browser copy
// stays as a cache; the server copy wins on page load, and every change is uploaded
// 1.5 s after the last edit (so a burst of edits is one write).
var cloudWatchOn = false;
var cloudWatchTimer = null;
function scheduleCloudWatchSave() {
  clearTimeout(cloudWatchTimer);
  cloudWatchTimer = setTimeout(saveCloudWatchNow, 1500);
}
async function saveCloudWatchNow() {
  try {
    const r = await fetch("/api/my-watchlist", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify((() => {
        // Save the stock names with the codes, so every device can show names immediately.
        const g = loadWatchGroups(), nm = loadWatchNames(), names = {};
        g.groups.forEach((x) => x.codes.forEach((c) => { if (nm[c]) names[c] = nm[c]; }));
        return { ...g, names };
      })()),
    });
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || `HTTP ${r.status}`);
    setCloudWatchBadge("☁️ 已同步");
  } catch (e) {
    setCloudWatchBadge("⚠️ 雲端同步失敗，已先存在這台裝置");
  }
}
function setCloudWatchBadge(text) {
  const el = document.getElementById("cloudWatchBadge");
  if (el) el.textContent = text;
}
async function initCloudWatchlist() {
  cloudWatchOn = true;
  setCloudWatchBadge("☁️ 雲端同步中…");
  try {
    const r = await fetch("/api/my-watchlist");
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    const { data } = await r.json();
    const countCodes = (g) => (g && Array.isArray(g.groups) ? g.groups.reduce((n, x) => n + ((x && x.codes) || []).length, 0) : 0);
    const local = loadWatchGroups();
    const localN = countCodes(local), cloudN = countCodes(data);
    if (cloudN === 0) {
      // Cloud is missing or empty: never let it wipe this device. Upload only if we have something.
      if (localN > 0) await saveCloudWatchNow();
      else setCloudWatchBadge("☁️ 已同步");
      return;
    }
    if (data && data.names && typeof data.names === "object") {
      try { localStorage.setItem("twstock_watch_names", JSON.stringify({ ...loadWatchNames(), ...data.names })); } catch {}
    }
    if (data && Array.isArray(data.groups)) {
      // Keep this device's previous list as a backup before the cloud copy replaces it.
      if (localN > 0 && JSON.stringify(local) !== JSON.stringify(data)) {
        try { localStorage.setItem("twstock_watch_groups_backup", JSON.stringify({ at: Date.now(), data: local })); } catch {}
      }
      storeWatchGroups(data, true);
      const g = loadWatchGroups();  // normalise (4 groups, valid codes)
      storeWatchGroups(g, true);
      refreshStarButtons();
      renderWatchGroupTabs();
      if (typeof currentMainTab !== "undefined" && currentMainTab === "tabWatchlist") loadWatchlist();
      setCloudWatchBadge("☁️ 已同步");
    } else {
      await saveCloudWatchNow();  // first time: upload this device's list
    }
  } catch (e) {
    setCloudWatchBadge("⚠️ 雲端讀取失敗，顯示這台裝置的自選");
  }
}

function getWatchlist() {
  const g = loadWatchGroups();
  return g.groups[g.active].codes.slice();
}

function refreshStarButtons() {
  document.querySelectorAll("[data-star-code]").forEach((btn) => {
    const st = starButtonLabel(btn.getAttribute("data-star-code"));
    btn.classList.toggle("saved", st.saved);
    btn.textContent = st.text;
  });
  document.querySelectorAll("[data-mini-star]").forEach((btn) => {
    const st = starButtonLabel(btn.getAttribute("data-mini-star"));
    btn.classList.toggle("saved", st.saved);
    btn.textContent = st.saved ? "★" : "☆";
  });
  // ETF 總覽（27 號檔）：自選變動後更新「自選 N 檔」
  try { if (typeof etfoOnWatchChanged === "function") etfoOnWatchChanged(); } catch {}
}

function saveWatchlist(list) {
  const g = loadWatchGroups();
  g.groups[g.active].codes = cleanCodes(list);
  storeWatchGroups(g);
  refreshStarButtons();
  renderWatchGroupTabs();
  return g.groups[g.active].codes;
}

function renderWatchGroupTabs() {
  const box = document.getElementById("watchGroupTabs");
  if (!box) return;
  const g = loadWatchGroups();
  box.innerHTML = g.groups.map((x, i) => `
    <button class="tab${i === g.active ? " active" : ""}" style="flex:1;text-align:center;white-space:nowrap;padding:6px 4px;" onclick="switchWatchGroup(${i})" title="${i === g.active ? "再點一次可以改名" : "切換到這個清單"}">
      ${escapeHtml(x.name)} <span style="font-size:0.72rem;opacity:0.75;">${x.codes.length}</span>${i === g.active ? ` <span style="font-size:0.72rem;opacity:0.8;">✏️</span>` : ""}
    </button>`).join("");
}

function switchWatchGroup(i) {
  const g = loadWatchGroups();
  if (i === g.active) {  // tapping the active tab renames it
    const name = prompt("自選清單名稱（最多 6 字）", g.groups[i].name);
    if (name === null) return;
    const nm = name.trim().slice(0, 6);
    if (!nm) return;
    g.groups[i].name = nm;
    storeWatchGroups(g);
    renderWatchGroupTabs();
    refreshStarButtons();
    return;
  }
  g.active = i;
  storeWatchGroups(g);
  renderWatchGroupTabs();
  refreshStarButtons();
  loadWatchlist(false);
  loadRealtime();
}

function toggleWatchlist(code) {
  const c = String(code || "").trim().toUpperCase();
  if (!isValidTwCode(c)) return;
  const list = getWatchlist();
  const next = list.includes(c) ? list.filter((x) => x !== c) : [...list, c];
  saveWatchlist(next);
  loadWatchlist(false);
}

function removeWatchlist(e, code) {
  e.stopPropagation();
  toggleWatchlist(code);
}

function addWatchSuggestion(code) {
  const clean = String(code || "").trim().toUpperCase();
  if (!clean) return;
  saveWatchlist([...getWatchlist(), clean]);
  const sugBox = document.getElementById("watchSuggestBox");
  if (sugBox) sugBox.innerHTML = "";
  const inp = document.getElementById("watchInput");
  if (inp) inp.value = "";
  loadWatchlist(false);
}

async function addWatchFromInput() {
  const inp = document.getElementById("watchInput");
  const sugBox = document.getElementById("watchSuggestBox");
  const raw = inp.value.trim();
  if (!raw) return;
  const tokens = [...new Set(raw.split(/[\s,，、]+/).map((s) => s.trim()).filter(Boolean))];
  if (!tokens.length) return;

  const btn = document.getElementById("btnAddWatch");
  if (btn) btn.disabled = true;
  if (sugBox) sugBox.innerHTML = `<div class="status-note" style="margin:0 0 10px;">⏳ 查詢並驗證「${escapeHtml(tokens.join("、"))}」中...</div>`;
  try {
    const results = await Promise.all(
      tokens.map(async (tok) => {
        try {
          const res = await fetch(`/api/stock/${encodeURIComponent(tok)}`);
          const data = await res.json();
          if (res.ok && data.code) {
            return { ok: true, code: data.code, name: data.name || "" };
          }
          return {
            ok: false,
            query: tok,
            detail: data.detail || `找不到「${tok}」`,
            hint: data.hint || "",
            suggestions: Array.isArray(data.suggestions) ? data.suggestions : [],
          };
        } catch {
          return { ok: false, query: tok, detail: `查詢「${tok}」時連線失敗`, hint: "", suggestions: [] };
        }
      })
    );

    const found = results.filter((r) => r.ok);
    const failed = results.filter((r) => !r.ok);

    if (found.length) {
      saveWatchlist([...getWatchlist(), ...found.map((x) => x.code)]);
      loadWatchlist(false);
      if (!failed.length) inp.value = "";
    }

    if (failed.length && sugBox) {
      sugBox.innerHTML = failed.map((f) => {
        const chipsHtml = f.suggestions.length
          ? `<div style="display:flex;flex-wrap:wrap;gap:6px;margin-top:8px;">
              ${f.suggestions.map((s) => {
                const mCls = s.market === "TWSE" ? "twse" : "tpex";
                return `<button class="chip" style="display:inline-flex;align-items:center;gap:5px;padding:5px 10px;font-size:0.84rem;" onclick="addWatchSuggestion('${s.code}')">
                  ＋ <strong>${escapeHtml(s.code)}</strong> ${escapeHtml(s.name)}
                  <span class="badge ${mCls}" style="font-size:0.66rem;padding:1px 4px;">${escapeHtml(s.market_label || "")}</span>
                </button>`;
              }).join("")}
            </div>`
          : "";
        return `
          <div class="error-msg" style="text-align:left;line-height:1.55;margin-bottom:10px;">
            <div style="font-weight:700;">${escapeHtml(f.detail)}</div>
            ${f.hint ? `<div style="margin-top:4px;color:#fde68a;font-size:0.85rem;">${escapeHtml(f.hint.replace("直接查詢", "直接加入自選"))}</div>` : ""}
            ${chipsHtml}
          </div>`;
      }).join("");
    } else if (sugBox) {
      sugBox.innerHTML = "";
    }
  } catch {
    if (sugBox) sugBox.innerHTML = `<div class="error-msg" style="margin-bottom:10px;">驗證股票時連線失敗，請稍後再試。</div>`;
  } finally {
    if (btn) btn.disabled = false;
  }
}

async function exportWatchlist() {
  const list = getWatchlist();
  if (!list.length) {
    alert("目前自選股清單是空的喔！");
    return;
  }
  const txt = list.join(",");
  try {
    await navigator.clipboard.writeText(txt);
    alert(`已複製 ${list.length} 檔自選代號：\n${txt}\n\n到手機或另一台電腦點「匯入清單代號」貼上即可同步！`);
  } catch {
    prompt("請複製以下自選股代號：", txt);
  }
}

function importWatchlist() {
  const val = prompt("請貼上股票代號（用逗號或空白分隔，例如 2330,2317,8069）：", getWatchlist().join(","));
  if (val === null) return;
  const tokens = val.split(/[\s,，、]+/).map((s) => s.trim().toUpperCase()).filter(Boolean);
  const bad = tokens.filter((t) => !isValidTwCode(t));
  const good = tokens.filter(isValidTwCode);
  if (bad.length) {
    alert(`已略過無效代號：${bad.join("、")}`);
  }
  saveWatchlist(good);
  loadWatchlist(false);
}

let watchViewMode = "price";
let lastWatchItems = [];

function switchWatchViewMode(mode) {
  watchViewMode = mode === "chips" ? "chips" : "price";
  document.querySelectorAll("#watchModeTabs .tab").forEach((b) => {
    b.classList.toggle("active", b.dataset.wmode === watchViewMode);
  });
  if (lastWatchItems.length) renderWatchlistItems(lastWatchItems);
}

var lastWatchSources = null;
function renderWatchlistItems(items) {
  const box = document.getElementById("watchlistBox");
  if (!box) return;
  lastWatchItems = items || [];
  const isChips = watchViewMode === "chips";
  const lotsHtml = (v) => v == null ? `<span style="color:var(--muted);">-</span>` : `<span class="${clsOf(v)}">${fmtSigned(v, 0)}</span>`;
  const instiDt = lastWatchItems.find((r) => r.insti_date)?.insti_date || "";
  const rows = lastWatchItems.map((r) => `
      <tr>
        <td style="cursor:pointer;position:static;max-width:none;white-space:normal;padding-right:6px;" onclick="selectStockFromRanking('${r.code}','${String(r.name || "").replace(/'/g, "")}','${r.market}')">
          <div style="font-weight:700;color:var(--text);line-height:1.25;"><span data-lim-code="${escapeHtml(r.code)}">${escapeHtml(r.name || r.code)}</span></div>
          <div style="font-size:0.72rem;color:var(--muted);margin-top:1px;">
            ${escapeHtml(r.code)}${r.alert ? ` <span class="badge" style="margin-left:3px;padding:2px 5px 1px;line-height:1.1;font-size:0.66rem;background:rgba(239,68,68,0.22);color:#fca5a5;">${escapeHtml(r.alert)}</span>` : ""}
          </div>
        </td>
        ${isChips
          ? `<td class="num" style="white-space:nowrap;">${lotsHtml(r.foreign_lots)}</td><td class="num" style="white-space:nowrap;">${lotsHtml(r.trust_lots)}</td>`
          : `<td data-rt-code="${r.code}" style="white-space:nowrap;">${formatRtInline(r.code)}</td>`}
        <td style="width:32px;text-align:center;padding:6px 4px;">
          <button class="secondary" style="padding:2px 7px;font-size:0.75rem;line-height:1.2;" onclick="removeWatchlist(event,'${r.code}')" title="移除 ${escapeHtml(r.code)}">✕</button>
        </td>
      </tr>`).join("");

  box.innerHTML = `
      <div class="table-wrap expanded" style="max-height:none;">
        <table style="table-layout:fixed;width:100%;">
          <thead>
            <tr>
              <th style="position:static;max-width:none;width:36%;">股票</th>
              ${isChips ? `<th class="num">外資(張)</th><th class="num">投信(張)</th>` : `<th>即時價</th>`}
              <th style="width:36px;text-align:center;"></th>
            </tr>
          </thead>
          <tbody>${rows}</tbody>
        </table>
      </div>
      ${isChips && instiDt ? `<div class="status-note" style="margin:6px 0 0;">法人日期：${escapeHtml(instiDt)}（單位：張）</div>` : ""}`;
  updateRealtimeSlots();
  appendSrcNote(box, { ...(lastWatchSources || {}), quotes: realtimeData?.sources?.quotes });
}

// Remembered stock names for the watchlist, so the list can show names before the server answers.
function loadWatchNames() {
  try { return JSON.parse(localStorage.getItem("twstock_watch_names") || "{}") || {}; } catch { return {}; }
}
function saveWatchNames(items) {
  try {
    const m = loadWatchNames();
    let changed = false;
    (items || []).forEach((r) => {
      if (r && (r.found !== false || r.name_from_backup) && r.name && r.name !== r.code && m[r.code] !== r.name) { m[r.code] = r.name; changed = true; }
    });
    localStorage.setItem("twstock_watch_names", JSON.stringify(m));
    if (changed && cloudWatchOn) scheduleCloudWatchSave();  // store new names in the cloud copy too
  } catch {}
}

async function loadWatchlist(forceRefresh = false) {
  const box = document.getElementById("watchlistBox");
  if (!box) return;  // etf.html 等沒有自選分頁的頁面
  renderWatchGroupTabs();
  const list = getWatchlist();
  if (!list.length) {
    box.innerHTML = `<div class="status-note">尚未加入自選股。可在上方輸入代號，或查詢個股後點「☆ 加入自選」。</div>`;
    return;
  }
  const cacheKey = `watch_meta_v2:${list.join(",")}`;
  let shownStale = false;
  if (!forceRefresh) {
    const cached = readLocalCache(cacheKey);
    if (cached && Array.isArray(cached.data)) {
      renderWatchlistItems(cached.data);
      loadRealtime();
      if (cached.fresh) return;
      shownStale = true;
    }
  }
  if (!shownStale) {
    // Show the list right away (names we already know, else the code); prices and 法人 fill in as they arrive.
    const known = new Map((lastWatchItems || []).filter((r) => r.found !== false).map((r) => [r.code, r]));
    const names = loadWatchNames();
    renderWatchlistItems(list.map((c) => known.get(c)
      || { code: c, name: names[c] || realtimeData?.stocks?.[c]?.name || c, market: "" }));
    loadRealtime();
    shownStale = true;
  }
  try {
    const qs = new URLSearchParams({ codes: list.join(",") });
    if (forceRefresh) qs.set("refresh", "true");
    const res = await fetch(`/api/watchlist?${qs.toString()}`);
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "載入自選股失敗");
    let items = data.items || [];
    if (data.partial) {
      // Exchange data unavailable right now: keep names we already know, and don't cache this.
      const known = new Map((lastWatchItems || []).filter((r) => r.found !== false).map((r) => [r.code, r]));
      items = items.map((r) => (r.found === false && known.get(r.code)) || r);
    } else {
      writeLocalCache(cacheKey, items, Date.now() + 24 * 60 * 60 * 1000);
    }
    saveWatchNames(items);
    lastWatchSources = data.sources || null;
    renderWatchlistItems(items);
    loadRealtime();
  } catch (err) {
    if (!shownStale && !isNavAbortError(err)) {
      box.innerHTML = `<div class="error-msg">${err.message}</div>`;
    }
  }
}

// Event listeners（只在首頁有這些元素；etf.html 等獨立頁面沒有首頁 DOM，整段略過）
if (document.getElementById("btnRealtime")) {
document.getElementById("btnRealtime").addEventListener("click", () => {
  if (currentMainTab === "tabHome") {
    loadRealtime("", true);
    loadGlobal(true);
    loadPulse(true);
  } else if (currentMainTab === "tabFutures") {
    loadFutures(true);
  } else if (currentMainTab === "tabInsti" || currentMainTab === "tabMargin") {
    loadedMainTabs.delete("tabInsti");
    loadedMainTabs.delete("tabMargin");
    loadTabDataIfNeeded(currentMainTab, true);
  } else if (currentMainTab === "tabWatchlist") {
    loadRealtime();
    loadWatchlist(true);
  } else if (currentMainTab === "tabStock") {
    loadRealtime(activeKlineCode);
    const q = document.getElementById("stockInput").value.trim();
    if (q) searchStock(q, true);
  } else if (currentMainTab === "tabActiveEtf") {
    if (typeof etfHubRefresh === "function") etfHubRefresh();  // ETF總覽：依目前子分頁更新
    else loadActiveEtf(currentActiveEtf, true);
  } else if (currentMainTab === "tabHeatmap") {
    if (currentHeatmapSub === "subsector") {
      loadSubsectors(true);
    } else if (currentHeatmapSub === "us") {
      loadUsHeatmap(true);
    } else {
      loadedMainTabs.delete("tabHeatmap");
      loadPulse(true);
    }
  } else if (currentMainTab === "tabPtt") {
    loadPttHot(true);
  } else if (currentMainTab === "tabExdiv") {
    if (currentExdivSub === "conf") {
      loadConferences(true);
    } else if (currentExdivSub === "cal") {
      loadCalendar(true);
    } else {
      loadedMainTabs.delete("tabExdiv");
      loadPulse(true);
    }
  } else if (currentMainTab === "tabAlerts") {
    loadAlerts(true);
  } else if (currentMainTab === "tabScreens") {
    if (currentPickSub === "tech") {
      liveQuoteMem.at = 0;
      loadTechScreens(true);
    } else {
      loadChipScreens(true);
    }
  }
});
document.getElementById("btnAddWatch").addEventListener("click", addWatchFromInput);
document.getElementById("watchInput").addEventListener("keydown", (e) => {
  if (e.key === "Enter") addWatchFromInput();
});
document.getElementById("chkHideWarrants").addEventListener("change", () => renderAlerts());
const syncEtfCheckboxes = (checked) => {
  const a = document.getElementById("chkIncludeEtf");
  const b = document.getElementById("chkIncludeEtfMargin");
  if (a) a.checked = checked;
  if (b) b.checked = checked;
  loadRankings(false);
};
document.getElementById("chkIncludeEtf").addEventListener("change", (e) => syncEtfCheckboxes(e.target.checked));
document.getElementById("chkIncludeEtfMargin").addEventListener("change", (e) => syncEtfCheckboxes(e.target.checked));
document.getElementById("btnSearchStock").addEventListener("click", () => searchStock());
document.getElementById("stockInput").addEventListener("keydown", (e) => {
  if (e.key === "Enter") searchStock();
});
document.querySelectorAll(".chip").forEach((el) => {
  el.addEventListener("click", () => {
    const chipName = el.textContent.replace(el.dataset.code, "").replace(/[（(][^）)]*[）)]/g, "").trim();
    searchStock(el.dataset.code, false, el.dataset.market || "", chipName);
  });
});

document.getElementById("btnQueryDate").addEventListener("click", () => {
  currentQueryDate = document.getElementById("dateInput").value;
  loadedMainTabs.delete("tabInsti");
  loadedMainTabs.delete("tabMargin");
  loadMarket(false);
  loadRankings(false);
  const q = document.getElementById("stockInput").value.trim();
  if (q) searchStock(q, false);
});

document.getElementById("btnLatest").addEventListener("click", () => {
  currentQueryDate = "";
  document.getElementById("dateInput").value = "";
  loadedMainTabs.delete("tabInsti");
  loadedMainTabs.delete("tabMargin");
  loadMarket(false);
  loadRankings(false);
  const q = document.getElementById("stockInput").value.trim();
  if (q) searchStock(q, false);
});
}  // end if (首頁 DOM)
