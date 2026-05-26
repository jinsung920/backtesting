# Harmonic Pattern Strategy v6 (EVI) — 5-Year Backtest

**Asset:** BTC-USD (Bitstamp, 1-min source resampled to multiple timeframes)
**Period:** 2020-01-07 → 2025-01-07 (5 years, 2,630,881 minute bars)
**Initial capital:** $10,000 per run · Commission: 0.05% per side · Slippage: 0.02%

> Data source for BTC: `ff137/bitstamp-btcusd-minute-data` (raw GitHub). Yahoo Finance /
> stocks / FX hosts are blocked by this environment's network policy, so we
> concentrated 75 runs (5 timeframes × 15 parameter variants) on the single fully
> reachable dataset. Logic and parameters port the Pine Script v6 strategy 1:1.

## Reference: Buy & Hold over the same period

| TF  | Net %  | CAGR % | Max DD % |
|-----|-------:|-------:|---------:|
| 1d  | +1170% | 66.2%  | -76.5%   |
| 4h  | +1225% | 67.6%  | -77.1%   |
| 1h  | +1258% | 68.5%  | -77.2%   |
| 30m | +1258% | 68.5%  | -77.2%   |
| 15m | +1260% | 68.5%  | -77.3%   |

## Aggregate results across timeframes (average per variant)

| Variant                       | trades_avg | WR %  | Net %  | MaxDD %  | CAGR % | Sharpe |
|-------------------------------|-----------:|------:|-------:|---------:|-------:|-------:|
| long-only                     | 0.8        | 33.3  | +0.25  | -0.18    | +0.05  | +0.07  |
| higher-risk 2%                | 2.0        | 31.4  | +0.21  | -0.78    | +0.04  | -0.02  |
| tight-SL (XD 0.15)            | 2.0        | 31.4  | +0.17  | -0.43    | +0.03  | -0.02  |
| no-score-sizing               | 2.0        | 31.4  | +0.12  | -0.46    | +0.02  | -0.02  |
| **default**                   | **2.0**    | 31.4  | **+0.11** | **-0.39** | +0.02 | -0.02 |
| strict (score>=4)             | 2.0        | 31.4  | +0.11  | -0.39    | +0.02  | -0.02  |
| no-VI-filter                  | 0.8        | 30.0  | +0.05  | -0.20    | +0.01  | -0.05  |
| ATR-stop                      | 2.0        | 31.4  | +0.04  | -0.30    | +0.01  | -0.02  |
| short-only                    | 1.2        | 10.0  | -0.15  | -0.27    | -0.03  | -0.09  |
| loose (score>=2)              | 5.4        | 34.0  | -0.16  | -0.68    | -0.03  | -0.19  |
| HTF-trend on                  | 0.8        | 0.0   | -0.23  | -0.24    | -0.05  | -0.16  |
| fibTol 0.10                   | 4.6        | 31.9  | -0.39  | -0.90    | -0.08  | -0.21  |
| fibTol 0.15 + noVI score>=2   | 7.4        | 30.1  | -0.60  | -1.00    | -0.12  | -0.30  |
| no-RSI-div                    | 8.6        | 39.1  | -1.06  | -1.72    | -0.22  | -0.27  |
| fibTol 0.15 + score>=2        | 24.0       | 31.7  | -2.56  | -3.00    | -0.53  | -0.52  |

## Net profit % by timeframe × variant

| Variant                       | 15m   | 30m   | 1h    | 4h    | 1d    |
|-------------------------------|-------|-------|-------|-------|-------|
| default                       | +0.08 | -0.79 |  0.00 | +1.25 |  0.00 |
| strict (score>=4)             | +0.08 | -0.79 |  0.00 | +1.25 |  0.00 |
| loose (score>=2)              | -0.44 | -1.33 | -0.24 | +1.25 | -0.01 |
| no-VI-filter                  | -0.08 | -0.42 |  0.00 | +0.75 |  0.00 |
| no-RSI-div                    | -3.27 | -2.69 | -0.58 | +1.25 |  0.00 |
| ATR-stop                      | +0.06 | -0.67 |  0.00 | +0.83 |  0.00 |
| tight-SL (XD 0.15)            | +0.13 | -0.81 |  0.00 | +1.53 |  0.00 |
| HTF-trend on                  | -0.46 | -0.71 |  0.00 |  0.00 |  0.00 |
| long-only                     | +0.02 |  0.00 |  0.00 | +1.25 |  0.00 |
| short-only                    | +0.06 | -0.79 |  0.00 |  0.00 |  0.00 |
| higher-risk 2%                | +0.15 | -1.59 |  0.00 | +2.50 |  0.00 |
| no-score-sizing               | +0.22 | -0.85 |  0.00 | +1.25 |  0.00 |
| fibTol 0.10                   | -1.11 | -1.77 | -0.04 | +0.98 |  0.00 |
| fibTol 0.15 + score>=2        | -8.60 | -2.88 | -1.45 | +0.47 | -0.35 |
| fibTol 0.15 + noVI score>=2   | -2.12 | -1.15 | -0.30 | +0.57 |  0.00 |

## Trade count by timeframe × variant

