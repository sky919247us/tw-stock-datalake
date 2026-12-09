"""T-21 排名區間（參考範圍）回測：買進排名帶內所有非成分股，看命中率與勝率。
python -m tw50.lead_range → reports/lead_range.html、reports/lead_range_candidates.csv
重用 backtest5y（LEAD=21 的排名）與 entry_timing（價格、除權息還原、成本）。"""
from __future__ import annotations

import datetime as dt
import html
from pathlib import Path

import numpy as np
import pandas as pd

from . import backtest5y as bt
from .calendar import get_review_dates, load_holidays, nth_friday
from .entry_timing import FEE, TAX, net, prices, trading_days
from .timing_html import CSS
from .tip_top50 import tip_review_dates

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "reports" / "lead_range.html"
CSV = ROOT / "reports" / "lead_range_candidates.csv"
SELLS = ["cutoff", "announce", "ann+1", "execution"]
SL = {"cutoff": "基準日", "announce": "公告日", "ann+1": "公告+1", "execution": "執行日"}
BANDS50, DEL50, BANDS_TIP = [35, 40, 45, 50, 55, 60], [50, 55, 60, 65], [45, 50, 55, 60, 65]
e = html.escape


def _pts(cutoff, announce, execution):
    cal = trading_days(cutoff - dt.timedelta(days=50), execution + dt.timedelta(days=10))
    if cutoff not in cal:
        cutoff = max(d for d in cal if d <= cutoff)
    i = cal.index(cutoff)
    ann = max((d for d in cal if d <= announce), default=None) if cal[-1] >= announce else None
    a1 = next((d for d in cal if ann and d > ann), None)
    ex = max((d for d in cal if d <= execution), default=None) if cal[-1] >= execution else None
    return {"T-20": cal[i - 20], "cutoff": cutoff, "announce": ann, "ann+1": a1, "execution": ex}


def _px(code, pts, cache={}):
    d0 = pts["T-20"]
    d1 = max(v for v in pts.values() if v)
    k = (code, d0, d1)
    if k not in cache:
        cache[k] = prices(code, d0, d1)
    df = cache[k]
    out = {}
    for p, d in pts.items():
        r = df[df.date == d] if d is not None and len(df) else df.iloc[0:0]
        out[p] = float(r.open.iloc[0] * r.adj.iloc[0]) if len(r) and r.open.iloc[0] > 0 else np.nan
    return out


def _mom(code, t20):
    """T-40 開盤 → T-20 開盤 報酬（買進前一個月動能，T-21 收盤後即可得知）。"""
    cal = trading_days(t20 - dt.timedelta(days=70), t20)
    if len(cal) < 21:
        return np.nan
    t40 = cal[-21]
    df = prices(code, t40, t20)
    a, b = df[df.date == t40], df[df.date == t20]
    if not len(a) or not len(b) or a.open.iloc[0] <= 0:
        return np.nan
    return float(b.open.iloc[0] * b.adj.iloc[0] / (a.open.iloc[0] * a.adj.iloc[0]) - 1)


def _rets(code, pts):
    s, b = _px(code, pts), _px("0050", pts)
    o = {}
    for p in SELLS:
        r = s[p] / s["T-20"] - 1
        bm = b[p] / b["T-20"] - 1
        o[f"ret_{p}"], o[f"bm_{p}"] = r, bm
        o[f"ex_{p}"] = r - bm
        o[f"nex_{p}"] = net(r) - bm if not pd.isna(r) else np.nan
    return o


# ---------------------------------------------------------------- 資料收集

def collect_0050():
    hol = load_holidays()
    t1 = pd.read_csv(ROOT / "reports" / "backtest_5y_0050.csv", dtype={"code": str})
    t1 = t1[(t1.action == "add") & (t1.predicted == 1)]
    bt.LEAD = 21
    rows = bt.run_0050([(y, q) for y in range(2022, 2027) for q in (1, 2, 3, 4)])
    cands, dels, qinfo = [], [], []
    for r in rows:
        y, q = int(r["review"][:4]), int(r["review"][-1])
        rd = get_review_dates(y, q, hol)
        pts = _pts(r["cutoff"], nth_friday(y, q * 3, 1), rd.execution)
        el = r["elig"]
        rank = dict(zip(el.code, el["rank"]))
        name = dict(zip(r["uni"].code, r["uni"].name))
        p1 = set(t1[t1.review == r["review"]].code)
        qinfo.append(dict(review=r["review"], act_add=r["act_add"], act_del=r["act_del"], pts=pts, members=r["members"]))
        for c in el.code[el["rank"] <= max(BANDS50)]:
            if c in r["members"]:
                continue
            cands.append(dict(etf="0050", review=r["review"], code=c, name=name.get(c, c), rank=rank[c],
                              added=int(c in r["act_add"]), t1_pred=int(c in p1),
                              mom=_mom(c, pts["T-20"]),
                              **{f"d_{k}": v for k, v in pts.items()}, **_rets(c, pts)))
        for c in r["members"]:
            rk = rank.get(c, 9999)
            if rk >= min(DEL50):
                dels.append(dict(review=r["review"], code=c, name=name.get(c, c), rank=rk,
                                 deleted=int(c in r["act_del"]), **_rets(c, pts)))
    return pd.DataFrame(cands), pd.DataFrame(dels), qinfo


