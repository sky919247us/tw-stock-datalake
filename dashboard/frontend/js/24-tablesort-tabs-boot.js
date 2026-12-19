function resetAllSorts() {
  const had = Object.keys(tableSortState).length || liveRadarSort.key
    || Object.values(rankSortByKey).some((v) => v !== "foreign");
  tableSortState = {};
  liveRadarSort = { key: "", dir: -1 };
  Object.keys(rankSortByKey).forEach((k) => { if (k === "twse" || k === "tpex") delete rankSortByKey[k]; else rankSortByKey[k] = "foreign"; });
  if (!had) return;
  Object.values(TABLE_SORT_RERENDER).forEach((fn) => { try { fn(); } catch {} });
  try { if (liveRadarData) renderLiveRadar(); } catch {}
}
const TABLE_SORT_RERENDER = {
  tech: () => renderTechScreens(),
  combo: () => renderComboScreens(),
  chip: () => renderChipScreens(),
  margin: () => { Object.values(rankDataByMarket).forEach((d) => d && renderRankings(d)); },
  etfdiff: () => lastActiveEtfData && renderActiveEtf(lastActiveEtfData),
  etfhold: () => lastActiveEtfData && renderActiveEtf(lastActiveEtfData),
  stketf: () => lastStockEtfHoldingsData && renderStockEtfHoldings(lastStockEtfHoldingsData),
};
function setTableSort(id, key) {
  const cur = tableSortState[id] || { key: "", dir: -1 };
  // big -> small only; the first column (股票) is the default order
  if ((cur.key || "") === (key || "")) return;
  const next = key ? { key, dir: -1 } : null;
  if (next) tableSortState[id] = next; else delete tableSortState[id];
  (TABLE_SORT_RERENDER[id] || (() => {}))();
}
function tableSort(id, arr, getters) {
  const st = tableSortState[id];
  if (!st || !getters[st.key]) return arr;
  const g = getters[st.key];
  return arr.slice().sort((a, b) => {
    const va = g(a), vb = g(b);
    const na = va == null || isNaN(Number(va)), nb = vb == null || isNaN(Number(vb));
    if (na || nb) return na === nb ? 0 : na ? 1 : -1;
    return Number(vb) - Number(va);  // always big -> small
  });
}
function tableSortHead(id, key, label, isDefault = false) {
  const st = tableSortState[id];
  const on = st ? st.key === key : isDefault;
  if (isDefault) key = "";  // the default column restores the original order
  return `<span role="button" tabindex="0" class="sort-chip${on ? " active" : ""}" onclick="event.stopPropagation();setTableSort('${id}','${key}')" onkeydown="if(event.key==='Enter')setTableSort('${id}','${key}')" title="依${label}排序">${label}</span>`;
}
function tableSortNote(id) {
  return "";  // the first column (股票) header now returns to the default order
}

async function loadLiveRadar(forceRefresh = false) {
  const box = document.getElementById("liveRadarBox");
  if (box && !liveRadarData) box.innerHTML = `<div class="card"><div class="loading">掃描全市場即時行情中...</div></div>`;
  try {
    const res = await fetch(`/api/intraday-radar${forceRefresh ? "?refresh=1" : ""}`);
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "載入盤中雷達失敗");
    liveRadarData = data;
    renderLiveRadar();
  } catch (err) {
    if (isNavAbortError(err)) return;
    if (box && !liveRadarData) box.innerHTML = `<div class="card"><div class="error-msg">${escapeHtml(err.message)}</div></div>`;
  }
}

