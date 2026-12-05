async function loadAlerts(forceRefresh = false) {
  const container = document.getElementById("alertsContainer");
  const cacheKey = "alerts_v3:latest";
  let shownStale = false;
  if (!forceRefresh) {
    const cached = readLocalCache(cacheKey);
    if (cached) {
      alertsData = cached.data;
      renderAlerts();
      if (cached.fresh) return;
      shownStale = true;
    }
  }

  if (!shownStale) {
    container.innerHTML = `
      <div class="grid-rank">
        <div class="card"><div class="loading">載入上市注意／處置股中...</div></div>
        <div class="card"><div class="loading">載入上櫃注意／處置股中...</div></div>
      </div>`;
  }

  try {
    const qs = forceRefresh ? "?refresh=true" : "";
    const res = await fetch(`/api/alerts${qs}`);
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "載入注意／處置股失敗");
    alertsData = data;
    const dStr = data.twse?.date || data.tpex?.date || "";
    writeLocalCache(cacheKey, data, getSmartExpireAt("", dStr, dStr));
    renderAlerts();
  } catch (err) {
    if (!shownStale) {
      container.innerHTML = `<div class="error-msg">${err.message}</div>`;
    }
  }
}

let currentAlertsSub = "risk";

function switchAlertsSubTab(sub) {
  currentAlertsSub = sub;
  document.querySelectorAll("#alertsSubTabs .sub-card-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.sub === sub);
  });
  renderAlerts();
}

