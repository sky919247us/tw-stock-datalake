import httpx
from ..config import UA, HTTP_TIMEOUT

_client: httpx.AsyncClient | None = None


def client() -> httpx.AsyncClient:
    global _client
    if _client is None:
        _client = httpx.AsyncClient(
            timeout=HTTP_TIMEOUT,
            headers={"User-Agent": UA, "Accept": "*/*"},
            follow_redirects=True,
        )
    return _client


async def get_json(url: str, **kw):
    r = await client().get(url, **kw)
    r.raise_for_status()
    return r.json()


async def get_text(url: str, **kw) -> str:
    r = await client().get(url, **kw)
    r.raise_for_status()
    return r.text
