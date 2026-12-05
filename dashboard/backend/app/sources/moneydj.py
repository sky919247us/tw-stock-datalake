"""MoneyDJ 主力分點（原站 API 回應直接附這個 source_url，已確認）。"""
from ..config import MONEYDJ_BROKER
from .http import get_text


async def brokers(code: str, period: str = "1") -> tuple[str, str]:
    """period: 1 / 5 / 20（近 N 日）。回 (html, source_url)。"""
    url = MONEYDJ_BROKER.format(code=code, period=period)
    return await get_text(url), url
