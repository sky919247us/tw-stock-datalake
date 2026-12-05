"""期交所：三大法人期貨未平倉。回傳 HTML，需解析表格。"""
from ..config import TAIFEX_INSTI
from .http import get_text


async def futures_insti(date_yyyy_mm_dd: str) -> str:
    return await get_text(TAIFEX_INSTI, params={"queryType": "1", "goDay": "", "doQuery": "1",
                                                "dateaddcnt": "", "queryDate": date_yyyy_mm_dd,
                                                "commodityId": "TXF"})
