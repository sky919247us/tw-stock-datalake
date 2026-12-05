# API 契約表（46 個端點路徑／51 個 方法＋路徑組合）

後端為 **FastAPI**（錯誤格式為 pydantic `{"detail":[{"type":"string_pattern_mismatch",...}]}`）。
所有端點掛在 `/api/` 之下，皆回 JSON。

認證：`GET /?k=<share_key>` 會種下 `twstock_session=link:<key>:<hash>` 與 `twstock_vid=<id>`（HttpOnly、1 年）。
之後所有 `/api/*` 以 cookie 驗證；無 cookie 回 `401 {"detail":"存取連結已過期或無效，請向管理員索取新的連結"}`。

> 每支端點的實際回應樣本都在 `api-samples/`，欄位名稱可直接對照。

---

## 1. 大盤 ／ 首頁

| 端點 | 方法 | 參數 | 回傳重點 | 上游資料源 |
|---|---|---|---|---|
| `/api/global` | GET | `force_refresh` | `items[]`：`symbol`(Yahoo ticker)、`label`、`price`、`prev`、`change`、`change_pct`、`spark[]`、`spark_ts[]` | **Yahoo Finance**（`NQ=F`、`ES=F`、`YM=F`、`^N225`、`^KS11`、`^HSI`、`TSM`、`^SOX`、`^IXIC`、`TWD=X`、`^VIX`、`GC=F`、`BTC-USD`、`CL=F`、`BZ=F`、`^FVX`/`^TNX`/`^TYX`） |
| `/api/realtime` | GET | — | `taiex`／`tpex`：`price`、`prev`、`open`、`high`、`low`、`change`、`pct`、`time`、`bids[]`、`asks[]` | 證交所盤中即時（MIS）`mis.twse.com.tw/stock/api/getStockInfo.jsp`，指數代號 `tse_t00.tw` / `otc_o00.tw` |
| `/api/pulse` | GET | `force_refresh` | `taiex`、`tpex_index`、`all_sectors[]`（類股漲跌）、漲跌家數 | 證交所收盤 + MIS 盤中（樣本註記「證交所收盤 + 盤中即時 30/37 格」） |
| `/api/market` | GET | `market`、`date` | `twse`/`tpex`.`insti`（foreign/trust/dealer buy·sell·net）、`margin` | TWSE `exchangeReport/BFI82U`、`MI_MARGN`；TPEx 對應 OpenAPI |
| `/api/market-insti-history` | GET | `market=twse\|tpex`、`days` | `days[]`：`date`、`foreign`、`trust`、`dealer_self`、`dealer_hedge`、`dealer`、`total`、`close`（億元） | 同上，逐日累積後存 DB |
| `/api/market-margin-history` | GET | `market`、`days` | `days[]`：`date`、`change`、`balance`、`close`（億元） | TWSE `MI_MARGN` / TPEx 融資融券 |
| `/api/market-futures-history` | GET | `days` | `days[]`：`date`、`foreign_oi`、`foreign_trade`、`trust_*`、`dealer_*`、`close` | **期交所 TAIFEX** 三大法人期貨 |
| `/api/futures` | GET | `date` | `insti`（`trade_long/short/net`、`oi_long/short/net`）、各盤別台指期報價 | TAIFEX 日報 + MIS 期貨即時 |
| `/api/live-quotes` | GET | `items=2330,2317` | `quotes{code:{close,pct,prev,change,limit_up,limit_down,date}}`、`sources` | 證交所 MIS |
| `/api/rankings` | GET | `market=twse\|tpex`（**小寫**）、`kind`、`days` | `insti_rankings.{total,foreign,trust,dealer}.{buy,sell}[]`、`margin_rankings` | TWSE/TPEx 個股法人買賣超日報 |
| `/api/subsectors` | GET | `force_refresh` | `sectors[]`：`name`、`pct`、`turnover_b`、`stocks[]`（含 `limit_up`/`limit_down`） | 證交所收盤 + 自建次產業分類表 |
| `/api/sector-stocks/{name}` | GET | — | 該類股成分股；查無回 `{"detail":"找不到「X」類股代碼對應"}` | 自建對照表 |
| `/api/us-heatmap` | GET | `force_refresh` | `groups[]`：`name`、`avg_pct`、`stocks[]`（`symbol`、中文 `name`、`weight`） | **Yahoo Finance** 美股報價 + 自建權重表 |
| `/api/intraday-radar` | GET | `force_refresh` | `limit_up[]`、`limit_down[]`、爆量／逼近漲停清單；`vol_ratio`、`touched_limit_up` | 證交所 MIS 全市場快照 |