function loadTabDataIfNeeded(tabId, force = false) {
  if (!force && loadedMainTabs.has(tabId)) return;
  loadedMainTabs.add(tabId);
  if (tabId === "tabHome") {
    loadRealtime();
    loadGlobal(force);
    loadPulse(force);
    loadedMainTabs.add("tabExdiv");
  } else if (tabId === "tabFutures") {
    loadFutures(force);
  } else if (tabId === "tabInsti" || tabId === "tabMargin") {
    loadedMainTabs.add("tabInsti");
    loadedMainTabs.add("tabMargin");
    loadMarket(force);
    loadRankings(force);
  } else if (tabId === "tabWatchlist") {
    loadWatchlist(force);
    loadRealtime();
  } else if (tabId === "tabStock") {
    loadRealtime(activeKlineCode);
  } else if (tabId === "tabActiveEtf") {
    // 📊 ETF總覽（27 號檔）：載入 universe 並依子分頁載入（主動式持股進出才呼叫 loadActiveEtf）
    if (typeof etfHubLoad === "function") etfHubLoad(force);
    else loadActiveEtf(currentActiveEtf, force);
  } else if (tabId === "tabHeatmap") {
    loadPulse(force);
    if (currentHeatmapSub === "subsector") loadSubsectors(force);
    else if (currentHeatmapSub === "us") loadUsHeatmap(force);
  } else if (tabId === "tabPtt") {
    loadPttHot(force);
  } else if (tabId === "tabExdiv") {
    loadPulse(force);
    if (currentExdivSub === "cal") loadCalendar(force);
  } else if (tabId === "tabAlerts") {
    loadAlerts(force);
  } else if (tabId === "tabEtfReview") {
    loadEtfRadar(force);
  } else if (tabId === "tabMacro") {
    loadMacro(force);
  } else if (tabId === "tabScreens") {
    if (currentPickSub === "tech") loadTechScreens(force);
    else if (currentPickSub === "combo") loadComboScreens(force);
    else if (currentPickSub === "live") loadLiveRadar(force);
    else loadChipScreens(force);
  }
}

let currentPickSub = "chip";
function switchPickSub(sub) {
  currentPickSub = ["chip", "tech", "combo", "live"].includes(sub) ? sub : "chip";
  document.querySelectorAll("#pickModeTabs .tab").forEach((b) => {
    b.classList.toggle("active", b.dataset.pick === currentPickSub);
  });
  const panes = {
    chip: document.getElementById("pickPaneChip"),
    tech: document.getElementById("pickPaneTech"),
    combo: document.getElementById("pickPaneCombo"),
    live: document.getElementById("pickPaneLive"),
  };
  Object.entries(panes).forEach(([k, el]) => {
    if (el) el.style.display = currentPickSub === k ? "block" : "none";
  });
  if (currentPickSub === "tech") loadTechScreens(false);
  else if (currentPickSub === "combo") loadComboScreens(false);
  else if (currentPickSub === "live") loadLiveRadar(false);
  else loadChipScreens(false);
  trackTabHit(`pick_${currentPickSub}`);
}

