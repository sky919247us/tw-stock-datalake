"""納入股進出場時機：獨立網頁報告（離線可開、內嵌 SVG 圖表）。
python -m tw50.timing_html  → reports/entry_timing.html
資料來源：reports/entry_timing_events.csv（python -m tw50.entry_timing 產生）"""
from __future__ import annotations

import datetime as dt
import html
from pathlib import Path

import numpy as np
import pandas as pd

from .entry_timing import PTS, matrix, net, ret

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "reports" / "entry_timing_events.csv"
OUT = ROOT / "reports" / "entry_timing.html"

LABEL = {"T-20": "基準日前20交易日", "cutoff": "審核資料基準日", "announce": "公告日（開獎）",
         "ann+1": "公告後首個交易日", "execution": "執行日", "effective": "生效日",
         "eff+5": "生效後5日", "eff+10": "生效後10日", "eff+20": "生效後20日"}
SHORT = {"T-20": "T-20", "cutoff": "基準日", "announce": "公告日", "ann+1": "公告+1",
         "execution": "執行日", "effective": "生效日", "eff+5": "生效+5", "eff+10": "生效+10", "eff+20": "生效+20"}
CORE = ["cutoff", "announce", "execution", "effective"]
PHASE = [("T-20", "cutoff", "預熱期", "#8a6fd1"), ("cutoff", "announce", "等待開獎", "#3d8bd9"),
         ("announce", "execution", "公告→執行", "#2fa37a"), ("execution", "effective", "換股", "#d9a23d"),
         ("effective", "eff+20", "生效後", "#d9573d")]
PCOLOR = {a: c for a, _, _, c in PHASE} | {"eff+20": "#d9573d", "ann+1": "#2fa37a", "eff+5": "#d9573d", "eff+10": "#d9573d"}

e = html.escape


def pct(v, d=1, sign=True):
    if v is None or pd.isna(v):
        return "—"
    return f"{v * 100:+.{d}f}%" if sign else f"{v * 100:.{d}f}%"


def cls(v):
    return "" if pd.isna(v) else ("pos" if v > 0 else "neg")


def excess(row, a, b, net_cost=False):
    r = ret(row, a, b)
    if net_cost and not pd.isna(r):
        r = net(r)
    return r - ret(row, a, b, "bm_")


def dday(row, k, base="cutoff"):
    a, b = row.get(f"{base}_date"), row.get(f"{k}_date")
    if pd.isna(a) or pd.isna(b):
        return None
    return (dt.date.fromisoformat(b) - dt.date.fromisoformat(a)).days


# ---------------------------------------------------------------- 圖 1：每季日期區間時間軸

def chart_timeline(df: pd.DataFrame) -> str:
    q = df.drop_duplicates("quarter").reset_index(drop=True)
    W, L, R, top, rh = 980, 78, 20, 34, 24
    lo, hi = -49, 64
    H = top + rh * len(q) + 30
    x = lambda d: L + (max(min(d, hi), lo) - lo) / (hi - lo) * (W - L - R)
    s = [f'<svg viewBox="0 0 {W} {H}" class="chart" role="img" aria-label="每季日期區間時間軸">']
    for d in range(-49, hi + 1, 7):
        s.append(f'<line x1="{x(d):.1f}" y1="{top-6}" x2="{x(d):.1f}" y2="{H-26}" class="grid"/>'
                 f'<text x="{x(d):.1f}" y="{H-10}" class="tick" text-anchor="middle">{d:+d}天</text>')
    for i, r in q.iterrows():
        y = top + i * rh + rh / 2
        s.append(f'<text x="{L-8}" y="{y+4}" class="lab" text-anchor="end">{e(r.quarter)}</text>')
        for a, b, name, c in PHASE:
            da, db = dday(r, a), dday(r, b)
            if da is None or db is None:
                continue
            s.append(f'<rect x="{x(da):.1f}" y="{y-6}" width="{max(x(db)-x(da),1):.1f}" height="12" fill="{c}" opacity=".8">'
                     f'<title>{e(r.quarter)} {name}：{r[a+"_date"]} → {r[b+"_date"]}（{db-da} 天）</title></rect>')
        for k in CORE:
            dk = dday(r, k)
            if dk is not None:
                s.append(f'<circle cx="{x(dk):.1f}" cy="{y}" r="4" class="dot"><title>{e(r.quarter)} {LABEL[k]} {r[k+"_date"]}</title></circle>')
    s.append("</svg>")
    leg = "".join(f'<span><i style="background:{c}"></i>{n}</span>' for _, _, n, c in PHASE)
    return "".join(s) + f'<div class="legend">{leg}<span><i class="ring"></i>四個關鍵日（基準、公告、執行、生效）</span></div>'


