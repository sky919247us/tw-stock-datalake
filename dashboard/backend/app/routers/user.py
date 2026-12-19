"""使用者／自選股／後台。身分：tw_auth 簽章 cookie（admin 或分享連結 s:<id>），資料存 Firestore（app/userstore.py）。"""
import datetime as dt
import time

from fastapi import APIRouter, Body, HTTPException, Request, Response

from .. import userstore as us

router = APIRouter()
_fails: dict[str, list[float]] = {}
_fb_hits: dict[str, list[float]] = {}


def _ip(req: Request) -> str:
    return (req.headers.get("x-forwarded-for") or (req.client.host if req.client else "")).split(",")[0].strip()


def _rate(bucket: dict, key: str, limit: int, window: int) -> bool:
    """回 True 表示超量。"""
    now = time.time()
    hits = [t for t in bucket.get(key, []) if now - t < window]
    bucket[key] = hits
    return len(hits) >= limit


async def current_user(req: Request) -> dict:
    """{'uid','role','exp','cloud_watch'}；role: admin / friend / guest。"""
    v = us.verify(req.cookies.get(us.AUTH_COOKIE))
    if v:
        sub, exp = v
        if sub == "admin":
            return {"uid": "admin", "role": "admin", "exp": exp, "cloud_watch": bool(us.db())}
        if sub.startswith("s:"):
            sh = await us.get_share(sub[2:])
            if sh and not sh.get("disabled") and sh.get("expires_at", 0) > time.time():
                return {"uid": "share_" + sh["id"], "role": "friend", "exp": int(sh["expires_at"]),
                        "cloud_watch": bool(sh.get("personal") and sh.get("cloud_watch"))}
    return {"uid": "", "role": "guest", "exp": 0, "cloud_watch": False}


async def _admin(req: Request) -> dict:
    u = await current_user(req)
    if u["role"] != "admin":
        raise HTTPException(403, "需要管理員登入")
    if not us.db():
        raise HTTPException(503, "Firestore 暫不可用")
    return u


@router.get("/me")
async def me(req: Request):
    u = await current_user(req)
    return {"role": u["role"], "exp": u["exp"], "cloud_watch": u["cloud_watch"]}


@router.post("/login")
async def login(req: Request, resp: Response, data: dict = Body(...)):
    ip = _ip(req)
    if not us.admin_password():
        raise HTTPException(503, "尚未設定管理員密碼")
    if _rate(_fails, ip, 5, 900):
        raise HTTPException(429, "嘗試次數過多，請 15 分鐘後再試")
    if not us.check_password(str(data.get("password", ""))):
        _fails.setdefault(ip, []).append(time.time())
        raise HTTPException(401, "密碼錯誤")
    exp = int(time.time()) + us.ADMIN_TTL
    resp.set_cookie(us.AUTH_COOKIE, us.sign("admin", exp), max_age=us.ADMIN_TTL, httponly=True,
                    secure=req.url.scheme == "https" or req.headers.get("x-forwarded-proto") == "https", samesite="lax")
    return {"ok": True}


@router.post("/logout")
async def logout(resp: Response):
    resp.delete_cookie(us.AUTH_COOKIE)
    return {"ok": True}


@router.get("/watchlist")
async def watchlist(codes: str = ""):
    """批次查多檔法人買賣超（recent.parquet）＋證交所 MIS 報價。"""
    from .. import stock_impl
    return await stock_impl.watchlist(codes.replace("，", ",").split(","))


@router.get("/my-watchlist")
async def my_watchlist(req: Request):
    u = await current_user(req)
    if not u["cloud_watch"]:
        raise HTTPException(403, "此身分未開啟雲端自選股")
    g = await us.get_watch(u["uid"])
    return {"data": g if g and g.get("groups") else None}


@router.put("/my-watchlist")
async def put_my_watchlist(req: Request, data: dict = Body(...)):
    u = await current_user(req)
    if not u["cloud_watch"]:
        raise HTTPException(403, "此身分未開啟雲端自選股")
    if len(str(data)) > 200_000:
        raise HTTPException(413, "自選股資料過大")
    await us.put_watch(u["uid"], data)
    return {"ok": True}


