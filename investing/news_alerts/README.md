# Stock news scanner

Scans the whole US market (today's biggest movers and most-active stocks, fresh press releases) plus your
watchlist, and alerts you when **strong news and the stock's price/volume agree**,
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

## Running automatically (GitHub Actions, no computer needed)
`.github/workflows/stock-scanner.yml` runs a scan every 30 minutes during market hours on GitHub's servers.
1. The workflow must be on the repo's **default branch**: scheduled workflows only run from there.
2. Install the ntfy app, subscribe to a long random topic, then in GitHub: Settings → Secrets and variables →
   Actions → New repository secret, name `SCANNER_NTFY_TOPIC`, value = the topic.
   (Optional: `SCANNER_DISCORD_WEBHOOK`, `ANTHROPIC_API_KEY` with `"use_claude": true`.)
3. State and `alerts_log.csv` are saved on the `scanner-data` branch; `last_run.log` there shows the latest run.
   To review: `git fetch origin scanner-data && git show origin/scanner-data:alerts_log.csv > alerts_log.csv &&
   python3 scanner.py review`.

Caveats: the repo is public, so run logs and the alert log are public (your ntfy topic stays secret).
GitHub's scheduled runs can start 5-20 minutes late at busy times, and GitHub disables schedules in a repo
with no activity for 60 days; re-enable under the Actions tab if that happens.

## Cash account (no margin)
`"margin_account": false` (default): no shorting shares and no spreads (most brokers require margin for both).
Bullish = calls or shares, bearish = puts only. A bearish signal with no affordable, liquid put isn't sent.
Suggested contracts cost at most `options.max_cost_per_contract` ($600) and are within 10% of the stock price.

## How it decides
0. **Universe**: Yahoo's day gainers / losers / most-active screens and tickers tagged in PR Newswire and
   GlobeNewswire releases, filtered to US stocks over $5 with $20M+/day traded and $300M+ market cap; the 40 most
   unusual are scanned each run, plus your watchlist. At most 5 alerts per run, strongest first.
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