def date_table(df: pd.DataFrame) -> str:
    q = df.drop_duplicates("quarter")
    rows = []
    for _, r in q.iterrows():
        cells = "".join(f"<td>{r[k+'_date'] if not pd.isna(r[k+'_date']) else '尚未發生'}</td>" for k in CORE)
        gaps = "".join(f"<td class='num'>{'' if dday(r,b,a) is None else dday(r,b,a)}</td>"
                       for a, b in [("cutoff", "announce"), ("announce", "execution"), ("execution", "effective")])
        note = e(str(r.date_notes)) if not pd.isna(r.date_notes) else ""
        rows.append(f"<tr><td>{e(r.quarter)}</td>{cells}{gaps}<td class='note'>{note}</td></tr>")
    return ("<table><thead><tr><th>季別</th><th>審核資料基準日</th><th>公告日</th><th>執行日</th><th>生效日</th>"
            "<th>基準→公告<br>天數</th><th>公告→執行<br>天數</th><th>執行→生效<br>天數</th><th>備註</th></tr></thead><tbody>"
            + "".join(rows) + "</tbody></table>")


# ---------------------------------------------------------------- 圖 2：平均累積超額報酬路徑

def chart_path(groups: dict[str, pd.DataFrame]) -> str:
    W, H, L, R, T, B = 980, 360, 60, 20, 20, 64
    pts = PTS
    xs = {k: L + i / (len(pts) - 1) * (W - L - R) for i, k in enumerate(pts)}
    series = {}
    for name, df in groups.items():
        series[name] = [(k, df.apply(lambda r: excess(r, "T-20", k) if k != "T-20" else 0.0, axis=1).dropna()) for k in pts]
    vals = [v.mean() for s in series.values() for _, v in s] + [v.median() for s in series.values() for _, v in s]
    lo, hi = min(min(vals), 0) - 0.02, max(vals) + 0.02
    y = lambda v: T + (hi - v) / (hi - lo) * (H - T - B)
    s = [f'<svg viewBox="0 0 {W} {H}" class="chart" role="img" aria-label="平均累積超額報酬路徑">']
    for a, b, _, c in PHASE:
        s.append(f'<rect x="{xs[a]:.1f}" y="{T}" width="{xs[b]-xs[a]:.1f}" height="{H-T-B}" fill="{c}" opacity=".07"/>')
    step = 0.05
    v = np.floor(lo / step) * step
    while v <= hi:
        s.append(f'<line x1="{L}" x2="{W-R}" y1="{y(v):.1f}" y2="{y(v):.1f}" class="{"zero" if abs(v)<1e-9 else "grid"}"/>'
                 f'<text x="{L-6}" y="{y(v)+4:.1f}" class="tick" text-anchor="end">{v*100:+.0f}%</text>')
        v += step
    for k in pts:
        s.append(f'<text x="{xs[k]:.1f}" y="{H-B+18}" class="tick" text-anchor="middle">{SHORT[k]}</text>')
    styles = {"0050 平均": ("var(--c1)", ""), "0050 中位數": ("var(--c1)", "5 4"),
              "009816 平均": ("var(--c2)", ""), "009816 中位數": ("var(--c2)", "5 4")}
    for name, sr in series.items():
        for stat in ("平均", "中位數"):
            key = f"{name} {stat}"
            col, dash = styles[key]
            p = [(xs[k], y(v.mean() if stat == "平均" else v.median()), k, v) for k, v in sr if len(v)]
            s.append(f'<polyline points="{" ".join(f"{a:.1f},{b:.1f}" for a, b, _, _ in p)}" fill="none" stroke="{col}" '
                     f'stroke-width="{2.5 if stat=="平均" else 1.6}" stroke-dasharray="{dash}"/>')
            if stat == "平均":
                for a, b, k, v in p:
                    s.append(f'<circle cx="{a:.1f}" cy="{b:.1f}" r="4" fill="{col}"><title>{key}｜T-20 開盤買進 → {LABEL[k]}開盤：'
                             f'{pct(v.mean())}（中位 {pct(v.median())}，n={len(v)}）</title></circle>')
    s.append("</svg>")
    leg = "".join(f'<span><i style="background:{c};{"opacity:.5" if "中位" in n else ""}"></i>{n}{"（虛線）" if "中位" in n else ""}</span>'
                  for n, (c, _) in styles.items())
    return "".join(s) + f'<div class="legend">{leg}</div>'


