"""證交所：盤中即時（MIS）＋ 收盤日報。"""
from ..config import TWSE_MIS, TWSE_RWD
from .http import get_json


async def mis_quotes(ex_chs: list[str]) -> dict:
    """ex_chs 例：['tse_2330.tw', 'tse_t00.tw', 'otc_o00.tw']"""
    return await get_json(
        TWSE_MIS,
        params={"ex_ch": "|".join(ex_chs), "json": "1", "delay": "0"},
        headers={"Referer": "https://mis.twse.com.tw/stock/index.jsp"},
    )


async def insti_summary(date_yyyymmdd: str) -> dict:
    """三大法人買賣金額統計表（BFI82U）。"""
    return await get_json(f"{TWSE_RWD}/fund/BFI82U", params={"dayDate": date_yyyymmdd, "type": "day", "response": "json"})


async def insti_by_stock(date_yyyymmdd: str) -> dict:
    """個股三大法人買賣超日報（T86）。"""
    return await get_json(f"{TWSE_RWD}/fund/T86", params={"date": date_yyyymmdd, "selectType": "ALL", "response": "json"})


async def margin_summary(date_yyyymmdd: str) -> dict:
    """融資融券彙總（MI_MARGN）。"""
    return await get_json(f"{TWSE_RWD}/exchangeReport/MI_MARGN", params={"date": date_yyyymmdd, "selectType": "MS", "response": "json"})


async def daily_quotes(date_yyyymmdd: str) -> dict:
    """每日收盤行情（STOCK_DAY_ALL / MI_INDEX）。"""
    return await get_json(f"{TWSE_RWD}/exchangeReport/MI_INDEX", params={"date": date_yyyymmdd, "type": "ALLBUT0999", "response": "json"})
