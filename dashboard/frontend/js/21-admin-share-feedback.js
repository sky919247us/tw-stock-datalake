async function loadAdminUsage(forceRefresh = false) {
  const bar = document.getElementById("adminUsageBar");
  if (!bar) return;
  try {
    const r = await fetch(`/api/usage${forceRefresh ? "?refresh=true" : ""}`);
    if (!r.ok) return;
    const u = await r.json();
    if (!u.available) return;
    bar.style.display = "flex";
    bar.innerHTML = `
      <span>📊 本月雲端用量（${u.month}）：請求 <strong style="color:var(--text);">${fmtNum(u.requests)}</strong> / ${fmtNum(u.requests_free_limit)} 次（<strong style="color:#6ee7b7;">${u.requests_pct}%</strong>）｜外傳流量 <strong style="color:var(--text);">${fmtNum(u.egress_mb, 2)} MB</strong>（預估約 <strong style="color:#fcd34d;">NT$ ${fmtNum(u.est_ntd, 2)}</strong>）</span>
      <button class="btn-expand" onclick="loadAdminUsage(true)">更新用量</button>`;
  } catch {}
}

function toggleSharePanel(forceOpen) {
  const panel = document.getElementById("adminSharePanel");
  if (!panel) return;
  const open = forceOpen !== undefined ? forceOpen : panel.style.display === "none";
  panel.style.display = open ? "block" : "none";
  if (open) loadManagedShares();
}

async function copyShareUrl(url, label) {
  const banner = document.getElementById("shareBanner");
  let copied = false;
  try {
    await navigator.clipboard.writeText(url);
    copied = true;
  } catch {}
  if (banner) {
    banner.style.display = "block";
    banner.innerHTML = `${copied ? `✅ 已複製「${label}」連結` : `🔗「${label}」連結`}：<br><code>${url}</code>`;
  }
}

