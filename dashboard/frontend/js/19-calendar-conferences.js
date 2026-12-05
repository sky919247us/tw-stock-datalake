function setConfFilterWeek(wk) {
  confFilterWeek = wk;
  if (conferencesData) renderConferences(conferencesData);
}

function setConfFilterCat(cat) {
  confFilterCat = cat;
  if (conferencesData) renderConferences(conferencesData);
}

let confFilterQueryTimer = null;
function setConfFilterQuery(val, ev) {
  if (ev && ev.isComposing) return;
  confFilterQuery = String(val || "").trim();
  clearTimeout(confFilterQueryTimer);
  confFilterQueryTimer = setTimeout(() => {
    if (conferencesData) renderConferences(conferencesData, true);
  }, 150);
}

function switchExdivSubTab(sub) {
  currentExdivSub = sub;
  document.querySelectorAll("#exdivSubTabs .sub-card-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.sub === sub);
  });
  const exBox = document.getElementById("exdivContainer");
  const cfBox = document.getElementById("confContainer");
  const calBox = document.getElementById("calContainer");
  if (exBox) exBox.style.display = sub === "exdiv" ? "block" : "none";
  if (cfBox) cfBox.style.display = sub === "conf" ? "block" : "none";
  if (calBox) calBox.style.display = sub === "cal" ? "block" : "none";
  const badge = document.getElementById("exdivCountBadge");
  if (sub === "cal") {
    if (badge) badge.textContent = calendarData ? `${(calendarData.events || []).length} 項` : "-";
    loadCalendar(false);
  } else if (sub === "exdiv") {
    if (badge && pulseData) badge.textContent = `共 ${(pulseData.exdiv || []).length} 檔`;
  } else {
    if (conferencesData && badge) badge.textContent = `共 ${conferencesData.count || 0} 場`;
    loadConferences(false);
  }
}

let calendarData = null;
const CAL_CAT = {
  us: { label: "🇺🇸 美國", color: "#f472b6", bg: "rgba(244,114,182,0.14)", bd: "rgba(244,114,182,0.38)" },
  idx: { label: "📊 指數", color: "#34d399", bg: "rgba(52,211,153,0.14)", bd: "rgba(52,211,153,0.38)" },
  tw: { label: "🇹🇼 台股", color: "#38bdf8", bg: "rgba(56,189,248,0.14)", bd: "rgba(56,189,248,0.38)" },
  conf: { label: "📢 法說", color: "#a78bfa", bg: "rgba(167,139,250,0.14)", bd: "rgba(167,139,250,0.38)" },
  exdiv: { label: "💰 除權息", color: "#fbbf24", bg: "rgba(251,191,36,0.14)", bd: "rgba(251,191,36,0.38)" },
};

