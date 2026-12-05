function buildStockChipsHtml(data) {
  const insti = data.insti;
  const margin = data.margin;
  const safeName = String(data.name || "").replace(/'/g, "");
  if (data.code && data.name) chipsHistState.names[String(data.code).toUpperCase()] = data.name;
  const clickCard = (who) => `class="kpi kpi-clickable" onclick="openChipsHistModal('${data.code}','${safeName}','${data.market || ""}','${who}')" title="點擊查看近 60 日歷史柱狀圖"`;

  const shortRatio =
    margin && margin.margin_balance > 0
      ? ((margin.short_balance / margin.margin_balance) * 100).toFixed(2)
      : "0.00";

  const instiBlock = insti
    ? `
      <div class="kpi-grid">
        <div ${clickCard("total")}>
          <div class="kpi-label" style="display:flex;justify-content:space-between;align-items:center;gap:6px;"><span>三大法人合計</span>${KPI_HIST_BADGE}</div>
          <div class="kpi-value ${clsOf(insti.total_net)}">${fmtSigned(sharesToLots(insti.total_net), 0, " 張")}</div>
          <div class="kpi-sub">${fmtSigned(insti.total_net, 0, " 股")}</div>
        </div>
        <div ${clickCard("foreign")}>
          <div class="kpi-label" style="display:flex;justify-content:space-between;align-items:center;gap:6px;"><span>外資及陸資</span>${KPI_HIST_BADGE}</div>
          <div class="kpi-value ${clsOf(insti.foreign_net)}">${fmtSigned(sharesToLots(insti.foreign_net), 0, " 張")}</div>
          ${kpiSubParts(`買 ${fmtNum(sharesToLots(insti.foreign_buy))}`, `賣 ${fmtNum(sharesToLots(insti.foreign_sell))} 張`)}
        </div>
        <div ${clickCard("trust")}>
          <div class="kpi-label" style="display:flex;justify-content:space-between;align-items:center;gap:6px;"><span>投信</span>${KPI_HIST_BADGE}</div>
          <div class="kpi-value ${clsOf(insti.trust_net)}">${fmtSigned(sharesToLots(insti.trust_net), 0, " 張")}</div>
          ${kpiSubParts(`買 ${fmtNum(sharesToLots(insti.trust_buy))}`, `賣 ${fmtNum(sharesToLots(insti.trust_sell))} 張`)}
        </div>
        <div ${clickCard("dealer")}>
          <div class="kpi-label" style="display:flex;justify-content:space-between;align-items:center;gap:6px;"><span>自營商合計</span>${KPI_HIST_BADGE}</div>
          <div class="kpi-value ${clsOf(insti.dealer_net)}">${fmtSigned(sharesToLots(insti.dealer_net), 0, " 張")}</div>
          ${kpiSubParts(`自行 ${fmtSigned(sharesToLots(insti.dealer_self_net))}`, `避險 ${fmtSigned(sharesToLots(insti.dealer_hedge_net))} 張`)}
        </div>
      </div>`
    : (data.errors && data.errors.insti)
      ? `<div class="error-msg">⚠️ 三大法人資料暫時抓不到（${escapeHtml(data.errors.insti)}），其他資料照常顯示，請稍後再試。</div>`
      : `<div class="status-note">此標的當日無三大法人買賣超紀錄。</div>`;

  const marginBlock = margin
    ? `
      <div class="kpi-grid">
        <div ${clickCard("margin")}>
          <div class="kpi-label" style="display:flex;justify-content:space-between;align-items:center;gap:6px;"><span>融資今日餘額</span>${KPI_HIST_BADGE}</div>
          <div class="kpi-value neutral">${fmtNum(margin.margin_balance)} 張</div>
          ${kpiSubParts(`前日 ${fmtNum(margin.margin_prev)} 張`, `使用率 ${fmtNum(margin.margin_usage_pct, 2)}%`)}
        </div>
        <div ${clickCard("margin")}>
          <div class="kpi-label" style="display:flex;justify-content:space-between;align-items:center;gap:6px;"><span>融資增減</span>${KPI_HIST_BADGE}</div>
          <div class="kpi-value ${clsOf(margin.margin_change)}">${fmtSigned(margin.margin_change, 0, " 張")}</div>
          ${kpiSubParts(`資買 ${fmtNum(margin.margin_buy)}`, `資賣 ${fmtNum(margin.margin_sell)}`, `現償 ${fmtNum(margin.margin_repay)}`)}
        </div>
        <div ${clickCard("short")}>
          <div class="kpi-label" style="display:flex;justify-content:space-between;align-items:center;gap:6px;"><span>融券今日餘額</span>${KPI_HIST_BADGE}</div>
          <div class="kpi-value neutral">${fmtNum(margin.short_balance)} 張</div>
          ${kpiSubParts(`增減 <span class="${clsOf(margin.short_change)}">${fmtSigned(margin.short_change, 0, " 張")}</span>`, `券資比 ${shortRatio}%`)}
        </div>
        <div class="kpi">
          <div class="kpi-label">資券互抵 / 融資限額</div>
          <div class="kpi-value neutral">${fmtNum(margin.offset)} 張</div>
          <div class="kpi-sub">融資限額 ${fmtNum(margin.margin_limit)} 張</div>
        </div>
      </div>`
    : (data.errors && data.errors.margin)
      ? `<div class="error-msg">⚠️ 融資融券資料暫時抓不到（${escapeHtml(data.errors.margin)}），其他資料照常顯示，請稍後再試。</div>`
      : `<div class="status-note">此標的當日無信用交易（融資融券）資料（可能非信用交易標的或尚未更新）。</div>`;

  return `
    <div class="grid-2">
      <div>
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:8px;">
          <span style="font-weight:600;color:var(--muted);white-space:nowrap;">三大法人${insti?.date ? `｜${insti.date}` : ""}</span>
          <span style="font-size:0.72rem;color:#64748b;white-space:nowrap;flex-shrink:0;">點卡片看歷史</span>
        </div>
        ${instiBlock}
      </div>
      <div>
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:8px;">
          <span style="font-weight:600;color:var(--muted);white-space:nowrap;">融資融券${margin?.date ? `｜${margin.date}` : ""}</span>
          <span style="font-size:0.72rem;color:#64748b;white-space:nowrap;flex-shrink:0;">點卡片看歷史</span>
        </div>
        ${marginBlock}
      </div>
    </div>
    ${srcHtml(data.sources)}`;
}

function buildStockExtraHtml(extra) {
  const dt = extra.day_trading;
  const tdcc = extra.tdcc;
  const val = extra.valuation;
  const rev = extra.revenue;
  const extraClick = (who, tip) => `class="kpi kpi-clickable" onclick="openChipsHistModal('${extra.code || ""}','','','${who}')" title="${tip}"`;

  const extraBlock = (dt || tdcc)
    ? `
      <div class="grid-2" style="margin-top:14px;">
        <div>
          <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:8px;">
            <span style="font-weight:600;color:var(--muted);white-space:nowrap;">現股當沖${dt?.date ? `｜${dt.date}` : ""}</span>
            <span style="font-size:0.72rem;color:#64748b;white-space:nowrap;flex-shrink:0;">點卡片看歷史</span>
          </div>
          ${dt ? `
          <div class="kpi-grid">
            <div ${extraClick("day_trading", "點擊查看當沖歷史柱狀圖")}>
              <div class="kpi-label" style="display:flex;justify-content:space-between;align-items:center;gap:6px;"><span>當沖成交張數</span>${KPI_HIST_BADGE}</div>
              <div class="kpi-value neutral">${fmtNum(sharesToLots(dt.shares))} 張</div>
              <div class="kpi-sub">${dt.suspended ? "⚠️ 暫停先賣後買當沖" : "可正常現股當沖"}</div>
            </div>
            <div ${extraClick("day_trading", "點擊查看當沖歷史柱狀圖")}>
              <div class="kpi-label" style="display:flex;justify-content:space-between;align-items:center;gap:6px;"><span>當沖買／賣金額</span>${KPI_HIST_BADGE}</div>
              <div class="kpi-value neutral">${fmtNum(toYi(dt.buy_amount), 2)} 億</div>
              <div class="kpi-sub">賣出 ${fmtNum(toYi(dt.sell_amount), 2)} 億</div>
            </div>
          </div>` : `<div class="status-note">此標的當日無現股當沖交易紀錄。</div>`}
        </div>
        <div>
          <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:8px;">
            <span style="font-weight:600;color:var(--muted);white-space:nowrap;">集保大戶${tdcc?.date ? `｜${tdcc.date}` : ""}</span>
            <span style="font-size:0.72rem;color:#64748b;white-space:nowrap;flex-shrink:0;">點卡片看歷史</span>
          </div>
          ${tdcc ? `
          <div class="kpi-grid">
            <div ${extraClick("tdcc", "點擊查看千張大戶每週歷史趨勢")}>
              <div class="kpi-label" style="display:flex;justify-content:space-between;align-items:center;gap:6px;"><span style="white-space:nowrap;">千張大戶</span>${KPI_HIST_BADGE}</div>
              <div class="kpi-value up">${fmtNum(tdcc.gt1000_pct, 2)}%</div>
              ${kpiSubParts(`${fmtNum(tdcc.gt1000_holders)} 人`, `400張以上 ${fmtNum(tdcc.gt400_pct, 2)}%`)}
            </div>
            <div ${extraClick("tdcc", "點擊查看千張大戶每週歷史趨勢")}>
              <div class="kpi-label" style="display:flex;justify-content:space-between;align-items:center;gap:6px;"><span style="white-space:nowrap;">散戶 &lt;10張</span>${KPI_HIST_BADGE}</div>
              <div class="kpi-value down">${fmtNum(tdcc.lt10_pct, 2)}%</div>
              ${kpiSubParts(`${fmtNum(tdcc.lt10_holders)} 人`, `總股東 ${fmtNum(tdcc.total_holders)} 人`)}
            </div>
          </div>` : `<div class="status-note">查無集保戶股權分散資料。</div>`}
        </div>
      </div>
      ${(() => {
        const own = extra.ownership;
        const ownCard = own && Array.isArray(own.items) && own.items.length ? (() => {
          const colorMap = { "外資持股": "#ef4444", "董監持股": "#f59e0b", "投信持股": "#38bdf8", "自營商持股": "#a855f7", "融資餘額": "#2dd4bf" };
          const rowsHtml = own.items.map((it) => {
            const p = Math.max(0, Math.min(100, Number(it.pct || 0)));
            const col = colorMap[it.label] || "#94a3b8";
            return `
              <div style="display:flex;flex-direction:column;gap:3px;">
                <div style="display:flex;justify-content:space-between;align-items:baseline;font-size:0.78rem;font-variant-numeric:tabular-nums;">
                  <span style="color:var(--text);font-weight:600;">${escapeHtml(it.label)}</span>
                  <span><strong style="color:${col};">${fmtNum(p, 2)}%</strong> <span style="color:var(--muted);font-size:0.72rem;">(${fmtNum(it.lots)}張)</span></span>
                </div>
                <div style="height:6px;border-radius:999px;background:#1e293b;overflow:hidden;">
                  <div style="width:${p.toFixed(1)}%;height:100%;background:${col};border-radius:999px;"></div>
                </div>
              </div>`;
          }).join("");
          return `
            <div class="kpi" style="padding:12px 14px;">
              <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
                <span style="font-weight:600;color:var(--muted);font-size:0.84rem;">🏦 籌碼分布（佔股本比例）</span>
                <span style="font-size:0.72rem;color:#64748b;">${escapeHtml(own.date || "")}</span>
              </div>
              <div style="display:flex;flex-direction:column;gap:8px;">${rowsHtml}</div>
            </div>`;
        })() : "";

        const distCard = tdcc && Array.isArray(tdcc.dist) && tdcc.dist.length >= 5 ? (() => {
          const labels = [
            ["≥1000張（千張大戶）", "#f59e0b"],
            ["400～1000張（大戶）", "#fb923c"],
            ["100～400張（中實戶）", "#38bdf8"],
            ["10～100張（中戶）", "#2dd4bf"],
            ["<10張（散戶）", "#10b981"],
            ["<1張（靈骨）", "#a78bfa"],
          ];
          const rowsHtml = tdcc.dist.slice(0, labels.length).map(([pct, cnt], i) => {
            const p = Math.max(0, Math.min(100, Number(pct || 0)));
            const [lbl, col] = labels[i];
            return `
              <div style="display:flex;flex-direction:column;gap:3px;">
                <div style="display:flex;justify-content:space-between;align-items:baseline;font-size:0.78rem;font-variant-numeric:tabular-nums;">
                  <span style="color:var(--text);font-weight:600;">${lbl}</span>
                  <span><strong style="color:${col};">${fmtNum(p, 2)}%</strong> <span style="color:var(--muted);font-size:0.72rem;">(${fmtNum(cnt)}人)</span></span>
                </div>
                <div style="height:6px;border-radius:999px;background:#1e293b;overflow:hidden;">
                  <div style="width:${p.toFixed(1)}%;height:100%;background:${col};border-radius:999px;"></div>
                </div>
              </div>`;
          }).join("");
          return `
            <div class="kpi" style="padding:12px 14px;">
              <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
                <span style="font-weight:600;color:var(--muted);font-size:0.84rem;">📊 集保股權分級</span>
                <span style="font-size:0.72rem;color:#64748b;">${tdcc.date || ""}</span>
              </div>
              <div style="display:flex;flex-direction:column;gap:8px;">${rowsHtml}</div>
            </div>`;
        })() : "";

        if (!ownCard && !distCard) return "";
        return `<div class="grid-2" style="margin-top:12px;">${ownCard}${distCard}</div>`;
      })()}`
    : "";

  const fundBlock = (val || rev)
    ? `
      <div class="grid-2" style="margin-top:14px;">
        <div>
          <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:8px;">
            <span style="font-weight:600;color:var(--muted);white-space:nowrap;">估值指標${val?.date ? `｜${val.date}` : ""}</span>
            ${val && val.pe > 0 ? `<span style="font-size:0.72rem;color:#64748b;white-space:nowrap;flex-shrink:0;">點卡片看歷史</span>` : ""}
          </div>
          ${val ? `
          <div class="kpi-grid">
            <div ${val.pe > 0 ? `class="kpi kpi-clickable" onclick="openFundHistModal('${extra.code || ""}','pe')" title="點擊查看近 1 年每月本益比柱狀圖"` : `class="kpi"`}>
              <div class="kpi-label" style="display:flex;justify-content:space-between;align-items:center;gap:6px;"><span>本益比 (PE)</span>${val.pe > 0 ? KPI_HIST_BADGE : ""}</div>
              <div class="kpi-value neutral">${val.pe > 0 ? fmtNum(val.pe, 2) : "-"}</div>
              <div class="kpi-sub">股價淨值比 (PB) ${val.pb > 0 ? fmtNum(val.pb, 2) : "-"}</div>
            </div>
            <div class="kpi">
              <div class="kpi-label">現金殖利率</div>
              <div class="kpi-value up">${val.yield_pct > 0 ? `${fmtNum(val.yield_pct, 2)}%` : "-"}</div>
              <div class="kpi-sub">${rev && rev.industry ? `產業：${rev.industry}` : ""}</div>
            </div>
          </div>` : `<div class="status-note">此標的無本益比／殖利率資料（如 ETF）。</div>`}
        </div>
        <div>
          <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:8px;">
            <span style="font-weight:600;color:var(--muted);white-space:nowrap;">月營收${rev?.ym ? `｜${rev.ym}` : ""}</span>
            ${rev ? `<span style="font-size:0.72rem;color:#64748b;white-space:nowrap;flex-shrink:0;">點卡片看歷史</span>` : ""}
          </div>
          ${rev ? `
          <div class="kpi-grid">
            <div class="kpi kpi-clickable" onclick="openFundHistModal('${extra.code || ""}','rev')" title="點擊查看近 12 個月營收柱狀圖與明細">
              <div class="kpi-label" style="display:flex;justify-content:space-between;align-items:center;gap:6px;"><span>單月營收</span>${KPI_HIST_BADGE}</div>
              <div class="kpi-value neutral">${fmtNum(kToYi(rev.revenue_k), 2)} 億</div>
              <div class="kpi-sub">${fmtNum(rev.revenue_k)} 仟元</div>
            </div>
            <div class="kpi kpi-clickable" onclick="openFundHistModal('${extra.code || ""}','rev')" title="點擊查看近 12 個月營收柱狀圖與明細">
              <div class="kpi-label" style="display:flex;justify-content:space-between;align-items:center;gap:6px;"><span>年增率 (YoY)</span>${KPI_HIST_BADGE}</div>
              <div class="kpi-value ${clsOf(rev.yoy_pct)}">${fmtSigned(rev.yoy_pct, 2, "%")}</div>
              <div class="kpi-sub">月增率 (MoM) <span class="${clsOf(rev.mom_pct)}">${fmtSigned(rev.mom_pct, 2, "%")}</span></div>
            </div>
          </div>` : `<div class="status-note">此標的無月營收資料（如 ETF）。</div>`}
        </div>
      </div>`
    : "";

  const newsList = Array.isArray(extra.news) ? extra.news : [];
  const escA = (s) => String(s || "").replace(/"/g, "&quot;");
  const newsBlock = newsList.length
    ? `
      <div style="margin-top:14px;">
        <div style="font-weight:600;margin-bottom:8px;color:var(--muted);">📢 最新重大訊息（${newsList.length} 則，點主旨看全文）</div>
        <div style="display:flex;flex-direction:column;gap:6px;">
          ${newsList.map((n) => {
            const dtLabel = `${n.date ? n.date.slice(5).replace("-", "/") : ""} ${n.time || ""}`.trim();
            const fullTxt = `${n.date || ""} ${n.time || ""}\n${n.subject || ""}\n\n${n.body || ""}`.trim();
            return `
            <div class="kpi" style="padding:8px 12px;cursor:pointer;display:flex;align-items:baseline;gap:8px;"
                 onclick="openReasonModal(this.dataset.rtitle, this.dataset.rbody)"
                 data-rtitle="${escA(`${extra.code}｜重大訊息（${dtLabel}）`)}"
                 data-rbody="${escA(fullTxt)}">
              <span style="color:#fcd34d;font-size:0.76rem;white-space:nowrap;font-weight:600;">${dtLabel || "-"}</span>
              <span style="font-size:0.84rem;color:var(--text);line-height:1.4;">${n.subject || "(無主旨)"}</span>
            </div>`;
          }).join("")}
        </div>
      </div>`
    : "";

  return {
    chips: extraBlock,
    fund: fundBlock || `<div class="status-note">此標的查無估值或月營收資料。</div>`,
    news: newsBlock || `<div class="status-note">📢 今日無重大訊息。</div>`,
  };
}

let activeEventsCode = "";
let activeEventsNews = [];

function openStockEventNews(idx) {
  const it = activeEventsNews[idx];
  if (!it) return;
  const meta = [it.date, it.source].filter(Boolean).join(" ｜ ");
  const summaryText = it.summary
    ? it.summary
    : "（此則新聞來源未提供內文摘要，可點擊下方「前往原文網頁」閱讀完整內容。）";
  openReasonModal("📰 新聞摘要", `${it.title}\n${meta ? `\n${meta}` : ""}\n\n${summaryText}`, it.url || "");
}

function renderStockEvents(data, name = "") {
  const box = document.getElementById("stockEventsPanel");
  if (!box) return;
  const alerts = Array.isArray(data.alerts) ? data.alerts : [];
  const cal = Array.isArray(data.calendar) ? data.calendar : [];
  const news = Array.isArray(data.news) ? data.news : [];
  activeEventsNews = news;
  const esc = escapeHtml;
  const escA = (v) => String(v || "").replace(/"/g, "&quot;");

  const alertHtml = alerts.map((a) => {
    const red = a.level === "disposal";
    const bg = red ? "rgba(239,68,68,0.14)" : "rgba(245,158,11,0.14)";
    const bd = red ? "rgba(239,68,68,0.55)" : "rgba(245,158,11,0.55)";
    const fg = red ? "#fca5a5" : "#fcd34d";
    return `
      <div style="padding:8px 12px;border-radius:8px;background:${bg};border:1px solid ${bd};cursor:pointer;margin-bottom:6px;"
           onclick="openReasonModal(this.dataset.t, this.dataset.b)"
           data-t="${escA(`${data.code}｜${a.label}`)}" data-b="${escA(`${a.date || ""}\n${a.text || ""}\n\n${a.detail || ""}`.trim())}">
        <span style="color:${fg};font-weight:700;font-size:0.84rem;">⚠️ ${esc(a.label)}</span>
        <span style="color:var(--muted);font-size:0.78rem;margin-left:6px;">${esc(a.date || "")}</span>
        <div style="font-size:0.8rem;color:var(--text);margin-top:2px;line-height:1.4;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;">${esc(a.text || "")}</div>
      </div>`;
  }).join("");

  const calHtml = cal.length ? `
    <div class="kpi" style="padding:10px 12px;margin-bottom:12px;">
      <div style="font-weight:600;margin-bottom:6px;color:var(--muted);font-size:0.84rem;">📅 近期行事曆</div>
      ${cal.map((c) => {
        const det = String(c.detail || "");
        const isLong = det.length > 26;
        const clickAttr = isLong ? ` onclick="const s=this.querySelector('.cal-det');const ic=this.querySelector('.cal-ic');const exp=s.dataset.exp==='1';s.dataset.exp=exp?'0':'1';s.style.whiteSpace=exp?'nowrap':'normal';s.style.overflow=exp?'hidden':'visible';s.style.textOverflow=exp?'ellipsis':'clip';if(ic)ic.textContent=exp?'▾':'▴';" style="display:flex;gap:8px;align-items:baseline;padding:4px 0;font-size:0.83rem;cursor:pointer;"` : ` style="display:flex;gap:8px;align-items:baseline;padding:4px 0;font-size:0.83rem;"`;
        const detStyle = isLong ? "color:var(--text);line-height:1.4;min-width:0;flex:1;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;" : "color:var(--text);line-height:1.4;min-width:0;flex:1;";
        return `
        <div${clickAttr}>
          <span style="color:#7dd3fc;font-weight:600;white-space:nowrap;flex-shrink:0;">${esc(c.date.slice(5).replace("-", "/"))}${c.time ? ` ${esc(c.time)}` : ""}</span>
          <span class="badge" style="font-size:0.7rem;padding:1px 6px;white-space:nowrap;flex-shrink:0;">${esc(c.kind)}</span>
          <span class="cal-det" data-exp="0" style="${detStyle}">${esc(det)}</span>${isLong ? `<span class="cal-ic" style="color:var(--muted);font-size:0.74rem;flex-shrink:0;">▾</span>` : ""}
        </div>`;
      }).join("")}
    </div>` : "";

  const refetchBtn = `<button class="btn-expand" id="btnRefetchNews" onclick="loadStockEvents('${esc(data.code)}','${esc(String(name).replace(/'/g, ""))}',true)">↻ 重抓新聞</button>`;
  const fetchedAt = data.fetched_at ? `<span class="status-note" style="margin:0;font-size:0.74rem;">更新於 ${esc(data.fetched_at)}</span>` : "";
  const newsHead = (label) => `
    <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;margin-bottom:8px;">
      <span style="font-weight:600;color:var(--muted);">${label}</span>
      <span style="display:flex;align-items:center;gap:8px;">${fetchedAt}${refetchBtn}</span>
    </div>`;
  const groupNewsItems = (arr, codeStr, nameStr) => {
    const cleanN = String(nameStr || "").replace(/\s+/g, "");
    const cleanC = String(codeStr || "").trim().toUpperCase();
    const normTokens = (title) => {
      let s = String(title || "").toLowerCase();
      s = s.replace(/[《【\[][^》】\]]{1,12}[》】\]]/g, " ");
      if (cleanN.length >= 2) s = s.split(cleanN.toLowerCase()).join(" ");
      if (cleanC) s = s.split(cleanC.toLowerCase()).join(" ");
      const toks = new Set();
      (s.match(/[a-z0-9]{2,}/g) || []).forEach((w) => toks.add(w));
      const cjk = s.replace(/[^\u4e00-\u9fff]+/g, " ").trim().split(/\s+/);
      for (const seg of cjk) {
        for (let i = 0; i < seg.length - 1; i++) toks.add(seg.slice(i, i + 2));
      }
      return toks;
    };
    const tsOf = (it) => {
      if (it.ts && Number(it.ts) > 0) return Number(it.ts);
      const m = String(it.date || "").match(/^(\d{4}-\d{2}-\d{2})(?:\s+(\d{2}:\d{2}))?/);
      if (!m) return 0;
      const d = new Date(`${m[1]}T${m[2] || "12:00"}:00+08:00`);
      return isNaN(d.getTime()) ? 0 : Math.floor(d.getTime() / 1000);
    };
    const groups = [];
    arr.forEach((it, idx) => {
      const toks = normTokens(it.title);
      const ts = tsOf(it);
      const dayKey = String(it.date || "").slice(0, 10);
      let matched = null;
      for (const g of groups) {
        const closeTime = (ts > 0 && g.ts > 0)
          ? Math.abs(ts - g.ts) <= 24 * 3600
          : (dayKey && dayKey === g.dayKey);
        if (!closeTime) continue;
        let inter = 0;
        toks.forEach((t) => { if (g.toks.has(t)) inter++; });
        const minSz = Math.min(toks.size, g.toks.size);
        const unionSz = toks.size + g.toks.size - inter;
        if (inter >= 3 && minSz > 0 && (inter / unionSz >= 0.22 || inter / minSz >= 0.42)) {
          matched = g;
          break;
        }
      }
      if (matched) {
        matched.related.push({ it, idx });
      } else {
        groups.push({ main: it, mainIdx: idx, toks, ts, dayKey, related: [] });
      }
    });
    return groups;
  };

  const newsGroups = groupNewsItems(news, data.code, name);
  const newsCardHtml = (it, idx, extraRight = "", isSub = false) => `
    <div onclick="openStockEventNews(${idx})"
         style="cursor:pointer;padding:${isSub ? "7px 10px" : "8px 12px"};border-radius:8px;background:${isSub ? "rgba(15,23,42,0.48)" : "rgba(15,23,42,0.72)"};border:1px solid var(--border);"
         onmouseover="this.style.borderColor='#38bdf8'" onmouseout="this.style.borderColor='var(--border)'">
      <div style="display:flex;align-items:center;justify-content:space-between;gap:6px;margin-bottom:2px;">
        <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap;min-width:0;">
          <span style="font-size:0.74rem;color:var(--muted);white-space:nowrap;">${esc(it.date || "-")}</span>
          ${it.source ? `<span class="badge" style="font-size:0.7rem;padding:1px 6px;">${esc(it.source)}</span>` : ""}
        </div>
        ${extraRight}
      </div>
      <div style="font-size:${isSub ? "0.82rem" : "0.86rem"};line-height:1.45;font-weight:${isSub ? "500" : "600"};color:#e2e8f0;">${esc(it.title)}</div>
    </div>`;

  const newsCountLabel = `📰 最新新聞（${newsGroups.length} 則）`;
  const newsHtml = news.length ? `
    ${newsHead(newsCountLabel)}
    <div style="display:flex;flex-direction:column;gap:6px;">
      ${newsGroups.map((g, gi) => {
        const relBtn = g.related.length
          ? `<button type="button" style="background:transparent;border:none;padding:8px 10px 6px 14px;margin:-8px -10px -4px 0;cursor:pointer;flex-shrink:0;display:inline-flex;align-items:center;" onclick="event.stopPropagation();const el=document.getElementById('newsGrpRel_${gi}');const sp=this.querySelector('span');if(!el||!sp)return;const open=el.style.display==='flex';el.style.display=open?'none':'flex';sp.textContent=open?'+${g.related.length}':'− 收合';" title="展開／收合類似報導"><span class="btn-expand" style="pointer-events:none;padding:2px 8px;border-color:rgba(56,189,248,0.45);color:#7dd3fc;">+${g.related.length}</span></button>`
          : "";
        const relList = g.related.length
          ? `<div id="newsGrpRel_${gi}" style="display:none;flex-direction:column;gap:5px;margin:4px 0 2px 12px;padding-left:10px;border-left:2px solid var(--border);">${g.related.map((r) => newsCardHtml(r.it, r.idx, "", true)).join("")}</div>`
          : "";
        return `<div>${newsCardHtml(g.main, g.mainIdx, relBtn, false)}${relList}</div>`;
      }).join("")}
    </div>` : `${newsHead("📰 最新新聞")}<div class="status-note">近期查無 ${esc(name || data.code)} 的相關新聞。</div>`;

  box.innerHTML = `
    ${alertHtml}
    ${calHtml}
    ${newsHtml}`;
}

async function loadStockEvents(code, name = "", forceRefresh = false) {
  const box = document.getElementById("stockEventsPanel");
  if (!box) return;
  activeEventsCode = code;
  const cacheKey = `stock_events_v5:${code}`;
  if (!forceRefresh) {
    const cached = readLocalCache(cacheKey);
    if (cached) {
      renderStockEvents(cached.data, name);
      if (cached.fresh) return;
    }
  }
  const btn = document.getElementById("btnRefetchNews");
  if (forceRefresh && btn) {
    btn.disabled = true;
    btn.textContent = "抓取中...";
  } else if (!box.innerHTML.trim()) {
    box.innerHTML = `<div class="status-note">載入新聞與近期事件中...</div>`;
  }
  const qs = new URLSearchParams();
  if (name) qs.set("name", name);
  if (forceRefresh) qs.set("refresh", "true");
  try {
    const res = await fetch(`/api/stock-events/${encodeURIComponent(code)}${qs.toString() ? `?${qs.toString()}` : ""}`);
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "載入新聞事件失敗");
    writeLocalCache(cacheKey, data, Date.now() + 60 * 60 * 1000);
    if (activeEventsCode === code) renderStockEvents(data, name);
  } catch (err) {
    if (isNavAbortError(err)) return;
    if (activeEventsCode === code && !readLocalCache(cacheKey)) {
      box.innerHTML = `<div class="error-msg">${escapeHtml(err.message)}</div>`;
    }
  }
}

function applyStockExtraParts(extra) {
  const parts = buildStockExtraHtml(extra);
  const cBox = document.getElementById("stockExtraChips");
  const fBox = document.getElementById("stockExtraFund");
  const nBox = document.getElementById("stockExtraNews");
  if (cBox) cBox.innerHTML = parts.chips;
  if (fBox) fBox.innerHTML = parts.fund;
  if (nBox) nBox.innerHTML = parts.news;
}

const stockExtraInflight = new Set();

async function loadStockExtra(code, market, forceRefresh = false) {
  const cBox = document.getElementById("stockExtraChips");
  const fBox = document.getElementById("stockExtraFund");
  const nBox = document.getElementById("stockExtraNews");
  if (!cBox && !fBox && !nBox) return;
  const cacheKey = `stock_extra_v6:${code}:${currentQueryDate || "latest"}`;
  if (!forceRefresh) {
    const cached = readLocalCache(cacheKey);
    if (cached) {
      applyStockExtraParts(cached.data);
      if (cached.fresh) return;
    }
  }
  if (cBox && !cBox.innerHTML) {
    cBox.innerHTML = `<div class="status-note" style="margin-top:8px;">載入當沖與集保大戶中...</div>`;
  }
  if (fBox && !fBox.innerHTML) {
    fBox.innerHTML = `<div class="status-note">載入基本面與月營收中...</div>`;
  }
  if (nBox && !nBox.innerHTML) {
    nBox.innerHTML = `<div class="status-note">載入最新重大訊息中...</div>`;
  }
  if (!forceRefresh && stockExtraInflight.has(cacheKey)) return;  // same request already running
  stockExtraInflight.add(cacheKey);
  const qs = new URLSearchParams({ market: market || "" });
  if (currentQueryDate) qs.set("date", currentQueryDate);
  if (forceRefresh) qs.set("refresh", "true");
  try {
    const res = await fetch(`/api/stock-extra/${encodeURIComponent(code)}?${qs.toString()}`);
    const data = await res.json();
    if (!res.ok) return;
    writeLocalCache(cacheKey, data, Date.now() + 30 * 60 * 1000);
    if (activeKlineCode === code || document.getElementById("stockInput").value.trim().toUpperCase() === code) {
      applyStockExtraParts(data);
    }
  } catch {
  } finally {
    stockExtraInflight.delete(cacheKey);
  }
}

function starButtonLabel(code) {
  const g = loadWatchGroups();
  const matched = g.groups.filter((x) => x.codes.includes(code));
  if (!matched.length) return { saved: false, text: "☆ 加入自選" };
  if (matched.length === 1) return { saved: true, text: `★ ${matched[0].name}` };
  return { saved: true, text: `★ ${matched.length} 組自選` };
}

function buildMiniStarHtml(code) {
  const st = starButtonLabel(code);
  return `<button type="button" class="mini-star${st.saved ? " saved" : ""}" data-mini-star="${escapeHtml(code)}" onclick="event.stopPropagation();openWatchGroupPicker('${escapeHtml(code)}')" title="${st.saved ? "已加入自選（點擊管理）" : "加入自選"}">${st.saved ? "★" : "☆"}</button>`;
}

function buildStarButtonHtml(code) {
  const st = starButtonLabel(code);
  return `<button class="btn-star ${st.saved ? "saved" : ""}" style="white-space:nowrap;flex-shrink:0;" data-star-code="${code}" onclick="openWatchGroupPicker('${code}')">${escapeHtml(st.text)}</button>`;
}

let watchPickCode = "";

function closeWatchGroupPicker() {
  const m = document.getElementById("watchPickModal");
  if (m) m.classList.remove("open");
}

function openWatchGroupPicker(code) {
  const clean = String(code || "").trim().toUpperCase();
  if (!isValidTwCode(clean)) return;
  watchPickCode = clean;
  const m = document.getElementById("watchPickModal");
  if (!m) return;
  document.getElementById("watchPickTitle").textContent = `⭐ ${chipsHistTitleText(clean, "")}`;
  renderWatchGroupPicker();
  m.classList.add("open");
}

function renderWatchGroupPicker() {
  const box = document.getElementById("watchPickList");
  if (!box || !watchPickCode) return;
  const g = loadWatchGroups();
  box.innerHTML = g.groups.map((grp, i) => {
    const has = grp.codes.includes(watchPickCode);
    return `
      <button type="button" onclick="toggleWatchlistInGroup('${watchPickCode}', ${i})"
        style="display:flex;align-items:center;justify-content:space-between;gap:8px;width:100%;padding:9px 12px;border-radius:8px;cursor:pointer;text-align:left;
               background:${has ? "rgba(245,158,11,0.14)" : "rgba(15,23,42,0.7)"};
               border:1px solid ${has ? "rgba(245,158,11,0.55)" : "var(--border)"};
               color:${has ? "#fcd34d" : "var(--text)"};font-weight:${has ? "700" : "500"};font-size:0.88rem;">
        <span>${has ? "★" : "☆"} ${escapeHtml(grp.name)}</span>
        <span style="font-size:0.75rem;color:var(--muted);">${grp.codes.length}/25</span>
      </button>`;
  }).join("");
}

function toggleWatchlistInGroup(code, groupIdx) {
  const c = String(code || "").trim().toUpperCase();
  if (!isValidTwCode(c)) return;
  const g = loadWatchGroups();
  const idx = Math.min(Math.max(Number(groupIdx) || 0, 0), g.groups.length - 1);
  const list = g.groups[idx].codes;
  g.groups[idx].codes = cleanCodes(list.includes(c) ? list.filter((x) => x !== c) : [...list, c]);
  storeWatchGroups(g);
  renderWatchGroupPicker();
  refreshStarButtons();
  renderWatchGroupTabs();
  if (idx === g.active) loadWatchlist(false);
}

