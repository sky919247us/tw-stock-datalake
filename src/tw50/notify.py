"""Telegram 通知：python -m tw50.notify [--dry-run] [--prev 舊prediction.json] [--fail 訊息]
環境變數：TELEGRAM_BOT_TOKEN、TELEGRAM_CHAT_ID、SITE_URL（選填）"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[2]
TZ = dt.timezone(dt.timedelta(hours=8))
KEY_DAYS = {"cutoff": "今天是資料截止日（收盤價定排名）", "announce": "今天盤後公告（開獎）",
            "execution": "今天收盤執行調倉（尾盤集合競價）"}


def names(xs):
    return "、".join(f"{x['name']}({x['code']})" for x in xs) or "（無）"


def build_message(p: dict, prev: dict | None, today: dt.date, extra: list[str] | None = None) -> str | None:
    """有變動或關鍵日才回傳訊息，否則 None。"""
    reasons = list(extra or [])
    for k, txt in KEY_DAYS.items():
        if p["dates"][k] == today.isoformat():
            reasons.append(txt)
    ex = dt.date.fromisoformat(p["dates"]["execution"])
    if (ex - today).days == 1 or (today.weekday() == 4 and (ex - today).days == 3):
        reasons.append("明天是執行日")
    timing = p.get("timing", [])
    for t in timing:
        if t["start"] == today.isoformat() and t["action"] in ("buy", "sell"):
            reasons.append(f"今天進入「{t['label']}」（{t['start'][5:]}～{(t['end'] or '')[5:]}）")
    if prev:
        old =({x["code"] for x in prev.get("adds", [])}, {x["code"] for x in prev.get("deletes", [])})
        new = ({x["code"] for x in p["adds"]}, {x["code"] for x in p["deletes"]})
        if old != new and prev.get("quarter") == p["quarter"]:
            reasons.append("⚠️ 預測名單有變動")
        if p["final"] and not prev.get("final"):
            reasons.append("截止日資料已定案")
    tip = p.get("tip")
    tip_lines = []
    if tip:
        td = tip["dates"]
        if td["cutoff"] == today.isoformat():
            reasons.append("009816：今天收盤為資料截止日")
        if td["effective"] == today.isoformat():
            reasons.append("009816：今天收盤換股（生效日）")
        for t in tip.get("timing", []):
            if t["start"] == today.isoformat() and t["action"] in ("buy", "sell"):
                reasons.append(f"009816：今天進入「{t['label']}」（{t['start'][5:]}～{(t['end'] or '')[5:]}）")
        ptip = (prev or {}).get("tip")
        if ptip and ptip.get("review") == tip["review"]:
            if ({x["code"] for x in ptip["adds"]}, {x["code"] for x in ptip["deletes"]}) != \
               ({x["code"] for x in tip["adds"]}, {x["code"] for x in tip["deletes"]}):
                reasons.append("⚠️ 009816 預測名單有變動")
            if tip["final"] and not ptip.get("final"):
                reasons.append("009816 截止日資料已定案")
        cur = next((t for t in tip.get("timing", []) if t["start"] <= today.isoformat() <= (t["end"] or "9999")), None)
        tip_lines = [
            "",
            f"🔷 009816 {tip['review']} 審核（{'定案' if tip['final'] else '暫定'}，資料日 {tip['data_date']}）",
            f"納入：{names(tip['adds'])}",
            f"刪除：{names(tip['deletes'])}",
            f"截止 {td['cutoff'][5:]}／基準 {td['base'][5:]}／換股 {td['effective'][5:]}",
            f"目前階段：{cur['label']}" if cur else "",
        ]
    if not reasons:
        return None
    msg = _compose(p, reasons, timing, tip_lines, today)
    import re
    return re.sub(r"\n{3,}", "\n\n", msg).strip()


def _compose(p, reasons, timing, tip_lines, today):
    site = os.environ.get("SITE_URL", "")
    tl = []
    for t in timing:
        mark = "▶ " if t["start"] <= today.isoformat() <= (t["end"] or "9999") else "　"
        span = f"{t['start'][5:]}～{t['end'][5:]}" if t["end"] else f"{t['start'][5:]} 起"
        tl.append(f"{mark}{span} {t['label']}")
    cur = next((t for t in timing if t["start"] <= today.isoformat() <= (t["end"] or "9999")), None)
    if cur:
        tl.append(f"說明：{cur['note']}")
    return "\n".join([
        f"📊 0050 {p['quarter']} 季審",
        *[f"• {r}" for r in reasons],
        "",
        f"納入：{names(p['adds'])}",
        f"刪除：{names(p['deletes'])}",
        f"候補：{names(p['reserve'])}",
        f"資料日 {p['data_date']}（{'定案' if p['final'] else '暫定'}）",
        f"公告 {p['dates']['announce']}／執行 {p['dates']['execution']}",
        "",
        "時機參考（歷史統計）：" if tl else "",
        *tl,
        *tip_lines,
        "",
        site,
        "（規則重建，非投資建議）",
    ]).strip()


def send(text: str) -> None:
    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not token or not chat:
        print("未設定 TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID，略過發送：\n" + text)
        return
    r = requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                      json={"chat_id": chat, "text": text, "disable_web_page_preview": True}, timeout=30)
    r.raise_for_status()


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--prev", help="上次部署的 prediction.json 路徑")
    ap.add_argument("--fail", help="排程失敗訊息")
    ap.add_argument("--force", action="store_true", help="不論是否有變動都發送")
    a = ap.parse_args(argv)
    if a.fail:
        text = f"❌ tw-stock-datalake 排程失敗\n{a.fail}"
    else:
        p = json.loads((ROOT / "site" / "data" / "prediction.json").read_text(encoding="utf-8"))
        prev = None
        if a.prev and Path(a.prev).exists():
            try:
                prev = json.loads(Path(a.prev).read_text(encoding="utf-8"))
            except ValueError:
                prev = None
        today = dt.datetime.now(TZ).date()
        text = build_message(p, prev, today)
        if text is None and a.force:
            text = build_message(p, prev, today, extra=["手動觸發"])
        if text is None:
            print("無變動、非關鍵日，不通知")
            return
    if a.dry_run:
        print(text)
    else:
        send(text)


if __name__ == "__main__":
    main()