async function loadManagedShares() {
  const box = document.getElementById("shareListBox");
  if (!box) return;
  try {
    const r = await fetch("/api/shares");
    const d = await r.json();
    if (!r.ok) throw new Error(d.detail || "讀取分享清單失敗");
    const items = d.items || [];
    const adm = d.admin_usage || null;
    const admUsageText = adm && adm.req_count > 0
      ? `流量 ${adm.mb_sent >= 0.1 ? `${fmtNum(adm.mb_sent, 2)} MB` : `${fmtNum(adm.kb_sent, 1)} KB`}（${fmtNum(adm.req_count)} 次）${adm.last_seen_str ? `｜最後開啟 ${adm.last_seen_str}` : ""}`
      : "統計中（重新操作後更新）";
    const adminRowHtml = `
      <div style="display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:8px;padding:8px 10px;border-bottom:1px solid var(--border);background:rgba(56,189,248,0.08);border-radius:8px;margin-bottom:6px;font-size:0.82rem;">
        <div style="display:flex;flex-direction:column;gap:3px;min-width:0;">
          <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
            <strong>👑 管理者（本人）</strong>
            <span class="badge" style="background:rgba(56,189,248,0.2);color:#7dd3fc;">永久有效</span>
          </div>
          <div style="color:#94a3b8;font-size:0.74rem;">📊 ${admUsageText}</div>
        </div>
      </div>`;

    if (!items.length) {
      box.innerHTML = adminRowHtml + `<div class="status-note">尚未建立任何朋友分享連結，在上方輸入備註名稱即可產生。</div>`;
      return;
    }
    const rowHtml = (x) => {
      const badge = x.status === "active"
        ? `<span class="badge" style="background:rgba(16,185,129,0.2);color:#6ee7b7;">有效｜剩 ${x.remain_days} 天</span>`
        : x.status === "disabled"
          ? `<span class="badge" style="background:rgba(239,68,68,0.22);color:#fca5a5;">已停用</span>`
          : `<span class="badge" style="background:rgba(148,163,184,0.2);color:#94a3b8;">已過期</span>`;
      const safeUrl = x.url.replace(/'/g, "");
      const safeLbl = x.label.replace(/'/g, "");
      const usageText = x.req_count > 0
        ? `累計 ${x.mb_sent >= 0.1 ? `${fmtNum(x.mb_sent, 2)} MB` : `${fmtNum(x.kb_sent, 1)} KB`}（${fmtNum(x.req_count)} 次）${x.last_seen_str ? `｜最後開啟 ${x.last_seen_str}` : ""}`
        : "尚未使用";
      const limEff = x.daily_req_limit > 0 ? x.daily_req_limit : 100000;
      const onlineTxt = x.max_users > 0
        ? `👥 在線 ${fmtNum(x.active_users || 0)} / ${fmtNum(x.max_users)} 人`
        : `👥 在線 ${fmtNum(x.active_users || 0)} 人（不限）`;
      const dailyTxt = `⚡ 今日 ${fmtNum(x.today_reqs || 0)} / ${fmtNum(limEff)} 次`;
      return `
        <div style="display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:8px;padding:8px 10px;border-bottom:1px solid var(--border);font-size:0.82rem;">
          <div style="display:flex;flex-direction:column;gap:3px;min-width:0;">
            <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
              <strong>${escapeHtml(x.label)}</strong>
              ${x.personal ? `<span class="badge" style="background:rgba(167,139,250,0.2);color:#c4b5fd;">👤 個人${x.cloud_watch ? "｜☁️ 雲端自選" : ""}</span>` : ""}
              ${badge}
              <span style="color:var(--muted);font-size:0.75rem;">到期：${x.expires_at_str}</span>
            </div>
            <div style="color:#7dd3fc;font-size:0.74rem;">${onlineTxt}｜${dailyTxt}</div>
            <div style="color:#94a3b8;font-size:0.74rem;">📊 ${usageText}</div>
          </div>
          <div style="display:flex;align-items:center;gap:4px;flex-wrap:nowrap;overflow-x:auto;">
            <button class="btn-expand" style="padding:4px 7px;font-size:0.74rem;white-space:nowrap;" onclick="copyShareUrl('${safeUrl}','${safeLbl}')">複製</button>
            <button class="btn-expand" style="padding:4px 7px;font-size:0.74rem;white-space:nowrap;color:#7dd3fc;" onclick="openShareLimitModal('${x.id}','${safeLbl}',${x.max_users || 0},${x.daily_req_limit || 0},${x.active_users || 0},${x.today_reqs || 0})">限流</button>
            <button class="btn-expand" style="padding:4px 7px;font-size:0.74rem;white-space:nowrap;color:#6ee7b7;" onclick="patchShare('${x.id}',{add_days:1})">+1</button>
            <button class="btn-expand" style="padding:4px 7px;font-size:0.74rem;white-space:nowrap;color:#6ee7b7;" onclick="patchShare('${x.id}',{add_days:7})">+7</button>
            <button class="btn-expand" style="padding:4px 7px;font-size:0.74rem;white-space:nowrap;color:#fcd34d;" onclick="patchShare('${x.id}',{add_days:-1})">-1</button>
            <button class="btn-expand" style="padding:4px 7px;font-size:0.74rem;white-space:nowrap;" onclick="patchShare('${x.id}',{disabled:${!x.disabled}})">${x.disabled ? "恢復" : "停用"}</button>
            <button class="btn-expand" style="padding:4px 7px;font-size:0.74rem;white-space:nowrap;color:#c4b5fd;" onclick="patchShare('${x.id}',{personal:${!x.personal}})" title="${x.personal ? "改回群組連結（會關閉雲端自選）" : "改成個人專用連結"}">${x.personal ? "改群組" : "改個人"}</button>
            ${x.personal ? `<button class="btn-expand" style="padding:4px 7px;font-size:0.74rem;white-space:nowrap;color:#7dd3fc;" onclick="patchShare('${x.id}',{cloud_watch:${!x.cloud_watch}})">${x.cloud_watch ? "☁️關" : "☁️開"}</button>` : ""}
            <button class="btn-expand" style="padding:4px 7px;font-size:0.74rem;white-space:nowrap;color:#fca5a5;" onclick="deleteShare('${x.id}','${safeLbl}')">刪</button>
          </div>
        </div>`;
    };
    const groupItems = items.filter((x) => !x.personal);
    const personalItems = items.filter((x) => x.personal);
    const personalOpen = getSharePersonalOpen();
    const personalHtml = personalItems.length ? `
      <div style="margin-top:8px;border:1px solid var(--border);border-radius:8px;">
        <button type="button" onclick="toggleSharePersonalOpen()" style="display:flex;align-items:center;gap:6px;width:100%;padding:8px 10px;background:rgba(167,139,250,0.10);border:0;border-radius:8px;color:var(--text);font-size:0.84rem;cursor:pointer;text-align:left;">
          <span>${personalOpen ? "▼" : "▶"}</span><strong>👤 個人專用連結</strong><span style="color:var(--muted);">（${personalItems.length}）</span>
        </button>
        ${personalOpen ? personalItems.map(rowHtml).join("") : ""}
      </div>` : "";
    box.innerHTML = adminRowHtml
      + (groupItems.length ? groupItems.map(rowHtml).join("") : `<div class="status-note">沒有群組連結。</div>`)
      + personalHtml;
  } catch (e) {
    box.innerHTML = `<div class="error-msg">${e.message}</div>`;
  }
}

const SHARE_PERSONAL_OPEN_KEY = "twstock_share_personal_open";
function getSharePersonalOpen() {
  try { return localStorage.getItem(SHARE_PERSONAL_OPEN_KEY) === "1"; } catch { return false; }
}
function toggleSharePersonalOpen() {
  try { localStorage.setItem(SHARE_PERSONAL_OPEN_KEY, getSharePersonalOpen() ? "0" : "1"); } catch {}
  loadManagedShares();
}
function onNewSharePersonalChange() {
  const on = !!document.getElementById("newSharePersonal")?.checked;
  const cloud = document.getElementById("newShareCloud");
  const lbl = document.getElementById("newShareCloudLbl");
  if (cloud) { cloud.disabled = !on; if (!on) cloud.checked = false; }
  if (lbl) lbl.style.opacity = on ? "1" : "0.45";
}

function calcRecommendedDailyLimit(maxUsers) {
  const n = parseInt(maxUsers, 10) || 0;
  if (n <= 0) return 0;
  return Math.max(1000, Math.round((n * 120) / 500) * 500);
}

function onShareMaxUsersInput() {
  const maxEl = document.getElementById("newShareMaxUsers");
  const limEl = document.getElementById("newShareDailyLimit");
  const hintEl = document.getElementById("shareLimitHint");
  const n = Math.max(0, parseInt(maxEl?.value || "0", 10) || 0);
  if (n > 0) {
    const rec = calcRecommendedDailyLimit(n);
    if (limEl) limEl.value = String(rec);
    if (hintEl) {
      const warn = rec > 65000 ? ` <span style="color:#fbbf24;">｜⚠️ 免費約 6.5 萬次/日</span>` : "";
      hintEl.innerHTML = `💡 依 ${fmtNum(n)} 人推薦 <strong>${fmtNum(rec)}</strong> 次/日（可改）${warn}`;
    }
  } else {
    if (limEl) limEl.value = "";
    if (hintEl) hintEl.textContent = "💡 留空或 0＝不限人數／預設 10 萬次/日；輸入人數自動推薦日上限。";
  }
}

let shareLimitEditId = "";
function openShareLimitModal(id, label, curMax, curDaily, activeUsers, todayReqs) {
  shareLimitEditId = id;
  const titleEl = document.getElementById("shareLimitModalTitle");
  const curEl = document.getElementById("shareLimitModalCur");
  const maxEl = document.getElementById("editShareMaxUsers");
  const dailyEl = document.getElementById("editShareDailyLimit");
  const hintEl = document.getElementById("editShareLimitHint");
  if (titleEl) titleEl.textContent = `⚙️ ${label}｜限流設定`;
  const effLim = curDaily > 0 ? curDaily : 100000;
  if (curEl) curEl.textContent = `目前在線 ${fmtNum(activeUsers)} 人｜今日已用 ${fmtNum(todayReqs)} / ${fmtNum(effLim)} 次`;
  if (maxEl) maxEl.value = String(curMax || 0);
  if (dailyEl) dailyEl.value = String(curDaily || 0);
  if (hintEl) {
    const rec = calcRecommendedDailyLimit(curMax);
    hintEl.textContent = rec > 0 ? `依 ${fmtNum(curMax)} 人推薦每日上限 ${fmtNum(rec)} 次；額度滿時可直接按上方「+1萬/+5萬」或「歸零今日已用」。` : "額度滿時可直接按上方「+1萬/+5萬」或「歸零今日已用」立刻解鎖。";
  }
  const m = document.getElementById("shareLimitModal");
  if (m) m.classList.add("open");
}
function closeShareLimitModal() {
  const m = document.getElementById("shareLimitModal");
  if (m) m.classList.remove("open");
}
function onEditShareMaxInput() {
  const maxEl = document.getElementById("editShareMaxUsers");
  const dailyEl = document.getElementById("editShareDailyLimit");
  const hintEl = document.getElementById("editShareLimitHint");
  const n = Math.max(0, parseInt(maxEl?.value || "0", 10) || 0);
  if (n > 0) {
    const rec = calcRecommendedDailyLimit(n);
    if (dailyEl) dailyEl.value = String(rec);
    if (hintEl) hintEl.textContent = `依 ${fmtNum(n)} 人自動推薦每日上限 ${fmtNum(rec)} 次（可自行加減）。`;
  } else {
    if (hintEl) hintEl.textContent = "0＝不限同時人數／預設 10 萬次/日。";
  }
}
function bumpEditShareDaily(delta) {
  const dailyEl = document.getElementById("editShareDailyLimit");
  if (!dailyEl) return;
  const cur = Math.max(0, parseInt(dailyEl.value || "0", 10) || 0);
  const base = cur > 0 ? cur : 100000;
  dailyEl.value = String(Math.min(5000000, base + delta));
}
async function resetShareTodayHits() {
  if (!shareLimitEditId) return;
  await patchShare(shareLimitEditId, { reset_today: true });
  closeShareLimitModal();
}
async function saveShareLimitModal() {
  if (!shareLimitEditId) return;
  const max_users = Math.max(0, parseInt(document.getElementById("editShareMaxUsers")?.value || "0", 10) || 0);
  const daily_req_limit = Math.max(0, parseInt(document.getElementById("editShareDailyLimit")?.value || "0", 10) || 0);
  await patchShare(shareLimitEditId, { max_users, daily_req_limit });
  closeShareLimitModal();
}

let currentAdminPanelTab = "shares";
function switchAdminPanelTab(tab) {
  currentAdminPanelTab = ["shares", "feedback", "stats"].includes(tab) ? tab : "shares";
  document.querySelectorAll("#adminPanelTabs .tab").forEach((b) => {
    b.classList.toggle("active", b.dataset.atab === currentAdminPanelTab);
  });
  const panes = {
    shares: document.getElementById("adminPaneShares"),
    feedback: document.getElementById("adminPaneFeedback"),
    stats: document.getElementById("adminPaneStats"),
  };
  Object.entries(panes).forEach(([k, el]) => {
    if (el) el.style.display = currentAdminPanelTab === k ? "block" : "none";
  });
  if (currentAdminPanelTab === "shares") loadManagedShares();
  else if (currentAdminPanelTab === "feedback") loadAdminFeedback();
  else if (currentAdminPanelTab === "stats") loadAdminTabStats();
}

async function loadAdminFeedback() {
  const box = document.getElementById("adminFeedbackBox");
  const badge = document.getElementById("adminFbBadge");
  try {
    const r = await fetch("/api/feedback");
    const d = await r.json();
    if (!r.ok) throw new Error(d.detail || "讀取回報失敗");
    const items = d.items || [];
    const unresolved = d.unresolved || 0;
    if (badge) {
      badge.innerHTML = unresolved > 0
        ? ` <span style="display:inline-block;padding:0 5px;border-radius:999px;background:#dc2626;color:#fff;font-size:0.68rem;line-height:1.4;margin-left:3px;">${unresolved}</span>`
        : "";
    }
    if (!box) return;
    if (!items.length) {
      box.innerHTML = `<div class="status-note">目前還沒有任何測試回報或許願。</div>`;
      return;
    }
    box.innerHTML = items.map((x) => {
      const catCol = x.category === "版面跑版" ? "#f59e0b" : x.category === "資料異常" ? "#ef4444" : x.category === "功能許願" ? "#38bdf8" : "#94a3b8";
      return `
        <div style="padding:8px 10px;border-bottom:1px solid var(--border);font-size:0.82rem;opacity:${x.resolved ? "0.55" : "1"};">
          <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;margin-bottom:4px;">
            <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
              <span class="badge" style="background:rgba(15,23,42,0.7);border:1px solid ${catCol};color:${catCol};">${escapeHtml(x.category)}</span>
              <span style="font-size:0.74rem;color:var(--muted);">${escapeHtml(x.created_at_str)}｜${escapeHtml(x.tab || "-")}｜${escapeHtml(x.device || "-")}｜${escapeHtml(x.source || "")}</span>
            </div>
            <div style="display:flex;gap:5px;">
              <button class="btn-expand" style="color:${x.resolved ? "#94a3b8" : "#6ee7b7"};" onclick="toggleFeedbackResolved('${x.id}',${!x.resolved})">${x.resolved ? "重開" : "已處理"}</button>
              <button class="btn-expand" style="color:#fca5a5;" onclick="deleteFeedbackItem('${x.id}')">刪除</button>
            </div>
          </div>
          <div style="white-space:pre-wrap;word-break:break-word;line-height:1.45;color:var(--text);">${escapeHtml(x.message)}</div>
        </div>`;
    }).join("");
  } catch (e) {
    if (box) box.innerHTML = `<div class="error-msg">${escapeHtml(e.message)}</div>`;
  }
}

async function toggleFeedbackResolved(id, resolved) {
  try {
    const r = await fetch(`/api/feedback/${encodeURIComponent(id)}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ resolved }),
    });
    if (!r.ok) throw new Error("更新失敗");
    loadAdminFeedback();
  } catch (e) { showError(e.message); }
}

async function deleteFeedbackItem(id) {
  if (!confirm("確定刪除這則回報？")) return;
  try {
    const r = await fetch(`/api/feedback/${encodeURIComponent(id)}`, { method: "DELETE" });
    if (!r.ok) throw new Error("刪除失敗");
    loadAdminFeedback();
  } catch (e) { showError(e.message); }
}

async function loadAdminTabStats() {
  const box = document.getElementById("adminStatsBox");
  if (!box) return;
  try {
    const r = await fetch("/api/tab-stats");
    const d = await r.json();
    if (!r.ok) throw new Error(d.detail || "讀取統計失敗");
    const items = d.items || [];
    const maxTotal = Math.max(1, ...items.map((x) => x.total || 0));
    box.innerHTML = items.map((x) => {
      const pct = Math.round(((x.total || 0) / maxTotal) * 100);
      return `
        <div style="display:grid;grid-template-columns:110px 1fr 92px;align-items:center;gap:8px;padding:5px 2px;font-size:0.78rem;border-bottom:1px solid rgba(148,163,184,0.1);">
          <span style="white-space:nowrap;overflow:hidden;text-overflow:ellipsis;color:var(--text);font-weight:600;">${escapeHtml(x.label)}</span>
          <div style="height:8px;background:rgba(148,163,184,0.14);border-radius:999px;overflow:hidden;">
            <div style="height:100%;width:${pct}%;background:linear-gradient(90deg,#38bdf8,#818cf8);border-radius:999px;"></div>
          </div>
          <span style="text-align:right;font-family:ui-monospace,Consolas,monospace;color:var(--muted);font-size:0.73rem;">今 ${fmtNum(x.today)} / 累 ${fmtNum(x.total)}</span>
        </div>`;
    }).join("");
  } catch (e) {
    box.innerHTML = `<div class="error-msg">${escapeHtml(e.message)}</div>`;
  }
}

let fbSelectedCat = "版面跑版";
function selectFbCat(cat) {
  fbSelectedCat = cat;
  document.querySelectorAll("#fbCatGrid button").forEach((b) => {
    b.classList.toggle("active", b.dataset.fbcat === cat);
  });
}
function openFeedbackModal() {
  const m = document.getElementById("feedbackModal");
  const msg = document.getElementById("fbStatusMsg");
  if (msg) msg.textContent = "";
  if (m) m.classList.add("open");
}
function closeFeedbackModal() {
  const m = document.getElementById("feedbackModal");
  if (m) m.classList.remove("open");
}
async function submitFeedbackForm() {
  const input = document.getElementById("fbMessageInput");
  const msgEl = document.getElementById("fbStatusMsg");
  const btn = document.getElementById("btnSubmitFb");
  const text = (input?.value || "").trim();
  if (text.length < 2) {
    if (msgEl) msgEl.innerHTML = `<span style="color:#fca5a5;">請輸入至少 2 個字的內容。</span>`;
    return;
  }
  const ua = navigator.userAgent || "";
  const dev = /iPhone/i.test(ua) ? "iPhone" : /iPad/i.test(ua) ? "iPad" : /Android/i.test(ua) ? "Android" : "桌面瀏覽器";
  const tabKey = currentMainTab === "tabScreens" ? `pick_${currentPickSub || "chip"}` : (currentMainTab || "tabHome");
  if (btn) btn.disabled = true;
  try {
    const r = await fetch("/api/feedback", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ category: fbSelectedCat, message: text, tab: tabKey, device: `${dev} (${window.innerWidth}px)` }),
    });
    const d = await r.json();
    if (!r.ok) throw new Error(d.detail || "送出失敗");
    if (input) input.value = "";
    if (msgEl) msgEl.innerHTML = `<span style="color:#6ee7b7;">✅ 已收到你的回報，感謝協助測試！</span>`;
    setTimeout(() => closeFeedbackModal(), 1100);
  } catch (e) {
    if (msgEl) msgEl.innerHTML = `<span style="color:#fca5a5;">${escapeHtml(e.message)}</span>`;
  } finally {
    if (btn) btn.disabled = false;
  }
}

function trackTabHit(tabKey) {
  try {
    fetch("/api/track-tab", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ tab: tabKey }),
      keepalive: true,
    }).catch(() => {});
  } catch {}
}

async function patchShare(id, payload) {
  try {
    const r = await fetch(`/api/shares/${encodeURIComponent(id)}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const d = await r.json();
    if (!r.ok) throw new Error(d.detail || "更新失敗");
    loadManagedShares();
  } catch (e) {
    showError(e.message);
  }
}

async function deleteShare(id, label) {
  if (!confirm(`確定要刪除「${label}」的分享連結嗎？刪除後對方將無法開啟。`)) return;
  try {
    const r = await fetch(`/api/shares/${encodeURIComponent(id)}`, { method: "DELETE" });
    if (!r.ok) throw new Error("刪除失敗");
    loadManagedShares();
  } catch (e) {
    showError(e.message);
  }
}

// ===== Admin-only data-source lines (debug aid): which source each part is using right now =====
var isAdminUser = false;
const SRC_LABELS = {
  TWSE_insti: "上市法人", TPEX_insti: "上櫃法人", TWSE_margin: "上市融資", TPEX_margin: "上櫃融資",
  TWSE_prices: "上市收盤", TPEX_prices: "上櫃收盤", TWSE_day_trading: "上市當沖", TPEX_day_trading: "上櫃當沖",
  names: "股名", history: "歷史", computed_at: "計算時間", quotes: "即時報價", sectors: "類股",
  taiex: "加權", breadth: "漲跌家數", kline: "K線", today: "今日K棒",
};
function srcHtml(sources) {
  if (!isAdminUser || !sources) return "";
  const parts = Object.entries(sources).filter(([, v]) => v).map(([k, v]) => `${SRC_LABELS[k] || k}：${escapeHtml(String(v))}`);
  if (!parts.length) return "";
  return `<div class="status-note" data-src-debug style="margin:6px 0 0;font-size:0.7rem;color:#a78bfa;">🛠 來源（管理員）｜${parts.join("｜")}</div>`;
}
function appendSrcNote(container, sources) {
  if (!container) return;
  container.querySelectorAll(":scope > [data-src-debug]").forEach((e) => e.remove());
  const html = srcHtml(sources);
  if (html) container.insertAdjacentHTML("beforeend", html);
}

async function adminLoginFromHash() {
  // 網址加 #login 登入管理員、#logout 登出（密碼存在 Cloud Run 環境變數 ADMIN_PASSWORD）
  const h = location.hash;
  if (h !== "#login" && h !== "#logout") return;
  history.replaceState(null, "", location.pathname + location.search);
  if (h === "#logout") {
    await fetch("/api/logout", { method: "POST" }).catch(() => {});
    location.reload();
    return;
  }
  const pw = prompt("管理員密碼");
  if (!pw) return;
  const r = await fetch("/api/login", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ password: pw }) });
  if (r.ok) { location.reload(); return; }
  const d = await r.json().catch(() => ({}));
  alert(d.detail || "登入失敗");
}
window.addEventListener("hashchange", adminLoginFromHash);

