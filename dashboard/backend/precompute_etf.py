"""盤後 ETF 總覽預算（契約：docs/ETF總覽規格.md §1–§5）。寫到 R2（或本機目錄）的 dashboard/ 底下：

累積檔（原始）
  dashboard/active_etf/{code}/{date}.json   持股快照（與 precompute_active_etf 同格式，擴大到全部 ETF；另多 others 欄＝海外／債券列）
  dashboard/active_etf_{code}.json          主動式 ETF 昨今比對（本支有抓到新快照時才寫；原 6 檔仍由 precompute_active_etf 產生）
  dashboard/etf/nav/{date}.json             MIS 淨值快照 {code: {nav, est_nav, close, premium, units}}
  dashboard/etf/tdcc/{date}.json            集保分級快照 {code: [{level, people, shares, pct}]}（每週）
  dashboard/etf/cache/{basics,divs,meta_tpex,industry}.json
產出（前端讀）
  dashboard/etf/universe.json、dashboard/etf/detail/{code}.json、dashboard/etf/dividends.json
  （dividends.json 規格未定，本支定為 {date, generated_at, window:[起,迄], count, items:[{code, name, market, ex_date,
   record_date, pay_date, amount, yield_ann, div_freq, close, est_yield, yield_ttm, last_div, aum_b, kinds}]}，
   收錄除息日或發放日落在 date-45 ~ date+120 天的配息，依除息日排序）

用法
  cd dashboard/backend
  python precompute_etf.py                                   # 讀寫 R2（R2_* 環境變數；行情讀 dashboard/recent.parquet）
  python precompute_etf.py --local D:/lake --out <目錄>       # 讀本機 lake、寫本機目錄，不碰 R2
  python precompute_etf.py --local D:/lake --only 0050,00981A --skip-holdings
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor

TZ = dt.timezone(dt.timedelta(hours=8))
PFX = "dashboard/"
K_UNIVERSE = PFX + "etf/universe.json"
K_DIVIDENDS = PFX + "etf/dividends.json"
K_DETAIL = PFX + "etf/detail/{code}.json"
K_NAV = PFX + "etf/nav/"
K_TDCC = PFX + "etf/tdcc/"
K_SNAP = PFX + "active_etf/"
K_CACHE = PFX + "etf/cache/{name}.json"

NEW_LISTING_DAYS = 30
CHANGE_SNAPSHOTS = 60      # 成分股進出：近 60 個快照日
INSTI_DAYS = 120
NAV_KEEP = 250
TDCC_KEEP = 60
DIV_WINDOW = (-45, 120)    # dividends.json：除息或發放日落在 asof-45 ~ asof+120 天
SNAP_FRESH_DAYS = 60       # universe 的 tsmc_pct 等只用 60 天內的持股快照
TSMC_KEYS = ("2330", "TSM.US", "TSM")


def log(*a) -> None:
    print(*a, flush=True)


def now_tw() -> dt.datetime:
    return dt.datetime.now(TZ)


def d_add(d: str, days: int) -> str:
    return (dt.date.fromisoformat(d) + dt.timedelta(days=days)).isoformat()


def r2(x, n=2):
    return None if x is None or (isinstance(x, float) and (math.isnan(x) or math.isinf(x))) else round(x, n)


# ================================================================ 存取工具
def jget(blob, key, default=None):
    try:
        return json.loads(blob.get(key))
    except Exception:
        return default


def jput(blob, key, obj) -> None:
    blob.put(key, json.dumps(obj, ensure_ascii=False, separators=(",", ":"), default=str).encode("utf-8"))


def get_many(blob, keys: list[str], workers: int = 16) -> dict[str, object]:
    keys = list(dict.fromkeys(keys))
    if not keys:
        return {}
    with ThreadPoolExecutor(workers) as ex:
        return dict(zip(keys, ex.map(lambda k: jget(blob, k), keys)))


def put_many(blob, items: list[tuple[str, object]], workers: int = 16) -> None:
    with ThreadPoolExecutor(workers) as ex:
        list(ex.map(lambda kv: jput(blob, kv[0], kv[1]), items))


def _date_of_key(k: str) -> str:
    return k.rsplit("/", 1)[-1][:-5]


# ================================================================ 純計算（可單元測試）
def adjust_splits(closes: list[float]) -> list[float]:
    """單日價格比 <0.55 或 >1.8 視為分割／合併，往前調整（純價格報酬，不含配息）。"""
    n = len(closes)
    if n == 0:
        return []
    adj = [0.0] * n
    adj[-1] = closes[-1]
    f = 1.0
    for i in range(n - 2, -1, -1):
        r = closes[i + 1] / closes[i] if closes[i] else 1.0
        if r < 0.55 or r > 1.8:
            f *= r
        adj[i] = closes[i] * f
    return adj


def price_stats(rows: list[tuple[str, float, float]], asof: str) -> dict:
    """rows=[(date, close, volume)] 舊→新（close 非空）。回 close/chg/chg_pct/volume_lots/ret_1m/ret_3m/ret_1y/vol_1y。"""
    out = {"close": None, "chg": None, "chg_pct": None, "volume_lots": None,
           "ret_1m": None, "ret_3m": None, "ret_1y": None, "vol_1y": None}
    if not rows:
        return out
    dates = [r[0] for r in rows]
    adj = adjust_splits([r[1] for r in rows])
    last = rows[-1]
    out["close"] = last[1]
    traded_today = last[0] == asof
    out["volume_lots"] = round((last[2] or 0) / 1000) if traded_today else 0
    if traded_today and len(rows) >= 2 and adj[-2]:
        out["chg"] = r2(last[1] - adj[-2])
        out["chg_pct"] = r2((last[1] / adj[-2] - 1) * 100)
    for key, days in (("ret_1m", 30), ("ret_3m", 91), ("ret_1y", 365)):
        base = d_add(asof, -days)
        idx = None
        for i in range(len(dates) - 1, -1, -1):
            if dates[i] <= base:
                idx = i
                break
        if idx is not None and adj[idx] and dt.date.fromisoformat(base) - dt.date.fromisoformat(dates[idx]) <= dt.timedelta(days=10):
            out[key] = r2((adj[-1] / adj[idx] - 1) * 100)
    start = d_add(asof, -365)
    rets = [adj[i] / adj[i - 1] - 1 for i in range(1, len(adj)) if dates[i] > start and adj[i - 1]]
    if len(rets) >= 60:
        m = sum(rets) / len(rets)
        sd = math.sqrt(sum((x - m) ** 2 for x in rets) / (len(rets) - 1))
        out["vol_1y"] = r2(sd * math.sqrt(252) * 100)
    return out


def div_stats(rows: list[dict], close: float | None, asof: str, freq_norm: str | None,
              has_basics: bool, age_years: float | None) -> dict:
    """rows 新→舊。回 div_freq/div_ttm/yield_ttm/last_div/est_yield。"""
    from app.etf_classify import DIV_FREQ_PER_YEAR, div_freq_from_count
    past = [r for r in rows if r.get("amount") and r["ex_date"] <= asof]
    ttm = [r for r in past if r["ex_date"] > d_add(asof, -365)]
    div_ttm = round(sum(r["amount"] for r in ttm), 4) if ttm else None
    known = sorted((r for r in rows if r.get("amount")), key=lambda r: r["ex_date"], reverse=True)
    last_div = known[0]["amount"] if known else None
    freq = freq_norm or (div_freq_from_count(len(ttm)) if ttm else None)
    if not freq:
        recent2y = [r for r in past if r["ex_date"] > d_add(asof, -730)]
        freq = "不配息" if has_basics and not recent2y and (age_years or 0) >= 1 else "未標示"
    per_year = DIV_FREQ_PER_YEAR.get(freq)
    return {"div_freq": freq, "div_ttm": div_ttm,
            "yield_ttm": r2(div_ttm / close * 100) if div_ttm and close else None,
            "last_div": last_div,
            "est_yield": r2(last_div * per_year / close * 100) if last_div and per_year and close else None}


def holdings_view(snap: dict | None, industry: dict[str, str]) -> dict:
    """持股快照 → detail.holdings、industry 彙總、tsmc_pct/top10_pct/n_holdings。"""
    from app.etf_sources import OTHER_INDUSTRY
    if not snap:
        return {"holdings": None, "industry": [], "tsmc_pct": None, "top10_pct": None, "n_holdings": None}
    rows = [{"code": r["code"], "name": r["name"], "weight": r.get("weight"), "lots": r.get("lots"),
             "industry": industry.get(r["code"], OTHER_INDUSTRY)} for r in snap.get("rows") or []]
    rows += [{"code": o.get("ticker"), "name": o.get("name"), "weight": o.get("weight"), "lots": None,
              "industry": OTHER_INDUSTRY} for o in snap.get("others") or []]
    rows.sort(key=lambda r: -(r["weight"] or 0))
    agg: dict[str, list] = {}
    for r in rows:
        a = agg.setdefault(r["industry"], [0.0, 0])
        a[0] += r["weight"] or 0
        a[1] += 1
    ind = [{"name": k, "weight": round(v[0], 2), "count": v[1]} for k, v in sorted(agg.items(), key=lambda kv: -kv[1][0])]
    tsmc = sum((r["weight"] or 0) for r in rows
               if (r["code"] or "").upper() in TSMC_KEYS or "TSMC" in (r["name"] or "").upper()
               or "TAIWAN SEMICONDUCTOR" in (r["name"] or "").upper())
    return {"holdings": {"date": snap.get("date"), "rows": rows}, "industry": ind,
            "tsmc_pct": round(tsmc, 2) if rows else None,
            "top10_pct": round(sum((r["weight"] or 0) for r in rows[:10]), 2) if rows else None,
            "n_holdings": len(rows) if rows else None}


def snap_changes(prev: dict | None, cur: dict | None) -> dict | None:
    """兩個持股快照比對 → {date, prev_date, added, removed, increased, decreased}；無變動回 None。
    台股列以股數比較（張＝1000 股）；海外／債券列只比進出（lots 為 null）。"""
    if not prev or not cur or not prev.get("date") or prev.get("date") == cur.get("date"):
        return None
    old = {r["code"]: r for r in prev.get("rows") or []}
    new = {r["code"]: r for r in cur.get("rows") or []}
    added, removed, inc, dec = [], [], [], []
    for c, r in new.items():
        if c not in old:
            added.append({"code": c, "name": r["name"], "lots": r.get("lots"), "weight": r.get("weight")})
    for c, r in old.items():
        if c not in new:
            removed.append({"code": c, "name": r["name"], "lots": r.get("lots"), "weight": r.get("weight")})
    for c in set(old) & set(new):
        a, b = old[c].get("shares"), new[c].get("shares")
        if a is None or b is None or a == b:
            continue
        d = b - a
        row = {"code": c, "name": new[c]["name"], "delta_lots": round(d / 1000) if abs(d) >= 500 else (1 if d > 0 else -1),
               "lots": new[c].get("lots"), "weight": new[c].get("weight")}
        (inc if d > 0 else dec).append(row)

    def okey(o):
        return o.get("ticker") or o.get("name")
    oo = {okey(o): o for o in prev.get("others") or [] if okey(o)}
    on = {okey(o): o for o in cur.get("others") or [] if okey(o)}
    for k, o in on.items():
        if k not in oo:
            added.append({"code": o.get("ticker"), "name": o.get("name"), "lots": None, "weight": o.get("weight")})
    for k, o in oo.items():
        if k not in on:
            removed.append({"code": o.get("ticker"), "name": o.get("name"), "lots": None, "weight": o.get("weight")})
    if not (added or removed or inc or dec):
        return None
    added.sort(key=lambda r: -(r["weight"] or 0))
    removed.sort(key=lambda r: -(r["weight"] or 0))
    inc.sort(key=lambda r: -r["delta_lots"])
    dec.sort(key=lambda r: r["delta_lots"])
    return {"date": cur["date"], "prev_date": prev["date"], "added": added, "removed": removed,
            "increased": inc, "decreased": dec}


def nav_series(code: str, nav_snaps: dict[str, dict], trade_dates: list[str]) -> list[dict]:
    """MIS 每日快照 → [{date, nav, close, premium_pct}]。快照的 nav（h）是前一營業日的正式淨值，
    故正式淨值回填到前一交易日；最新一日沒有正式淨值時用 est_nav 與 MIS 折溢價。"""
    import bisect
    dates = sorted(d for d, s in nav_snaps.items() if s and code in s)
    official: dict[str, float] = {}
    for d in dates:
        x = nav_snaps[d][code]
        i = bisect.bisect_left(trade_dates, d)
        if x.get("nav") and i > 0:
            official[trade_dates[i - 1]] = x["nav"]
    out = []
    for d in dates:
        x = nav_snaps[d][code]
        nav = official.get(d)
        close = x.get("close")
        if nav:
            prem = r2((close / nav - 1) * 100) if close else None
        else:
            nav, prem = x.get("est_nav"), x.get("premium")
        if nav is None and close is None:
            continue
        out.append({"date": d, "nav": nav, "close": close, "premium_pct": prem})
    return out[-NAV_KEEP:]


# ================================================================ 主流程
class Run:
    def __init__(self, args):
        from app import etf_sources as S
        self.S = S
        self.args = args
        self.t0 = time.time()
        self.now = now_tw()
        self.today = self.now.date().isoformat()
        self.http = S.Fetcher()
        self.notes: list[str] = []
        self.failed: list[str] = []
        self.only = {c.strip().upper() for c in (args.only or "").split(",") if c.strip()}
        # 儲存：--out / --local → 本機目錄；否則 R2
        out_dir = args.out or args.local
        if args.local:
            os.environ["DATALAKE_LOCAL"] = args.local
            os.environ["DATALAKE_MODE"] = "full"
        os.environ.setdefault("DATALAKE_DAYS", "420")
        from app.datalake_store import DatalakeStore, open_blob_store
        if out_dir:
            from datalake.store import LocalStore
            self.blob = LocalStore(out_dir)
        else:
            self.blob = open_blob_store()
        self.local_out = bool(out_dir)
        self.st = DatalakeStore()

    # ---------------------------------------------------------- 時間預算
    def left(self) -> float:
        return self.args.max_minutes * 60 - (time.time() - self.t0)

    def step(self, name, fn, *a, **kw):
        t = time.time()
        try:
            r = fn(*a, **kw)
            log(f"  ✓ {name}（{time.time() - t:.1f}s）")
            return r
        except Exception as e:
            self.failed.append(name)
            log(f"  ✗ {name}: {e!r}")
            return None

    # ---------------------------------------------------------- 1. lake
    def load_lake(self):
        st = self.st
        D = st.sql("SELECT strftime(CAST(max(date) AS DATE), '%Y-%m-%d') AS d FROM price")[0]["d"]
        since = d_add(D, -400)
        today = st.sql("""SELECT market, code, name, close, volume FROM price
                          WHERE CAST(date AS DATE) = CAST(? AS DATE) AND code LIKE '00%'""", [D])
        hist = st.sql("""SELECT code, strftime(CAST(date AS DATE), '%Y-%m-%d') AS d, close, volume FROM price
                         WHERE code LIKE '00%' AND CAST(date AS DATE) >= CAST(? AS DATE) AND close IS NOT NULL
                         ORDER BY code, d""", [since])
        tdays = [r["d"] for r in st.sql("""SELECT DISTINCT strftime(CAST(date AS DATE), '%Y-%m-%d') AS d FROM price
                                          WHERE CAST(date AS DATE) >= CAST(? AS DATE) ORDER BY d""", [since])]
        i_since = tdays[-INSTI_DAYS] if len(tdays) >= INSTI_DAYS else tdays[0]
        insti = st.sql("""SELECT code, strftime(CAST(date AS DATE), '%Y-%m-%d') AS d,
                                 foreign_net, trust_net, dealer_net, total_net FROM insti
                          WHERE code LIKE '00%' AND CAST(date AS DATE) >= CAST(? AS DATE) ORDER BY code, d""", [i_since])
        self.D = D
        self.trade_dates = tdays
        self.lake_today = {r["code"]: r for r in today}
        self.hist: dict[str, list] = {}
        for r in hist:
            self.hist.setdefault(r["code"], []).append((r["d"], r["close"], r["volume"]))
        self.insti: dict[str, list] = {}
        for r in insti:
            k = lambda v: None if v is None else round(v / 1000)
            self.insti.setdefault(r["code"], []).append(
                {"date": r["d"], "foreign": k(r["foreign_net"]), "trust": k(r["trust_net"]),
                 "dealer": k(r["dealer_net"]), "total": k(r["total_net"])})
        log(f"lake 最新交易日 {D}：ETF {len(today)} 檔（上市 {sum(r['market'] == 'TWSE' for r in today)}、"
            f"上櫃 {sum(r['market'] != 'TWSE' for r in today)}），價量 {len(hist)} 列，法人 {len(insti)} 列")

    # ---------------------------------------------------------- 主程式
    def run(self) -> int:
        S, blob, a = self.S, self.blob, self.args
        log(f"== ETF 總覽預算 {self.now:%Y-%m-%d %H:%M}（{'本機 ' + (a.out or a.local) if self.local_out else 'R2'}）")
        self.load_lake()
        D = self.D
        prev_uni = jget(blob, K_UNIVERSE, {}) or {}
        prev_items = {it["code"]: it for it in prev_uni.get("items", [])}
        cache = {n: jget(blob, K_CACHE.format(name=n), {}) or {} for n in ("basics", "divs", "meta_tpex", "industry")}
        basics, divs, meta_tpex, industry = cache["basics"], cache["divs"], cache["meta_tpex"], cache["industry"]

        # ---- 2. 官方清單
        log("-- 官方清單")
        twse = self.step("上市清單 t187ap47_L", S.fetch_twse_list, self.http) or {}
        tpex = self.step("上櫃清單 etfFilter", S.fetch_tpex_filter, self.http) or {}
        codes = sorted(self.lake_today)
        if self.only:
            codes = [c for c in codes if c in self.only]
        self.codes = codes
        market = {c: ("TWSE" if self.lake_today[c]["market"] == "TWSE" else "TPEX") for c in codes}
        self.market = market
        new_codes = [c for c in codes if prev_items and c not in prev_items]
        gone = [c for c in prev_items if c not in self.lake_today]
        if new_codes:
            log(f"  新出現 {len(new_codes)} 檔：{','.join(new_codes[:20])}")
        if gone and not self.only:
            log(f"  從清單消失 {len(gone)} 檔（universe 移除，detail 保留）：{','.join(gone[:20])}")
        self.diff_official = {
            "twse_list_not_lake": sorted(c for c in twse if c not in self.lake_today),
            "tpex_list_not_lake": sorted(c for c in tpex if c not in self.lake_today),
            "lake_twse_not_list": sorted(c for c in codes if market[c] == "TWSE" and twse and c not in twse),
            "lake_tpex_not_list": sorted(c for c in codes if market[c] == "TPEX" and tpex and c not in tpex),
        }

        # ---- 3. MIS 淨值快照
        log("-- MIS 淨值")
        r = self.step("MIS all_etf.txt", S.fetch_mis_nav, self.http)
        if r and r[0] and r[1]:
            mis_date, mis = r
            old = jget(blob, f"{K_NAV}{mis_date}.json", {}) or {}
            old.update(mis)
            jput(blob, f"{K_NAV}{mis_date}.json", old)
            log(f"  淨值快照 {mis_date}：{len(mis)} 檔")
        nav_keys = sorted(k for k in blob.list(K_NAV) if k.endswith(".json"))[-NAV_KEEP - 5:]
        nav_snaps = {_date_of_key(k): v for k, v in get_many(blob, nav_keys).items()}
        self.nav_snaps = nav_snaps
        latest_nav = nav_snaps[max(nav_snaps)] if nav_snaps else {}

        # ---- 4. TPEx etfProduct（只抓新代號）
        todo = [c for c in codes if market[c] == "TPEX" and c not in meta_tpex]
        if todo:
            log(f"-- TPEx etfProduct 新代號 {len(todo)} 檔")
            for c in todo:
                if self.left() < 60:
                    self.notes.append("時間預算不足，etfProduct 未抓完")
                    break
                try:
                    p = S.fetch_tpex_product(self.http, c)
                    if p:
                        meta_tpex[c] = {**p, "fetched": self.today}
                except Exception as e:
                    log(f"  ✗ etfProduct {c}: {e!r}")
            jput(blob, K_CACHE.format(name="meta_tpex"), meta_tpex)

        # ---- 5. 配息（官方）
        log("-- 配息")
        prepost = self.step("櫃買除權息預告 tpex_exright_prepost", S.fetch_tpex_prepost, self.http) or {}
        for src_name, fn in (("證交所 etfDiv", S.fetch_twse_etfdiv), ("證交所 TWT48U", S.fetch_twt48u)):
            got = self.step(src_name, fn, self.http) or {}
            for c, rows in got.items():
                e = divs.setdefault(c, {"fetched": None, "rows": []})
                e["rows"] = S.merge_div_rows(e["rows"], rows, prefer_new=True)
                e["fetched"] = self.today
        for c, rows in prepost.items():
            e = divs.setdefault(c, {"fetched": None, "rows": []})
            e["rows"] = S.merge_div_rows(e["rows"], rows, prefer_new=False)
        tp_codes = [c for c in codes if market[c] == "TPEX"]
        tp_todo = sorted(tp_codes, key=lambda c: (c not in prepost, (divs.get(c) or {}).get("tpex_fetched") or "", c))
        n_tp = 0
        for c in tp_todo:
            if n_tp >= a.tpex_div_limit and c not in prepost:
                break
            if self.left() < 120:
                self.notes.append("時間預算不足，上櫃配息未抓完")
                break
            try:
                rows = S.fetch_tpex_exdiv(self.http, c)
                e = divs.setdefault(c, {"fetched": None, "rows": []})
                e["rows"] = S.merge_div_rows(e["rows"], rows, prefer_new=True)
                e["fetched"] = e["tpex_fetched"] = self.today
            except Exception as ex:
                log(f"  ✗ etfExDivPopup {c}: {ex!r}")
            n_tp += 1
        log(f"  上櫃 etfExDivPopup {n_tp} 檔（含近期除息 {len([c for c in prepost if c in tp_codes])} 檔）")

        # ---- 6. 每週：集保、產業別
        weekday = self.now.weekday()
        tdcc_keys = sorted(k for k in blob.list(K_TDCC) if k.endswith(".json"))
        weekly = a.weekly or weekday == 5
        if (weekly or not tdcc_keys) and not a.no_weekly:
            log("-- 集保股權分散（每週）")
            r = self.step("TDCC 1-5", S.fetch_tdcc, self.http)
            if r and r[0] and r[1]:
                jput(blob, f"{K_TDCC}{r[0]}.json", r[1])
                tdcc_keys = sorted(set(tdcc_keys) | {f"{K_TDCC}{r[0]}.json"})
                log(f"  集保快照 {r[0]}：{len(r[1])} 檔")
        if (weekly or not industry) and not a.no_weekly:
            ind = self.step("產業別 t187ap03_L＋mopsfin_t187ap03_O", S.fetch_industry, self.http)
            if ind:
                industry = cache["industry"] = ind
                jput(blob, K_CACHE.format(name="industry"), industry)
        tdcc_snaps = {_date_of_key(k): v for k, v in get_many(blob, tdcc_keys[-TDCC_KEEP:]).items()}
        latest_tdcc = tdcc_snaps[max(tdcc_snaps)] if tdcc_snaps else {}

        # ---- 7. 先算一次分類（持股排程要用 kinds）
        self.meta = {c: self.static_meta(c, twse, tpex, meta_tpex, basics, prev_items) for c in codes}

        # ---- 8. 持股
        snap_dates: dict[str, list[str]] = {}
        for k in blob.list(K_SNAP):
            parts = k[len(K_SNAP):].split("/")
            if len(parts) == 2 and parts[1].endswith(".json"):
                snap_dates.setdefault(parts[0], []).append(parts[1][:-5])
        for v in snap_dates.values():
            v.sort()
        new_snaps: dict[str, tuple[dict, dict | None]] = {}
        if not a.skip_holdings:
            self.fetch_holdings(codes, snap_dates, new_snaps)

        # ---- 9. MoneyDJ 基本資料＋配息記錄輪抓
        log(f"-- MoneyDJ 基本資料輪抓（上限 {a.basics_limit} 檔）")

        def last_try(c):
            b = basics.get(c) or {}
            return max(b.get("fetched") or "", b.get("tried") or "")
        order = sorted(codes, key=lambda c: (bool((basics.get(c) or {}).get("fetched")),
                                             not self.is_new_listing(self.meta[c].get("listing_date")), last_try(c), c))
        n_b = 0
        for c in order[:a.basics_limit]:
            if self.left() < 90:
                self.notes.append("時間預算不足，MoneyDJ 基本資料輪抓提前結束")
                break
            stamp = self.now.strftime("%Y-%m-%d %H:%M")
            try:
                b = S.fetch_moneydj_basic(self.http, c)
                if b:
                    from app.etf_classify import div_freq_norm
                    basics[c] = {**b, "div_freq": div_freq_norm(b.get("div_freq_raw")), "fetched": stamp, "tried": stamp}
                else:
                    basics[c] = {**(basics.get(c) or {}), "tried": stamp}
            except Exception as e:
                basics[c] = {**(basics.get(c) or {}), "tried": stamp}
                log(f"  ✗ Basic0004 {c}: {e!r}")
            try:
                rows = S.fetch_moneydj_divs(self.http, c)
                if rows is not None:
                    e = divs.setdefault(c, {"fetched": None, "rows": []})
                    e["rows"] = S.merge_div_rows(e["rows"], rows, prefer_new=False)
                    for r in e["rows"]:  # 年化配息率只有 MoneyDJ 有，一律以它為準
                        m = next((x for x in rows if x["ex_date"] == r["ex_date"]), None)
                        if m and m.get("yield_ann") is not None:
                            r["yield_ann"] = m["yield_ann"]
                    e["fetched"] = e["mdj_fetched"] = self.today
            except Exception as e:
                log(f"  ✗ Basic0005 {c}: {e!r}")
            n_b += 1
            if n_b % 25 == 0:
                log(f"  … {n_b} 檔（{time.time() - self.t0:.0f}s，請求 {self.http.total}）")
        log(f"  MoneyDJ 輪抓 {n_b} 檔；快取共 {sum(1 for c in codes if (basics.get(c) or {}).get('fetched'))}/{len(codes)} 檔有基本資料")
        for name in ("basics", "divs"):
            jput(blob, K_CACHE.format(name=name), cache[name])

        # ---- 10. 組 universe / detail / dividends
        log("-- 組裝產出")
        self.meta = {c: self.static_meta(c, twse, tpex, meta_tpex, basics, prev_items) for c in codes}
        latest_snap_keys = {c: f"{K_SNAP}{c}/{snap_dates[c][-1]}.json" for c in codes
                            if c in snap_dates and c not in new_snaps}
        got = get_many(blob, list(latest_snap_keys.values()))
        latest_snaps = {c: got.get(k) for c, k in latest_snap_keys.items()}
        for c, (snap, _) in new_snaps.items():
            latest_snaps[c] = snap
        got = get_many(blob, [K_DETAIL.format(code=c) for c in codes])
        prev_details = {c: got.get(K_DETAIL.format(code=c)) for c in codes}
        # 淨值快照日可能比 lake 新（lake 晚到）：交易日曆補上快照日，才能把正式淨值回填到正確的前一交易日
        self.nav_tdays = sorted(set(self.trade_dates) | {d for d in nav_snaps if d > D})
        nav_since = min(nav_snaps) if nav_snaps else None
        tdcc_since = min(tdcc_snaps) if tdcc_snaps else None
        items, details = [], []
        for c in codes:
            it, det = self.build_one(c, basics.get(c) or {}, (divs.get(c) or {}).get("rows") or [],
                                     latest_nav.get(c) or {}, latest_tdcc.get(c), tpex.get(c) or {},
                                     latest_snaps.get(c), industry, tdcc_snaps, snap_dates.get(c, []),
                                     prev_details.get(c), new_snaps.get(c), nav_since, tdcc_since)
            items.append(it)
            details.append((K_DETAIL.format(code=c), det))
        items.sort(key=lambda x: (-(x["aum_b"] or 0), x["code"]))
        universe = {"date": D, "generated_at": self.now.isoformat(timespec="seconds"),
                    "nav_since": nav_since, "tdcc_since": tdcc_since, "count": len(items), "items": items}
        events = self.dividend_events(items, divs)
        dividends = {"date": D, "generated_at": universe["generated_at"], "window": [d_add(D, DIV_WINDOW[0]), d_add(D, DIV_WINDOW[1])],
                     "count": len(events), "items": events}
        put_many(blob, details)
        if self.only and not self.local_out:
            log("  ⚠ --only 且寫 R2：不覆寫 universe.json / dividends.json")
        else:
            jput(blob, K_UNIVERSE, universe)
            jput(blob, K_DIVIDENDS, dividends)
        self.report(items, events)
        return 1 if self.failed else 0  # 有步驟失敗仍寫出產出（沿用快取），但回非 0 讓 workflow 發通知

    # ---------------------------------------------------------- 持股抓取
    def fetch_holdings(self, codes, snap_dates, new_snaps):
        from app import etf_holdings_src as hsrc
        S, a = self.S, self.args
        monday = self.now.weekday() == 0
        forced = [c.strip().upper() for c in (a.holdings_codes or "").split(",") if c.strip()]
        original = hsrc.ACTIVE_ETFS + hsrc.GENERAL_ETFS

        def daily(c):
            k = set(self.meta[c]["cls"]["kinds"])
            return bool(k & {"主動式"}) or (bool(k & {"股票型", "平衡型"}) and not k & {"債券型", "槓桿反向", "期貨型"})
        # 今天已有快照者略過；但 precompute_active_etf 寫的快照沒有 others（海外／現金／期貨列），重抓一次補齊（約 14 檔）
        today_have = {c: f"{K_SNAP}{c}/{snap_dates[c][-1]}.json" for c in codes
                      if snap_dates.get(c) and snap_dates[c][-1] >= self.D}
        got = get_many(self.blob, list(today_have.values()))
        self.upgrade = {c for c, k in today_have.items() if got.get(k) is not None and "others" not in got[k]}
        due = []
        for c in codes:
            have = snap_dates.get(c, [])
            if c in today_have and c not in self.upgrade:
                continue
            if c in self.upgrade or c in forced or daily(c) or monday or a.weekly or not have:
                due.append(c)
        aum = {c: (self.meta[c].get("aum_hint") or 0) for c in codes}
        due.sort(key=lambda c: (c not in forced, c not in original, bool(snap_dates.get(c)), -aum[c], c))
        if a.holdings_limit is not None:
            due = due[:a.holdings_limit]
        log(f"-- 持股 Basic0007B：本次 {len(due)} 檔（週一／--weekly 才含債券、槓桿反向、期貨型）")
        n_new = 0
        for i, c in enumerate(due):
            if self.left() < 240:
                self.notes.append(f"時間預算不足，持股只抓了 {i}/{len(due)} 檔")
                break
            try:
                snap = S.fetch_holdings(self.http, c)
            except Exception as e:
                log(f"  ✗ 持股 {c}: {e!r}")
                continue
            if not snap or not snap.get("date"):
                continue
            have = snap_dates.get(c, [])
            upgrade = c in self.upgrade and have and snap["date"] == have[-1]
            if have and snap["date"] <= have[-1] and not upgrade:
                continue  # MoneyDJ 尚未更新
            base = have[:-1] if upgrade else have
            prev = jget(self.blob, f"{K_SNAP}{c}/{base[-1]}.json") if base else None
            jput(self.blob, f"{K_SNAP}{c}/{snap['date']}.json", snap)
            if not upgrade:
                snap_dates.setdefault(c, []).append(snap["date"])
            new_snaps[c] = (snap, prev)
            n_new += 1
            if "主動式" in self.meta[c]["cls"]["kinds"] and snap.get("rows") and not upgrade:
                res = hsrc.diff(snap, prev)
                res.update({"code": c, "name": snap.get("name", ""), "source": "MoneyDJ 基金持股（Basic0007B）"})
                jput(self.blob, f"{PFX}active_etf_{c}.json", res)
            if (i + 1) % 25 == 0:
                log(f"  … {i + 1}/{len(due)}（{time.time() - self.t0:.0f}s）")
        log(f"  新快照 {n_new} 檔")

    # ---------------------------------------------------------- 單檔靜態資料與分類
    def is_new_listing(self, listing_date) -> bool:
        return bool(listing_date) and listing_date >= d_add(self.D, -NEW_LISTING_DAYS)

    def static_meta(self, c, twse, tpex, meta_tpex, basics, prev_items) -> dict:
        from app.etf_classify import classify, issuer_from_name
        tw, tp, mt, b, pv = twse.get(c) or {}, tpex.get(c) or {}, meta_tpex.get(c) or {}, basics.get(c) or {}, prev_items.get(c) or {}
        lake_name = (self.lake_today.get(c) or {}).get("name")
        name = tw.get("name") or tp.get("name") or lake_name or pv.get("name") or c
        index = tw.get("index") or tp.get("index") or mt.get("index") or b.get("index") or pv.get("index")
        fund_type = tw.get("fund_type") or mt.get("cate") or pv.get("fund_type")
        cls = classify(c, name, index or "", tw.get("fund_type") or "", tw.get("foreign") or "", mt.get("cate") or "",
                       mt.get("tags") or [], b.get("target") or "", b.get("region") or "")
        issuer = tp.get("issuer") or mt.get("issuer") or b.get("issuer") or \
            issuer_from_name(tw.get("full_name") or "", name, mt.get("full_name") or "") or pv.get("issuer")
        return {"name": lake_name or name, "listing_date": tw.get("listing_date") or tp.get("listing_date") or
                mt.get("listing_date") or b.get("listing_date") or pv.get("listing_date"),
                "inception": tw.get("inception") or b.get("inception") or pv.get("inception"),
                "issuer": issuer, "index": index, "fund_type": fund_type,
                "manager": tw.get("manager") or mt.get("manager") or b.get("manager") or pv.get("manager"),
                "custodian": b.get("custodian") or tw.get("custodian"), "target": b.get("target"),
                "cls": cls, "aum_hint": tp.get("aum_b") or (b.get("aum_m") or 0) / 100 or pv.get("aum_b") or 0}

    # ---------------------------------------------------------- 單檔組裝
    def build_one(self, c, b, div_rows, nav, tdcc_lv, tp, snap, industry, tdcc_snaps, sdates, prev_det,
                  new_snap, nav_since, tdcc_since):
        from app.etf_classify import div_freq_norm
        m = self.meta[c]
        cls = m["cls"]
        ps = price_stats(self.hist.get(c, []), self.D)
        close = ps["close"]
        inception = m["inception"] or m["listing_date"]
        age = r2((dt.date.fromisoformat(self.D) - dt.date.fromisoformat(inception)).days / 365.25, 1) if inception else None
        ds = div_stats(div_rows, close, self.D, b.get("div_freq") or div_freq_norm(b.get("div_freq_raw")),
                       bool(b.get("fetched")), age)
        units, nv = nav.get("units"), nav.get("nav") or nav.get("est_nav")
        aum_b = r2(units * nv / 1e8, 1) if units and nv else (tp.get("aum_b") or (r2(b["aum_m"] / 100, 1) if b.get("aum_m") else None))
        holders = None
        if tdcc_lv:
            from app.etf_sources import tdcc_summary
            holders = tdcc_summary(tdcc_lv)["holders"] or None
        holders = holders or tp.get("holders")
        fresh_snap = snap if snap and snap.get("date") and snap["date"] >= d_add(self.D, -SNAP_FRESH_DAYS) else None
        hv = holdings_view(snap, industry)
        hv_fresh = hv if fresh_snap else holdings_view(None, industry)
        item = {
            "code": c, "name": m["name"], "market": self.market[c], "listing_date": m["listing_date"],
            "inception": m["inception"], "issuer": m["issuer"], "index": m["index"], "fund_type": m["fund_type"],
            "manager": m["manager"], "kinds": cls["kinds"], "themes": cls["themes"], "markets": cls["markets"],
            "bond_tags": cls["bond_tags"], "close": close, "chg": ps["chg"], "chg_pct": ps["chg_pct"],
            "volume_lots": ps["volume_lots"], "est_nav": nav.get("est_nav"), "nav": nav.get("nav"),
            "premium_pct": nav.get("premium"), "aum_b": aum_b, "holders": holders,
            "fee_mgmt": b.get("fee_mgmt"), "fee_total": b.get("fee_total"), "div_freq": ds["div_freq"],
            "div_ttm": ds["div_ttm"], "yield_ttm": ds["yield_ttm"], "last_div": ds["last_div"], "est_yield": ds["est_yield"],
            "ret_1m": ps["ret_1m"], "ret_3m": ps["ret_3m"], "ret_1y": ps["ret_1y"], "vol_1y": ps["vol_1y"],
            "tsmc_pct": hv_fresh["tsmc_pct"], "top10_pct": hv_fresh["top10_pct"], "n_holdings": hv_fresh["n_holdings"],
            "bond_tenor": cls["bond_tenor"], "bond_credit": cls["bond_credit"],
            "is_active": "主動式" in cls["kinds"], "new_listing": self.is_new_listing(m["listing_date"]), "age_years": age,
        }
        # 成分股進出：沿用上次 detail 的 changes，加上今天新快照的比對；沒有上次 detail 時從既有快照重建
        changes = {x["date"]: x for x in ((prev_det or {}).get("changes") or [])}
        if prev_det is None and len(sdates) >= 2:
            ds_ = sdates[-(CHANGE_SNAPSHOTS + 1):]
            got = get_many(self.blob, [f"{K_SNAP}{c}/{d}.json" for d in ds_], workers=8)
            snaps = [got[f"{K_SNAP}{c}/{d}.json"] for d in ds_]
            for p_, q_ in zip(snaps, snaps[1:]):
                ch = snap_changes(p_, q_)
                if ch:
                    changes[ch["date"]] = ch
        elif new_snap:
            ch = snap_changes(new_snap[1], new_snap[0])
            if ch:
                changes[ch["date"]] = ch
        cutoff = sdates[-CHANGE_SNAPSHOTS] if len(sdates) >= CHANGE_SNAPSHOTS else ""
        changes_l = sorted((x for d, x in changes.items() if d >= cutoff), key=lambda x: x["date"], reverse=True)
        tdcc_rows = []
        if tdcc_snaps:
            from app.etf_sources import tdcc_summary
            for d in sorted(tdcc_snaps):
                lv = (tdcc_snaps[d] or {}).get(c)
                if lv:
                    tdcc_rows.append({"date": d, **tdcc_summary(lv)})
        notes = []
        notes.append(f"每日淨值自 {nav_since} 起累積" if nav_since else "每日淨值尚未開始累積")
        notes.append(f"集保股權分散自 {tdcc_since} 起每週累積" if tdcc_since else "集保股權分散尚未開始累積")
        if sdates:
            notes.append(f"持股快照自 {sdates[0]} 起累積；成分股進出依相鄰快照比對（近 {CHANGE_SNAPSHOTS} 個快照日）")
        else:
            notes.append("尚無持股快照（MoneyDJ 未揭露或尚未輪抓到）")
        if snap and not fresh_snap:
            notes.append(f"持股資料日 {snap.get('date')} 已超過 {SNAP_FRESH_DAYS} 天，總覽不顯示台積電占比等欄位")
        if ds["div_freq"] == "未標示":
            notes.append("配息頻率未標示（MoneyDJ 無資料且近一年無除息紀錄）")
        detail = {
            "code": c, "name": m["name"],
            "basics": {**item, "target": m["target"], "custodian": m["custodian"]},
            "holdings": hv["holdings"], "industry": hv["industry"], "changes": changes_l,
            "nav": nav_series(c, self.nav_snaps, self.nav_tdays) if self.nav_snaps else [],
            "insti": self.insti.get(c, [])[-INSTI_DAYS:], "tdcc": tdcc_rows,
            "dividends": [{"ex_date": r["ex_date"], "record_date": r.get("record_date"), "pay_date": r.get("pay_date"),
                           "amount": r.get("amount"), "yield_ann": r.get("yield_ann")} for r in div_rows[:24]],
            "yield_ttm": ds["yield_ttm"], "div_freq": ds["div_freq"],
            "sources": {
                "holdings": (f"MoneyDJ 基金持股（Basic0007B），資料日 {snap.get('date')}；海外／債券等無台股代號的列 lots 為 null"
                             if snap else "MoneyDJ 基金持股（Basic0007B）：尚無資料"),
                "nav": "證交所 MIS all_etf.txt 每日快照（正式淨值為次一交易日公布的前一營業日淨值；最新一日為預估淨值）",
                "tdcc": "集保 OpenData 1-5 每週快照（>400 張＝分級 12–15、>1000 張＝15、散戶＝≤10 張）",
                "dividends": "證交所 ETF 分配收益／除權息預告、櫃買中心 ETF 除息查詢／除權息預告、MoneyDJ 配息記錄（近二年，年化配息率）",
                "insti": "tw-stock-datalake 三大法人買賣超（張）",
                "basics": "MoneyDJ 基本資料（經理費／總管理費用／配息頻率）＋證交所 t187ap47_L／櫃買中心 ETF 清單",
            },
            "notes": notes,
        }
        return item, detail

    # ---------------------------------------------------------- 領息工具事件
    def dividend_events(self, items, divs) -> list[dict]:
        lo, hi = d_add(self.D, DIV_WINDOW[0]), d_add(self.D, DIV_WINDOW[1])
        out = []
        for it in items:
            for r in (divs.get(it["code"]) or {}).get("rows") or []:
                ex, pay = r.get("ex_date"), r.get("pay_date")
                if not ((ex and lo <= ex <= hi) or (pay and lo <= pay <= hi)):
                    continue
                out.append({"code": it["code"], "name": it["name"], "market": it["market"], "ex_date": ex,
                            "record_date": r.get("record_date"), "pay_date": pay, "amount": r.get("amount"),
                            "yield_ann": r.get("yield_ann"), "div_freq": it["div_freq"], "close": it["close"],
                            "est_yield": it["est_yield"], "yield_ttm": it["yield_ttm"], "last_div": it["last_div"],
                            "aum_b": it["aum_b"], "kinds": it["kinds"]})
        out.sort(key=lambda e: (e["ex_date"] or "", e["code"]))
        return out

    # ---------------------------------------------------------- 回報
    def report(self, items, events) -> None:
        n = len(items) or 1
        tw = sum(1 for x in items if x["market"] == "TWSE")
        log(f"== 完成：universe {len(items)} 檔（上市 {tw}、上櫃 {len(items) - tw}），配息事件 {len(events)} 筆")

        def pct(f):
            return f"{sum(1 for x in items if f(x)) / n * 100:.0f}%"
        log("  非空比例：kinds " + pct(lambda x: x["kinds"]) + "、themes " + pct(lambda x: x["themes"]) +
            "、markets " + pct(lambda x: x["markets"]))
        cols = ["close", "chg", "est_nav", "nav", "premium_pct", "aum_b", "holders", "fee_mgmt", "fee_total",
                "div_freq", "yield_ttm", "last_div", "est_yield", "ret_1m", "ret_1y", "vol_1y", "tsmc_pct",
                "top10_pct", "issuer", "listing_date", "inception", "age_years"]
        log("  欄位非 null：" + "、".join(f"{k} {pct(lambda x, k=k: x.get(k) is not None)}" for k in cols))
        log("  div_freq 非「未標示」：" + pct(lambda x: x["div_freq"] not in (None, "未標示")))
        bonds = [x for x in items if "債券型" in x["kinds"]]
        if bonds:
            log(f"  債券型 {len(bonds)} 檔：bond_tenor 非 null {sum(1 for x in bonds if x['bond_tenor']) / len(bonds) * 100:.0f}%、"
                f"bond_credit 非 null {sum(1 for x in bonds if x['bond_credit']) / len(bonds) * 100:.0f}%")
        for k, v in self.diff_official.items():
            if v:
                log(f"  {k}：{len(v)} 檔 {','.join(v[:40])}")
        log(f"  外部請求 {self.http.total} 次：" + "、".join(f"{h} {c}" for h, c in self.http.count.most_common())
            + (f"；失敗 {dict(self.http.errors)}" if self.http.errors else ""))
        log(f"  耗時 {time.time() - self.t0:.0f} 秒")
        for x in self.notes:
            log(f"  ⚠ {x}")
        if self.failed:
            log(f"  ✗ 失敗步驟：{', '.join(self.failed)}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="ETF 總覽盤後預算")
    ap.add_argument("--local", help="讀本機 lake 目錄（並預設寫到同一目錄），不碰 R2")
    ap.add_argument("--out", help="輸出根目錄（本機）；未給且無 --local 時寫 R2")
    ap.add_argument("--only", help="只處理這些代號（逗號分隔）；寫 R2 時不覆寫 universe／dividends")
    ap.add_argument("--skip-holdings", action="store_true", help="不抓持股")
    ap.add_argument("--holdings-limit", type=int, default=None, help="持股最多抓幾檔")
    ap.add_argument("--holdings-codes", help="持股必抓代號（逗號分隔，優先）")
    ap.add_argument("--basics-limit", type=int, default=60, help="MoneyDJ 基本資料／配息記錄每次輪抓檔數（預設 60）")
    ap.add_argument("--tpex-div-limit", type=int, default=20, help="上櫃 etfExDivPopup 每次輪抓檔數（近期除息者另計）")
    ap.add_argument("--weekly", action="store_true", help="強制跑每週項目（集保、產業別、債券等持股）")
    ap.add_argument("--no-weekly", action="store_true", help="不跑集保、產業別")
    ap.add_argument("--max-minutes", type=float, default=35, help="時間預算（分鐘），超過就略過剩下的外部抓取")
    args = ap.parse_args(argv)
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    return Run(args).run()


if __name__ == "__main__":
    sys.exit(main())
