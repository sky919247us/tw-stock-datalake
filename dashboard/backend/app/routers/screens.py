"""選股／事件／PTT 端點骨架。"""
from fastapi import APIRouter, HTTPException
from ..sources import ptt

from ..db import store
from .. import analytics
from starlette.concurrency import run_in_threadpool

router = APIRouter()


async def _cached(key: str, fn, ttl: int = 1800):
    if not hasattr(store, "sql"):
        _todo(key)
    hit = store.cache_get(key)
    if hit is None:
        # 先讀盤後預算 JSON（Cloud Run 省記憶體）；沒有才現算
        hit = await run_in_threadpool(store.precomputed, key) or await run_in_threadpool(fn)
        store.cache_set(key, hit, ttl)
    return hit


def _todo(name: str):
    raise HTTPException(501, f"{name}: 待接資料庫。回應格式見 api-samples/{name}.json")


@router.get("/chip-screens")
async def chip_screens():
    """外資連買 6 日 / 投信連買 4 日，門檻 300 張，首次買超回看 10 日。
    用 store.daily_chips 逐檔算連續天數即可。"""
    return await _cached("chipscreens", lambda: analytics.chip_screens(store))


@router.get("/tech-screens")
async def tech_screens():
    """flags: volx2 / bias5_up / kd_gold / macd_up / ma20，門檻 min_lots=500、bias_th=7.0。
    用 store.daily_prices 近 60 日算 MA/KD/MACD。"""
    return await _cached("techscreens", lambda: analytics.tech_screens(store))


@router.get("/alerts")
async def alerts():
    _todo("alerts")


@router.get("/calendar")
async def calendar():
    from .. import home_impl
    return await home_impl.calendar()


@router.get("/conferences")
async def conferences(force_refresh: int = 0):
    _todo("conferences")


@router.get("/ptt-hot")
async def ptt_hot(force_refresh: int = 0):
    # html = await ptt.board_index()  # 解析推文數、爆文、個股提及
    _todo("ptthot")


@router.get("/ptt-article")
async def ptt_article(path: str):
    html = await ptt.article(path)
    return {"path": path, "html_len": len(html)}  # TODO: 解析內文與推文
