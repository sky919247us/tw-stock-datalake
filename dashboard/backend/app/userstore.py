"""使用者資料（雲端自選股／問題回報／分頁統計／分享連結）存 Firestore，並處理管理員登入。

- 管理員：Cloud Run 環境變數 ADMIN_PASSWORD；POST /api/login 成功後發簽章 cookie（30 天）。
- 分享連結：管理員建立 ?k=<id> 連結；朋友開啟後取得自己的雲端自選股身分（到期即失效）。
  本站為公開網站，max_users／daily_req_limit 只記錄顯示，不做存取限制。
- 未設 ADMIN_PASSWORD 或 Firestore 不可用時，相關功能自動停用（前端只用 localStorage）。
"""
from __future__ import annotations

import datetime as dt
import hashlib
import hmac
import os
import secrets
import time
from typing import Any
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Asia/Taipei")
AUTH_COOKIE = "tw_auth"
ADMIN_TTL = 30 * 86400
_db = None


def admin_password() -> str:
    return os.environ.get("ADMIN_PASSWORD", "")


def _key() -> bytes:
    return hashlib.sha256(("tw-dashboard:" + admin_password()).encode()).digest()


def sign(sub: str, exp: int) -> str:
    body = f"{sub}|{exp}"
    return body + "|" + hmac.new(_key(), body.encode(), hashlib.sha256).hexdigest()[:32]


def verify(tok: str | None) -> tuple[str, int] | None:
    if not tok or not admin_password():
        return None
    try:
        sub, exp, sig = tok.rsplit("|", 2)
        exp_i = int(exp)
    except ValueError:
        return None
    good = hmac.new(_key(), f"{sub}|{exp}".encode(), hashlib.sha256).hexdigest()[:32]
    if not hmac.compare_digest(sig, good) or exp_i < time.time():
        return None
    return sub, exp_i


def check_password(pw: str) -> bool:
    ap = admin_password()
    return bool(ap) and hmac.compare_digest(pw.encode(), ap.encode())


def db():
    """Firestore AsyncClient（延遲建立；失敗回 None）。"""
    global _db
    if _db is None:
        try:
            from google.cloud import firestore
            _db = firestore.AsyncClient()
        except Exception as e:
            print(f"[userstore] Firestore 無法使用: {e!r}")
            _db = False
    return _db or None


def now_str() -> str:
    return dt.datetime.now(TZ).strftime("%Y-%m-%d %H:%M")


def today() -> str:
    return dt.datetime.now(TZ).strftime("%Y-%m-%d")


# ---- 自選股 ---------------------------------------------------------------
async def get_watch(uid: str) -> dict | None:
    d = db()
    if not d:
        return None
    snap = await d.collection("watchlists").document(uid).get()
    return (snap.to_dict() or {}).get("data") if snap.exists else None


async def put_watch(uid: str, data: dict) -> None:
    d = db()
    if d:
        await d.collection("watchlists").document(uid).set({"data": data, "updated": now_str()})


# ---- 問題回報 -------------------------------------------------------------
async def add_feedback(item: dict, source: str) -> str:
    d = db()
    if not d:
        raise RuntimeError("回報儲存暫不可用")
    fid = secrets.token_hex(6)
    await d.collection("feedback").document(fid).set({
        "id": fid, "category": str(item.get("category", ""))[:20], "message": str(item.get("message", ""))[:2000],
        "tab": str(item.get("tab", ""))[:40], "device": str(item.get("device", ""))[:60], "source": source,
        "created_at": time.time(), "created_at_str": now_str(), "resolved": False})
    return fid


async def list_feedback() -> list[dict]:
    d = db()
    if not d:
        return []
    items = [s.to_dict() async for s in d.collection("feedback").stream()]
    return sorted(items, key=lambda x: -x.get("created_at", 0))[:300]


async def patch_feedback(fid: str, resolved: bool) -> None:
    await db().collection("feedback").document(fid).update({"resolved": bool(resolved)})


async def delete_feedback(fid: str) -> None:
    await db().collection("feedback").document(fid).delete()


# ---- 分頁點擊統計（每日一份文件，欄位為分頁 key）-----------------------
async def track_tab(tab: str) -> None:
    d = db()
    if not d or not tab or len(tab) > 40 or not all(c.isalnum() or c == "_" for c in tab):
        return
    from google.cloud import firestore
    await d.collection("tab_stats").document(today()).set({tab: firestore.Increment(1)}, merge=True)


async def tab_stats() -> dict[str, tuple[int, int]]:
    d = db()
    if not d:
        return {}
    t, out = today(), {}
    async for s in d.collection("tab_stats").stream():
        for k, v in (s.to_dict() or {}).items():
            a, b = out.get(k, (0, 0))
            out[k] = (a + (v if s.id == t else 0), b + v)
    return out


# ---- 分享連結 -------------------------------------------------------------
async def list_shares() -> list[dict]:
    d = db()
    if not d:
        return []
    items = [s.to_dict() async for s in d.collection("shares").stream()]
    return sorted(items, key=lambda x: -x.get("created_at", 0))


async def get_share(sid: str) -> dict | None:
    d = db()
    if not d or not sid or len(sid) > 40:
        return None
    s = await d.collection("shares").document(sid).get()
    return s.to_dict() if s.exists else None


async def create_share(data: dict) -> dict:
    sid = secrets.token_urlsafe(9)
    days = max(1, min(3650, int(data.get("days") or 7)))
    item = {"id": sid, "label": str(data.get("label") or "朋友連結")[:40], "created_at": time.time(),
            "created_at_str": now_str(), "expires_at": time.time() + days * 86400,
            "max_users": int(data.get("max_users") or 0), "daily_req_limit": int(data.get("daily_req_limit") or 0),
            "personal": bool(data.get("personal")), "cloud_watch": bool(data.get("cloud_watch")),
            "users": 0, "visits": 0, "last_seen": 0, "disabled": False}
    await db().collection("shares").document(sid).set(item)
    return item


async def patch_share(sid: str, data: dict) -> None:
    upd = {k: data[k] for k in ("label", "max_users", "daily_req_limit", "personal", "cloud_watch") if k in data}
    if "disabled" in data:
        upd["disabled"] = bool(data["disabled"])
    if data.get("personal") is False:
        upd["cloud_watch"] = False
    if data.get("add_days"):
        cur = (await get_share(sid)) or {}
        base = max(cur.get("expires_at", 0), time.time()) if int(data["add_days"]) > 0 else cur.get("expires_at", time.time())
        upd["expires_at"] = base + int(data["add_days"]) * 86400
    if data.get("reset_today"):
        upd["users"] = 0
    if upd:
        await db().collection("shares").document(sid).update(upd)


async def delete_share(sid: str) -> None:
    await db().collection("shares").document(sid).delete()
    await db().collection("watchlists").document("share_" + sid).delete()


async def touch_share(sid: str, new_user: bool) -> None:
    from google.cloud import firestore
    upd: dict[str, Any] = {"last_seen": time.time(), "visits": firestore.Increment(1)}
    if new_user:
        upd["users"] = firestore.Increment(1)
    try:
        await db().collection("shares").document(sid).update(upd)
    except Exception:
        pass
