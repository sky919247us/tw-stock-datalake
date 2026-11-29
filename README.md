# tw-stock-datalake

台股全市場資料管線（TWSE／TPEx → Cloudflare R2），以及台灣50（0050）成分股調整預測器。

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

## 規劃中

- 每日 GitHub Actions 抓 TWSE／TPEx 全市場資料 → Parquet → Cloudflare R2
- DuckDB 查詢層
- 流通率、流動性、處置股納入預測模型

## 已知限制

- 發行股數使用最新快照，套用到歷史日期是近似值
- 流通率資料尚未取得，預設全部通過
- 2026Q3 回測：刪除名單與官方不符（規則擠出京元電子，官方擠出世芯-KY），原因待查
