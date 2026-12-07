"""台股看盤後端（FastAPI）。

獨立跑：
    cd backend && pip install -r requirements.txt
    uvicorn app.main:app --reload --port 8000

整合進你現有的站：直接 include 這些 router 到你的 FastAPI app，
並呼叫 app.db.use_store(你的 Store 實作)。
"""
import os
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from .config import FRONTEND_DIR
from . import db
from .datalake_store import available, DatalakeStore

if available():
    db.use_store(DatalakeStore())  # 須在匯入 routers 之前，routers 以 from ..db import store 綁定
from .routers import market, stock, screens, user, macro  # noqa: E402

app = FastAPI(title="tw-stock-dashboard", docs_url="/_docs")

for r in (market.router, stock.router, screens.router, user.router, macro.router):
    app.include_router(r, prefix="/api")

@app.middleware("http")
async def _no_stale_frontend(request, call_next):
    """前端 html/js/css 每次都向伺服器驗證（ETag 沒變回 304），避免更新後手機仍跑舊版。"""
    resp = await call_next(request)
    if not request.url.path.startswith("/api/"):
        resp.headers["Cache-Control"] = "no-cache"
    return resp


if os.path.isdir(FRONTEND_DIR):
    app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")