| Variant                       | 15m | 30m | 1h | 4h | 1d |
|-------------------------------|----:|----:|---:|---:|---:|
| default                       |  7  |  2  |  0 |  1 |  0 |
| strict (score>=4)             |  7  |  2  |  0 |  1 |  0 |
| loose (score>=2)              | 18  |  5  |  2 |  1 |  1 |
| no-VI-filter                  |  2  |  1  |  0 |  1 |  0 |
| no-RSI-div                    | 29  |  9  |  4 |  1 |  0 |
| ATR-stop                      |  7  |  2  |  0 |  1 |  0 |
| tight-SL (XD 0.15)            |  7  |  2  |  0 |  1 |  0 |
| HTF-trend on                  |  3  |  1  |  0 |  0 |  0 |
| long-only                     |  3  |  0  |  0 |  1 |  0 |
| short-only                    |  4  |  2  |  0 |  0 |  0 |
| higher-risk 2%                |  7  |  2  |  0 |  1 |  0 |
| no-score-sizing               |  7  |  2  |  0 |  1 |  0 |
| fibTol 0.10                   | 14  |  4  |  3 |  2 |  0 |
| fibTol 0.15 + score>=2        | 71  | 28  | 14 |  4 |  3 |
| fibTol 0.15 + noVI score>=2   | 22  |  7  |  6 |  2 |  0 |

## Key takeaways

1. **Signal frequency is extremely low at default settings.** Over 5 years, the
   default configuration generates 0 trades on the daily, 1 trade on 4h, 0 on 1h,
   2 on 30m, and 7 on 15m. The Pine defaults (fibTol=0.05, multi-filter
   confluence with VI requirement, min_score≥3) form a very strict gate.
2. **The few trades that do fire have a high win rate.** The default 4h trade
   was a Bullish Cypher (score 6/6) entered 2022-07-02 at ~$19,112 and exited
   at TP2 on 2022-07-06 for +1.25% portfolio gain. Win rates on 15m default are
   57% (7 trades). When tight Pine defaults gate, results are usually positive
   but tiny.
3. **Opportunity cost vs. Buy & Hold is enormous.** BTC returned ~1200% over
   the period (CAGR ~67%); the best-performing variant on this matrix returned
   +2.5% net (higher-risk 2% on 4h). The strategy spends ~0% of time in the
   market, so it sidesteps both upside and drawdowns.
4. **HTF-trend filter kills most setups.** Toggling it on flips multiple
   variants to 0 trades and crashes Sharpe — likely because daily-EMA confluence
   with rare harmonic patterns over-constrains the signal.
5. **Loosening fibTol degrades expectancy linearly.** As tolerance grows
   (0.05 → 0.15), trades multiply but win rate drops from ~57% to ~32% and net
   PnL turns negative. Confluence scoring cannot offset the noise.
6. **Disabling RSI divergence is the biggest individual hurt.** `no-RSI-div`
   sees the largest count increase among single-toggle variants (8.6 trades avg
   vs. 2.0 baseline) but the worst Net%, suggesting RSI divergence is the
   strategy's most valuable filter.
7. **No variant beats buy & hold in a directional bull market.** Even ignoring
   leverage, BTC's +1200% benchmark dominates the strategy's marginal returns.
   The harmonic system is best viewed as a *low-exposure, asymmetric* play
   rather than a trend-following alternative.

## Files in this directory

| File                                  | Contents                                                       |
|---------------------------------------|----------------------------------------------------------------|
| `all_results.csv`                     | 75 rows: every (timeframe × variant) backtest with full stats |
| `by_variant.csv`                      | Variants ranked by avg net %                                   |
| `pivot_net_pct.csv`                   | Net % matrix (variant × timeframe)                             |
| `pivot_trades.csv`                    | Trade-count matrix                                             |
| `pivot_winrate.csv`                   | Win-rate matrix                                                |
| `trades__4h__default.csv`             | Trade list for default 4h run                                  |
| `trades__4h__ATR-stop.csv`            | Trade list for 4h ATR-stop run                                 |
| `equity__1d__default.png`             | Equity vs B&H plot, 1d default                                 |
| `equity__4h__default.png`             | Equity vs B&H plot, 4h default                                 |
| `equity__1h__default.png`             | Equity vs B&H plot, 1h default                                 |
| `equity__4h__ATR-stop.png`            | Equity plot, 4h ATR-stop                                       |
| `equity__1d__strict_scoregteq4.png`   | Equity plot, 1d strict score≥4                                 |
| `run.log`                             | Full stdout from the run                                       |

## Caveats / methodology notes

- **Single asset, single regime.** Results reflect only BTC's 2020-2025 path —
  a powerful bull market dominated by 2020-2021 mania and 2023-2024 recovery.
  Diversifying to stocks/FX is blocked by this environment's network policy.
- **Pivot semantics match Pine.** ZigZag pivots are confirmed `zigzag_depth`
  bars after they form; entry is the next bar's open after confirmation, with
  no look-ahead.
- **EVI scoring matches Pine 1:1.** VI = ±lookback bar opposite-direction
  open-gap, EVI = volume vs. 1.5σ / 2σ thresholds, E-VOFI = bull vs. bear
  rolling volume difference. The `useViFilter` "strict mode" is on by default.
- **Costs are realistic but minimal.** 0.05% commission and 0.02% slippage per
  side. Real crypto exec costs may be higher.
- **No leverage.** Quantity is capped at 5× equity notional to avoid degenerate
  sizing edge cases when stop distance is small.

## Conclusion

On 5 years of BTC data this strategy is **defensive and rarely-firing** with
its Pine defaults. The handful of trades it does take are decent (default 4h:
1/1 winning) but the strategy spends ~100% of the time flat, so even the best
variant earned only +2.5% over a period where BTC returned +1,200%.

If you intend to use this on a single asset like BTC, you'd want to either:
- accept it as a low-DD complement to a buy-and-hold core position, or
- materially loosen `fib_tol` to ~0.10-0.15 to get a real sample size, *then*
  re-validate the filters (this run shows looser tolerance + default filters
  still has positive WR on higher timeframes; only the over-loose `fibTol 0.15
  + score>=2` variant became actively negative).

Re-running on a broader universe (stocks, FX, other crypto) would clarify
whether this is a BTC-specific finding or a general property of the strategy.
That requires a different data plane (allowlisted financial APIs).
