"""Temporary: which free data sources answer from GitHub's servers? Plain requests, no keys."""
import json, sys, time, urllib.request
UA = "Mozilla/5.0 (compatible; stock-news-scanner/1.0)"
URLS = {
 "cboe_options": "https://cdn.cboe.com/api/global/delayed_quotes/options/AAPL.json",
 "cboe_quote": "https://cdn.cboe.com/api/global/delayed_quotes/quotes/AAPL.json",
 "cboe_history": "https://cdn.cboe.com/api/global/delayed_quotes/charts/historical/AAPL.json",
 "google_news": "https://news.google.com/rss/search?q=AAPL+stock+when:1d&hl=en-US&gl=US&ceid=US:en",
 "yahoo_rss": "https://feeds.finance.yahoo.com/rss/2.0/headline?s=AAPL&region=US&lang=en-US",
 "stooq_daily": "https://stooq.com/q/d/l/?s=aapl.us&i=d",
 "nasdaq_screener": "https://api.nasdaq.com/api/screener/stocks?tableonly=true&limit=25&exchange=nasdaq",
 "nasdaq_movers": "https://api.nasdaq.com/api/marketmovers",
 "prnewswire": "https://www.prnewswire.com/rss/news-releases-list.rss",
}
for k, u in URLS.items():
    try:
        with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": UA, "Accept": "*/*"}), timeout=20) as r:
            b = r.read(); print(f"{k}: {r.status} {len(b)} bytes :: {b[:300]!r}")
            if k.startswith("cboe") and b[:1] == b"{":
                d = json.loads(b); dd = d.get("data", d)
                print(f"   keys: {list(dd)[:25] if isinstance(dd, dict) else type(dd)}")
                if isinstance(dd, dict) and dd.get("options"): print(f"   option[0]: {dd['options'][0]}")
                if isinstance(dd, list) and dd: print(f"   row[0]: {dd[0]}")
    except Exception as e:
        print(f"{k}: FAIL {e}")
    time.sleep(0.5)