# ---------------------------------------------------------------- 圖 3：各區間（相鄰點）長條 + 勝率

def chart_bars(df: pd.DataFrame, segs) -> str:
    rows = []
    for a, b in segs:
        ex = df.apply(lambda r: excess(r, a, b), axis=1).dropna()
        nx = df.apply(lambda r: excess(r, a, b, True), axis=1).dropna()
        rows.append((a, b, ex.mean(), ex.median(), (ex > 0).mean(), nx.mean(), len(ex)))
    W, L, R, T, rh = 980, 210, 150, 20, 34
    H = T + rh * len(rows) + 30
    m = max(abs(r[2]) for r in rows + [(0, 0, 0.05)]) * 1.15
    x0 = L + (W - L - R) / 2
    sc = (W - L - R) / 2 / m
    s = [f'<svg viewBox="0 0 {W} {H}" class="chart" role="img" aria-label="各區間平均超額報酬">',
         f'<line x1="{x0}" x2="{x0}" y1="{T-4}" y2="{H-26}" class="zero"/>']
    for i, (a, b, mean, med, win, nm, n) in enumerate(rows):
        y = T + i * rh
        w = mean * sc
        s.append(f'<text x="{L-10}" y="{y+19}" class="lab" text-anchor="end">{SHORT[a]} → {SHORT[b]}</text>'
                 f'<rect x="{min(x0, x0+w):.1f}" y="{y+6}" width="{abs(w):.1f}" height="20" rx="3" class="{"bpos" if mean>0 else "bneg"}">'
                 f'<title>{LABEL[a]} → {LABEL[b]}：平均 {pct(mean)}、中位 {pct(med)}、勝率 {pct(win,0,False)}、扣成本 {pct(nm)}（n={n}）</title></rect>'
                 f'<line x1="{x0+med*sc:.1f}" x2="{x0+med*sc:.1f}" y1="{y+3}" y2="{y+29}" class="med"/>'
                 f'<text x="{x0+w+(6 if w>=0 else -6):.1f}" y="{y+20}" class="val" text-anchor="{"start" if w>=0 else "end"}">{pct(mean)}</text>'
                 f'<text x="{W-R+10}" y="{y+20}" class="lab">勝率 {pct(win,0,False)}　n={n}</text>')
    s.append(f'<text x="{x0}" y="{H-8}" class="tick" text-anchor="middle">0%（長條＝平均，直線＝中位數）</text></svg>')
    return "".join(s)


# ---------------------------------------------------------------- 圖 4：個別事件分布（點圖）

def chart_strip(df: pd.DataFrame, segs) -> str:
    W, L, R, T, rh = 980, 210, 30, 16, 46
    data = [(a, b, df.apply(lambda r: (excess(r, a, b), f"{r.quarter} {r['name']}"), axis=1)) for a, b in segs]
    allv = [v for _, _, s in data for v, _ in s if not pd.isna(v)]
    lo, hi = max(min(allv), -0.6), min(max(allv), 0.9)
    H = T + rh * len(segs) + 30
    x = lambda v: L + (min(max(v, lo), hi) - lo) / (hi - lo) * (W - L - R)
    s = [f'<svg viewBox="0 0 {W} {H}" class="chart" role="img" aria-label="個別事件超額報酬分布">']
    for v in np.arange(np.ceil(lo * 10) / 10, hi + 1e-9, 0.1):
        s.append(f'<line x1="{x(v):.1f}" x2="{x(v):.1f}" y1="{T}" y2="{H-26}" class="{"zero" if abs(v)<1e-9 else "grid"}"/>'
                 f'<text x="{x(v):.1f}" y="{H-10}" class="tick" text-anchor="middle">{v*100:+.0f}%</text>')
    rng = np.random.default_rng(3)
    for i, (a, b, ser) in enumerate(data):
        y = T + i * rh + rh / 2
        s.append(f'<text x="{L-10}" y="{y+4}" class="lab" text-anchor="end">{SHORT[a]} → {SHORT[b]}</text>')
        for v, lab in ser:
            if pd.isna(v):
                continue
            jy = y + rng.uniform(-12, 12)
            s.append(f'<circle cx="{x(v):.1f}" cy="{jy:.1f}" r="4.5" class="{"dpos" if v>0 else "dneg"}"><title>{e(lab)}：{pct(v)}</title></circle>')
    s.append("</svg>")
    return "".join(s)


