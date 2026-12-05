"""後端設定。整合你自己的看盤站時，改這裡就好。"""
import os

# 前端靜態檔位置（預設指向本專案 frontend/）
FRONTEND_DIR = os.environ.get(
    "FRONTEND_DIR",
    os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "frontend"),
)

# 你現有資料庫的連線字串（db.py 會用）
DATABASE_URL = os.environ.get("DATABASE_URL", "")

# 是否啟用 ?k= 分享連結驗證。整合進已有登入系統時設 0，改用你自己的 auth。
ENABLE_SHARE_KEY_AUTH = os.environ.get("ENABLE_SHARE_KEY_AUTH", "1") == "1"
SESSION_COOKIE = "twstock_session"
VISITOR_COOKIE = "twstock_vid"

# 上游來源
YAHOO_CHART = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
TWSE_MIS = "https://mis.twse.com.tw/stock/api/getStockInfo.jsp"
TWSE_RWD = "https://www.twse.com.tw/rwd/zh"
TPEX_OPENAPI = "https://www.tpex.org.tw/openapi/v1"
TAIFEX_INSTI = "https://www.taifex.com.tw/cht/3/futContractsDate"
MONEYDJ_BROKER = "https://kgieworld.moneydj.com/z/zc/zco/zco_{code}_{period}.djhtm"
TDCC_OPENDATA = "https://opendata.tdcc.com.tw/getOD.ashx?id=1-5"
PTT_STOCK = "https://www.ptt.cc/bbs/Stock"

UA = "Mozilla/5.0 (compatible; tw-stock-dashboard/1.0)"
HTTP_TIMEOUT = 20.0