def collect_tip():
    hol = load_holidays()
    ann = pd.read_csv(ROOT / "data" / "announcements_009816.csv", dtype=str)
    bt.LEAD = 21
    rows = bt.run_009816([(2025, 11)] + [(2026, m) for m in (2, 5, 8, 11)])
    cands, qinfo = [], []
    for r in rows:
        if not r["has_actual"]:
            continue
        m = int(r["review"][5:])
        td = tip_review_dates(2026, m, hol)
        sub = ann[ann.review_date.str[5:7] == f"{m:02d}"]
        exe = dt.date.fromisoformat(sub.review_date.iloc[0])
        pts = _pts(r["cutoff"], td.base, exe)
        el = r["elig"]
        name = dict(zip(r["uni"].code, r["uni"].name))
        qinfo.append(dict(review=r["review"], act_add=r["act_add"], pts=pts))
        for c, rk in zip(el.code, el["rank"]):
            if rk > max(BANDS_TIP) or c in r["members"]:
                continue
            cands.append(dict(etf="009816", review=r["review"], code=c, name=name.get(c, c), rank=rk,
                              added=int(c in r["act_add"]), t1_pred=0,
                              **{f"d_{k}": v for k, v in pts.items()}, **_rets(c, pts)))
    return pd.DataFrame(cands), qinfo


# ---------------------------------------------------------------- 統計

def band_stats(c: pd.DataFrame, qinfo, bands):
    out = []
    nq = len(qinfo)
    tot_add = sum(len(q["act_add"]) for q in qinfo)
    for n in bands:
        s = c[c["rank"] <= n]
        row = dict(N=n, nq=nq, cand=len(s), per_q=len(s) / nq, hit=int(s.added.sum()), tot_add=tot_add,
                   prec=s.added.mean() if len(s) else np.nan, rec=s.added.sum() / tot_add if tot_add else np.nan)
        for p in SELLS:
            x = s[f"ex_{p}"].dropna()
            row[f"n_{p}"] = len(x)
            row[f"mean_{p}"], row[f"med_{p}"] = x.mean(), x.median()
            row[f"win_{p}"] = (x > 0).mean() if len(x) else np.nan
            row[f"nmean_{p}"] = s[f"nex_{p}"].dropna().mean()
            row[f"nwin_{p}"] = (s[f"nex_{p}"].dropna() > 0).mean() if len(x) else np.nan
            bq = s.groupby("review")[f"nex_{p}"].mean().dropna()
            row[f"bq_{p}"], row[f"bqwin_{p}"], row[f"bqn_{p}"] = bq.mean(), (bq > 0).mean() if len(bq) else np.nan, len(bq)
        row["add_ex"] = s[s.added == 1].ex_execution.dropna().mean()
        row["non_ex"] = s[s.added == 0].ex_execution.dropna().mean()
        row["add_ex_c"] = s[s.added == 1].ex_cutoff.dropna().mean()
        row["non_ex_c"] = s[s.added == 0].ex_cutoff.dropna().mean()
        # 兩步驟：T-1 預測未納入者於基準日開盤賣出；預測納入者抱到執行日開盤
        two = np.where(s.t1_pred == 1, s.nex_execution, s.nex_cutoff)
        two = pd.Series(two, index=s.index)
        ok = s.d_execution.notna()
        tw = two[ok].dropna()
        row["two_mean"], row["two_med"] = tw.mean(), tw.median()
        row["two_win"] = (tw > 0).mean() if len(tw) else np.nan
        row["two_n"] = len(tw)
        bq2 = two[ok].groupby(s.review[ok]).mean().dropna()
        row["two_bq"], row["two_bqwin"] = bq2.mean(), (bq2 > 0).mean()
        row["kept"] = int(s[ok].t1_pred.sum())
        out.append(row)
    return pd.DataFrame(out)