# ---------------------------------------------------------------- 熱力圖（買點×賣點）

def heatmap(m: pd.DataFrame, col: str, wincol: str) -> str:
    buys = [p for p in PTS[:-1]]
    sells = [p for p in PTS[1:]]
    lim = max(0.05, m[col].abs().max())
    head = "".join(f"<th>{SHORT[b]}</th>" for b in sells)
    rows = []
    for a in buys:
        cells = []
        for b in sells:
            r = m[(m.buy == a) & (m.sell == b)]
            if r.empty:
                cells.append("<td class='na'></td>")
                continue
            r = r.iloc[0]
            v = r[col]
            t = 0 if pd.isna(v) else min(abs(v) / lim, 1)
            bg = f"rgba(47,163,122,{t*.85:.2f})" if v > 0 else f"rgba(217,87,61,{t*.85:.2f})"
            cells.append(f"<td style='background:{bg}' title='{LABEL[a]} 買 → {LABEL[b]} 賣，n={int(r.n)}'>"
                         f"<b>{pct(v)}</b><small>勝率 {pct(r[wincol],0,False)}</small></td>")
        rows.append(f"<tr><th>{SHORT[a]}</th>{''.join(cells)}</tr>")
    return f"<table class='heat'><thead><tr><th>買＼賣</th>{head}</tr></thead><tbody>{''.join(rows)}</tbody></table>"


# ---------------------------------------------------------------- 明細表

def event_table(df: pd.DataFrame) -> str:
    rows = []
    for _, r in df.iterrows():
        def cell(k):
            o, d = r[k + "_open"], r[k + "_date"]
            ov = "尚未發生" if pd.isna(o) else f"{o:,.2f}"
            dv = "" if pd.isna(d) else d[5:]
            return f"<td class='num'>{ov}<small>{dv}</small></td>"
        opens = "".join(cell(k) for k in CORE)
        segs = [("cutoff", "announce"), ("announce", "execution"), ("execution", "effective"), ("cutoff", "effective")]
        rets = "".join(f"<td class='num {cls(v)}'>{pct(v)}</td>" for v in (excess(r, a, b) for a, b in segs))
        flag = "●" if str(r.get("exdiv_in_window", "")) not in ("", "nan", "False") else ""
        rows.append(f"<tr><td>{e(r.quarter)}</td><td>{e(str(r.code))} {e(r['name'])}</td>{opens}{rets}<td>{flag}</td></tr>")
    return ("<table><thead><tr><th>季別</th><th>股票</th><th>基準日開盤</th><th>公告日開盤</th><th>執行日開盤</th><th>生效日開盤</th>"
            "<th>基準→公告<br>超額</th><th>公告→執行<br>超額</th><th>執行→生效<br>超額</th><th>基準→生效<br>超額</th><th>窗口內<br>除權息</th>"
            "</tr></thead><tbody>" + "".join(rows) + "</tbody></table>")