function renderAlerts() {
  if (!alertsData) return;
  const container = document.getElementById("alertsContainer");
  const hideWarrants = document.getElementById("chkHideWarrants")?.checked ?? true;
  const filt = (arr) => (arr || []).filter((x) => !hideWarrants || !x.is_warrant);

  const twseRisk = filt(alertsData.twse.at_risk);
  const tpexRisk = filt(alertsData.tpex.at_risk);
  const twseDisp = filt(alertsData.twse.disposal);
  const tpexDisp = filt(alertsData.tpex.disposal);
  const twseNot = filt(alertsData.twse.notice);
  const tpexNot = filt(alertsData.tpex.notice);

  const safeName = (s) => String(s || "").replace(/'/g, "");

  const buildCard = (title, badgeCls, badgeText, dateText, headers, rowsHtml, emptyMsg) => `
    <div class="card">
      <div class="card-header">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;min-width:0;">
          <h3 class="card-title">${title}</h3>
          <span class="badge ${badgeCls}" style="white-space:nowrap;">${badgeText}</span>
        </div>
        <div style="display:flex;align-items:center;gap:6px;flex-shrink:0;">
          ${dateText ? `<span class="badge" style="white-space:nowrap;font-variant-numeric:tabular-nums;">${dateText}</span>` : ""}
        </div>
      </div>
      ${rowsHtml ? `
      <div class="table-wrap expanded" style="max-height:none;">
        <table style="table-layout:fixed;width:100%;">
          <colgroup>${headers.map((h, i) => {
            if (i === 0) return `<col style="width:94px;">`;
            if (i === headers.length - 1) return `<col>`;
            if (h === "處置期間") return `<col style="width:96px;">`;
            if (h === "收盤") return `<col style="width:62px;">`;
            return `<col style="width:68px;">`;
          }).join("")}</colgroup>
          <thead><tr>${headers.map((h, i) => `<th style="text-align:${i === 0 || i === headers.length - 1 ? "left" : "center"};">${h}</th>`).join("")}</tr></thead>
          <tbody>${rowsHtml}</tbody>
        </table>
      </div>` : `<div class="status-note">${emptyMsg}</div>`}
    </div>`;

  const escAttr = (s) => String(s || "").replace(/"/g, "&quot;");
  const openReasonAttr = (title, body) =>
    `onclick="openReasonModal(this.dataset.rtitle, this.dataset.rbody)" data-rtitle="${escAttr(title)}" data-rbody="${escAttr(body)}"`;

  const riskTwseRows = twseRisk.map((r) => `
    <tr>
      <td class="alert-stock" style="cursor:pointer;" onclick="selectStockFromRanking('${r.code}','${safeName(r.name)}','TWSE')">${stockNameStackHtml(r.code, r.name)}</td>
      <td class="up" style="font-weight:700;text-align:center;">累計 ${r.count} 次</td>
      <td class="alert-reason" title="${escAttr(r.reason)}" ${openReasonAttr(`${r.code} ${r.name}｜注意原因（累計 ${r.count} 次）`, r.reason)}><div class="alert-reason-clamp">${r.reason}</div></td>
    </tr>`).join("");

  const riskTpexRows = tpexRisk.map((r) => {
    const cntLabel = r.count ? `累計 ${r.count} 次` : "累計異常";
    const modalBody = r.detail || r.reason;
    return `
    <tr>
      <td class="alert-stock" style="cursor:pointer;" onclick="selectStockFromRanking('${r.code}','${safeName(r.name)}','TPEX')">${stockNameStackHtml(r.code, r.name)}</td>
      <td class="up" style="font-weight:700;text-align:center;">${cntLabel}</td>
      <td class="alert-reason" title="${escAttr(r.reason)}" ${openReasonAttr(`${r.code} ${r.name}｜注意原因（${cntLabel}）`, modalBody)}><div class="alert-reason-clamp">${r.reason}</div></td>
    </tr>`;
  }).join("");

  const fmtShortPeriod = (p) => {
    const s = String(p || "").trim();
    if (!s) return "-";
    const norm = s
      .replace(/\b(?:1\d{2})(\d{2})(\d{2})\b/g, "$1/$2")
      .replace(/\b(?:1\d{2}|20\d{2})[\/\-](\d{1,2})[\/\-](\d{1,2})\b/g, "$1/$2")
      .replace(/[~～\-－]+/g, "～");
    return norm || "-";
  };
  const dispRows = (list, mCode) => list.map((r) => {
    const detailTxt = r.detail || "";
    const mTxt = r.measure || "";
    const isSecond = /第二次|20\s*分鐘|二十分鐘|45\s*分鐘|四十五分鐘/.test(mTxt + detailTxt);
    const isFirst = !isSecond && /第一次|5\s*分鐘|五分鐘/.test(mTxt + detailTxt);
    const tagText = isSecond
      ? (mTxt.includes("第二次") ? "第二次處置" : "20分盤")
      : isFirst
        ? (mTxt.includes("第一次") ? "第一次處置" : "5分盤")
        : (mTxt || "處置股");
    const tagStyle = isSecond
      ? "background:rgba(239,68,68,0.25);color:#fca5a5;border:1px solid rgba(239,68,68,0.45);"
      : isFirst
        ? "background:rgba(245,158,11,0.22);color:#fcd34d;border:1px solid rgba(245,158,11,0.4);"
        : "background:rgba(148,163,184,0.2);color:#cbd5e1;";
    const fullReason = `[${tagText}] ${r.reason}`;
    const shortP = fmtShortPeriod(r.period);
    const modalBody = detailTxt ? detailTxt : `處置期間：${shortP}\n\n${fullReason}`;
    return `
    <tr>
      <td class="alert-stock" style="cursor:pointer;" onclick="selectStockFromRanking('${r.code}','${safeName(r.name)}','${mCode}')">${stockNameStackHtml(r.code, r.name)}</td>
      <td style="color:${isSecond ? "#fca5a5" : "#fcd34d"};font-weight:600;font-size:0.8rem;text-align:center;" title="${escAttr(r.period)}">${shortP}</td>
      <td class="alert-reason" title="${escAttr(fullReason)}" ${openReasonAttr(`${r.code} ${r.name}｜${tagText}`, modalBody)}><div class="alert-reason-clamp"><span class="badge" style="${tagStyle}margin-right:4px;padding:1px 6px;font-size:0.7rem;">${tagText}</span>${r.reason}</div></td>
    </tr>`;
  }).join("");

  const noticeRows = (list, mCode) => list.map((r) => `
    <tr>
      <td class="alert-stock" style="cursor:pointer;" onclick="selectStockFromRanking('${r.code}','${safeName(r.name)}','${mCode}')">${stockNameStackHtml(r.code, r.name)}</td>
      <td style="font-size:0.84rem;text-align:center;">${r.close || "-"}</td>
      ${mCode === "TWSE" ? `<td class="${r.count >= 2 ? "up" : ""}" style="font-size:0.82rem;font-weight:600;text-align:center;">${r.count ? `${r.count}次` : "-"}</td>` : ""}
      <td class="alert-reason" title="${escAttr(r.reason)}" ${openReasonAttr(`${r.code} ${r.name}｜注意原因`, r.reason)}><div class="alert-reason-clamp">${r.reason}</div></td>
    </tr>`).join("");

  if (currentAlertsSub === "risk") {
    container.innerHTML = `
      <div class="grid-rank">
        ${buildCard("🔥 處置聽牌", "twse", "上市", alertsData.twse.date, ["股票", "累計", "注意原因"], riskTwseRows, "目前無累計 2 次以上之上市注意股。")}
        ${buildCard("🔥 處置聽牌", "tpex", "上櫃", alertsData.tpex.date, ["股票", "累計", "注意原因"], riskTpexRows, "目前無上櫃注意累計次數異常個股。")}
      </div>`;
  } else if (currentAlertsSub === "disp") {
    container.innerHTML = `
      <div class="grid-rank">
        ${buildCard("🔒 現行處置", "twse", "上市", "", ["股票", "處置期間", "處置原因"], dispRows(twseDisp, "TWSE"), "目前無上市處置個股。")}
        ${buildCard("🔒 現行處置", "tpex", "上櫃", "", ["股票", "處置期間", "處置原因"], dispRows(tpexDisp, "TPEX"), "目前無上櫃處置個股。")}
      </div>`;
  } else {
    container.innerHTML = `
      <div class="grid-rank">
        ${buildCard("⚠️ 最新注意", "twse", "上市", alertsData.twse.date, ["股票", "收盤", "累計", "注意原因"], noticeRows(twseNot, "TWSE"), "目前無上市注意個股。")}
        ${buildCard("⚠️ 最新注意", "tpex", "上櫃", alertsData.tpex.date, ["股票", "收盤", "注意原因"], noticeRows(tpexNot, "TPEX"), "目前無上櫃注意個股。")}
      </div>`;
  }

  // Pass mouse wheel through to main page
  container.querySelectorAll(".table-wrap").forEach((el) => {
    el.addEventListener("wheel", (e) => {
      if (!el.classList.contains("expanded")) {
        e.preventDefault();
        window.scrollBy(0, e.deltaY);
      }
    }, { passive: false });
  });
}

// -----------------------------------------------------------------------
// 國際盤前 + 加權/櫃買指數 + 強弱類股 + 除權息預告
// -----------------------------------------------------------------------
let globalItems = [];
let taiexSpark = null;
let tpexSpark = null;
let pulseData = null;
let realtimeData = { taiex: null, tpex: null, txf_day: null, txf_night: null, stocks: {} };
try {
  const lastTxf = readLocalCache("txf_last_v1", true);
  if (lastTxf && lastTxf.data) {
    realtimeData.txf_day = lastTxf.data.day || null;
    realtimeData.txf_night = lastTxf.data.night || null;
  }
} catch {}