function renderCalendar(data) {
  const box = document.getElementById("calContainer");
  if (!box) return;
  calendarData = data;
  const badge = document.getElementById("exdivCountBadge");
  if (badge && currentExdivSub === "cal") badge.textContent = `${(data.events || []).length} 項`;
  const wd = ["日", "一", "二", "三", "四", "五", "六"];
  const todayIso = new Date(Date.now() + 8 * 3600e3).toISOString().slice(0, 10);
  const groups = {};
  (data.events || []).forEach((e) => { (groups[e.date] = groups[e.date] || []).push(e); });
  const days = Object.keys(groups).sort();
  const html = days.map((d) => {
    const dt = new Date(`${d}T00:00:00Z`);  // weekday of the calendar date itself, independent of the viewer's timezone
    const isToday = d === todayIso;
    const items = groups[d].map((e) => {
      const c = CAL_CAT[e.cat] || CAL_CAT.tw;
      const timeTag = e.time
        ? `<span style="font-size:0.78rem;color:var(--muted);font-variant-numeric:tabular-nums;white-space:nowrap;">${escapeHtml(e.time)}</span>`
        : "";
      return `<div style="display:flex;gap:10px;align-items:flex-start;padding:7px 0;border-bottom:1px dashed rgba(51,65,85,0.5);">
          <span style="flex:0 0 auto;min-width:78px;text-align:center;font-size:0.82rem;font-weight:700;color:${c.color};background:${c.bg};border:1px solid ${c.bd};border-radius:6px;padding:2px 6px;line-height:1.35;white-space:nowrap;">${c.label}</span>
          <div style="min-width:0;flex:1;">
            <div style="display:flex;align-items:baseline;gap:8px;flex-wrap:wrap;line-height:1.4;">
              <strong style="font-size:0.88rem;color:var(--text);">${escapeHtml(e.title)}</strong>
              ${timeTag}
            </div>
            ${e.detail ? `<div style="margin-top:3px;font-size:0.8rem;color:var(--muted);line-height:1.5;white-space:pre-line;">${escapeHtml(e.detail)}</div>` : ""}
          </div>
        </div>`;
    }).join("");
    return `<div class="card" style="margin:0 0 8px;${isToday ? "border-color:#38bdf8;" : ""}">
        <div style="font-weight:800;font-size:0.96rem;margin-bottom:6px;padding-bottom:5px;border-bottom:1px solid rgba(51,65,85,0.6);">${d.slice(5).replace("-", "/")}（${wd[dt.getUTCDay()]}）${isToday ? `<span class="badge" style="margin-left:6px;">今天</span>` : ""}</div>
        ${items}
      </div>`;
  }).join("");
  const wdOf = (iso) => wd[new Date(`${iso}T00:00:00Z`).getUTCDay()];
  const nextIdx = (data.next_index || []).map((e) => `<span style="white-space:nowrap;">${escapeHtml(e.title.replace("（台灣50／中型100 同步）", "（含台灣50）"))}：<strong>${e.date.slice(5).replace("-", "/")}（${wdOf(e.date)}）</strong></span>`).join("　");
  box.innerHTML = `
    ${nextIdx ? `<div class="card" style="margin:0 0 8px;padding:10px 12px;border-color:rgba(52,211,153,0.5);"><div style="font-size:0.9rem;color:#34d399;font-weight:700;">📊 下次指數調整</div><div style="font-size:0.84rem;margin-top:4px;line-height:1.6;">${nextIdx}</div></div>` : ""}
    <div class="status-note" style="margin:0 0 8px;">※ 未來兩週（${escapeHtml(data.from || "")} ～ ${escapeHtml(data.to || "")}，台灣時間）</div>
    ${html || `<div class="card"><div class="status-note">這段期間沒有排定的重要事件。</div></div>`}`;
}

async function loadCalendar(forceRefresh = false) {
  const box = document.getElementById("calContainer");
  const cacheKey = "calendar_v3";
  if (!forceRefresh) {
    const cached = readLocalCache(cacheKey);
    if (cached) {
      renderCalendar(cached.data);
      if (cached.fresh) return;
    }
  }
  try {
    const res = await fetch("/api/calendar");
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "載入財經行事曆失敗");
    writeLocalCache(cacheKey, data, Date.now() + 60 * 60 * 1000);
    renderCalendar(data);
  } catch (err) {
    if (isNavAbortError(err)) return;
    if (box && !calendarData) box.innerHTML = `<div class="card"><div class="error-msg">${escapeHtml(err.message)}</div></div>`;
  }
}