## 2. 個股

| 端點 | 參數 | 回傳重點 | 上游資料源 |
|---|---|---|---|
| `/api/stock/{code}` | `date` | `code`、`name`、`market`、`insti{...}`、`margin{...}` | TWSE/TPEx 個股日報 |
| `/api/kline/{code}` | `interval=^(1d\|1wk\|1mo)$`、`range=^(3mo\|6mo\|1y\|2y\|5y\|10y\|max)$` | OHLCV | **Yahoo Finance** `chart/{code}.TW`（參數名與 Yahoo 完全一致，是直接轉打） |
| `/api/intraday/{code}` | — | `symbol:"2330.TW"`、`points[]{t,m,p,v}`、`prev_close`、`high`、`low` | **Yahoo Finance** chart 1m（前端註記「Yahoo 台股，約延遲 1 秒」） |
| `/api/stock-chips-history/{code}` | `days` | `days[]`：`foreign`、`trust`、`dealer`、`total`、`margin`、`short`、`day_trading`、`close`（張） | TWSE/TPEx 逐日彙整（DB） |
| `/api/stock-brokers/{code}` | `period=1\|5\|20`、`side` | `source_url`、`buy_total`、`sell_total`、`buy_avg_cost`、`top_buy[]`、`top_sell[]` | **MoneyDJ**：`https://kgieworld.moneydj.com/z/zc/zco/zco_{code}_{period}.djhtm`（原站直接存 URL，確認） |
| `/api/stock-extra/{code}` | — | `day_trading{...}`、`tdcc{total_holders,gt1000_pct,...}`、`sources` | TWSE 當沖日報 + **集保 TDCC** 股權分散表 |
| `/api/stock-fundamentals/{code}` | `force_refresh` | `revenues[]`（`ym`、`rev_k`、`mom_pct`、`yoy_pct`、`cum_yoy_pct`）、EPS | **公開資訊觀測站 MOPS** 月營收 ＆ 財報 |
| `/api/stock-pe-history/{code}` | — | `months[]`：`close`、`ttm_eps`、`pe` | MOPS EPS + 收盤價自算 |
| `/api/stock-dividends/{code}` | — | `symbol:"2330.TW"`、`events[]`：`ex_date`、`cash_div`、`pre_close`、`yield_pct`、`fill_days`、`fill_date` | **Yahoo Finance** dividends event + 自算填息天數 |
| `/api/stock-events/{code}` | — | `alerts[]`、`calendar[]`、`news[]`（`source` 欄見下） | 新聞聚合：`yahoo_tw`、聯合新聞網、經濟日報、CMoney、鉅亨、MSN…（推測為 **Yahoo 新聞搜尋／Google News RSS**，未確認確切端點） |
| `/api/stock-reports/{code}` | — | `items[]`：`title`、`source`、`date`、`url`、`summary`（目標價／外資報告） | 同新聞聚合 |
| `/api/stock-ptt/{code}` | `days` | `search_url`、`posts[]`：`title`、`url`、`push`、`author`、`date` | **PTT Stock 板**：`https://www.ptt.cc/bbs/Stock/search?q={code}` |
| `/api/etf-holdings/{code}` | `force_refresh` | `holdings[]`：`code`、`name`、`weight`、`lots`、`shares` | 各投信官網持股明細 |
| `/api/etf-nav/{code}` | — | `price`、`nav`、`premium_pct`、`prev_nav`、`aum_b` | 投信即時預估淨值頁 |
| `/api/active-etf/{code}` | `force_refresh` | `added[]`、`reduced[]`、`removed[]`（含 `diff_lots`、`diff_weight`、`tag`） | 主動式 ETF 每日持股，昨今比對 |

## 3. 選股 ／ 事件