async function initAuthUI() {
  await adminLoginFromHash();
  try {
    const res = await fetch("/api/me");
    if (!res.ok) return;
    const me = await res.json();
    if (me.cloud_watch) initCloudWatchlist();
    if (me.role === "admin") {
      isAdminUser = true;
      loadAdminUsage();
      // Admin-only Home tab auto-refresh (weekdays & visible tab only)
      (() => {
        const isTwMarketOrNight = () => {
          const tw = getTwNow();
          const wd = tw.getDay(); // 0=Sun, 6=Sat
          const hm = tw.getHours() * 100 + tw.getMinutes();
          if ((wd === 6 && hm >= 505) || wd === 0 || (wd === 1 && hm < 840)) return false;
          return (hm >= 845 && hm <= 1346) || hm >= 1500 || hm <= 505;
        };
        const isWeekendOff = () => {
          const tw = getTwNow();
          const wd = tw.getDay();
          const hm = tw.getHours() * 100 + tw.getMinutes();
          return (wd === 6 && hm >= 600) || wd === 0 || (wd === 1 && hm < 800);
        };
        setInterval(() => {
          if (currentMainTab === "tabHome" && document.visibilityState === "visible" && isTwMarketOrNight()) {
            loadRealtime("", false);
          }
        }, 10000);
        setInterval(() => {
          if (currentMainTab === "tabHome" && document.visibilityState === "visible" && !isWeekendOff()) {
            loadGlobal(false);
          }
        }, 120000);
      })();
      const wrap = document.getElementById("adminShareControls");
      wrap.style.display = "inline-flex";
      document.getElementById("btnToggleSharePanel").addEventListener("click", () => toggleSharePanel());
      const btnCreate = document.getElementById("btnCreateShare");
      btnCreate.addEventListener("click", async () => {
        btnCreate.disabled = true;
        try {
          const label = document.getElementById("newShareLabel").value.trim() || "朋友連結";
          const days = parseInt(document.getElementById("newShareDays").value, 10) || 7;
          const max_users = Math.max(0, parseInt(document.getElementById("newShareMaxUsers")?.value || "0", 10) || 0);
          const daily_req_limit = Math.max(0, parseInt(document.getElementById("newShareDailyLimit")?.value || "0", 10) || 0);
          const r = await fetch("/api/shares", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              label, days, max_users, daily_req_limit,
              personal: !!document.getElementById("newSharePersonal")?.checked,
              cloud_watch: !!document.getElementById("newShareCloud")?.checked,
            }),
          });
          const d = await r.json();
          if (!r.ok) throw new Error(d.detail || "產生連結失敗");
          document.getElementById("newShareLabel").value = "";
          if (document.getElementById("newShareMaxUsers")) document.getElementById("newShareMaxUsers").value = "";
          if (document.getElementById("newShareDailyLimit")) document.getElementById("newShareDailyLimit").value = "";
          if (document.getElementById("newSharePersonal")) document.getElementById("newSharePersonal").checked = false;
          onNewSharePersonalChange();
          onShareMaxUsersInput();
          await copyShareUrl(d.url, d.label);
          loadManagedShares();
        } catch (e) {
          showError(e.message);
        } finally {
          btnCreate.disabled = false;
        }
      });
    }
  } catch {}
}

// Section collapse/expand state (saved per browser in localStorage)
const SEC_STATE_KEY = "twstock_sections_v1";
