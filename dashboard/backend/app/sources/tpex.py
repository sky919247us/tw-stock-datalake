"""櫃買中心 OpenAPI。"""
from ..config import TPEX_OPENAPI
from .http import get_json


async def openapi(path: str):
    return await get_json(f"{TPEX_OPENAPI}/{path}")


# 常用資源（上櫃對應上市的各張表）
async def insti_by_stock():
    return await openapi("tpex_3insti_daily_trading")


async def daily_quotes():
    return await openapi("tpex_mainboard_daily_close_quotes")


async def margin():
    return await openapi("tpex_margin_balance")
