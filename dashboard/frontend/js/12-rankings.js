async function loadSingleRankings(market, forceRefresh = false) {
  const instiGrid = document.getElementById(market === "twse" ? "twseInstiRankGrid" : "tpexInstiRankGrid");
  const marginGrid = document.getElementById(market === "twse" ? "twseMarginRankGrid" : "tpexMarginRankGrid");
  const includeEtf = document.getElementById("chkIncludeEtf")?.checked !== false;
  const cacheKey = `rank_v2:${market}:${includeEtf ? "etf" : "noetf"}:${currentQueryDate || "latest"}`;
  let shownStale = false;
  if (!forceRefresh) {
    const cached = readLocalCache(cacheKey);
    if (cached) {
      renderRankings(cached.data);
      if (cached.fresh) return;
      shownStale = true;
    }
  }

  if (!shownStale) {
    if (instiGrid) {
      instiGrid.innerHTML = `
        <div class="card"><div class="loading">載入買超排行中...</div></div>
        <div class="card"><div class="loading">載入賣超排行中...</div></div>`;
    }
    if (marginGrid) {
      marginGrid.innerHTML = `
        <div class="card"><div class="loading">載入融資增加排行中...</div></div>
        <div class="card"><div class="loading">載入融資減少排行中...</div></div>`;
    }
  }

  const qs = new URLSearchParams({ market, limit: "30", include_etf: includeEtf ? "true" : "false" });
  if (currentQueryDate) qs.set("date", currentQueryDate);
  if (forceRefresh) qs.set("refresh", "true");

  try {
    const res = await fetch(`/api/rankings?${qs.toString()}`);
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "載入排行失敗");
    // Partial result (one exchange file down): show it, but recheck in 2 minutes instead of caching it
    writeLocalCache(
      cacheKey,
      data,
      (data.insti_error || data.margin_error || data.fallback)
        ? Date.now() + 2 * 60 * 1000
        : getSmartExpireAt(currentQueryDate, data.insti_date || "", data.margin_date || "")
    );
    renderRankings(data);
  } catch (err) {
    if (!shownStale) {
      if (instiGrid) instiGrid.innerHTML = `<div class="error-msg">${err.message}</div>`;
      if (marginGrid) marginGrid.innerHTML = `<div class="error-msg">${err.message}</div>`;
    }
  }
}

let currentInstiSide = "buy";
let currentMarginSide = "inc";

function switchInstiSide(side) {
  currentInstiSide = side;
  document.querySelectorAll("#instiSideTabs .tab").forEach((b) => {
    b.classList.toggle("active", b.dataset.side === side);
  });
  if (rankDataByMarket.twse) renderRankings(rankDataByMarket.twse);
  if (rankDataByMarket.tpex) renderRankings(rankDataByMarket.tpex);
}

function switchMarginSide(side) {
  currentMarginSide = side;
  document.querySelectorAll("#marginSideTabs .tab").forEach((b) => {
    b.classList.toggle("active", b.dataset.side === side);
  });
  if (rankDataByMarket.twse) renderRankings(rankDataByMarket.twse);
  if (rankDataByMarket.tpex) renderRankings(rankDataByMarket.tpex);
}

function setRankSort(market, side, sortKey) {
  rankSortByKey[market] = sortKey;
  const data = rankDataByMarket[market];
  if (data) renderRankings(data);
}

function switchInstiMarket(mkt) {
  activeInstiMarket = mkt === "tpex" ? "tpex" : "twse";
  document.querySelectorAll("#instiMarketTabs .tab").forEach((b) => {
    b.classList.toggle("active", b.dataset.mkt === activeInstiMarket);
  });
  const tw = document.getElementById("instiRankTwse");
  const tp = document.getElementById("instiRankTpex");
  if (tw) tw.style.display = activeInstiMarket === "twse" ? "block" : "none";
  if (tp) tp.style.display = activeInstiMarket === "tpex" ? "block" : "none";
  if (marketData) renderMarketGrouped(false);
}

function switchMarginMarket(mkt) {
  activeMarginMarket = mkt === "tpex" ? "tpex" : "twse";
  document.querySelectorAll("#marginMarketTabs .tab").forEach((b) => {
    b.classList.toggle("active", b.dataset.mkt === activeMarginMarket);
  });
  const tw = document.getElementById("marginRankTwse");
  const tp = document.getElementById("marginRankTpex");
  if (tw) tw.style.display = activeMarginMarket === "twse" ? "block" : "none";
  if (tp) tp.style.display = activeMarginMarket === "tpex" ? "block" : "none";
  if (marketData) renderMarketGrouped(false);
}

