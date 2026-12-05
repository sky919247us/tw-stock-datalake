"""集保股權分散表（TDCC OpenData）。"""
from ..config import TDCC_OPENDATA
from .http import get_json


async def shareholding() -> list[dict]:
    """全市場最新一期股權分散，需自行依 code 過濾。"""
    return await get_json(TDCC_OPENDATA)
