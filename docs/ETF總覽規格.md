# ETF 總覽（改版「🤖 主動ETF」分頁）規格 — 2026-12-19

範圍、驗收、不做什麼見 scratchpad task-brief-etf.md；本檔是實作契約（後端產出 JSON ↔ 前端）。

## 0. 原則
- 不用 TWSE ETFortune（e添富）任何端點：使用條款禁止爬蟲。
- 每個外部請求間隔 ≥ 0.7 秒、一般瀏覽器 UA、不帶偽造 referer/cookie、失敗不重試超過 3 次（沿用 `tw50.fetch.HTTP` 的 Retry）。
- 無歷史來源的資料（每日淨值、集保分散）從上線日起每日/每週累積，前端註明「自 YYYY-MM-DD 起累積」。
- 分類依「名稱＋追蹤指數＋官方基金類型＋TPEx 標籤」判定；判不出就不標（不硬分）。

## 1. 資料來源
| 項目 | 來源 | 頻率 |
|---|---|---|
| 上市清單 | `https://openapi.twse.com.tw/v1/opendata/t187ap47_L`（基金代號/簡稱/基金類型/追蹤指數/是否含國外成分股/成立日期/上市日期/基金經理人/基金中文名稱/發行單位數）。只保留「當日 lake price 有成交資料、代號 00 開頭」者 | 每日 |
| 上櫃清單 | `POST https://info.tpex.org.tw/api/etfFilter`（body 空；stockNo,stockName,listingDate,indexName,totalAv(億),holders,issuer）＋ 必要時 `POST https://info.tpex.org.tw/api/etfProduct?lang=zh-tw&query={code}`（etfCate, manager, etfHashTags, name）只對新出現代號抓並快取 | 每日 1 請求；明細僅新檔 |
| 行情、報酬、波動、成交量 | lake `price` view（ETF 已含在 twse_price/tpex_price） | 每日 |
| 三大法人 | lake `insti` view | 每日 |
| 即時淨值、折溢價、單位數（規模） | `https://mis.twse.com.tw/stock/data/all_etf.txt`（現有 `stock_impl.etf_nav` 已解析） | 每日存一份快照 |
| 基本資料：經理費、總費用率、配息頻率、成立日、規模、經理人、投資標的、追蹤指數 | MoneyDJ `https://www.moneydj.com/ETF/X/Basic/Basic0004.xdjhtm?etfId={code}.TW`（上櫃也用 .TW；UTF-8） | 輪抓：每日最多 60 檔（最久沒更新者優先、新檔最優先），快取 |
| 持股 | MoneyDJ `Basic0007B`（現有 `etf_holdings_src.parse`） | 股票型/平衡型/主動式每日；債券型每週一 |
| 配息（含發放日） | 上市 `https://www.twse.com.tw/rwd/zh/ETF/etfDiv?response=json`（一次全抓）；上櫃 `POST https://info.tpex.org.tw/api/etfExDivPopup` form `stkNo={code}&lang=zh-tw`（只抓 `tpex_exright_prepost` 列出的近期除息 ETF＋輪抓）；歷史 MoneyDJ `Basic0005`（近 8 次，輪抓同 Basic0004）；除息預告補 TWT48U / tpex_exright_prepost | 每日 |
| 集保股權分散 | `https://opendata.tdcc.com.tw/getOD.ashx?id=1-5`（CSV, UTF-8 BOM；代號需 strip；分級 17=合計） | 每週（週六）存快照 |
| 成分股產業 | `t187ap03_L`（產業別）＋ `mopsfin_t187ap03_O`（SecuritiesIndustryCode）＋ 自建代碼→名稱對照表 | 每週 |

## 2. R2 物件（皆在 `dashboard/` 底下）
累積檔（原始）：
- `active_etf/{code}/{YYYY-MM-DD}.json` 持股快照（沿用現有路徑與格式，擴大到全部 ETF）
- `etf/nav/{YYYY-MM-DD}.json` `{code: {nav, est_nav, close, premium, units}}`
- `etf/tdcc/{YYYY-MM-DD}.json` `{code: [{level, people, shares, pct}]}`
- `etf/cache/basics.json` `{code: {fetched, fee_mgmt, fee_total, div_freq, inception, aum_m, manager, target, index, exchange}}`
- `etf/cache/divs.json` `{code: {fetched, rows:[{ex_date, record_date, pay_date, amount, yield_ann}]}}`
- `etf/cache/meta_tpex.json` TPEx etfProduct 明細快取
- `etf/cache/industry.json` `{stock_code: industry_name}`