const RANK_EXPAND_KEY = "twstock_rank_expand_v1";
let rankExpandPref = (() => {
  try {
    const raw = JSON.parse(localStorage.getItem(RANK_EXPAND_KEY) || "{}");
    return { insti: !!raw.insti, margin: !!raw.margin };
  } catch {
    return { insti: false, margin: false };
  }
})();

function saveRankExpandPref() {
  try {
    localStorage.setItem(RANK_EXPAND_KEY, JSON.stringify(rankExpandPref));
  } catch {}
}

function renderRankings(data) {
    const market = data.market;
    const instiGrid = document.getElementById(market === "twse" ? "twseInstiRankGrid" : "tpexInstiRankGrid");
    const marginGrid = document.getElementById(market === "twse" ? "twseMarginRankGrid" : "tpexMarginRankGrid");
    rankDataByMarket[market] = data;

    const labelMap = {
      foreign: "外資",
      trust: "投信",
      dealer: "自營商",
    };
    const cols = [
      { key: "foreign", label: "外資(張)", field: "foreign_net" },
      { key: "trust", label: "投信(張)", field: "trust_net" },
      { key: "dealer", label: "自營(張)", field: "dealer_net" },
    ];

    const renderInstiTable = (side, fixedKey = null) => {
      const activeKey = fixedKey || rankSortByKey[market] || "foreign";
      const dirLabel = side === "buy" ? "買超" : "賣超";
      const title = `${labelMap[activeKey]}${dirLabel} Top 30`;
      const rankings = data.insti_rankings || {
        foreign: { buy: data.top_insti_buy || [], sell: data.top_insti_sell || [] },
      };
      const rows = (rankings[activeKey] && rankings[activeKey][side]) || [];

      const ths = cols.map((c) => {
        const isAct = c.key === activeKey;
        const arrow = "";  // no arrows: the highlighted column is the sort column
        if (fixedKey) {
          return `<th class="${isAct ? "active" : ""}" style="width:22%;">${c.label}${arrow}</th>`;
        }
        return `<th class="sortable ${isAct ? "active" : ""}" style="width:22%;" onclick="setRankSort('${market}','${side}','${c.key}')" title="點選切換為${labelMap[c.key]}${dirLabel}排行">${c.label}${arrow}</th>`;
      }).join("");

      const mCode = market === "twse" ? "TWSE" : "TPEX";
      const trs = rows.map((r, idx) => `
        <tr>
          <td style="cursor:pointer;" onclick="selectStockFromRanking('${r.code}','${String(r.name || "").replace(/'/g, "")}','${mCode}')" title="${r.code} ${r.name}">${stockNameStackHtml(r.code, r.name, { rank: idx + 1 })}</td>
          ${cols.map((c) => {
            const v = r[c.field];
            const content = fmtSigned(sharesToLots(v));
            return `<td class="${clsOf(v)}">${c.key === activeKey ? `<strong>${content}</strong>` : content}</td>`;
          }).join("")}
        </tr>`).join("");

      const isExp = !!rankExpandPref.insti;
      return `
      <div class="card">
        <div class="card-header">
          <h3 class="card-title">${title}</h3>
          <div style="display:flex;align-items:center;gap:6px;">
            <button class="btn-expand" data-expand-group="insti" onclick="toggleExpandTable(this)">${isExp ? "收合" : "展開全部"}</button>
            <span class="badge">${data.insti_date || "-"}</span>
          </div>
        </div>
        <div class="table-wrap${isExp ? " expanded" : ""}">
          <table style="table-layout:fixed;width:100%;">
            <thead>
              <tr>
                <th style="width:34%;">股票</th>
                ${ths}
              </tr>
            </thead>
            <tbody>
              ${trs}
            </tbody>
          </table>
        </div>
      </div>`;
    };

    const renderMarginTable = (title, rows) => {
      const isExp = !!rankExpandPref.margin;
      rows = tableSort("margin", rows || [], { chg: (r) => r.margin_change, bal: (r) => r.margin_balance, use: (r) => r.margin_usage_pct });
      return `
      <div class="card">
        <div class="card-header">
          <h3 class="card-title">${title}${tableSortNote("margin")}</h3>
          <div style="display:flex;align-items:center;gap:6px;">
            <button class="btn-expand" data-expand-group="margin" onclick="toggleExpandTable(this)">${isExp ? "收合" : "展開全部"}</button>
            <span class="badge">${data.margin_date || "-"}</span>
          </div>
        </div>
        <div class="table-wrap${isExp ? " expanded" : ""}">
          <table style="table-layout:fixed;width:100%;">
            <thead>
              <tr>
                <th style="width:32%;">股票</th>
                <th style="width:24%;">${tableSortHead("margin", "chg", "融資增減(張)", true)}</th>
                <th style="width:24%;">${tableSortHead("margin", "bal", "今日餘額(張)")}</th>
                <th style="width:20%;">${tableSortHead("margin", "use", "使用率")}</th>
              </tr>
            </thead>
            <tbody>
              ${rows.map((r, idx) => `
                <tr>
                  <td style="cursor:pointer;" onclick="selectStockFromRanking('${r.code}','${String(r.name || "").replace(/'/g, "")}','${market === "twse" ? "TWSE" : "TPEX"}')" title="${r.code} ${r.name}">${stockNameStackHtml(r.code, r.name, { rank: idx + 1 })}</td>
                  <td class="${clsOf(r.margin_change)}"><strong>${fmtSigned(r.margin_change)}</strong></td>
                  <td>${fmtNum(r.margin_balance)}</td>
                  <td>${fmtNum(r.margin_usage_pct, 1)}%</td>
                </tr>`).join("")}
            </tbody>
          </table>
        </div>
      </div>`;
    };

    const errCard = (msg) => `<div class="card"><div class="error-msg">⚠️ ${escapeHtml(msg)}，請稍後按重新整理再試</div></div>`;
    if (instiGrid) {
      instiGrid.innerHTML = data.insti_error ? errCard(`法人資料暫時抓不到：${data.insti_error}`) : renderInstiTable(currentInstiSide);
    }
    if (marginGrid && data.margin_error) {
      marginGrid.innerHTML = errCard(`融資資料暫時抓不到：${data.margin_error}`);
    } else if (marginGrid) {
      marginGrid.innerHTML = currentMarginSide === "inc"
        ? renderMarginTable("融資增加 Top 30", data.top_margin_inc)
        : renderMarginTable("融資減少 Top 30", data.top_margin_dec);
    }

    const rs = data.sources || {};
    const mk = market === "twse" ? "TWSE" : "TPEX";
    appendSrcNote(instiGrid, { [`${mk}_insti`]: rs[`${mk}_insti`] });
    appendSrcNote(marginGrid, { [`${mk}_margin`]: rs[`${mk}_margin`] });

    // Pass mouse wheel directly to the main page so scrolling never gets trapped
    [instiGrid, marginGrid].forEach((g) => {
      if (!g) return;
      g.querySelectorAll(".table-wrap").forEach((el) => {
        el.addEventListener("wheel", (e) => {
          if (!el.classList.contains("expanded")) {
            e.preventDefault();
            window.scrollBy(0, e.deltaY);
          }
        }, { passive: false });
      });
    });
}

