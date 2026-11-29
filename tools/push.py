"""推播共用模組（只用標準函式庫，GitHub Actions 不必安裝套件也能用）。
python tools/push.py "訊息內容"      # 送出 Telegram 與 LINE（有設定的才送）

環境變數：
  Telegram：TELEGRAM_BOT_TOKEN、TELEGRAM_CHAT_ID
  LINE：    LINE_USER_ID，以及以下二擇一
            LINE_CHANNEL_TOKEN（長期 channel access token）
            LINE_CHANNEL_ID + LINE_CHANNEL_SECRET（每次發送前換發短效 stateless token）
"""
from __future__ import annotations

import json
import os
import sys
import urllib.parse
import urllib.request


def _post(url: str, data: bytes, headers: dict) -> dict:
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=30) as r:
        body = r.read().decode("utf-8") or "{}"
        return json.loads(body)


def send_telegram(text: str) -> str:
    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not token or not chat:
        return "telegram: 未設定，略過"
    _post(f"https://api.telegram.org/bot{token}/sendMessage",
          json.dumps({"chat_id": chat, "text": text[:4000], "disable_web_page_preview": True}).encode(),
          {"Content-Type": "application/json"})
    return "telegram: 已送出"


def _line_token() -> str | None:
    tok = os.environ.get("LINE_CHANNEL_TOKEN")
    if tok:
        return tok
    cid, secret = os.environ.get("LINE_CHANNEL_ID"), os.environ.get("LINE_CHANNEL_SECRET")
    if not cid or not secret:
        return None
    r = _post("https://api.line.me/oauth2/v3/token",
              urllib.parse.urlencode({"grant_type": "client_credentials", "client_id": cid,
                                      "client_secret": secret}).encode(),
              {"Content-Type": "application/x-www-form-urlencoded"})
    return r["access_token"]


def send_line(text: str) -> str:
    to = os.environ.get("LINE_USER_ID")
    if not to:
        return "line: 未設定 LINE_USER_ID，略過"
    tok = _line_token()
    if not tok:
        return "line: 未設定 token 或 channel ID/secret，略過"
    _post("https://api.line.me/v2/bot/message/push",
          json.dumps({"to": to, "messages": [{"type": "text", "text": text[:4900]}]}).encode(),
          {"Content-Type": "application/json", "Authorization": f"Bearer {tok}"})
    return "line: 已送出"


def send_all(text: str) -> list[str]:
    results, failed = [], False
    for fn in (send_telegram, send_line):
        try:
            results.append(fn(text))
        except Exception as e:  # 一個管道失敗不影響另一個
            failed = True
            results.append(f"{fn.__name__}: 失敗 {e}")
    for r in results:
        print(r)
    if failed:
        raise RuntimeError("部分推播失敗：" + "；".join(results))
    return results


if __name__ == "__main__":
    send_all(" ".join(sys.argv[1:]) or "測試訊息")