def del_stats(d: pd.DataFrame, qinfo):
    tot = sum(len(q["act_del"]) for q in qinfo)
    out = []
    for m in DEL50:
        s = d[d["rank"] >= m]
        x = s.ex_execution.dropna()
        out.append(dict(M=m, cnt=len(s), per_q=len(s) / len(qinfo), hit=int(s.deleted.sum()), tot=tot,
                        prec=s.deleted.mean() if len(s) else np.nan, rec=s.deleted.sum() / tot,
                        mean=x.mean(), med=x.median(), win=(x > 0).mean(), n=len(x),
                        mean_del=s[s.deleted == 1].ex_execution.dropna().mean(),
                        mean_keep=s[s.deleted == 0].ex_execution.dropna().mean()))
    return pd.DataFrame(out)


# ---------------------------------------------------------------- HTML

def pct(v, d=1, sign=True):
    if v is None or pd.isna(v):
        return "—"
    return f"{v * 100:+.{d}f}%" if sign else f"{v * 100:.{d}f}%"


def cl(v):
    return "" if v is None or pd.isna(v) else ("pos" if v > 0 else "neg")


def line_chart(bs: pd.DataFrame, series, title):
    W, H, L, R, T, B = 720, 280, 50, 130, 20, 40
    xs = list(bs.N)
    vals = [v for k, _, _ in series for v in bs[k] if not pd.isna(v)]
    lo, hi = min(0, min(vals)), max(vals)
    hi = hi + (hi - lo) * 0.08
    fx = lambda n: L + (n - xs[0]) / (xs[-1] - xs[0]) * (W - L - R)
    fy = lambda v: T + (hi - v) / (hi - lo) * (H - T - B)
    g = []
    for k in range(6):
        v = lo + (hi - lo) * k / 5
        g.append(f"<line class='grid' x1='{L}' x2='{W-R}' y1='{fy(v):.1f}' y2='{fy(v):.1f}'/>"
                 f"<text class='tick' x='{L-6}' y='{fy(v)+4:.1f}' text-anchor='end'>{v*100:.0f}%</text>")
    if lo < 0:
        g.append(f"<line class='zero' x1='{L}' x2='{W-R}' y1='{fy(0):.1f}' y2='{fy(0):.1f}'/>")
    for n in xs:
        g.append(f"<text class='tick' x='{fx(n):.1f}' y='{H-B+18}' text-anchor='middle'>前{n}</text>")
    for k, lab, col in series:
        pts = [(fx(n), fy(v)) for n, v in zip(xs, bs[k]) if not pd.isna(v)]
        g.append(f"<polyline fill='none' stroke='{col}' stroke-width='2.2' points='{' '.join(f'{a:.1f},{b:.1f}' for a, b in pts)}'/>")
        g += [f"<circle cx='{a:.1f}' cy='{b:.1f}' r='3.5' fill='{col}'/>" for a, b in pts]
        a, b = pts[-1]
        g.append(f"<text class='lab' x='{a+8:.1f}' y='{b+4:.1f}' fill='{col}' style='fill:{col}'>{lab}</text>")
    return (f"<svg class='chart' viewBox='0 0 {W} {H}' role='img' aria-label='{e(title)}'>{''.join(g)}</svg>")


def band_table(bs, tip=False):
    h = ("<tr><th>排名帶</th><th>候選/期</th><th>命中/候選<br>精確</th><th>命中/實際<br>召回</th>"
         "<th>→執行 平均超額</th><th>中位數</th><th>勝率</th><th>扣成本平均</th><th>籃子期勝率</th>"
         "<th>→基準日 平均超額</th><th>中位數</th><th>勝率</th><th>扣成本平均</th><th>納入者→執行</th><th>未納入者→執行</th></tr>")
    rows = []
    for r in bs.itertuples():
        rows.append(
            f"<tr><td>前 {r.N}</td><td class='num'>{r.per_q:.1f}</td><td class='num'>{r.hit}/{r.cand} = {pct(r.prec,0,False)}</td>"
            f"<td class='num'>{r.hit}/{r.tot_add} = {pct(r.rec,0,False)}</td>"
            + "".join(f"<td class='num {cl(v)}'>{f(v)}</td>" for v, f in [
                (r.mean_execution, pct), (r.med_execution, pct), (r.win_execution, lambda v: pct(v, 0, False)),
                (r.nmean_execution, pct), (r.bqwin_execution, lambda v: pct(v, 0, False)),
                (r.mean_cutoff, pct), (r.med_cutoff, pct), (r.win_cutoff, lambda v: pct(v, 0, False)),
                (r.nmean_cutoff, pct), (r.add_ex, pct), (r.non_ex, pct)]) + "</tr>")
    return f"<table><thead>{h}</thead><tbody>{''.join(rows)}</tbody></table>"


