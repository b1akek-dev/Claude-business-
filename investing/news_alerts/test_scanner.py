"""Offline tests: python3 -m unittest test_scanner (run from this folder)."""
import json, time, unittest
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
import scanner as s

NOW = datetime(2026, 12, 4, 16, 0, tzinfo=timezone.utc)

def rss(*items):
    body = "".join(f"<item><title>{t}</title><link>https://x/{i}</link><pubDate>{format_datetime(NOW - timedelta(hours=h))}</pubDate></item>"
                   for i, (t, h) in enumerate(items))
    return f"<?xml version='1.0'?><rss><channel>{body}</channel></rss>".encode()

def cfg():
    return json.loads(json.dumps(s.DEFAULTS))

def flat_quote(change_pct=0.0, rel_vol=1.0, chg5=0.0):
    return {"price": 100 * (1 + change_pct / 100), "prev_close": 100, "change_pct": change_pct,
            "move_z": change_pct / 1.5, "rel_volume": rel_vol, "change_5d_pct": chg5, "realized_vol": 0.24}

class Scoring(unittest.TestCase):
    def test_keywords(self):
        self.assertGreater(s.keyword_score("Acme beats estimates, raises full-year guidance")[0], 0.7)
        self.assertLess(s.keyword_score("Acme cuts outlook as demand slows")[0], -0.7)
        self.assertLess(s.keyword_score("Analyst downgrades Acme to Sell")[0], 0)
        self.assertEqual(s.keyword_score("Acme to host investor day in March")[0], 0)
        self.assertLess(abs(s.keyword_score("3 stocks to buy after Acme upgrade")[0]), 0.2)  # listicle damped

    def test_parse_and_dedupe(self):
        items = s.parse_rss(rss(("Acme beats estimates - Reuters", 1), ("Acme beats estimates - CNBC", 2)), "t")
        self.assertEqual(len(items), 2)
        self.assertEqual(s.headline_id(items[0]["title"]), s.headline_id(items[1]["title"]))

    def test_recency_and_lookback(self):
        items = s.parse_rss(rss(("Acme beats estimates", 1), ("Acme misses estimates", 40)), "t")
        for i in items: i["id"] = s.headline_id(i["title"])
        score, scored = s.news_signal(items, NOW, 24)
        self.assertEqual(len(scored), 1)  # 40h-old item outside lookback
        self.assertGreater(score, 0.4)

    def test_relevance(self):
        self.assertTrue(s.is_relevant("AMD shares jump", "AMD", None))
        self.assertFalse(s.is_relevant("Samd rally", "AMD", None))
        self.assertTrue(s.is_relevant("Apple unveils new chip", "AAPL", "Apple"))

class Decision(unittest.TestCase):
    def test_confirmed_bullish_alerts(self):
        sig = s.evaluate("ACME", 0.7, [], flat_quote(3.0, 2.5), cfg())
        self.assertEqual(sig["direction"], "bullish"); self.assertTrue(sig["alert"])

    def test_divergence_damped(self):
        sig = s.evaluate("ACME", 0.7, [], flat_quote(-4.0, 2.5), cfg())
        self.assertFalse(sig["alert"]); self.assertTrue(any("AGAINST" in f for f in sig["flags"]))

    def test_weak_news_never_alerts(self):
        self.assertIsNone(s.evaluate("ACME", 0.1, [], flat_quote(8.0, 5.0), cfg()))

    def test_bearish(self):
        sig = s.evaluate("ACME", -0.8, [], flat_quote(-3.0, 2.0), cfg())
        self.assertEqual(sig["direction"], "bearish"); self.assertTrue(sig["alert"])
        self.assertIn("puts", s.strategy_text(sig))

    def test_quote_stats(self):
        closes = [100 + (i % 3) for i in range(30)] ; vols = [1000] * 29 + [3000]
        q = s.quote_stats(closes, vols, closes[-1])
        self.assertAlmostEqual(q["rel_volume"], 3.0); self.assertGreater(q["realized_vol"], 0)

class Options(unittest.TestCase):
    def chain(self, exp, iv=0.5):
        def c(k, kind, bid, ask, oi=500):
            return {"contractSymbol": f"ACME{kind}{k}", "strike": k, "bid": bid, "ask": ask, "openInterest": oi,
                    "impliedVolatility": iv, "expiration": exp}
        return {"options": [{"calls": [c(95, "C", 6.0, 6.2), c(100, "C", 3.0, 3.1), c(103, "C", 1.9, 2.0),
                                       c(110, "C", 0.1, 0.4)],
                             "puts": [c(97, "P", 1.8, 1.9), c(100, "P", 2.9, 3.0, oi=10)]}]}

    def test_pick_expiry(self):
        now = time.time(); d = 86400
        self.assertEqual(s.pick_expiry([now + 5 * d, now + 28 * d, now + 90 * d], now, cfg()["options"]), now + 28 * d)
        self.assertIsNone(s.pick_expiry([now + 5 * d], now, cfg()["options"]))

    def test_call_idea(self):
        exp = int(time.time()) + 30 * 86400
        idea = s.build_idea(self.chain(exp), "bullish", flat_quote(), cfg(), {})
        self.assertEqual(idea["strike"], 103)  # ~3% OTM, liquid
        self.assertAlmostEqual(idea["breakeven"], 104.95)
        self.assertTrue(any("expensive" in n for n in idea["notes"]))  # IV 0.5 vs realized 0.24

    def test_put_idea_skips_illiquid(self):
        exp = int(time.time()) + 30 * 86400
        idea = s.build_idea(self.chain(exp, iv=0.25), "bearish", flat_quote(), cfg(),
                            {"earningsTimestamp": int(time.time()) + 10 * 86400})
        self.assertEqual(idea["strike"], 97)
        self.assertTrue(any("Earnings" in n for n in idea["notes"]))
        text = s.format_alert(s.evaluate("ACME", -0.8, [], flat_quote(-3, 2), cfg()), idea)
        self.assertIn("PUT 97", text)