function openReasonModal(title, body, externalUrl = "") {
  const m = document.getElementById("reasonModal");
  if (!m) return;
  document.getElementById("reasonModalTitle").textContent = title || "詳細說明";
  document.getElementById("reasonModalBody").textContent = body || "-";
  const foot = document.getElementById("reasonModalFoot");
  if (foot) {
    if (externalUrl) {
      foot.style.display = "flex";
      foot.innerHTML = `<a href="${escapeHtml(externalUrl)}" target="_blank" rel="noopener noreferrer" class="chip" style="text-decoration:none;font-size:0.82rem;padding:5px 12px;background:rgba(56,189,248,0.16);border-color:#38bdf8;color:#e0f2fe;">前往原文網頁 ↗</a>`;
    } else {
      foot.style.display = "none";
      foot.innerHTML = "";
    }
  }
  m.classList.add("open");
}
function closeReasonModal() {
  const m = document.getElementById("reasonModal");
  if (m) m.classList.remove("open");
}

function toggleExpandTable(btn) {
  const wrap = btn.closest(".card").querySelector(".table-wrap");
  const expanded = wrap.classList.toggle("expanded");
  btn.textContent = expanded ? "收合" : "展開全部";
  const grp = btn.dataset.expandGroup;
  if (grp === "insti" || grp === "margin") {
    rankExpandPref[grp] = expanded;
    saveRankExpandPref();
    document.querySelectorAll(`.btn-expand[data-expand-group="${grp}"]`).forEach((otherBtn) => {
      const otherWrap = otherBtn.closest(".card")?.querySelector(".table-wrap");
      if (otherWrap) otherWrap.classList.toggle("expanded", expanded);
      otherBtn.textContent = expanded ? "收合" : "展開全部";
    });
  }
}

function loadRankings(forceRefresh = false) {
  loadSingleRankings("twse", forceRefresh);
  loadSingleRankings("tpex", forceRefresh);
}

let alertsData = null;