產出（前端讀）：
- `etf/universe.json`
- `etf/detail/{code}.json`
- `etf/dividends.json`

## 3. `etf/universe.json`
```json
{"date":"2026-12-18","generated_at":"...","nav_since":"2026-12-19","tdcc_since":"2026-12-19",
 "items":[{
  "code":"00400A","name":"主動國泰動能高息","market":"TWSE","listing_date":"2026-04-09","inception":"2026-03-30",
  "issuer":"國泰投信","index":null,"fund_type":"國內成分證券主動式交易所交易基金(股票)","manager":"梁恩溢",
  "kinds":["股票型","主動式"],            // 股票型/債券型/主動式/槓桿反向/期貨型/平衡型/海外成分（上市/上櫃看 market）
  "themes":["高股息"],                   // 見 §5；一檔可多個，可為空
  "markets":["台灣"],                    // 「各市場」子標籤：台灣/美國/中國/日本/印度/越南/歐洲/韓國/新興市場/全球…
  "bond_tags":[],                        // 債券類子標籤：美債/公司債/投資等級/非投資等級/新興市場債/主權債/金融債/電信債…
  "close":10.28,"chg":-0.93,"chg_pct":-8.30,"volume_lots":42344,
  "est_nav":10.39,"nav":10.40,"premium_pct":-1.06,
  "aum_b":257.3,"holders":123456,"fee_mgmt":0.7,"fee_total":0.92,
  "div_freq":"月配",                     // 月配/雙月配/季配/半年配/年配/不配息/未標示
  "div_ttm":0.66,"yield_ttm":6.42,       // 近 365 天除息合計 / 現價；近一年無配息→null
  "last_div":0.055,"est_yield":7.1,      // 最近一次 × 每年次數 / 現價
  "ret_1m":-5.1,"ret_3m":2.3,"ret_1y":28.12, // 還原配息？否：純價格漲跌（%），資料不足→null
  "vol_1y":18.2,                         // 近 1 年日報酬年化標準差 %，資料<60日→null
  "tsmc_pct":12.3,"top10_pct":55.1,"n_holdings":51, // 持股不可得→null
  "bond_tenor":"20年以上","bond_credit":"投資等級", // 非債券→null；判不出→null
  "is_active":true,"new_listing":true,   // listing_date 在 30 天內
  "age_years":0.7
 }]}
```

## 4. `etf/detail/{code}.json`
```json
{"code":"0050","name":"...","basics":{...universe 同欄位...,"target":"股票型","custodian":null},
 "holdings":{"date":"2026-12-18","rows":[{"code":"2330","name":"台積電","weight":58.1,"lots":123456,"industry":"半導體業"}]},
 "industry":[{"name":"半導體業","weight":70.2,"count":12}],     // 依持股權重加總，非台股/無產業→「其他／海外」
 "changes":[{"date":"2026-12-18","prev_date":"2026-12-17",
             "added":[{"code","name","lots","weight"}],"removed":[...],
             "increased":[{"code","name","delta_lots","lots","weight"}],"decreased":[...]}], // 近 60 個快照日，只列有變動的日子
 "nav":[{"date":"2026-12-18","nav":90.19,"close":90.0,"premium_pct":-0.21}], // 累積起
 "insti":[{"date":"2026-12-18","foreign":-1234,"trust":0,"dealer":56,"total":-1178}], // 張，近 120 交易日
 "tdcc":[{"date":"2026-12-13","holders":4173747,"big400_pct":40.1,"big1000_pct":35.2,"retail_pct":20.3}], // 每週
 "dividends":[{"ex_date":"2026-11-20","pay_date":"2026-12-11","amount":0.28,"yield_ann":4.23}],
 "yield_ttm":4.2,"div_freq":"季配",
 "sources":{"holdings":"...","nav":"...","tdcc":"...","dividends":"..."},
 "notes":["每日淨值自 2026-12-19 起累積", "..."]}
```