def heat(bs):
    vals = [bs[f"nmean_{p}"].abs().max() for p in SELLS]
    lim = max(0.02, max(vals))
    head = "".join(f"<th>{SL[p]}</th>" for p in SELLS)
    rows = []
    for _, r in bs.iterrows():
        cells = []
        for p in SELLS:
            v, w = r[f"nmean_{p}"], r[f"nwin_{p}"]
            t = 0 if pd.isna(v) else min(abs(v) / lim, 1)
            bg = f"rgba(47,163,122,{t*.85:.2f})" if v > 0 else f"rgba(217,87,61,{t*.85:.2f})"
            cells.append(f"<td style='background:{bg}' title='n={int(r['n_' + p])}'><b>{pct(v)}</b><small>勝率 {pct(w,0,False)}</small></td>")
        rows.append(f"<tr><th>前 {int(r.N)}</th>{''.join(cells)}</tr>")
    return f"<table class='heat'><thead><tr><th>帶＼賣點</th>{head}</tr></thead><tbody>{''.join(rows)}</tbody></table>"


def two_table(bs):
    rows = []
    for r in bs.itertuples():
        rows.append(f"<tr><td>前 {r.N}</td><td class='num'>{r.two_n}</td><td class='num'>{r.kept}</td>"
                    f"<td class='num {cl(r.nmean_execution)}'>{pct(r.nmean_execution)}</td><td class='num'>{pct(r.nwin_execution,0,False)}</td>"
                    f"<td class='num {cl(r.nmean_cutoff)}'>{pct(r.nmean_cutoff)}</td><td class='num'>{pct(r.nwin_cutoff,0,False)}</td>"
                    f"<td class='num {cl(r.two_mean)}'><b>{pct(r.two_mean)}</b></td><td class='num {cl(r.two_med)}'>{pct(r.two_med)}</td>"
                    f"<td class='num'>{pct(r.two_win,0,False)}</td><td class='num {cl(r.two_bq)}'>{pct(r.two_bq)}</td><td class='num'>{pct(r.two_bqwin,0,False)}</td></tr>")
    return ("<table><thead><tr><th>排名帶</th><th>筆數</th><th>T-1 留倉數</th><th>全抱到執行<br>扣成本平均</th><th>勝率</th>"
            "<th>全在基準日賣<br>扣成本平均</th><th>勝率</th><th>兩步驟<br>扣成本平均</th><th>中位數</th><th>勝率</th>"
            "<th>籃子/期平均</th><th>期勝率</th></tr></thead><tbody>" + "".join(rows) + "</tbody></table>")


def del_table(ds):
    rows = [f"<tr><td>排名 ≥ {r.M}</td><td class='num'>{r.cnt}（{r.per_q:.1f}/期）</td><td class='num'>{r.hit}/{r.cnt} = {pct(r.prec,0,False)}</td>"
            f"<td class='num'>{r.hit}/{r.tot} = {pct(r.rec,0,False)}</td><td class='num {cl(r.mean)}'>{pct(r.mean)}</td>"
            f"<td class='num {cl(r.med)}'>{pct(r.med)}</td><td class='num'>{pct(r.win,0,False)}</td>"
            f"<td class='num {cl(r.mean_del)}'>{pct(r.mean_del)}</td><td class='num {cl(r.mean_keep)}'>{pct(r.mean_keep)}</td></tr>"
            for r in ds.itertuples()]
    return ("<table><thead><tr><th>條件（現有成分股）</th><th>檔數</th><th>精確</th><th>召回</th><th>T-20→執行 平均超額</th>"
            "<th>中位數</th><th>超額>0 比例</th><th>實際被刪者</th><th>未被刪者</th></tr></thead><tbody>" + "".join(rows) + "</tbody></table>")


def cand_list(c, n):
    s = c[c["rank"] <= n].sort_values(["review", "rank"])
    out = []
    for q, g in s.groupby("review", sort=True):
        items = "".join(
            f"<tr><td>{e(str(r.code))} {e(str(r.name))}</td><td class='num'>{r.rank}</td><td>{'✔ 納入' if r.added else '—'}</td>"
            f"<td>{'是' if r.t1_pred else ''}</td><td class='num {cl(r.ex_cutoff)}'>{pct(r.ex_cutoff)}</td>"
            f"<td class='num {cl(r.ex_execution)}'>{pct(r.ex_execution) if not pd.isna(r.ex_execution) else '尚未發生'}</td></tr>"
            for r in g.itertuples())
        out.append(f"<tr><th colspan='6'>{q}（T-20 {g['d_T-20'].iloc[0]}）</th></tr>{items}")
    return ("<table><thead><tr><th>股票</th><th>T-21 排名</th><th>實際</th><th>T-1 預測納入</th><th>→基準日 超額</th><th>→執行 超額</th></tr></thead><tbody>"
            + "".join(out) + "</tbody></table>")


