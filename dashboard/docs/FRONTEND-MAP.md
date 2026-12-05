# 前端模組對照表

原檔 `index.html` 的 `<script>` 區塊（第 1960–11355 行，9,396 行）切成 24 個檔案。

> **重要**：原始 JS **沒有任何 closure 包裹**，全部是 top-level 宣告（`function` / `let` / `const`）。
> classic script 之間共用 global lexical scope，所以依序載入後行為完全一致。
> **不要改成 `type="module"`**，會讓 HTML 裡的 `onclick="switchMainTab(...)"` 全數失效。
> 新增檔案時也請維持編號順序，立即執行的程式碼（如第 24 檔尾端的 IIFE）必須留在最後。

| 檔案 | 原始行號 | 內容 |
|---|---|---|
| `01-core-time.js` | 1–124 | 全域狀態、`pagehide`/`pageshow`、台灣時區工具、各類快取過期時間計算 |
| `02-futures.js` | 125–533 | 期貨分頁、三大法人期貨歷史 modal、日／夜／全時段切換 |
| `03-cache.js` | 534–665 | localStorage 快取讀寫、LRU 逐出、stale 標記、`showError` |
| `04-market-insti-margin.js` | 666–1208 | 大盤法人／融資卡片與 60 日歷史 modal、分市場渲染 |
| `05-stock-search-shell.js` | 1209–1507 | 個股查詢主流程、K 線／分時外殼 HTML、MA 設定 |
| `06-stock-chips-history.js` | 1508–1896 | 個股籌碼歷史 modal（TDCC／當沖／法人三種模式圖表） |
| `07-stock-fund-modal.js` | 1897–2350 | 基本面歷史 modal、EPS 變化格式化 |
| `08-stock-panels-watchstar.js` | 2351–2934 | 籌碼／extra 面板 HTML、新聞事件、自選星號與群組選擇器 |
| `09-stock-brokers-etf-reports.js` | 2935–3511 | 主力分點、ETF 淨值與持股、目標價報告 |
| `10-stock-fund-div-subtabs.js` | 3512–4238 | 營收／EPS bar chart、配息填息、8 個子分頁切換、PTT 面板 |
| `11-kline-intraday-chart.js` | 4239–4839 | 分時圖繪製、K 線載入、MA/KD/MACD 計算、lightweight-charts 繪製 |
| `12-rankings.js` | 4840–5143 | 法人／融資買賣超排行、排序、展開、原因 modal |
| `13-alerts.js` | 5144–5345 | 注意／處置／預警股 |
| `14-sparkline-modal.js` | 5346–5581 | SVG sparkline 與走勢 modal（含台指期） |
| `15-ticker-bar-realtime.js` | 5582–6009 | 國際指標跑馬燈、拖曳排序、即時五檔、漲跌停價計算、tick size |
| `16-global-pulse.js` | 6010–6204 | `/api/global`、大盤脈動、熱度配色 |
| `17-heatmap-ptt.js` | 6205–6682 | 類股熱力圖、PTT 股板閒聊、美股熱力圖 |
| `18-treemap-subsectors.js` | 6683–6960 | treemap 矩形計算、次產業熱力圖、即時報價套用 |
| `19-calendar-conferences.js` | 6961–7274 | 行事曆、法說會篩選 |
| `20-watchlist.js` | 7275–7782 | 自選股群組、雲端同步、匯出入、兩種檢視模式 |
| `21-admin-share-feedback.js` | 7783–8290 | 管理員後台、分享連結管理、問題回報、資料源 debug 行、`initAuthUI` |
| `22-sections-active-etf.js` | 8291–8502 | 區塊摺疊狀態、主動式 ETF 持股異動 |
| `23-screens-radar.js` | 8503–9021 | 籌碼選股、技術面選股、複合交集、盤中即時雷達 |
| `24-tablesort-tabs-boot.js` | 9022–9396 | 通用表格排序、分頁切換與懶載入、啟動 IIFE |

## 第三方相依

| 套件 | 版本 | 用途 |
|---|---|---|
| lightweight-charts | 4.2.0 | K 線蠟燭圖與 KD/MACD 副圖 |
| SortableJS | 1.15.6 | 指標跑馬燈長按拖曳排序 |

兩者皆由 jsDelivr CDN 載入；要自託管的話下載後改 `index.html` 的 `<script src>` 即可。
分時走勢圖、sparkline、營收／EPS bar、treemap 全是**自繪 SVG**，沒有額外相依。