| 端點 | 回傳重點 | 上游 |
|---|---|---|
| `/api/chip-screens` | `rules{foreign_streak_days:6,trust_streak_days:4,streak_min_lots:300,...}`、`streaks[]` | 自家 DB 的籌碼歷史運算 |
| `/api/tech-screens` | `items[]`：`flags[]`（`volx2`、`bias5_up`、`kd_gold`、`macd_up`、`ma20`）、`bias5`、`kd{k,d}` | 自家 DB 的價量歷史運算 |
| `/api/alerts` | `twse`/`tpex`：`at_risk[]`、`notice[]`、`disposal[]`（含處置原因全文） | TWSE／TPEx 注意處置公告 |
| `/api/calendar` | `events[]`：`date`、`time`、`cat`（`exdiv`／`us`…）、`title`、`detail` | 除權息行事曆 + 美國經濟數據行事曆 |
| `/api/conferences` | `items[]` 法說會 | MOPS 法說會行事曆 |
| `/api/ptt-hot` | `title`、`url`、`total_pushes`、`bull_total`、`bear_total`、`boom_posts[]`、個股提及排行 | **PTT Stock 板**爬蟲 |
| `/api/ptt-article` | `path=` | 單篇內文／推文 | PTT |

## 4. 自選股 ／ 使用者

| 端點 | 方法 | 說明 |
|---|---|---|
| `/api/me` | GET | `{"role":"guest\|admin","exp":<epoch>,"cloud_watch":bool}` |
| `/api/watchlist?codes=` | GET | 批次查多檔法人買賣超，回 `items[]` + `sources` |
| `/api/my-watchlist` | GET / PUT | 雲端自選清單（需 `cloud_watch`） |

## 5. 管理員後台

| 端點 | 方法 | 說明 |
|---|---|---|
| `/api/usage` | GET | 使用量統計 |
| `/api/tab-stats` | GET | 各分頁點擊統計 |
| `/api/track-tab` | POST | 回報分頁點擊 |
| `/api/shares` | GET / POST | 分享連結清單／建立 |
| `/api/shares/{id}` | PATCH / DELETE | 改每日上限、人數上限、重設今日次數／刪除 |
| `/api/feedback` | GET / POST | 問題回報 |
| `/api/feedback/{id}` | PATCH / DELETE | 標記已處理／刪除 |

---

## 上游免費 API 一覽（照抄用）

| 來源 | 基底 URL | 用途 | 確認程度 |
|---|---|---|---|
| Yahoo Finance chart | `https://query1.finance.yahoo.com/v8/finance/chart/{symbol}` | 國際指標、K 線、分時、配息 | 高（回應中出現 `NQ=F`、`2330.TW`、Yahoo 專屬 `interval`/`range` 參數值） |
| 證交所 MIS 盤中即時 | `https://mis.twse.com.tw/stock/api/getStockInfo.jsp?ex_ch=tse_2330.tw` | 即時價、五檔、漲跌停、即時雷達 | 高（前端標示「證交所盤中即時系統」） |
| TWSE OpenAPI／日報 | `https://www.twse.com.tw/rwd/zh/fund/BFI82U`、`T86`、`MI_MARGN`、`exchangeReport/*` | 法人、融資、收盤、當沖 | 高 |
| TPEx OpenAPI | `https://www.tpex.org.tw/openapi/v1/...` | 上櫃對應資料 | 高 |
| 期交所 TAIFEX | `https://www.taifex.com.tw/cht/3/futContractsDate` | 三大法人期貨未平倉 | 高 |
| MoneyDJ 分點 | `https://kgieworld.moneydj.com/z/zc/zco/zco_{code}_{period}.djhtm` | 主力分點買賣 | **已確認**（API 回應直接附 `source_url`） |
| 集保 TDCC | `https://opendata.tdcc.com.tw/getOD.ashx?id=1-5` | 股權分散表 | 中 |
| 公開資訊觀測站 MOPS | `https://mopsov.twse.com.tw/mops/web/...` | 月營收、EPS、法說會 | 中 |
| PTT Stock 板 | `https://www.ptt.cc/bbs/Stock/index.html`、`/search?q=` | 閒聊熱度、個股討論 | **已確認**（前端直接連這些 URL） |
| 新聞聚合 | Yahoo 新聞／Google News RSS（**未確認**） | 個股新聞、目標價報告 | 低，只能從 `source` 欄推斷 |

### 快取策略（從前端 expiry 邏輯逆推）
前端有 `getSmartExpireAt` / `pulseExpireAt` / `getFuturesExpireAt`，依台股盤中（09:00–13:30）、收盤後（14:20 期貨、15:00 法人、21:00 信用交易）切換 TTL；`localStorage` 前綴 `twstock_v5:`，個股／K 線快取上限 20 筆。後端亦有「資料庫備份 YYYY-MM-DD（交易所抓取失敗）」的 fallback 機制——抓取失敗時回落到 DB 最後一筆並在 `sources` 標註。這個降級設計建議照抄。
