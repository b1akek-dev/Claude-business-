# Stock news scanner

Watches news for your watchlist and alerts you when **strong news and the stock's price/volume agree**,
with a concrete option contract (strike, expiry, cost, breakeven) and the risks that apply.

It is a screen, not a signal service. Read "Limits" before you put money on it.

## Setup (on your own computer)
Python 3.9+, no packages needed (optional `pip install anthropic` for Claude scoring).

```
cd investing/news_alerts
cp config.example.json config.json     # edit watchlist + alert channel
python3 scanner.py test-alert          # check alerts reach you
python3 scanner.py scan                # one pass
python3 scanner.py watch               # every 15 min during market hours
python3 scanner.py review              # how past alerts actually did
python3 -m unittest test_scanner       # offline tests
```

**Phone alerts, easiest:** install the free ntfy app, subscribe to a long random topic name, put it in
`alerts.ntfy_topic`. Anyone who guesses the topic can read it, so make it random.
Discord/Slack: paste a webhook URL. Email: fill `alerts.email` and set `SCANNER_SMTP_PASSWORD` in your environment.

## How it decides
1. **News**: Yahoo Finance + Google News RSS for each ticker, last 24h, de-duplicated. Each headline gets a
   score from a keyword list (earnings beat/miss, guidance raise/cut, upgrades, FDA, M&A, probes, offerings...),
   weighted toward the most recent. With `"use_claude": true` Claude scores sentiment and materiality instead
   (better at "is this new information or a rehash?"; costs a little per scan; run `ant auth login` or set `ANTHROPIC_API_KEY`).
2. **Confirmation**: today's move in units of the stock's normal daily volatility, and volume vs its 20-day average.
   Good news + stock up on heavy volume = high conviction. Good news + stock down = damped and flagged.
   A price move with no news never alerts.
3. **Option idea**: ~30-day expiry, ~3% out-of-the-money call (bullish) or put (bearish), filtered for open
   interest and bid/ask spread. It warns when implied volatility is high vs realized (suggests a spread instead)
   and when earnings fall before expiry (IV crush).
4. Every alert is logged to `alerts_log.csv`; `review` scores them against today's price.

## Limits (be honest with yourself)
- Headlines reach algorithms in milliseconds. By the time an RSS feed shows it and this alerts you, the
  first move is usually done. The realistic edge, if any, is in follow-through (post-earnings drift), not the pop.
- Keyword scoring misreads things ("misses" in a headline about a competitor, sarcasm, old news re-published).
- Buying options means being right on direction, size **and** timing, after paying the spread and the premium.
  Most short-dated options bought by retail expire worthless.
- Yahoo's endpoints are unofficial and can change or rate-limit (HTTP 429) without notice.
- Run it, don't trade it, for a few weeks. Use `review`. If the direction hit rate isn't clearly above 55%
  over 30+ alerts, it has no edge and you should not pay option premiums on it.
