# 看盤儀表板（dashboard/）

前端照 tw-stock-dashboard 原站設計（`frontend/`，未改樣式），後端 FastAPI（`backend/`），
歷史資料改讀本 repo 的 R2 datalake（`backend/app/datalake_store.py`、`analytics.py`）。

## 本機執行

```powershell
cd dashboard/backend; pip install -r requirements.txt
$env:R2_ACCOUNT_ID="..."; $env:R2_ACCESS_KEY_ID="..."; $env:R2_SECRET_ACCESS_KEY="..."; $env:R2_BUCKET="..."
uvicorn app.main:app --port 8000
```
或 `$env:DATALAKE_LOCAL="D:/lake"` 讀本機 Parquet。開 http://127.0.0.1:8000

## 預先計算

資料管線（`.github/workflows/data.yml`）每日抓完後執行 `backend/precompute.py`，
把法人排行、籌碼選股、技術選股寫成 R2 的 `dashboard/*.json`。後端先讀這些 JSON，讀不到才現算，
因此 Cloud Run 用 512 MiB 就夠。

## 部署到 Cloud Run（你需要自己做的步驟）

1. 建 GCP 專案、啟用帳單，安裝 gcloud 並登入：`gcloud auth login`、`gcloud config set project <專案ID>`
2. 建映像倉庫（只需一次），再在 repo 根目錄建映像：

```powershell
gcloud artifacts repositories create web --repository-format=docker --location=asia-east1
```

```powershell
gcloud builds submit --config dashboard/cloudbuild.yaml .
```

3. 部署：

```powershell
gcloud run deploy tw-dashboard --image asia-east1-docker.pkg.dev/<專案ID>/web/tw-dashboard --region asia-east1 --memory 512Mi --cpu 1 --min-instances 0 --max-instances 2 --allow-unauthenticated --set-env-vars "R2_ACCOUNT_ID=...,R2_ACCESS_KEY_ID=...,R2_SECRET_ACCESS_KEY=...,R2_BUCKET=..."
```
建議 R2 用**唯讀**的 API token；密鑰可改放 Secret Manager（`--set-secrets`）。
4. 把部署得到的網址填進 `site/index.html` 的 `DASHBOARD_URL`。

注意：目前後端沒有登入驗證，`--allow-unauthenticated` 代表知道網址的人都能看。

## 端點進度

| 狀態 | 端點 |
|---|---|
| 開箱即用（Yahoo／MIS） | global、live-quotes、realtime、kline、intraday、stock-dividends |
| 已接 datalake | stock-chips-history（無融資券／當沖）、rankings（僅上市；無融資排行）、chip-screens、tech-screens |
| 待做（回 501） | stock、stock-extra、fund、pe-history、events、reports、stock-ptt、etf-*、market*、futures、pulse、subsectors、us-heatmap、intraday-radar、alerts、calendar、conferences、後台 |

已知限制：`insti` view 只有上市（tpex_insti 未進 view）；漲跌停價為 ±10% 近似。