MOM_TH = (0.0, 0.05, 0.10)
STAKE = 10000


def money_html(c50, N) -> str:
    """每檔 1 萬元、T-20 開盤買、執行日開盤賣的實際損益（扣成本），以及動能篩選比較。"""
    d = c50[c50.ret_execution.notna()].copy()
    d["pnl"] = STAKE * d.ret_execution.map(net)
    d["bmv"] = STAKE * d.bm_execution
    b = d[d["rank"] <= N]
    q = b.groupby("review").agg(n=("code", "size"), pnl=("pnl", "sum"), bmv=("bmv", "sum"))
    rows = "".join(f"<tr><td>{k}</td><td class='num'>{int(r.n)}</td><td class='num'>{r.n*STAKE:,.0f}</td>"
                   f"<td class='num {cl(r.pnl)}'>{r.pnl:+,.0f}</td><td class='num {cl(r.bmv)}'>{r.bmv:+,.0f}</td></tr>"
                   for k, r in q.iterrows())
    nq = len(q)
    head = (f"<p>前 {N}：{nq} 季共 {len(b)} 檔次、投入 {len(b)*STAKE:,.0f} 元，<b class='{cl(b.pnl.sum())}'>總損益 {b.pnl.sum():+,.0f} 元</b>"
            f"（{b.pnl.sum()/len(b)/STAKE:+.1%}），每季平均 {q.pnl.mean():+,.0f} 元，賺錢季 {(q.pnl>0).sum()}/{nq}；"
            f"同額同期買 0050 損益 {b.bmv.sum():+,.0f} 元，勝過 0050 的季 {(q.pnl>q.bmv).sum()}/{nq}。</p>")
    tbl = ("<table><thead><tr><th>季</th><th>檔數</th><th>投入</th><th>損益（扣成本）</th><th>同額買 0050</th></tr></thead><tbody>"
           + rows + "</tbody></table>")
    variants = [(f"前 {N}（基準）", b), ("前 35", d[d["rank"] <= 35])]
    variants += [(f"前 {N} 且 動能 &gt; {t:.0%}", b[b.mom > t]) for t in MOM_TH]
    variants.append((f"前 35 或（前 {N} 且 動能 &gt; 10%）", b[(b["rank"] <= 35) | (b.mom > 0.10)]))
    ann = b.copy()
    ann["pnl"] = np.where(ann.added == 1, ann.pnl, STAKE * ann["ret_ann+1"].map(net))
    variants.append(("公告隔日賣掉未納入者", ann))
    vr = []
    for tag, s_ in variants:
        g = s_.groupby("review").agg(pnl=("pnl", "sum"), bmv=("bmv", "sum"))
        vr.append(f"<tr><td>{tag}</td><td class='num'>{len(s_)}</td><td class='num'>{len(g)}</td>"
                  f"<td class='num {cl(s_.pnl.sum())}'>{s_.pnl.sum():+,.0f}</td><td class='num'>{s_.pnl.sum()/max(len(s_),1)/STAKE:+.1%}</td>"
                  f"<td class='num'>{(s_.pnl>0).mean():.0%}</td><td class='num'>{(g.pnl>0).mean():.0%}</td>"
                  f"<td class='num'>{(s_.pnl>s_.bmv).mean():.0%}</td><td class='num'>{s_.bmv.sum():+,.0f}</td></tr>")
    vt = ("<table><thead><tr><th>方案</th><th>檔次</th><th>出手季</th><th>總損益</th><th>單檔平均</th><th>單檔勝率</th>"
          "<th>季勝率</th><th>單檔贏 0050</th><th>同額 0050</th></tr></thead><tbody>" + "".join(vr) + "</tbody></table>")
    ma, mn = b[b.added == 1].mom, b[b.added == 0].mom
    return f"""<h2>每檔 1 萬元實際損益（T-20 開盤買 → 執行日開盤賣）</h2>
<div class="card">{head}{tbl}<p class="sub">損益扣買賣手續費與證交稅；0050 對照不扣費。零股、股數取整未計。尚未到執行日的季不計。</p></div>
<h2>提高勝率：加上買進前動能</h2>
<div class="card">
<p>動能 = T-40 開盤 → T-20 開盤 的還原報酬（買進前一個月漲幅，T-21 收盤即可得知，未用到未來資料）。
帶內實際被納入者動能平均 {pct(ma.mean())}、中位 {pct(ma.median())}；未納入者平均 {pct(mn.mean())}、中位 {pct(mn.median())}——市場在 T-20 前就開始卡位，強勢股較可能是真的會被納入的。</p>
{vt}
<ul><li>動能 &gt; 10% 把單檔報酬與季勝率拉高，但出手季數與總損益變少；門檻是事後挑的，樣本 19 季，有過度配適風險。</li>
<li>「公告後才砍未納入者」反而較差：未納入者多半在公告前已跌完，公告後再賣是賣在低點。</li></ul>
</div>"""