@router.post("/track-tab")
async def track_tab(data: dict = Body(...)):
    try:
        await us.track_tab(str(data.get("tab", "")))
    except Exception as e:
        print(f"[user] track_tab 失敗: {e!r}")
    return {"ok": True}


@router.get("/feedback")
async def list_feedback(req: Request):
    await _admin(req)
    items = await us.list_feedback()
    return {"items": items, "unresolved": sum(1 for x in items if not x.get("resolved"))}


@router.post("/feedback")
async def add_feedback(req: Request, data: dict = Body(...)):
    ip = _ip(req)
    if _rate(_fb_hits, ip, 10, 3600):
        raise HTTPException(429, "回報太頻繁，請稍後再試")
    if len(str(data.get("message", "")).strip()) < 2:
        raise HTTPException(400, "內容太短")
    u = await current_user(req)
    try:
        fid = await us.add_feedback(data, {"admin": "管理者", "friend": "分享連結"}.get(u["role"], "訪客"))
    except Exception as e:
        raise HTTPException(503, f"回報暫時無法儲存：{e}")
    _fb_hits.setdefault(ip, []).append(time.time())
    return {"id": fid}


@router.patch("/feedback/{fid}")
async def patch_feedback(fid: str, req: Request, data: dict = Body(...)):
    await _admin(req)
    await us.patch_feedback(fid, bool(data.get("resolved")))
    return {"ok": True}


@router.delete("/feedback/{fid}")
async def del_feedback(fid: str, req: Request):
    await _admin(req)
    await us.delete_feedback(fid)
    return {"ok": True}


# ---- 管理員後台 ------------------------------------------------------------
@router.get("/usage")
async def usage(req: Request):
    await _admin(req)
    return {"available": False}  # Cloud Run 用量請看 GCP 主控台（未接 Cloud Monitoring API）


TAB_LABELS = {"tabHome": "首頁", "tabWatchlist": "自選", "tabStock": "個股", "tabInsti": "法人", "tabMargin": "融資",
              "tabFutures": "期貨", "tabMacro": "總經", "tabHeatmap": "熱力圖", "tabScreens": "選股", "tabActiveEtf": "📊 ETF總覽",
              "tabAlerts": "處置", "tabEtfReview": "換股", "tabExdiv": "行事曆", "tabPtt": "股板閒聊"}


@router.get("/tab-stats")
async def tab_stats(req: Request):
    await _admin(req)
    st = await us.tab_stats()
    items = [{"key": k, "label": TAB_LABELS.get(k, k.replace("pick_", "選股・")), "today": a, "total": b}
             for k, (a, b) in st.items()]
    return {"items": sorted(items, key=lambda x: -x["total"])}


def _share_view(x: dict, base: str) -> dict:
    now = time.time()
    exp = x.get("expires_at", 0)
    status = "disabled" if x.get("disabled") else "active" if exp > now else "expired"
    ls = x.get("last_seen", 0)
    return {**x, "url": f"{base}?k={x['id']}", "status": status, "remain_days": max(0, int((exp - now) // 86400) + 1),
            "expires_at_str": dt.datetime.fromtimestamp(exp, us.TZ).strftime("%Y-%m-%d %H:%M"),
            "req_count": x.get("visits", 0), "kb_sent": 0, "mb_sent": 0, "active_users": x.get("users", 0), "today_reqs": 0,
            "last_seen_str": dt.datetime.fromtimestamp(ls, us.TZ).strftime("%m-%d %H:%M") if ls else ""}


def _base(req: Request) -> str:
    proto = req.headers.get("x-forwarded-proto", req.url.scheme)
    return f"{proto}://{req.headers.get('host', req.url.netloc)}/"


@router.get("/shares")
async def list_shares(req: Request):
    await _admin(req)
    return {"items": [_share_view(x, _base(req)) for x in await us.list_shares()], "admin_usage": None}


@router.post("/shares")
async def create_share(req: Request, data: dict = Body(...)):
    await _admin(req)
    return _share_view(await us.create_share(data), _base(req))


@router.patch("/shares/{sid}")
async def patch_share(sid: str, req: Request, data: dict = Body(...)):
    await _admin(req)
    await us.patch_share(sid, data)
    return {"ok": True}


@router.delete("/shares/{sid}")
async def delete_share(sid: str, req: Request):
    await _admin(req)
    await us.delete_share(sid)
    return {"ok": True}