function switchMainTab(tabId, scrollTop = true, preserveBack = false) {
  if (tabId === "tabTech") {
    tabId = "tabScreens";
    currentPickSub = "tech";
  }
  if (!VALID_MAIN_TABS.has(tabId)) tabId = "tabHome";
  const prevMainTab = currentMainTab;
  currentMainTab = tabId;
  if (prevMainTab !== tabId) { trackTabHit(tabId); try { resetAllSorts(); } catch {} }
  if (!preserveBack) {
    stockReturnContext = { tabId: "", scrollY: 0, code: "" };
    renderStockBackControls();
  }
  document.querySelectorAll("#mainNavTabs .main-nav-btn").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.tab === tabId);
  });
  const navEl = document.getElementById("mainNavTabs");
  if (navEl) navEl.classList.remove("nav-hidden");
  document.querySelectorAll(".tab-pane").forEach((pane) => {
    pane.classList.toggle("active", pane.id === tabId);
  });
  const dateBar = document.getElementById("chipsDateBar");
  if (dateBar) {
    if (tabId === "tabInsti") {
      const slot = document.getElementById("instiDateBarSlot");
      if (slot && dateBar.parentElement !== slot) slot.appendChild(dateBar);
      dateBar.style.display = "flex";
    } else if (tabId === "tabMargin") {
      const slot = document.getElementById("marginDateBarSlot");
      if (slot && dateBar.parentElement !== slot) slot.appendChild(dateBar);
      dateBar.style.display = "flex";
    } else {
      dateBar.style.display = "none";
    }
  }
  try { localStorage.setItem(MAIN_TAB_KEY, tabId); } catch {}
  if (tabId === "tabFutures") loadedMainTabs.delete("tabFutures");
  if (!checkTabExpiry(tabId)) loadTabDataIfNeeded(tabId, false);
  if (tabId === "tabStock" && prevMainTab !== "tabStock") {
    // Don't greet the user with an old failed search's error: clear it back to the empty page.
    const sb = document.getElementById("stockResult");
    if (sb && sb.querySelector("[data-stock-error]")) {
      sb.innerHTML = "";
      const si = document.getElementById("stockInput");
      if (si) si.value = "";
      const chips = document.getElementById("stockSampleChips");
      if (chips) chips.style.display = "";
    }
  }
  if (tabId === "tabExdiv" && currentExdivSub === "cal") loadCalendar(false);  // browser cache keeps this cheap
  if (tabId === "tabStock" && activeKlineChart) {
    const container = document.getElementById("klineChart");
    if (container && container.clientWidth > 0) {
      requestAnimationFrame(() => {
        if (activeKlineChart && container.clientWidth > 0) {
          activeKlineChart.applyOptions({ width: container.clientWidth });
        }
      });
    }
  }
  if (scrollTop) {
    const nav = document.getElementById("mainNavTabs");
    if (nav) {
      const topY = Math.max(0, nav.getBoundingClientRect().top + window.scrollY - 6);
      if (window.scrollY > topY) window.scrollTo({ top: topY, behavior: "smooth" });
    }
  }
}

