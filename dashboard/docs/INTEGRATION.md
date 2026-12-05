# 整合到你現有的看盤網站

## 路線 A：整頁掛進去（最省事）

把 `frontend/` 整包丟進你的靜態目錄，例如掛在 `/chips/`：

1. `index.html` 的三個相對路徑 `css/app.css`、`js/*.js` 本來就是相對的，放在子目錄即可運作。
2. 後端把 `/api/*` 指到本專案的 router（見下）。若你的站 API 前綴不同，改前端的 `API_BASE`：
   目前前端是硬寫 `/api/...`，最小改動是在 `01-core-time.js` 開頭加
   `const API_BASE = "/chips/api";`，再用編輯器把 `` `/api/ `` 批次換成 `` `${API_BASE}/ ``（共 48 處）。

## 路線 B：只取需要的分頁

每個分頁是獨立的 `<section id="tabXxx">` 加上對應的 JS 檔，相依性很乾淨：

- 只要**個股 K 線**：`index.html` 留 `#tabStock`，JS 留 `01、03、05、06、07、08、09、10、11、24`。
- 只要**法人／融資**：留 `01、03、04、12、24`。
- 只要**首頁跑馬燈**：留 `01、03、14、15、16、24`。

每個檔案都是純 top-level 宣告，少載入某個檔只會讓對應的 `onclick` 找不到函式，不會連鎖壞掉。

## 後端接你的資料庫

1. 實作 `backend/app/db.py` 的 `Store` 介面（SQLAlchemy／asyncpg／你現有的 DAO 都行）。
2. 啟動時呼叫：

```python
from app.db import use_store
from app.routers import market, stock, screens, user

use_store(MyStore())
for r in (market.router, stock.router, screens.router, user.router):
    my_app.include_router(r, prefix="/api")
```

3. 回 `501` 的端點依 `api-samples/<name>.json` 的欄位補完。

### 你的 DB 需要哪些表

| 表 | 欄位 | 餵給哪些端點 |
|---|---|---|
| `daily_chips` | code, date, foreign, trust, dealer, total, margin, short, day_trading, close | `/stock-chips-history`、`/chip-screens`、`/rankings` |
| `daily_prices` | code, date, open, high, low, close, volume | `/tech-screens`、`/stock-pe-history`、填息計算 |
| `market_insti` | market, date, foreign, trust, dealer_self, dealer_hedge, total, close | `/market`、`/market-insti-history` |
| `market_margin` | market, date, change, balance, close | `/market-margin-history` |
| `futures_insti` | date, foreign_oi/trade, trust_*, dealer_*, close | `/futures`、`/market-futures-history` |
| `stock_meta` | code, name, market, sector, subsector, is_etf | 全站股名與類股分類 |
| `monthly_revenue` | code, ym, rev_k, mom_pct, yoy_pct, cum_yoy_pct | `/stock-fundamentals` |
| `quarterly_eps` | code, yq, eps | `/stock-fundamentals`、`/stock-pe-history` |
| `etf_holdings` | code, date, holding_code, weight, shares | `/etf-holdings`、`/active-etf` |
| `kv_cache` | key, value(json), expire_at | 所有 `force_refresh` 端點 |
| `user_watchlist` | user_id, payload(json), updated_at | `/my-watchlist` |
| `tab_hits` / `feedback` / `shares` | — | 管理員後台 |

### 排程（原站明顯有這些 cron）

| 時間（台北） | 工作 |
|---|---|
| 盤中每分鐘 | MIS 即時快照 → 盤中雷達、即時報價 |
| 14:20 | 期交所三大法人期貨 |
| 15:00 | TWSE/TPEx 個股三大法人買賣超、收盤行情 |
| 21:00 | 信用交易（融資融券） |
| 每日收盤後 | 技術面／籌碼面選股預運算、ETF 持股比對 |
| 每 10 分鐘 | PTT 股板爬取、新聞聚合 |
| 每週 | 集保 TDCC 股權分散 |

### 降級策略（建議照抄）

原站每支端點都有 `sources` 欄，抓取失敗時回落到 DB 最後一筆並標註
「資料庫備份 2026-11-30（交易所抓取失敗）」，前端會把這行顯示在區塊下方。
`app/db.py` 的 `cache_get`/`cache_set` 就是為這個設計保留的位置。

## 認證

原站用 `?k=<key>` 分享連結種 `twstock_session` cookie。
要改用你自己的登入系統：`config.ENABLE_SHARE_KEY_AUTH=0`，
並改 `routers/user.py` 的 `current_user()` 回你的 user id 與 role。
前端只讀 `/api/me` 的 `{role, exp, cloud_watch}` 三個欄位，`role=="admin"` 才顯示後台。
