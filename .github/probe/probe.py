"""Temporary: sample row formats of Nasdaq endpoints."""
import json, time, urllib.request
from datetime import date, timedelta
UA = "Mozilla/5.0 (compatible; stock-news-scanner/1.0)"
t = date.today()
def get(u):
    with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": UA, "Accept": "application/json"}), timeout=20) as r:
        return json.loads(r.read())
def show(k, rows):
    print(f"== {k}: {len(rows)} rows"); [print("  ", json.dumps(r)) for r in rows[:4]]
try:
    show("historical", get(f"https://api.nasdaq.com/api/quote/AAPL/historical?assetclass=stocks&fromdate={t - timedelta(days=60)}&todate={t}&limit=60")["data"]["tradesTable"]["rows"])
    c = get(f"https://api.nasdaq.com/api/quote/AAPL/option-chain?assetclass=stocks&limit=400&fromdate={t + timedelta(days=20)}&todate={t + timedelta(days=45)}&excode=oprac&callput=callput&money=at&type=all")["data"]
    show("chain(money=at)", c["table"]["rows"]); print("  total", c["totalRecord"], "rows", len(c["table"]["rows"]))
    rows = c["table"]["rows"]; print("  sample mid rows:"); [print("  ", json.dumps(r)) for r in rows[10:13]]
    print("  fromdate filters:", json.dumps(c["filterlist"]["fromdate"]["filter"][:6]))
    print("  money filters:", json.dumps(c["filterlist"]["money"]["filter"]))
    g = get("https://api.nasdaq.com/api/quote/AAPL/option-chain/greeks?assetclass=stocks")["data"]
    d = g["filters"][8]["value"]; print("greeks filter sample:", g["filters"][:3])
    g2 = get(f"https://api.nasdaq.com/api/quote/AAPL/option-chain/greeks?assetclass=stocks&date={d}")["data"]
    rows = g2["table"]["rows"]; show(f"greeks date={d}", rows[len(rows)//2 - 2:])
    m = get("https://api.nasdaq.com/api/marketmovers")["data"]["STOCKS"]
    for k in ("MostAdvanced", "MostDeclined", "MostActiveByDollarVolume"):
        show(k, m[k]["table"]["rows"]); print("   headers", m[k]["table"]["headers"])
    print("== earnings:", json.dumps(get("https://api.nasdaq.com/api/analyst/AAPL/earnings-date")["data"])[:600])
except Exception as e:
    import traceback; traceback.print_exc()