function renderConferences(data, bodyOnly = false) {
  const box = document.getElementById("confContainer");
  if (!box) return;
  conferencesData = data;
  const allItems = data.items || [];

  const fmtIso = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
  const baseDt = data.from_date ? new Date(`${data.from_date}T00:00:00+08:00`) : new Date();
  const monOffset = (baseDt.getDay() + 6) % 7; // Mon=0 ... Sun=6
  const thisEndDt = new Date(baseDt.getTime() + (6 - monOffset) * 86400000);
  const nextStartDt = new Date(thisEndDt.getTime() + 86400000);
  const nextEndDt = new Date(thisEndDt.getTime() + 7 * 86400000);
  const thisStartIso = fmtIso(baseDt);
  const thisEndIso = fmtIso(thisEndDt);
  const nextStartIso = fmtIso(nextStartDt);
  const nextEndIso = fmtIso(nextEndDt);

  const watchSet = new Set(getWatchlist());
  const qLow = confFilterQuery.toLowerCase();

  const classifyConf = (r) => {
    const loc = r.location || "";
    const sum = r.summary || "";
    const isOnline = /線上|網路|視訊|web/i.test(loc + " " + sum);
    const isEarnings = /財報|財務|季報|Q[1-4]|營運成果|營收/i.test(sum);
    const isBroker = /受邀|證券|投顧|論壇|投資論壇|法說日/i.test(sum + " " + loc);
    return { isOnline, isEarnings, isBroker };
  };

  const filtered = allItems.filter((r) => {
    if (confFilterWeek === "this") {
      if (r.date < thisStartIso || r.date > thisEndIso) return false;
    } else {
      if (r.date < nextStartIso || r.date > nextEndIso) return false;
    }
    const c = classifyConf(r);
    if (confFilterCat === "watch" && !watchSet.has(r.code)) return false;
    if (confFilterCat === "physical" && c.isOnline) return false;
    if (confFilterCat === "online" && !c.isOnline) return false;
    if (confFilterCat === "earnings" && !c.isEarnings) return false;
    if (confFilterCat === "broker" && !c.isBroker) return false;
    if (qLow) {
      const hay = `${r.code} ${r.name} ${r.location || ""} ${r.summary || ""}`.toLowerCase();
      if (!hay.includes(qLow)) return false;
    }
    return true;
  });

  if (currentExdivSub === "conf") {
    const badge = document.getElementById("exdivCountBadge");
    if (badge) badge.textContent = `顯示 ${filtered.length} / ${allItems.length} 場`;
  }

  const dayBtns = [
    { k: "this", lbl: "本週" },
    { k: "next", lbl: "下週" },
  ].map((x) =>
    `<button class="tab ${confFilterWeek === x.k ? "active" : ""}" onclick="setConfFilterWeek('${x.k}')">${x.lbl}</button>`
  ).join("");

  const catBtns = [
    { k: "all", lbl: "全部" },
    { k: "watch", lbl: "⭐ 自選" },
    { k: "physical", lbl: "🏢 實體" },
    { k: "online", lbl: "💻 線上" },
    { k: "earnings", lbl: "📊 財報" },
  ].map((x) =>
    `<button class="chip ${confFilterCat === x.k ? "active" : ""}" style="${confFilterCat === x.k ? "background:rgba(56,189,248,0.22);border-color:#38bdf8;color:#e0f2fe;" : ""}" onclick="setConfFilterCat('${x.k}')">${x.lbl}</button>`
  ).join("");

  const filterBarHtml = `
    <div class="card" style="margin-bottom:12px;padding:10px 12px;">
      <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;margin-bottom:8px;">
        <div class="tabs" id="confWeekTabs">${dayBtns}</div>
        <input type="text" id="confSearchInput" value="${escapeHtml(confFilterQuery)}" placeholder="🔍 篩選代號／公司／券商..." style="padding:5px 10px;font-size:0.82rem;min-width:165px;flex:1 1 165px;max-width:260px;" oninput="setConfFilterQuery(this.value, event)" oncompositionend="setConfFilterQuery(this.value)" />
      </div>
      <div id="confCatChips" style="display:flex;flex-wrap:wrap;gap:6px;align-items:center;">
        ${catBtns}
      </div>
    </div>`;

  // Group filtered items by date
  const wdNames = ["日", "一", "二", "三", "四", "五", "六"];
  const groups = new Map();
  for (const r of filtered) {
    if (!groups.has(r.date)) groups.set(r.date, []);
    groups.get(r.date).push(r);
  }

  let bodyHtml = "";
  if (!filtered.length) {
    bodyHtml = `<div class="card"><div class="status-note">此篩選條件下無符合的法說會日程，可切換時間範圍或點「全部」查看。</div></div>`;
  } else {
    const todayIso = new Date(Date.now() + 8 * 3600e3).toISOString().slice(0, 10);
    const dayCardsHtml = [];
    for (const [dtIso, list] of groups.entries()) {
      const dtObj = new Date(`${dtIso}T00:00:00+08:00`);
      const wd = isNaN(dtObj.getTime()) ? "" : `（${wdNames[dtObj.getDay()]}）`;
      const dtShort = dtIso.replace(/^\d{4}-/, "").replace("-", "/");
      const isToday = dtIso === todayIso;
      const dayRows = list.map((r) => {
        const c = classifyConf(r);
        const locTag = c.isOnline ? "線上" : "實體";
        const locStyle = c.isOnline
          ? "background:rgba(56,189,248,0.18);color:#7dd3fc;"
          : "background:rgba(245,158,11,0.18);color:#fbbf24;";
        const earnTag = c.isEarnings
          ? `<span class="badge" style="font-size:0.66rem;padding:1px 4px;margin-right:4px;background:rgba(168,85,247,0.2);color:#d8b4fe;">財報</span>`
          : "";
        const safeName = String(r.name || "").replace(/'/g, "");
        const modalTitle = encodeURIComponent(`${r.code} ${r.name}｜法說會明細`);
        const mcap = Number(r.mktcap_b || 0);
        const mcapCell = mcap > 0
          ? `<span style="color:${mcap >= 1000 ? "#fbbf24" : "var(--text)"};font-weight:${mcap >= 1000 ? "700" : "500"};">${mcap >= 100 ? fmtNum(Math.round(mcap)) : fmtNum(mcap, 1)}億</span>`
          : `<span style="color:var(--muted);">-</span>`;
        const modalBody = encodeURIComponent(
          `日期時間：${r.date} ${r.time || ""}\n市場：${r.market_label}${mcap > 0 ? `｜市值約 ${fmtNum(mcap, 1)} 億元` : ""}\n地點／形式：${r.location || "-"}\n\n摘要說明：\n${r.summary || "-"}`
        );
        return `
          <tr>
            <td class="alert-stock" style="cursor:pointer;white-space:nowrap;text-align:left;" onclick="selectStockFromRanking('${r.code}','${safeName}','${r.market}')" title="${r.code} ${escapeHtml(r.name)}（${r.market_label}）">${stockNameStackHtml(r.code, r.name)}</td>
            <td class="num" style="white-space:nowrap;font-size:0.8rem;">${mcapCell}</td>
            <td style="white-space:nowrap;font-size:0.8rem;color:var(--muted);text-align:center;">${escapeHtml(r.time || "-")}</td>
            <td style="font-size:0.8rem;white-space:normal;word-break:break-word;cursor:pointer;text-align:left;line-height:1.45;" onclick="openReasonModal(decodeURIComponent('${modalTitle}'), decodeURIComponent('${modalBody}'))">
              <span class="badge" style="font-size:0.66rem;padding:1px 5px;margin-right:4px;vertical-align:middle;${locStyle}">${locTag}</span>${earnTag}<span style="color:var(--muted);vertical-align:middle;">${escapeHtml((r.summary || r.location || "-").slice(0, 32))}${(r.summary || "").length > 32 ? "…" : ""}</span>
            </td>
          </tr>`;
      }).join("");

      dayCardsHtml.push(`
        <div class="card" style="margin:0 0 10px;${isToday ? "border-color:#38bdf8;" : ""}">
          <div class="card-header" style="margin-bottom:6px;">
            <span style="font-weight:800;font-size:0.95rem;">${dtShort}${wd}${isToday ? `<span class="badge" style="margin-left:6px;">今天</span>` : ""}</span>
            <span class="badge">${list.length} 場</span>
          </div>
          <div class="table-wrap expanded" style="max-height:none;">
            <table style="table-layout:fixed;width:100%;">
              <thead>
                <tr><th style="text-align:left;width:28%;">股票</th><th class="num" style="width:18%;">市值</th><th style="text-align:center;width:16%;">時間</th><th style="text-align:left;width:38%;">形式／摘要</th></tr>
              </thead>
              <tbody>${dayRows}</tbody>
            </table>
          </div>
        </div>`);
    }

    bodyHtml = `<div class="status-note" style="margin:0 0 8px;">共 ${filtered.length} 場（點股名查個股｜點摘要看詳情）</div>` + dayCardsHtml.join("");
  }

  const existingBody = document.getElementById("confListBody");
  if (existingBody && document.getElementById("confSearchInput")) {
    if (!bodyOnly) {
      const wt = document.getElementById("confWeekTabs");
      const cc = document.getElementById("confCatChips");
      if (wt) wt.innerHTML = dayBtns;
      if (cc) cc.innerHTML = catBtns;
    }
    existingBody.innerHTML = bodyHtml;
  } else {
    box.innerHTML = filterBarHtml + `<div id="confListBody" style="min-height:60vh;">${bodyHtml}</div>`;
  }
}

async function loadConferences(forceRefresh = false) {
  const box = document.getElementById("confContainer");
  if (!box) return;
  const cacheKey = "mops_conferences_v2";
  let shownStale = false;
  if (!forceRefresh) {
    const cached = readLocalCache(cacheKey);
    if (cached) {
      renderConferences(cached.data);
      if (cached.fresh) return;
      shownStale = true;
    }
  }
  if (!shownStale) {
    box.innerHTML = `<div class="card"><div class="loading">⏳ 載入公開資訊觀測站（MOPS）法說會日程中...</div></div>`;
  }
  try {
    const res = await fetch(`/api/conferences${forceRefresh ? "?refresh=true" : ""}`);
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "載入法說會日程失敗");
    writeLocalCache(cacheKey, data, Date.now() + 2 * 60 * 60 * 1000);
    renderConferences(data);
  } catch (err) {
    if (!shownStale && !isNavAbortError(err)) {
      box.innerHTML = `<div class="card"><div class="error-msg">${escapeHtml(err.message)}</div></div>`;
    }
  }
}

// -----------------------------------------------------------------------
// ⭐ 自選股清單（每台瀏覽器各自獨立存於 localStorage）
// -----------------------------------------------------------------------
const WATCHLIST_KEY = "twstock_watchlist_v1";

