"""
Run the Harmonic Pattern Strategy v6 backtest across multiple timeframes
over the past 5 years (2020-01-07 → 2025-01-07), using BTC-USD as the
primary asset (only fully reachable source: Bitstamp 1-minute via GitHub).

Outputs:
  results/all_results.csv         — per (timeframe × variant) row
  results/by_variant.csv          — aggregated across timeframes
  results/by_tf_variant.csv       — aggregated by timeframe × variant
  results/trades__{tf}__{var}.csv — sample trade lists for default variant
  results/equity__{tf}__{var}.png — equity curves for select runs
  results/README_RESULTS.md       — human-readable summary
"""

from __future__ import annotations

import os
import sys
import time
import gzip
from pathlib import Path

import numpy as np
import pandas as pd

# Headless plotting
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from harmonic_strategy import StrategyParams, run_backtest, default_pattern_set


HERE = Path(__file__).parent
RESULTS = HERE / "results"
DATA = HERE / "data"
RESULTS.mkdir(exist_ok=True)
DATA.mkdir(exist_ok=True)

BTC_GZ = DATA / "btcusd_bitstamp_1min.csv.gz"

# 5 years ending at the dataset's last day (2025-01-07).
END   = pd.Timestamp("2025-01-07", tz="UTC")
START = pd.Timestamp("2020-01-07", tz="UTC")


# ─────────────────────── Data ───────────────────────

def load_btc_minute() -> pd.DataFrame:
    df = pd.read_csv(BTC_GZ, compression="gzip")
    df["Datetime"] = pd.to_datetime(df["timestamp"], unit="s", utc=True)
    df = df.rename(columns={"open":"Open","high":"High","low":"Low","close":"Close","volume":"Volume"})
    df = df[["Datetime","Open","High","Low","Close","Volume"]].set_index("Datetime").sort_index()
    df = df.loc[START:END]
    return df


def resample(df: pd.DataFrame, tf: str) -> pd.DataFrame:
    agg = {"Open":"first", "High":"max", "Low":"min", "Close":"last", "Volume":"sum"}
    out = df.resample(tf, label="left", closed="left").agg(agg).dropna()
    return out


TIMEFRAMES = [
    ("1d",  "1D"),
    ("4h",  "4h"),
    ("1h",  "1h"),
    ("30m", "30min"),
    ("15m", "15min"),
]


# ─────────────────────── Variants ───────────────────────

def base_params(**over) -> StrategyParams:
    p = StrategyParams()
    for k, v in over.items():
        setattr(p, k, v)
    return p


VARIANTS = [
    # ── faithful to Pine defaults ──
    ("default",            base_params()),
    ("strict (score>=4)",  base_params(min_score=4)),
    ("loose (score>=2)",   base_params(min_score=2)),
    ("no-VI-filter",       base_params(use_vi_filter=False, min_score=3)),
    ("no-RSI-div",         base_params(use_rsi_div=False)),
    ("ATR-stop",           base_params(sl_mode="ATR", atr_mult=1.5)),
    ("tight-SL (XD 0.15)", base_params(sl_buffer=0.15)),
    ("HTF-trend on",       base_params(use_htf=True)),
    ("long-only",          base_params(trade_bear=False)),
    ("short-only",         base_params(trade_bull=False)),
    ("higher-risk 2%",     base_params(risk_pct=2.0)),
    ("no-score-sizing",    base_params(use_score_size=False)),
    # ── looser fib tolerance (more trades) ──
    ("fibTol 0.10",        base_params(fib_tol=0.10)),
    ("fibTol 0.15 + score>=2", base_params(fib_tol=0.15, min_score=2)),
    ("fibTol 0.15 + noVI score>=2", base_params(fib_tol=0.15, use_vi_filter=False, min_score=2)),
]


# ─────────────────────── Utils ───────────────────────

def fmt(v, n=2):
    if v is None or (isinstance(v, float) and (np.isnan(v) or np.isinf(v))):
        return "—"
    return f"{v:.{n}f}"


def buy_hold(df: pd.DataFrame, init_cap=10_000.0):
    if df.empty: return dict(net_profit_pct=0.0, max_dd_pct=0.0, cagr=0.0)
    rets = df["Close"].pct_change().fillna(0)
    eq = (1 + rets).cumprod() * init_cap
    running = eq.cummax()
    dd_pct = ((eq - running) / running * 100).min()
    np_pct = (eq.iloc[-1] / init_cap - 1) * 100
    days = (df.index[-1] - df.index[0]).days
    years = days / 365.25 if days > 0 else 1
    cagr = (eq.iloc[-1] / init_cap) ** (1 / years) - 1 if years > 0 else 0.0
    return dict(net_profit_pct=float(np_pct), max_dd_pct=float(dd_pct), cagr=float(cagr * 100))


def plot_equity(eq: pd.Series, df: pd.DataFrame, title: str, path: Path):
    fig, ax = plt.subplots(2, 1, figsize=(11, 6), sharex=True, gridspec_kw={"height_ratios":[2,1]})
    eq.plot(ax=ax[0], color="#1f77b4", lw=1.3, label="Strategy equity")
    bh_eq = (1 + df["Close"].pct_change().fillna(0)).cumprod() * 10_000
    bh_eq.plot(ax=ax[0], color="#888888", lw=1.0, ls="--", label="Buy & Hold")
    ax[0].set_title(title, fontsize=11)
    ax[0].set_ylabel("Equity ($)")
    ax[0].legend(loc="upper left", fontsize=9)
    ax[0].grid(alpha=0.3)

    running = eq.cummax()
    dd_pct = (eq - running) / running * 100
    dd_pct.plot(ax=ax[1], color="#d62728", lw=0.9)
    ax[1].fill_between(dd_pct.index, dd_pct.values, 0, color="#d62728", alpha=0.25)
    ax[1].set_ylabel("Drawdown (%)")
    ax[1].grid(alpha=0.3)

    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)


