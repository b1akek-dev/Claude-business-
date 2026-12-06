"""Backtest an earnings-drift rule on recent earnings seasons, using Nasdaq's free data.

  python3 backtest.py --out DIR [--max-symbols 800] [--min-cap 2e9]

Rules are fixed here, before looking at results, so they can't be fitted to the data:
  Event:   a quarterly earnings report (Nasdaq earnings-surprise history, ~last 4 per stock).
  Day 0:   first trading day on or after the report date; day 1 is the next trading day.
  Signal:  BULL if EPS surprise >= +5%, close(day1)/close(day-1) - 1 >= +4%, and the higher of day 0/day 1
           volume >= 2x the prior 20-day average. BEAR is the mirror (<= -5%, <= -4%, same volume rule).
  Entry:   close of day 1 (both reaction days are known by then: no look-ahead).
  Measure: return after 5, 10, 20 trading days, and the same window's SPY return (excess = stock - SPY).
  Exits:   stop at entry -/+ 2x ATR(14), target at entry +/- 3x ATR(14), else exit at day 20's close.
           If a day touches both, the stop is assumed hit first (conservative).
Baseline:  every earnings event, no filter, held the same way, to show what "no skill" looks like.
Not tested: option prices (no free historical option data), so this says nothing about option P&L directly.
"""
import argparse, csv, json, math, statistics, sys, time
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import scanner as s  # Http, num

HORIZONS = (5, 10, 20)
SURPRISE_MIN, MOVE_MIN, VOL_MULT = 5.0, 0.04, 2.0
STOP_ATR, TARGET_ATR, MAX_HOLD = 2.0, 3.0, 20

def history(http, sym, years=3):
    today = date.today()
    d = http.nasdaq(sym, "historical", f"&fromdate={today - timedelta(days=365 * years)}&todate={today}&limit=9999")
    rows = []
    for r in (d.get("tradesTable") or {}).get("rows") or []:
        c = s.num(r.get("close"))
        if c > 0:
            rows.append((datetime.strptime(r["date"], "%m/%d/%Y").date(), s.num(r.get("open")) or c,
                         s.num(r.get("high")) or c, s.num(r.get("low")) or c, c, s.num(r.get("volume"))))
    rows.sort()
    return rows

def surprises(http, sym):
    d = http.json(f"https://api.nasdaq.com/api/company/{sym}/earnings-surprise")
    rows = ((d.get("data") or {}).get("earningsSurpriseTable") or {}).get("rows") or []
    out = []
    for r in rows:
        try:
            out.append((datetime.strptime(r["dateReported"], "%m/%d/%Y").date(), s.num(r.get("percentageSurprise"))))
        except (KeyError, ValueError, TypeError):
            continue
    return out, rows[:1]

def atr(rows, i, n=14):
    trs = [max(rows[k][2] - rows[k][3], abs(rows[k][2] - rows[k - 1][4]), abs(rows[k][3] - rows[k - 1][4]))
           for k in range(i - n + 1, i + 1)]
    return sum(trs) / n

def walk_exit(rows, i_entry, entry, a, side):
    stop = entry - side * STOP_ATR * a
    target = entry + side * TARGET_ATR * a
    for k in range(i_entry + 1, min(len(rows), i_entry + MAX_HOLD + 1)):
        _, _, hi, lo, c, _ = rows[k]
        hit_stop = lo <= stop if side > 0 else hi >= stop
        hit_tgt = hi >= target if side > 0 else lo <= target
        if hit_stop:
            return "stop", side * (stop / entry - 1), k - i_entry
        if hit_tgt:
            return "target", side * (target / entry - 1), k - i_entry
    k = min(len(rows) - 1, i_entry + MAX_HOLD)
    return "time", side * (rows[k][4] / entry - 1), k - i_entry

def events_for(sym, rows, surp, spy_close):
    dates = [r[0] for r in rows]
    out = []
    for rep, pct in surp:
        i0 = next((k for k, d in enumerate(dates) if d >= rep), None)
        if i0 is None or i0 < 21 or i0 + 1 + MAX_HOLD >= len(rows):
            continue
        i1, ip = i0 + 1, i0 - 1
        move = rows[i1][4] / rows[ip][4] - 1
        avg_vol = sum(r[5] for r in rows[ip - 19:ip + 1]) / 20
        vol_ratio = max(rows[i0][5], rows[i1][5]) / avg_vol if avg_vol else 0
        entry, a = rows[i1][4], atr(rows, i1)
        signal = ("bull" if pct >= SURPRISE_MIN and move >= MOVE_MIN and vol_ratio >= VOL_MULT else
                  "bear" if pct <= -SURPRISE_MIN and move <= -MOVE_MIN and vol_ratio >= VOL_MULT else "none")
        side = -1 if signal == "bear" else 1  # baseline events are scored long
        ev = {"symbol": sym, "reported": rep.isoformat(), "entry_date": rows[i1][0].isoformat(), "signal": signal,
              "surprise_pct": round(pct, 2), "two_day_move_pct": round(move * 100, 2), "vol_ratio": round(vol_ratio, 2),
              "entry": entry, "atr": round(a, 4)}
        for h in HORIZONS:
            r = rows[i1 + h][4] / entry - 1
            s0, s1 = spy_close.get(rows[i1][0]), spy_close.get(rows[i1 + h][0])
            spy = (s1 / s0 - 1) if s0 and s1 else 0.0
            ev[f"ret_{h}d"] = round(side * r * 100, 3)
            ev[f"excess_{h}d"] = round(side * (r - spy) * 100, 3)
        how, ret, held = walk_exit(rows, i1, entry, a, side)
        ev.update({"exit": how, "exit_ret_pct": round(ret * 100, 3), "held_days": held})
        out.append(ev)
    return out