CSS = """
:root{--bg:#fbfaf7;--fg:#1f2328;--mut:#6a7079;--line:#e3e1db;--card:#fff;--c1:#2563c9;--c2:#c2410c;
--pos:#1f8a63;--neg:#c2452f}
@media (prefers-color-scheme:dark){:root{--bg:#15171a;--fg:#e6e6e3;--mut:#9aa0a8;--line:#2c3036;--card:#1c1f23;--c1:#6ea2ff;--c2:#ff9a5c;--pos:#4fc493;--neg:#ff7a62}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.65 "Noto Sans TC","Microsoft JhengHei",system-ui,sans-serif}
main{max-width:1060px;margin:0 auto;padding:40px 24px 80px}
h1{font-size:28px;margin:0 0 6px}h2{font-size:20px;margin:48px 0 8px;padding-top:12px;border-top:1px solid var(--line)}
h3{font-size:16px;margin:24px 0 6px}.sub{color:var(--mut);margin:0 0 20px}p{margin:8px 0}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:12px;margin:20px 0}
.kpi{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px 16px}
.kpi b{display:block;font-size:24px}.kpi span{color:var(--mut);font-size:13px}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px;margin:12px 0;overflow-x:auto}
.chart{width:100%;height:auto;display:block}
.chart .grid{stroke:var(--line)}.chart .zero{stroke:var(--mut);stroke-width:1.2}
.chart .tick{fill:var(--mut);font-size:11px}.chart .lab{fill:var(--fg);font-size:12px}.chart .val{fill:var(--fg);font-size:12px;font-weight:600}
.chart .dot{fill:var(--card);stroke:var(--fg);stroke-width:1.5}.chart .bpos,.chart .dpos{fill:var(--pos)}.chart .bneg,.chart .dneg{fill:var(--neg)}
.chart .dpos,.chart .dneg{opacity:.75}.chart .med{stroke:var(--fg);stroke-width:2}
.legend{display:flex;flex-wrap:wrap;gap:14px;font-size:12px;color:var(--mut);margin-top:6px}
.legend i{display:inline-block;width:12px;height:12px;border-radius:3px;margin-right:5px;vertical-align:-1px}
.legend i.ring{border:1.5px solid var(--fg);border-radius:50%}
table{border-collapse:collapse;width:100%;font-size:13px}th,td{border-bottom:1px solid var(--line);padding:6px 8px;text-align:left;vertical-align:top}
th{color:var(--mut);font-weight:600;white-space:nowrap}td{white-space:nowrap}td.note{white-space:normal}td.num{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
td small{display:block;color:var(--mut);font-size:11px}td.note{color:var(--mut);font-size:12px}
.pos{color:var(--pos)}.neg{color:var(--neg)}
table.heat td{text-align:center;min-width:76px}table.heat td b{display:block;font-size:13px}table.heat td small{font-size:10.5px;color:var(--fg);opacity:.75}
.callout{border-left:4px solid var(--c1);background:var(--card);padding:12px 16px;border-radius:0 8px 8px 0;margin:14px 0}
.warn{border-left-color:var(--c2)}ul{padding-left:22px}li{margin:4px 0}footer{color:var(--mut);font-size:12px;margin-top:48px}
"""