// Initial load: restore last active tab and lazy-load only that tab first!
initAuthUI();
let initialTab = "tabHome";
try {
  const saved = localStorage.getItem(MAIN_TAB_KEY);
  if (saved && VALID_MAIN_TABS.has(saved)) initialTab = saved;
} catch {}
// Mobile auto-hide sticky nav on scroll down, reveal on scroll up
(() => {
  let lastY = window.scrollY || 0;
  let ticking = false;
  const updateNav = () => {
    ticking = false;
    const nav = document.getElementById("mainNavTabs");
    if (!nav) return;
    const y = Math.max(0, window.scrollY || 0);
    const sp = document.getElementById("sharePanel");
    const shareVisible = sp && sp.style.display !== "none" && sp.getBoundingClientRect().bottom > 4;
    if (window.innerWidth > 900 || y <= 24 || shareVisible) {
      nav.classList.remove("nav-hidden");
      lastY = y;
      return;
    }
    const isHidden = nav.classList.contains("nav-hidden");
    if (!isHidden && nav.getBoundingClientRect().top > 4) {
      lastY = y;
      return;
    }
    const nearBottom = y + window.innerHeight >= document.documentElement.scrollHeight - 24;
    const delta = y - lastY;
    if (delta > 12 && y > 80 && !nearBottom) {
      nav.classList.add("nav-hidden");
      lastY = y;
    } else if (delta < -10 && !nearBottom) {
      nav.classList.remove("nav-hidden");
      lastY = y;
    }
  };
  window.addEventListener("scroll", () => {
    if (!ticking) {
      ticking = true;
      requestAnimationFrame(updateNav);
    }
  }, { passive: true });
})();
switchMainTab(initialTab, false);
// iOS Safari / PWA wakeup repaint guard (prevents blank white compositor after returning from external links like PTT)
(() => {
  let hiddenAt = 0;
  const wakeRepaint = () => {
    if (!document.body || document.body.children.length === 0) {
      location.reload();
      return;
    }
    requestAnimationFrame(() => {
      const y = window.scrollY;
      document.documentElement.style.opacity = "0.999";
      void document.documentElement.offsetHeight;
      document.documentElement.style.opacity = "";
      window.scrollTo(window.scrollX, y);
    });
  };
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "hidden") {
      hiddenAt = Date.now();
    } else if (document.visibilityState === "visible" && hiddenAt && (Date.now() - hiddenAt) > 3000) {
      hiddenAt = 0;
      wakeRepaint();
    }
  });
  window.addEventListener("pageshow", (e) => {
    if (e.persisted) wakeRepaint();
  });
})();
// Mobile (iOS & Android) first-visit "Add to Home Screen" centered modal guide
(() => {
  try {
    const ua = navigator.userAgent || "";
    const isIos = /iPhone|iPad|iPod/i.test(ua) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
    const isAndroid = /Android/i.test(ua);
    const isStandalone = !!window.navigator.standalone || (window.matchMedia && window.matchMedia("(display-mode: standalone)").matches);
    if ((!isIos && !isAndroid) || isStandalone) return;
    const key = "tw_mobile_a2hs_dismissed_v2";
    if (localStorage.getItem(key) === "1") return;

    let deferredPrompt = null;
    const shareIco = `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#38bdf8" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" style="vertical-align:-3px;margin:0 3px;" aria-hidden="true"><path d="M12 3v12"/><path d="M8 7l4-4 4 4"/><path d="M5 12v7a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-7"/></svg>`;
    const step1 = isIos
      ? (/CriOS/i.test(ua)
          ? `點右上角網址列的 <strong>「分享」</strong> 圖示 ${shareIco}`
          : `點右下角 <strong>「•••」</strong> → <strong>「分享」</strong> ${shareIco}（舊版直接點下方分享）`)
      : `點右上角選單 <strong>「⋮」</strong>`;
    const step2 = isIos
      ? `往下滑選擇 <strong>「加入主畫面」</strong> → 點右上角「新增」`
      : `選擇 <strong>「加到主畫面」</strong>（或安裝應用程式）`;

    const overlay = document.createElement("div");
    overlay.id = "mobileA2hsBanner";
    overlay.style.cssText = "position:fixed;inset:0;z-index:200;background:rgba(2,6,23,0.76);backdrop-filter:blur(4px);-webkit-backdrop-filter:blur(4px);display:flex;align-items:center;justify-content:center;padding:18px;";
    overlay.innerHTML = `
      <div style="width:100%;max-width:360px;background:linear-gradient(160deg,#1e293b 0%,#0f172a 100%);border:1.5px solid #38bdf8;border-radius:16px;padding:18px 18px 16px;box-shadow:0 0 0 4px rgba(56,189,248,0.16),0 18px 42px rgba(0,0,0,0.7);color:#f8fafc;">
        <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;margin-bottom:10px;">
          <div style="font-weight:800;font-size:1.05rem;color:#7dd3fc;">📱 加到手機桌面變 App！</div>
          <button type="button" id="btnCloseMobileA2hs" style="background:rgba(148,163,184,0.16);border:none;color:#cbd5e1;font-size:0.95rem;line-height:1;padding:5px 8px;border-radius:8px;cursor:pointer;" aria-label="關閉">✕</button>
        </div>
        <div style="font-size:0.84rem;color:#cbd5e1;margin-bottom:12px;">加入主畫面後，可像一般 App 一樣<strong style="color:#fde68a;">全螢幕一鍵開啟</strong>看盤：</div>
        <div style="display:flex;flex-direction:column;gap:8px;background:rgba(15,23,42,0.75);border:1px solid rgba(148,163,184,0.22);border-radius:11px;padding:11px 12px;font-size:0.86rem;line-height:1.5;">
          <div style="display:flex;align-items:flex-start;gap:8px;">
            <span style="flex-shrink:0;width:20px;height:20px;border-radius:999px;background:#38bdf8;color:#0f172a;font-weight:800;font-size:0.76rem;display:inline-flex;align-items:center;justify-content:center;margin-top:2px;">1</span>
            <div>${step1}</div>
          </div>
          <div style="display:flex;align-items:flex-start;gap:8px;">
            <span style="flex-shrink:0;width:20px;height:20px;border-radius:999px;background:#38bdf8;color:#0f172a;font-weight:800;font-size:0.76rem;display:inline-flex;align-items:center;justify-content:center;margin-top:2px;">2</span>
            <div>${step2}</div>
          </div>
        </div>
        <div style="margin-top:10px;font-size:0.75rem;color:#94a3b8;line-height:1.45;">🔒 僅在桌面建立網頁捷徑，不會下載程式或要求任何手機權限，隨時可長按刪除。</div>
        <div style="display:flex;gap:8px;margin-top:12px;">
          <button type="button" id="btnInstallAndroidA2hs" style="display:none;flex:1;padding:9px 12px;font-size:0.88rem;border-radius:10px;background:#10b981;color:#052e16;font-weight:800;border:none;cursor:pointer;">一鍵加入桌面</button>
          <button type="button" id="btnDismissMobileA2hs" style="flex:1;padding:9px 12px;font-size:0.88rem;border-radius:10px;background:#38bdf8;color:#0f172a;font-weight:800;border:none;cursor:pointer;">我知道了</button>
        </div>
      </div>`;
    const dismiss = () => {
      try { localStorage.setItem(key, "1"); } catch {}
      overlay.remove();
    };
    document.body.appendChild(overlay);
    overlay.addEventListener("click", (e) => { if (e.target === overlay) dismiss(); });
    overlay.querySelector("#btnCloseMobileA2hs")?.addEventListener("click", dismiss);
    overlay.querySelector("#btnDismissMobileA2hs")?.addEventListener("click", dismiss);

    if (isAndroid) {
      const installBtn = overlay.querySelector("#btnInstallAndroidA2hs");
      window.addEventListener("beforeinstallprompt", (e) => {
        e.preventDefault();
        deferredPrompt = e;
        if (installBtn) installBtn.style.display = "inline-block";
      });
      installBtn?.addEventListener("click", async () => {
        if (!deferredPrompt) return;
        deferredPrompt.prompt();
        try { await deferredPrompt.userChoice; } catch {}
        deferredPrompt = null;
        dismiss();
      });
    }
  } catch {}
})();

