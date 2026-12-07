"""總經分頁端點：讀盤後預算的 dashboard/macro_*.json。
yields／vol 在預算檔不存在時（例如本機無 datalake）改即時抓取並快取 30 分鐘；energy／erp 只讀預算檔。"""
from __future__ import annotations

import os
import sys

from fastapi import APIRouter
from starlette.concurrency import run_in_threadpool

from ..db import store
from ..stock_impl import cached

router = APIRouter()

_BACKEND = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if _BACKEND not in sys.path:
    sys.path.insert(0, _BACKEND)


async def _pre(name: str):
    fn = getattr(store, "precomputed", None)
    return await run_in_threadpool(fn, name) if fn else None


async def _get(name: str, live_mod: str | None = None, force: bool = False):
    key = f"macro:{name}"
    if not force:
        hit = store.cache_get(key)
        if hit:
            return hit
    data = await _pre(name)
    if data is None and live_mod:
        async def live():
            return await run_in_threadpool(__import__(live_mod).build)
        try:
            data = await cached(f"macro_live:{name}", 1800, live, force=force)
            if data:
                data = {**data, "live": True}
        except Exception as e:
            print(f"[macro] {name} 即時抓取失敗: {e!r}")
    if data is None:
        return {"available": False, "error": "尚無盤後資料（預算檔不存在）"}
    store.cache_set(key, data, 600)
    return data


@router.get("/macro/yields")
async def macro_yields(force_refresh: int = 0):
    return await _get("macro_yields", "precompute_macro_yields", bool(force_refresh))


@router.get("/macro/vol")
async def macro_vol(force_refresh: int = 0):
    return await _get("macro_vol", "precompute_macro_vol", bool(force_refresh))


@router.get("/macro/energy")
async def macro_energy(force_refresh: int = 0):
    return await _get("macro_energy", None, bool(force_refresh))


@router.get("/macro/erp")
async def macro_erp(force_refresh: int = 0):
    return await _get("macro_erp", None, bool(force_refresh))