SITE_OUT = ROOT / "site" / "lead_range.html"
SITE_NAV_CSS = '.tabs{display:flex;gap:6px;margin:0 0 16px;border-bottom:1px solid var(--line,#ddd)}.tabs a{padding:8px 14px;text-decoration:none;color:inherit;opacity:.65;border-bottom:2px solid transparent;margin-bottom:-1px;font-weight:600}.tabs a.on{opacity:1;border-color:var(--accent,#2563eb);color:var(--accent,#2563eb)}'


def advice_html(b50, ds, rec) -> str:
    """報告底部「買賣建議」：時點與選股規則，數字取自本頁回測。"""
    N = int(rec.N)
    r35 = b50[b50.N == 35].iloc[0] if (b50.N == 35).any() else None
    d55 = ds[ds.M == 55].iloc[0] if (ds.M == 55).any() else None
    cons = (f"<li><b>保守版：只買 T-21 排名前 35 的非成分股</b>——每期約 {r35.per_q:.1f} 檔，精確 {pct(r35.prec,0,False)}、"
            f"召回 {int(r35.hit)}/{int(r35.tot_add)}，T-20→執行扣成本平均 {pct(r35.nmean_execution)}、勝率 {pct(r35.win_execution,0,False)}。"
            "出手機會少，但幾乎買到的都會被納入。</li>") if r35 is not None else ""
    dele = (f"<li><b>迴避：</b>手上若有現有成分股 T-21 排名 ≥ 55，被剔除機率約 {pct(d55.prec,0,False)}，"
            f"T-20→執行超額中位 {pct(d55.med)}，建議在 T-20 前減碼或換股（放空需另計借券費，未回測）。</li>") if d55 is not None else ""
    return f"""<h2>買賣建議（依 0050 回測整理）</h2>
<div class="card">
<h3>何時買</h3>
<ul>
<li><b>審核資料基準日前約 20 個交易日（T-20）開盤買進。</b>T-20→基準日是整段最強的區間（實際納入股平均超額約 +11%、勝率約 8 成，見 reports/entry_timing.md）；等到基準日才買，大部分漲幅已經發生。</li>
<li>選股用前一天（T-21）收盤排名，當天就能算出，不需要等公告。</li>
<li>不建議等公告日才追：基準日→公告日平均 −2.4%、勝率 39%，公告前常先回檔；公告後到執行日仍有約 +5%，但屬於較少數股票的表現。</li>
</ul>
<h3>何時賣</h3>
<ul>
<li><b>最晚在執行日（FTSE 調整生效前最後交易日，通常是審核月第 3 個週五）開盤賣出。</b>執行日→生效後 5 日平均 −4.0%、勝率只有 16%，被動買盤結束後普遍回落，不要抱過生效日。</li>
<li>基準日後若 T-1 精準預測顯示「不會納入」，回測顯示提早砍掉反而較差（前 {N} 兩步驟策略平均 {pct(rec.two_mean)}，整籃抱到執行 {pct(rec.nmean_execution)}），因此建議整籃抱到執行日開盤一起出場，簡單且結果較好。</li>
</ul>
<h3>怎麼選股</h3>
<ul>
<li><b>主方案：T-21 收盤時，市值排名前 {N} 名、但還不是 0050 成分股的股票全部買進（等權）。</b>每期約 {rec.per_q:.1f} 檔，召回 {int(rec.hit)}/{int(rec.tot_add)}（過去 20 季實際納入股全部在內），
精確 {pct(rec.prec,0,False)}；T-20→執行扣成本平均超額 {pct(rec.nmean_execution)}、中位 {pct(rec.med_execution)}、勝率 {pct(rec.win_execution,0,False)}。
賺錢靠「被納入的那幾檔」撐起整籃（帶內納入股平均 {pct(rec.add_ex)}、未納入股平均 {pct(rec.non_ex)}），所以要整籃買、不要只挑一兩檔。</li>
{cons}
<li><b>提高勝率版：</b>前 {N} 中只買 T-40→T-20 已上漲超過 10% 的（見上節「提高勝率」表）；出手次數變少、單檔與季勝率較高。</li>
<li>排除：manual_exclude 名單、全額交割／停止交易股、流動性太差的股票；排名用全部股數市值（自由流通率未建模）。</li>
{dele}
<li>009816 樣本只有 4 次，回測找不到穩定的區間，暫不建議套用同一套做法。</li>
</ul>
<p class="sub">以上為歷史回測歸納，平均值受少數大漲股影響大（中位數遠低於平均），未計滑價與衝擊成本；非投資建議。</p>
</div>"""


