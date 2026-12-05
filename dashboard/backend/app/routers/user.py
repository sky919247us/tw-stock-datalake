"""使用者／自選股／後台。整合你自己的登入系統時，改 current_user() 即可。"""
from fastapi import APIRouter, Request, Body, HTTPException
from ..db import store
from ..config import VISITOR_COOKIE

router = APIRouter()


def current_user(req: Request) -> tuple[str, str]:
    """回 (user_id, role)。接上你的 auth 後換掉這裡。"""
    return req.cookies.get(VISITOR_COOKIE, "anon"), getattr(req.state, "role", "guest")


@router.get("/me")
async def me(req: Request):
    uid, role = current_user(req)
    return {"role": role, "exp": getattr(req.state, "exp", 0), "cloud_watch": role == "admin"}


@router.get("/watchlist")
async def watchlist(codes: str = ""):
    """批次查多檔法人買賣超（recent.parquet）＋證交所 MIS 報價。"""
    from .. import stock_impl
    return await stock_impl.watchlist(codes.replace("，", ",").split(","))


@router.get("/my-watchlist")
async def my_watchlist(req: Request):
    """前端讀 {data}；Cloud Run 無持久儲存，僅存記憶體（/api/me 的 cloud_watch 為 false 時前端只用 localStorage）。"""
    uid, _ = current_user(req)
    g = store.get_watchlist(uid)
    return {"data": g if g and g.get("groups") else None}


@router.put("/my-watchlist")
async def put_my_watchlist(req: Request, data: dict = Body(...)):
    uid, _ = current_user(req)
    store.put_watchlist(uid, data)
    return {"ok": True}


@router.post("/track-tab")
async def track_tab(req: Request, data: dict = Body(...)):
    uid, _ = current_user(req)
    store.track_tab(uid, str(data.get("tab", "")))
    return {"ok": True}


@router.get("/feedback")
async def list_feedback():
    return {"items": store.list_feedback()}


@router.post("/feedback")
async def add_feedback(data: dict = Body(...)):
    return {"id": store.add_feedback(data)}


@router.patch("/feedback/{fid}")
async def patch_feedback(fid: str, data: dict = Body(...)):
    raise HTTPException(501, "待接資料庫")


@router.delete("/feedback/{fid}")
async def del_feedback(fid: str):
    raise HTTPException(501, "待接資料庫")


# ---- 管理員後台 ------------------------------------------------------------
@router.get("/usage")
async def usage(force_refresh: int = 0):
    raise HTTPException(501, "待接資料庫")


@router.get("/tab-stats")
async def tab_stats():
    raise HTTPException(501, "待接資料庫")


@router.get("/shares")
async def list_shares():
    raise HTTPException(501, "待接資料庫")


@router.post("/shares")
async def create_share(data: dict = Body(...)):
    raise HTTPException(501, "待接資料庫")


@router.patch("/shares/{sid}")
async def patch_share(sid: str, data: dict = Body(...)):
    raise HTTPException(501, "待接資料庫")


@router.delete("/shares/{sid}")
async def delete_share(sid: str):
    raise HTTPException(501, "待接資料庫")
