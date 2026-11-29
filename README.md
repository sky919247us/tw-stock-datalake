# tw-stock-datalake：台股 ETF 換股雷達

台股全市場資料管線（TWSE／TPEx → Cloudflare R2），以及 0050、009816 成分股季審預測、時機參考與通知。

網頁：https://sky919247us.github.io/tw-stock-datalake/

> 本專案僅供研究，非投資建議。

## 目前內容

| 模組 | 說明 |
|---|---|
| `src/tw50/calendar.py` | 季審時間軸：截止日、公告日、執行日、生效日 |
| `src/tw50/fetch.py` | TWSE 收盤價（MI_INDEX）與發行股數（t187ap03_L） |
| `src/tw50/rank.py`、`rules.py` | 調整前總市值排名、緩衝區（40／61）、固定 50 檔、候補 |
| `src/tw50/predict.py` | `python -m tw50.predict --cutoff 2026-11-23 --quarter 2026Q4` |
| `src/tw50/event_study.py` | 納入股公告→執行日的超額報酬 |
| `data/announcements.csv` | 2013–2026 歷次納入／刪除（來源：維基百科「臺灣50指數」，2025Q3 起與官方公告核對） |

## 開發

```bash
pip install -e .   # 或 pip install pandas pyyaml requests pytest
python -m pytest
```

## 自動化（GitHub Actions）

| workflow | 時間（台灣） | 內容 |
|---|---|---|
| 資料管線 | 平日 19:30／每天 02:00 | 抓當日全市場資料 → R2；續補 2013 年起歷史；品質檢查 |
| 成分股與休市日更新 | 週二至週六 08:00 | 0050、009816 每日持股；變動時對答案、推播、寫回公告紀錄；休市日表 |
| 更新網頁與通知 | 平日 18:30 | 重算預測、被動資金估算、部署網頁、Telegram／LINE |

## 查詢資料（DuckDB）

```bash
python -m datalake.query "SELECT * FROM price WHERE code='2330' ORDER BY date DESC LIMIT 5"
```
需要環境變數 `R2_ACCOUNT_ID`、`R2_ACCESS_KEY_ID`、`R2_SECRET_ACCESS_KEY`、`R2_BUCKET`。view：`price`、`insti`、`valuation`、`shares`。

## 待辦

- 用 R2 歷史發行股數重跑 2013–2026 回測（等歷史回補完成）
- 0050 流通率估算、全額交割股；009816 流動性篩選與財報四季獲利

## 已知限制

- 發行股數使用最新快照，套用到歷史日期是近似值
- 流通率資料尚未取得，預設全部通過
- 2026Q3 回測：刪除名單與官方不符（規則擠出京元電子，官方擠出世芯-KY），原因待查