def main():
    c50, d50, q50 = collect_0050()
    ctip, qtip = collect_tip()
    pd.concat([c50, ctip]).to_csv(CSV, index=False, encoding="utf-8-sig")
    b50, bt_ = band_stats(c50, q50, BANDS50), band_stats(ctip, qtip, BANDS_TIP)
    ds = del_stats(d50, q50)
    # 推薦：召回 ≥ 80% 的帶中，扣成本「T-20→執行」平均超額最高者
    ok = b50[b50.rec >= 0.8]
    rec = ok.loc[ok.nmean_execution.idxmax()] if len(ok) else b50.loc[b50.nmean_execution.idxmax()]
    best_two = b50.loc[b50.two_mean.idxmax()]
    N = int(rec.N)
    miss = c50[(c50["rank"] <= N)]
    tot_add = int(rec.tot_add)
    act_codes = [(q["review"], a) for q in q50 for a in q["act_add"]]
    rk = {(r.review, r.code): r.rank for r in c50.itertuples()}
    outside = [f"{q} {a}（T-21 排名 {rk.get((q, a), '>' + str(max(BANDS50)) + ' 或不合格')}）" for q, a in act_codes if rk.get((q, a), 999) > N]

    ser = [("prec", "精確", "#2563c9"), ("rec", "召回", "#8a6fd1"), ("win_execution", "勝率→執行", "#2fa37a"), ("win_cutoff", "勝率→基準日", "#d9a23d")]
    ser2 = [("mean_execution", "平均→執行", "#2fa37a"), ("med_execution", "中位→執行", "#1f6f50"),
            ("mean_cutoff", "平均→基準日", "#d9a23d"), ("med_cutoff", "中位→基準日", "#c2410c")]
    n_px_miss = int(c50.ex_cutoff.isna().sum())
    advice = money_html(c50, N) + advice_html(b50, ds, rec)
    html_ = f"""<!DOCTYPE html><html lang="zh-Hant"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>T-21 排名區間參考範圍回測</title><style>{CSS}</style></head><body><main>
<h1>提前一個月：用「排名區間」代替精準預測</h1>
<p class="sub">0050 2022Q1–2026Q4（20 季）、009816 2026 年 4 次實際審核。T-21 收盤排名 → T-20 開盤買進帶內所有非成分股。產生於 {dt.date.today()}。非投資建議。</p>
<div class="kpis">
<div class="kpi"><span>推薦帶（召回≥80% 中扣成本→執行最佳）</span><b>0050 前 {N}</b><span>{rec.per_q:.1f} 檔/期，精確 {pct(rec.prec,0,False)}、召回 {int(rec.hit)}/{tot_add}</span></div>
<div class="kpi"><span>前 {N}｜T-20→執行 扣成本平均超額</span><b class="{cl(rec.nmean_execution)}">{pct(rec.nmean_execution)}</b><span>中位 {pct(rec.med_execution)}、勝率 {pct(rec.win_execution,0,False)}、籃子期勝率 {pct(rec.bqwin_execution,0,False)}</span></div>
<div class="kpi"><span>前 {N}｜T-20→基準日 扣成本平均超額</span><b class="{cl(rec.nmean_cutoff)}">{pct(rec.nmean_cutoff)}</b><span>勝率 {pct(rec.win_cutoff,0,False)}</span></div>
<div class="kpi"><span>兩步驟最佳帶 前 {int(best_two.N)}</span><b class="{cl(best_two.two_mean)}">{pct(best_two.two_mean)}</b><span>勝率 {pct(best_two.two_win,0,False)}、期勝率 {pct(best_two.two_bqwin,0,False)}</span></div>
</div>
<div class="callout"><b>精準預測命中率對照（0050 納入/刪除）</b><br>
T-1（截止前一交易日）：納入 32/33、刪除 28/33。<br>
T-21（提前一個月）：納入召回 16/33、精確 16/21；刪除 16/33（reports/backtest_5y_lead21.md）。009816 T-21 納入 9/15。<br>
改用排名帶「前 {N}」：召回 {int(rec.hit)}/{tot_add}，代價是每期多買 {rec.per_q - rec.hit/len(q50):.1f} 檔最後未被納入的股票。
帶外漏網：{e('、'.join(outside)) or '無'}。</div>

<h2>0050：排名帶 vs 命中與報酬</h2>
<div class="card">{line_chart(b50, ser, '命中率與勝率')}</div>
<div class="card">{line_chart(b50, ser2, '超額報酬')}</div>
<p>超額 = 個股含息還原報酬 − 0050 含息還原報酬（開盤買、開盤賣）。「扣成本」= 手續費 {FEE*100:.4f}%×2 + 證交稅 {TAX*100:.1f}%。2026Q4 執行日（2026-12-18）尚未發生，→執行 統計不含該季。</p>
<div class="card">{band_table(b50)}</div>

<h2>熱圖：排名帶 × 賣出時點（扣成本平均超額、勝率）</h2>
<div class="card">{heat(b50)}</div>

<h2>兩步驟策略：T-20 買帶 → T-1 預測篩選</h2>
<p>T-20 開盤買進整個帶；以 T-1 的精準預測（reports/backtest_5y_0050.csv）在基準日開盤賣掉「預測不納入」者，「預測納入」者抱到執行日開盤。僅含已到執行日的 19 季。</p>
<div class="card">{two_table(b50)}</div>

<h2>刪除參考：現有成分股 T-21 排名 ≥ M</h2>
<p>僅供迴避／放空參考（未扣成本、未計借券費）。不在合格名單者（人工排除或無資料）視為排名 9999。</p>
<div class="card">{del_table(ds)}</div>

<h2>推薦帶「前 {N}」每季候選清單</h2>
<div class="card">{cand_list(c50, N)}</div>

<h2>009816（2026 年 4 次，樣本極小）</h2>
<div class="card">{line_chart(bt_, ser, '009816 命中率')}</div>
<div class="card">{band_table(bt_, True)}</div>
<div class="card">{heat(bt_)}</div>
<p>009816 時點：基準日 = 前一月最後交易日、公告日欄 = 審核基準日（實際公告日未確認）、執行日 = data/announcements_009816.csv review_date。</p>

{advice}

<h2>限制與注意</h2>
<ul>
<li>樣本小：0050 20 季、009816 僅 4 次；平均值易受極端值影響，請同時看中位數與勝率。</li>
<li>未計滑價、衝擊成本；開盤價成交為假設。兩步驟策略只計一次來回成本。</li>
<li>自由流通率未建模（0050 一律視為通過）；manual_exclude 依 config.yaml。2023Q4 視為無變動季、2026Q4 實際結果取自新聞（未確認）。</li>
<li>0050 公告日以「審核月第一個週五」推定（部分季未逐一查證，未確認）。</li>
<li>價格缺漏（如上櫃股無 TWSE 日資料）者不計報酬：0050 候選中 {n_px_miss} 筆。</li>
<li>本頁為歷史回測，非投資建議。</li></ul>
<footer>python -m tw50.lead_range；明細 reports/lead_range_candidates.csv</footer>
</main></body></html>"""
    OUT.write_text(html_, encoding="utf-8")
    # 網站分頁版（GitHub Pages site/）：加上頁籤導覽
    site_nav = ('<style>' + SITE_NAV_CSS + '</style><nav class="tabs"><a href="index.html">季審預測</a>'
                '<a href="lead_range.html" class="on">提前佈局回測</a></nav>')
    SITE_OUT.write_text(html_.replace("<main>", "<main>" + site_nav, 1), encoding="utf-8")
    pd.set_option("display.width", 250)
    print(b50[["N", "per_q", "hit", "cand", "prec", "rec", "mean_execution", "med_execution", "win_execution", "nmean_execution",
               "bqwin_execution", "nmean_cutoff", "win_cutoff", "add_ex", "non_ex", "two_mean", "two_win"]].round(3).to_string())
    print(ds.round(3).to_string())
    print(bt_[["N", "per_q", "hit", "cand", "prec", "rec", "nmean_execution", "win_execution", "nmean_cutoff", "win_cutoff"]].round(3).to_string())
    print("outside", outside, "px miss", n_px_miss)
    print("輸出：", OUT)


if __name__ == "__main__":
    main()