class Clock(unittest.TestCase):
    def test_market_open(self):
        self.assertTrue(s.market_open(datetime(2026, 12, 4, 15, 0, tzinfo=timezone.utc)))    # Fri 10:00 EST
        self.assertFalse(s.market_open(datetime(2026, 12, 4, 22, 0, tzinfo=timezone.utc)))   # Fri 17:00 EST
        self.assertTrue(s.market_open(datetime(2026, 7, 6, 19, 30, tzinfo=timezone.utc)))    # Mon 15:30 EDT
        self.assertFalse(s.market_open(datetime(2026, 12, 5, 15, 0, tzinfo=timezone.utc)))   # Saturday

class Market(unittest.TestCase):
    def test_press_release_tickers(self):
        xml = rss(("Acme Corp (NASDAQ: ACME) Announces Record Quarter", 1), ("Beta Inc. (NYSE:BETA) prices offering", 2),
                  ("Old news (NASDAQ: OLDX)", 30), ("Foreign Co (TSX: FOO) update", 1))
        class H:
            def get(self, url): return xml
        found = s.press_candidates(H(), ["u"], NOW)
        self.assertEqual(set(found), {"ACME", "BETA"})

    def test_cost_cap(self):
        exp = int(time.time()) + 30 * 86400
        c = cfg(); c["options"]["max_cost_per_contract"] = 150
        idea = s.build_idea(Options.chain(None, exp), "bullish", flat_quote(), c, {})
        self.assertIn("error", idea)  # cheapest near-the-money call is ~$195
        self.assertIn("195", idea["error"])

    def test_no_margin_text(self):
        sig = s.evaluate("ACME", -0.8, [], flat_quote(-3, 2), cfg())
        self.assertNotIn("short", s.strategy_text(sig, margin=False).lower())

class Nasdaq(unittest.TestCase):
    # Rows as Nasdaq returned them from GitHub's servers on 2026-12-04.
    CHAIN = {"table": {"rows": [
        {"expirygroup": "December 24, 2026", "expiryDate": None, "strike": None},
        {"expirygroup": "", "expiryDate": "Dec 24", "c_Bid": "2.56", "c_Ask": "2.70", "c_Volume": "774", "c_Openinterest": "1184",
         "strike": "360.00", "p_Bid": "14.75", "p_Ask": "15.80", "p_Volume": "21", "p_Openinterest": "866"},
        {"expirygroup": "", "expiryDate": "Dec 24", "c_Bid": "0.79", "c_Ask": "0.90", "c_Volume": "577", "c_Openinterest": "6446",
         "strike": "370.00", "p_Bid": "21.95", "p_Ask": "25.25", "p_Volume": "--", "p_Openinterest": "187"}]}}

    def test_num(self):
        self.assertEqual(s.num("$1,234.50"), 1234.5); self.assertEqual(s.num("-94.17%"), -94.17)
        self.assertEqual(s.num("--"), 0.0); self.assertEqual(s.num(None), 0.0)

    def test_chain(self):
        chains = s.parse_nasdaq_chain("AAPL", self.CHAIN, 346.77)
        (exp, ch), = chains.items()
        c = ch["calls"][0]
        self.assertEqual(c["contractSymbol"], "AAPL261224C00360000")
        self.assertEqual(ch["puts"][1]["contractSymbol"], "AAPL261224P00370000")
        self.assertEqual(c["openInterest"], 1184); self.assertEqual(ch["puts"][1]["volume"], 0)

    def test_implied_vol_roundtrip(self):
        price = s._bs(100, 105, 30 / 365, 0.04, 0.35, True)
        self.assertAlmostEqual(s.implied_vol(price, 100, 105, 30 / 365, 0.04, True), 0.35, places=4)
        self.assertIsNone(s.implied_vol(0.5, 100, 90, 30 / 365, 0.04, True))  # below intrinsic

    def test_screener_filters(self):
        rows = [{"symbol": "MU", "name": "Micron", "lastsale": "$760.8", "pctchange": "5.7%", "marketCap": "850,000,000,000", "volume": "30,000,000"},
                {"symbol": "PRENW", "lastsale": "$0.0061", "pctchange": "454%", "marketCap": "0"},
                {"symbol": "ABC^A", "lastsale": "$25", "pctchange": "1%", "marketCap": "1,000,000,000"},
                {"symbol": "TINY", "lastsale": "$12", "pctchange": "30%", "marketCap": "50,000,000"}]
        self.assertEqual(set(s.rank_screener(rows, s.DEFAULTS["market"])), {"MU"})

if __name__ == "__main__":
    unittest.main()