# ─────────────────────── Main ───────────────────────

def main():
    print("Loading BTC 1-min Bitstamp data...")
    btc1m = load_btc_minute()
    print(f"  {len(btc1m):,} minute bars from {btc1m.index[0]} → {btc1m.index[-1]}")

    rows = []
    save_trades_for = {("1d", "default"), ("4h", "default"), ("1h", "default"),
                       ("1d", "strict (score>=4)"), ("4h", "ATR-stop")}

    for tf_label, tf_rule in TIMEFRAMES:
        print(f"\n══════════════ Timeframe: {tf_label} ══════════════")
        df = resample(btc1m, tf_rule)
        if df.empty:
            print(f"  ! {tf_label}: empty after resample"); continue
        bh = buy_hold(df)
        print(f"  bars={len(df):,}  range: {df.index[0]} → {df.index[-1]}")
        print(f"  Buy&Hold over period: net={fmt(bh['net_profit_pct'])}%  "
              f"CAGR={fmt(bh['cagr'])}%  MaxDD={fmt(bh['max_dd_pct'])}%")

        for vname, p in VARIANTS:
            t0 = time.time()
            trades, eq, st = run_backtest(df, p)
            dt = time.time() - t0

            row = dict(
                timeframe=tf_label, variant=vname,
                bars=len(df),
                trades=st.get("trades", 0),
                long_trades=st.get("long_trades", 0),
                short_trades=st.get("short_trades", 0),
                win_rate=st.get("win_rate", 0.0),
                profit_factor=st.get("profit_factor", 0.0),
                avg_rr=st.get("avg_rr", 0.0),
                avg_win=st.get("avg_win", 0.0),
                avg_loss=st.get("avg_loss", 0.0),
                net_profit=st.get("net_profit", 0.0),
                net_profit_pct=st.get("net_profit_pct", 0.0),
                max_dd=st.get("max_dd", 0.0),
                max_dd_pct=st.get("max_dd_pct", 0.0),
                sharpe=st.get("sharpe", 0.0),
                cagr=st.get("cagr", 0.0),
                exposure_pct=st.get("exposure_pct", 0.0),
                buy_hold_pct=bh["net_profit_pct"],
                buy_hold_cagr=bh["cagr"],
                buy_hold_mdd_pct=bh["max_dd_pct"],
                runtime_s=round(dt, 2),
            )
            rows.append(row)
            pf = st.get("profit_factor", 0.0)
            pf_str = "inf" if pf == float("inf") else fmt(pf, 2)
            print(
                f"    [{vname:>22s}] trades={row['trades']:>3d}  "
                f"WR={fmt(row['win_rate'],1):>5s}%  PF={pf_str:>5s}  "
                f"Net={fmt(row['net_profit_pct'],2):>8s}%  MDD={fmt(row['max_dd_pct'],2):>7s}%  "
                f"CAGR={fmt(row['cagr'],2):>7s}%  Sharpe={fmt(row['sharpe'],2):>5s}  ({dt:.1f}s)"
            )

            if (tf_label, vname) in save_trades_for:
                if trades:
                    t_df = pd.DataFrame([t.__dict__ for t in trades])
                    t_df.to_csv(RESULTS / f"trades__{tf_label}__{vname.replace(' ','_').replace('(','').replace(')','').replace('>','gt').replace('=','eq')}.csv", index=False)
                plot_equity(eq, df, f"BTC-USD {tf_label} — {vname}", RESULTS / f"equity__{tf_label}__{vname.replace(' ','_').replace('(','').replace(')','').replace('>','gt').replace('=','eq')}.png")

    df_out = pd.DataFrame(rows)
    df_out.to_csv(RESULTS / "all_results.csv", index=False)
    print(f"\n✓ Saved full table → results/all_results.csv ({len(df_out)} rows)")

    # Aggregates
    print("\n══════════════ Aggregate by Variant (averaged across timeframes) ══════════════")
    agg = df_out.groupby("variant").agg(
        n=("trades", "count"),
        trades_avg=("trades", "mean"),
        win_rate_avg=("win_rate", "mean"),
        net_pct_avg=("net_profit_pct", "mean"),
        mdd_pct_avg=("max_dd_pct", "mean"),
        cagr_avg=("cagr", "mean"),
        sharpe_avg=("sharpe", "mean"),
        pf_avg=("profit_factor", lambda s: np.mean([x for x in s if np.isfinite(x)])),
    ).round(2).sort_values("net_pct_avg", ascending=False)
    print(agg.to_string())
    agg.to_csv(RESULTS / "by_variant.csv")

    print("\n══════════════ Aggregate by Timeframe × Variant ══════════════")
    pivot_net = df_out.pivot(index="variant", columns="timeframe", values="net_profit_pct").round(2)
    print("Net Profit % matrix:")
    print(pivot_net.to_string())
    pivot_net.to_csv(RESULTS / "pivot_net_pct.csv")

    pivot_trades = df_out.pivot(index="variant", columns="timeframe", values="trades")
    print("\nTrade count matrix:")
    print(pivot_trades.to_string())
    pivot_trades.to_csv(RESULTS / "pivot_trades.csv")

    pivot_wr = df_out.pivot(index="variant", columns="timeframe", values="win_rate").round(1)
    print("\nWin rate % matrix:")
    print(pivot_wr.to_string())
    pivot_wr.to_csv(RESULTS / "pivot_winrate.csv")

    return df_out


if __name__ == "__main__":
    df = main()
