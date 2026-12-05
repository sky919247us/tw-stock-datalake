"""資料庫接點 —— 這是你要接上自己現有資料庫的唯一檔案。

原站的設計：所有交易所／爬蟲資料抓到後寫進 DB，API 先讀 DB；
抓取失敗時回落到 DB 最後一筆，並在回應的 `sources` 欄標註
「資料庫備份 YYYY-MM-DD（交易所抓取失敗）」。建議照抄這個降級行為。

把下面每個函式換成你自己的 ORM／SQL 即可，其餘程式碼不必動。
"""
from __future__ import annotations
from typing import Any, Optional


class Store:
    """最小介面。實作成你自己的 DB 後端。"""

    # ---- 通用快取（鍵值 + 過期時間）-------------------------------------
    def cache_get(self, key: str) -> Optional[dict[str, Any]]:
        raise NotImplementedError

    def cache_set(self, key: str, value: dict[str, Any], ttl_sec: int) -> None:
        raise NotImplementedError

    # ---- 日線／籌碼歷史（選股與歷史 modal 都靠這個）---------------------
    def daily_chips(self, code: str, days: int) -> list[dict[str, Any]]:
        """回 [{date, foreign, trust, dealer, total, margin, short, day_trading, close}]"""
        raise NotImplementedError

    def daily_prices(self, code: str, days: int) -> list[dict[str, Any]]:
        """回 [{date, open, high, low, close, volume}]，技術面選股用。"""
        raise NotImplementedError

    def market_insti_history(self, market: str, days: int) -> list[dict[str, Any]]:
        raise NotImplementedError

    def market_margin_history(self, market: str, days: int) -> list[dict[str, Any]]:
        raise NotImplementedError

    def market_futures_history(self, days: int) -> list[dict[str, Any]]:
        raise NotImplementedError

    # ---- 使用者 ---------------------------------------------------------
    def get_watchlist(self, user_id: str) -> dict[str, Any]:
        raise NotImplementedError

    def put_watchlist(self, user_id: str, data: dict[str, Any]) -> None:
        raise NotImplementedError

    # ---- 後台 -----------------------------------------------------------
    def track_tab(self, user_id: str, tab: str) -> None:
        raise NotImplementedError

    def list_feedback(self) -> list[dict[str, Any]]:
        raise NotImplementedError

    def add_feedback(self, item: dict[str, Any]) -> str:
        raise NotImplementedError


class MemoryStore(Store):
    """開發用的記憶體實作，讓骨架可以直接跑起來。"""

    def __init__(self) -> None:
        self._cache: dict[str, tuple[float, dict[str, Any]]] = {}
        self._watch: dict[str, dict[str, Any]] = {}
        self._feedback: list[dict[str, Any]] = []
        self._tabs: dict[str, int] = {}

    def cache_get(self, key):
        import time
        hit = self._cache.get(key)
        if not hit or hit[0] < time.time():
            return None
        return hit[1]

    def cache_set(self, key, value, ttl_sec):
        import time
        self._cache[key] = (time.time() + ttl_sec, value)

    def daily_chips(self, code, days): return []
    def daily_prices(self, code, days): return []
    def market_insti_history(self, market, days): return []
    def market_margin_history(self, market, days): return []
    def market_futures_history(self, days): return []
    def get_watchlist(self, user_id): return self._watch.get(user_id, {"groups": []})
    def put_watchlist(self, user_id, data): self._watch[user_id] = data
    def track_tab(self, user_id, tab): self._tabs[tab] = self._tabs.get(tab, 0) + 1
    def list_feedback(self): return list(self._feedback)

    def add_feedback(self, item):
        import uuid
        item = {**item, "id": uuid.uuid4().hex[:12]}
        self._feedback.append(item)
        return item["id"]


store: Store = MemoryStore()


def use_store(s: Store) -> None:
    """在你的 app 啟動時呼叫，換成自己的 DB 實作。"""
    global store
    store = s