## 5. 分類規則（`dashboard/backend/app/etf_classify.py`，純函式＋單元測試）
輸入：code、name、index、fund_type、foreign、tpex_cate、tpex_tags、moneydj_target。
- kinds：
  - 主動式：代號以 A/D 結尾或 fund_type 含「主動式」。
  - 槓桿反向：名稱含「正2/反1/槓桿/反向/2X/-1X」或 fund_type 含「槓桿」「反向」。
  - 期貨型：fund_type/名稱/指數含「期貨」（且非槓桿反向亦可同時屬期貨型）。
  - 債券型：代號 B/D 結尾或 fund_type/cate 含「債」。
  - 平衡型：代號 T 結尾或 fund_type/名稱含「平衡」「多重資產」「收益組合」。
  - 股票型：fund_type 含「股票」或（非上述債/期貨/平衡且 moneydj_target=股票型）。
  - 海外成分：foreign=是，或指數/名稱含海外市場關鍵字。
- themes（關鍵字比對 name＋index＋tags，多選）：AI、半導體、科技、電力基建（電力/電網/基建/公用事業）、金融（金融/銀行/保險，排除「金融債」歸債券類）、高股息（高股息/高息/股息/收益/優息/價值高息）、ESG（ESG/永續/低碳/淨零/公司治理）、電動車（電動車/車用/智能車）、醫療生技（醫療/生技/健康/醫藥）、綠能（綠能/潔淨能源/太陽能/氫能/風電）、航太衛星（航太/衛星/太空/國防）、REITs（REIT/不動產）、黃金原物料（黃金/原油/原物料/礦業/白銀/商品）、各市場（有 markets 子標籤者）、債券類（kinds 含債券型）、特別股（特別股）。
- 規則表放在 Python 常數，前端不另寫一份。

## 6. 前端
- 主分頁按鈕文字改為「📊 ETF總覽」（id 仍為 `tabActiveEtf`，避免動到分享/統計）；`TAB_LABELS` 同步。
- 分頁內子分頁：「ETF總覽」（預設）｜「領息工具」｜「主動式持股進出」（原功能，按鈕改由 universe 中 is_active 的檔動態產生，保留原 6 檔在前）。
- ETF總覽：標題列（共 N 檔、資料日期、自選 N 檔、更新資料）、搜尋（代號/中文）、排序（自選優先/規模/成交量/殖利率/近1年漲跌/折溢價）、分類 chips（全部、自選、上市、上櫃、kinds）、投資方向 chips（附檔數）、「進階細分 ▼」面板（每組單選、可多組疊加、每個選項附檔數＝在目前其他已選條件下的檔數）；卡片網格（見截圖：名稱、☆、代號・市場・類型・發行公司・配息頻率、主題 tag、價格與漲跌、預估淨值、折溢價、成交量、整年殖利率、近1年漲跌；新上市 tag）。
- 點分類 / 方向 chip → `window.open('etf.html?f=<編碼條件>')` 新頁；新頁頂端只有「← 回首頁」與分類標題＋同一套卡片網格與排序。進階細分選好後按「開新頁顯示（N 檔）」。
- 點卡片 → `etf.html?code=XXXX` 單檔頁：基本資料、淨值與折溢價走勢（SVG）、產業分類（橫條）、持股表、成分股進出紀錄、三大法人（近 120 日表＋累計）、大股東動向（每週）、配息紀錄＋整年殖利率。無資料時顯示說明，不空白。
- 領息工具：即將除息 / 即將領息 / 預估殖利率高；配息頻率 chips；月領目標 5千/1萬/2萬/5萬 → 「要買幾張」= ceil(目標×12 ÷ (last_div×每年次數×1000))、「投入成本(萬)」= 張數×1000×close÷10000；欄位可排序；公式顯示在表下。
- 自選：沿用 `20-watchlist.js` 的星號／分組／雲端同步；etf.html 需能載入並使用同一套（localStorage 同源共用）。
- 手機寬度（375px）可用：卡片單欄、chips 可橫向捲動。

## 7. 後端 API（FastAPI，讀 R2 JSON，快取 10 分鐘）
- `GET /api/etf/universe`
- `GET /api/etf/detail/{code}`
- `GET /api/etf/dividends`
- 既有 `/api/active-etf/{code}`、`/api/etf-nav/{code}` 不變。

## 8. 排程
新 workflow `.github/workflows/etf.yml`：週一至五 台灣 20:30、隔日 07:30 備援（UTC `30 12,23 * * 1-5`）＋ workflow_dispatch；週六另跑一次集保/產業（UTC `0 4 * * 6`）。不併入 data.yml（避免和回補搶 concurrency）。腳本 `dashboard/backend/precompute_etf.py`，`--local D:/lake` 可本機跑。失敗用 tools/push.py 通知。