def main():
    df = pd.read_csv(SRC, dtype={"code": str, "index": str})
    d50 = df[df["index"].isin(["50", "0050"])].reset_index(drop=True)
    d816 = df[df["index"].isin(["9816", "009816"])].reset_index(drop=True)
    m50, m816 = matrix(d50), matrix(d816)
    core_segs = [("T-20", "cutoff"), ("cutoff", "announce"), ("announce", "execution"), ("execution", "effective"),
                 ("effective", "eff+5"), ("effective", "eff+20")]
    key = {(a, b): m50[(m50.buy == a) & (m50.sell == b)].iloc[0] for a, b in
           [("T-20", "cutoff"), ("announce", "execution"), ("execution", "eff+5"), ("cutoff", "effective")]}

    def k(a, b, lab):
        r = key[(a, b)]
        return (f'<div class="kpi"><span>{lab}</span><b class="{cls(r.mean_ex)}">{pct(r.mean_ex)}</b>'
                f'<span>中位 {pct(r.median_ex)}｜勝率 {pct(r.win,0,False)}｜n={int(r.n)}</span></div>')

    body = f"""
<main>
<h1>0050 納入股：四個關鍵日的開盤價與進出場時機</h1>
<p class="sub">2022Q1–2026Q4 共 20 次季審（2023Q4 無納入股，圖表為 {d50.quarter.nunique()} 季）、{len(d50)} 檔實際納入股；另附 009816（2026 年 4 次審核、{len(d816)} 檔）。
報酬一律以<strong>開盤價</strong>進出、相對 0050 ETF 的<strong>超額報酬</strong>，已做除權息還原。產生時間 {dt.datetime.now():%Y-%m-%d %H:%M}。歷史統計，非投資建議。</p>

<div class="kpis">
{k("T-20", "cutoff", "基準日前 20 交易日 → 基準日")}
{k("announce", "execution", "公告日 → 執行日")}
{k("execution", "eff+5", "執行日 → 生效後 5 日")}
{k("cutoff", "effective", "基準日 → 生效日（整段持有）")}
</div>

<div class="callout"><strong>結論（0050）</strong>
<ul>
<li><strong>進場：</strong>超額報酬大多在審核資料基準日之前就已發生（T-20→基準日 平均 {pct(key[("T-20","cutoff")].mean_ex)}、勝率 {pct(key[("T-20","cutoff")].win,0,False)}）。基準日之後到公告日，平均反而回吐。</li>
<li><strong>公告日到執行日：</strong>還有正報酬，但被少數大漲股拉高（平均 {pct(key[("announce","execution")].mean_ex)}、中位僅 {pct(key[("announce","execution")].median_ex)}）。</li>
<li><strong>賣出：</strong>執行日之後明顯反轉（執行日→生效後 5 日 勝率僅 {pct(key[("execution","eff+5")].win,0,False)}）。數據支持<strong>最晚在執行日開盤出場</strong>，不要抱過生效日。</li>
</ul></div>
<div class="callout warn"><strong>限制：</strong>樣本小（約 33 筆），極端值影響大；未計滑價；公告日 5 季經新聞查證、其餘依「審核月第 1 個週五盤後」規律推定（未確認）；
要在 T-20 進場需要更早的預測，那個時點的預測準確度尚未驗證（基準日前一天的預測，納入命中率 97%）。2026Q4 的執行日、生效日尚未發生。</div>

<h2>一、日期區間：四個關鍵日落在哪裡</h2>
<p>以審核資料基準日為 0，橫軸是日曆天。每一列是一季，色塊是各階段，圓點是四個關鍵日。滑鼠停在色塊上可看日期與天數。</p>
<div class="card">{chart_timeline(d50)}</div>
<h3>各季日期與間隔天數</h3>
<div class="card">{date_table(d50)}</div>

<h2>二、平均累積超額報酬路徑</h2>
<p>假設在基準日前 20 個交易日開盤買進，持有到各時點開盤的平均（實線）與中位數（虛線）超額報酬。背景色對應上方的階段。</p>
<div class="card">{chart_path({"0050": d50, "009816": d816})}</div>

<h2>三、各階段報酬：該進還是該出</h2>
<h3>0050：相鄰區間</h3>
<div class="card">{chart_bars(d50, core_segs)}</div>
<h3>0050：每一筆事件的分布</h3>
<p>每個點是一檔納入股，紅色為輸給 0050、綠色為贏過 0050。可看出平均值是不是被少數極端值撐起來。</p>
<div class="card">{chart_strip(d50, core_segs)}</div>

<h2>四、所有買點 × 賣點組合</h2>
<h3>0050：平均超額報酬（扣手續費 0.1425%×2、證交稅 0.3%）與淨勝率</h3>
<div class="card">{heatmap(m50, "mean_net_ex", "win_net")}</div>
<h3>0050：未扣成本</h3>
<div class="card">{heatmap(m50, "mean_ex", "win")}</div>

<h2>五、009816（樣本僅 15 筆，僅供參考）</h2>
<p>公告日查不到公開資料，「公告日」欄以審核基準日（審核月第 7 個交易日）代替（未確認）。</p>
<div class="card">{chart_bars(d816, core_segs)}</div>
<div class="card">{heatmap(m816, "mean_net_ex", "win_net")}</div>

<h2>六、逐筆明細：四個關鍵日開盤價</h2>
<h3>0050</h3>
<div class="card">{event_table(d50)}</div>
<h3>009816</h3>
<div class="card">{event_table(d816)}</div>

<footer>資料：TWSE 個股日成交（STOCK_DAY）、除權息（TWT49U）；納入名單：data/announcements.csv、data/announcements_009816.csv（2026Q4 台塑依新聞，未與官方公告核對）。
由 python -m tw50.timing_html 產生。</footer>
</main>"""
    OUT.write_text(f'<!DOCTYPE html><html lang="zh-Hant"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
                   f"<title>0050 納入股進出場時機</title><style>{CSS}</style></head><body>{body}</body></html>", encoding="utf-8")
    print(OUT)


if __name__ == "__main__":
    main()
