"""PTT Stock 板。注意：進板不需 over18 cookie，但部分板需要。"""
from ..config import PTT_STOCK
from .http import get_text


async def board_index() -> str:
    return await get_text(f"{PTT_STOCK}/index.html")


async def search(keyword: str) -> str:
    return await get_text(f"{PTT_STOCK}/search", params={"q": keyword})


async def article(path: str) -> str:
    return await get_text(f"https://www.ptt.cc{path}")