def stats(evs):
    if not evs:
        return {"n": 0}
    out = {"n": len(evs)}
    for h in HORIZONS:
        rs = [e[f"ret_{h}d"] for e in evs]; xs = [e[f"excess_{h}d"] for e in evs]
        se = statistics.stdev(xs) / math.sqrt(len(xs)) if len(xs) > 1 else float("nan")
        out[f"{h}d"] = {"hit_rate": round(sum(r > 0 for r in rs) / len(rs), 3),
                        "mean_ret_pct": round(statistics.mean(rs), 2), "median_ret_pct": round(statistics.median(rs), 2),
                        "mean_excess_pct": round(statistics.mean(xs), 2),
                        "excess_95ci": [round(statistics.mean(xs) - 1.96 * se, 2), round(statistics.mean(xs) + 1.96 * se, 2)]}
    ex = [e["exit_ret_pct"] for e in evs]
    out["stop_target_exit"] = {"win_rate": round(sum(r > 0 for r in ex) / len(ex), 3),
                               "mean_ret_pct": round(statistics.mean(ex), 2),
                               "by_exit": {k: sum(e["exit"] == k for e in evs) for k in ("target", "stop", "time")},
                               "mean_days_held": round(statistics.mean(e["held_days"] for e in evs), 1)}
    return out

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--out", required=True)
    ap.add_argument("--max-symbols", type=int, default=800); ap.add_argument("--min-cap", type=float, default=2e9)
    a = ap.parse_args()
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    http = s.Http(); t0 = time.time()
    rows = http.json("https://api.nasdaq.com/api/screener/stocks?tableonly=true&download=true")["data"]["rows"]
    uni = sorted(((r["symbol"].strip(), s.num(r.get("marketCap"))) for r in rows
                  if r.get("symbol", "").strip().isalpha() and s.num(r.get("marketCap")) >= a.min_cap
                  and s.num(r.get("lastsale")) >= 5), key=lambda x: -x[1])[:a.max_symbols]
    print(f"universe: {len(uni)} stocks with market cap >= ${a.min_cap / 1e9:.0f}B", flush=True)
    spy_close = {r[0]: r[4] for r in history(http, "SPY")}
    events, failures, sample = [], 0, None
    for n, (sym, _) in enumerate(uni, 1):
        try:
            surp, raw = surprises(http, sym)
            sample = sample or raw
            if surp:
                events += events_for(sym, history(http, sym), surp, spy_close)
        except Exception as e:
            failures += 1
            if failures <= 10:
                print(f"  {sym}: {e}", flush=True)
        if n % 100 == 0:
            print(f"  {n}/{len(uni)} done, {len(events)} events, {time.time() - t0:.0f}s", flush=True)
        time.sleep(0.15)
    with open(out / "events.csv", "w", newline="") as f:
        if events:
            w = csv.DictWriter(f, list(events[0])); w.writeheader(); w.writerows(events)
    summary = {"generated": datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC"), "universe": len(uni), "failures": failures,
               "rules": {"surprise_min_pct": SURPRISE_MIN, "two_day_move_min_pct": MOVE_MIN * 100, "volume_mult": VOL_MULT,
                         "stop_atr": STOP_ATR, "target_atr": TARGET_ATR, "max_hold_days": MAX_HOLD},
               "date_range": [min((e["reported"] for e in events), default=None), max((e["reported"] for e in events), default=None)],
               "bull": stats([e for e in events if e["signal"] == "bull"]),
               "bear": stats([e for e in events if e["signal"] == "bear"]),
               "baseline_all_events_long": stats(events),
               "sample_surprise_row": sample}
    (out / "summary.json").write_text(json.dumps(summary, indent=1))
    print(json.dumps({k: summary[k] for k in ("universe", "failures", "date_range")}), flush=True)
    for k in ("bull", "bear", "baseline_all_events_long"):
        print(k, json.dumps(summary[k]), flush=True)

if __name__ == "__main__":
    main()