// Site-wide date style: show dates with slashes (2026/11/28) instead of dashes (2026-11-28).
// Rewrites visible text only (not inputs, scripts or attributes), including content rendered later.
(() => {
  const RE = /\b(20\d{2})-(\d{2})-(\d{2})\b/g;
  const SKIP = new Set(["SCRIPT", "STYLE", "TEXTAREA", "INPUT", "CODE", "PRE"]);
  const fix = (root) => {
    if (!root) return;
    if (root.nodeType === 3) {
      if (RE.test(root.nodeValue)) { RE.lastIndex = 0; root.nodeValue = root.nodeValue.replace(RE, "$1/$2/$3"); }
      RE.lastIndex = 0;
      return;
    }
    if (root.nodeType !== 1 || SKIP.has(root.tagName) || root.isContentEditable) return;
    const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    let n;
    while ((n = w.nextNode())) {
      if (n.parentElement && SKIP.has(n.parentElement.tagName)) continue;
      RE.lastIndex = 0;
      if (RE.test(n.nodeValue)) { RE.lastIndex = 0; n.nodeValue = n.nodeValue.replace(RE, "$1/$2/$3"); }
    }
  };
  try {
    fix(document.body);
    new MutationObserver((muts) => {
      for (const m of muts) {
        if (m.type === "characterData") fix(m.target);
        else m.addedNodes.forEach(fix);
      }
    }).observe(document.body, { childList: true, subtree: true, characterData: true });
  } catch {}
})();
