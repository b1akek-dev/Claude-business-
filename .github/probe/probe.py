"""Temporary: probe Nasdaq quote/history/options endpoints from GitHub's servers."""
import json, time, urllib.request
from datetime import date, timedelta
UA = "Mozilla/5.0 (compatible; stock-news-scanner/1.0)"
t = date.today()
URLS = {
 "info": "https://api.nasdaq.com/api/quote/AAPL/info?assetclass=stocks",
 "summary": "https://api.nasdaq.com/api/quote/AAPL/summary?assetclass=stocks",
 "historical": f"https://api.nasdaq.com/api/quote/AAPL/historical?assetclass=stocks&fromdate={t - timedelta(days=60)}&todate={t}&limit=60",
 "chain": f"https://api.nasdaq.com/api/quote/AAPL/option-chain?assetclass=stocks&limit=200&fromdate={t + timedelta(days=20)}&todate={t + timedelta(days=45)}&excode=oprac&callput=callput&money=all&type=all",
 "chain_plain": "https://api.nasdaq.com/api/quote/AAPL/option-chain?assetclass=stocks&limit=10",
 "greeks": "https://api.nasdaq.com/api/quote/AAPL/option-chain/greeks?assetclass=stocks",
 "movers_full": "https://api.nasdaq.com/api/marketmovers",
}
def short(o, depth=0):
    if isinstance(o, dict): return {k: short(v, depth + 1) for k, v in list(o.items())[:30]} if depth < 4 else "{..}"
    if isinstance(o, list): return [short(x, depth + 1) for x in o[:2]] + ([f"...{len(o)} items"] if len(o) > 2 else [])
    return o
for k, u in URLS.items():
    try:
        with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": UA, "Accept": "application/json"}), timeout=20) as r:
            d = json.loads(r.read()); print(f"== {k}: {r.status}\n{json.dumps(short(d))[:2500]}\n")
    except Exception as e:
        print(f"== {k}: FAIL {e}\n")
    time.sleep(0.5)
