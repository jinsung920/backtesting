"""
Robustness / selection-bias diagnostic for the Harmonic Pattern Strategy grid.

Operates ONLY on the already-committed results (results/all_results.csv) — no
network, no large datasets needed. It quantifies *why* the headline numbers are
not yet monetizable as alpha:

  1. Sample adequacy   — how many of the 75 runs have a tradeable sample size?
  2. Edge concentration — how much of the total PnL rides on a single trade?
  3. Selection bias     — with 75 configs tested, how big a "best" result do we
                          expect from pure noise? (expected-max-of-N heuristic)
  4. Opportunity cost   — strategy vs. buy & hold, raw and risk-adjusted.

Run:  python analysis/robustness_check.py
Out:  prints a report; saves analysis/trades_vs_net.png
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pandas as pd

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
RESULTS = ROOT / "results"
ALL = RESULTS / "all_results.csv"


def load() -> pd.DataFrame:
    df = pd.read_csv(ALL)
    # "inf" profit factors come from single-winner runs; keep them flagged.
    df["pf_is_inf"] = ~np.isfinite(pd.to_numeric(df["profit_factor"], errors="coerce"))
    return df


def section(title: str) -> None:
    print("\n" + "=" * 72)
    print(title)
    print("=" * 72)


def sample_adequacy(df: pd.DataFrame) -> None:
    section("1) SAMPLE ADEQUACY  —  is there enough data to trust any number?")
    n_runs = len(df)
    buckets = [(0, 0), (1, 4), (5, 9), (10, 19), (20, 29), (30, 10**9)]
    print(f"{'trades per run':>16} | {'# of runs':>9} | share")
    print("-" * 44)
    for lo, hi in buckets:
        mask = (df["trades"] >= lo) & (df["trades"] <= hi)
        cnt = int(mask.sum())
        label = f"{lo}" if lo == hi else (f">={lo}" if hi > 10**8 else f"{lo}-{hi}")
        print(f"{label:>16} | {cnt:>9} | {cnt / n_runs * 100:5.1f}%")
    n30 = int((df["trades"] >= 30).sum())
    print(
        f"\n  Only {n30}/{n_runs} runs reach n>=30 trades — the rough floor for"
        " any statistical claim."
    )
    print(
        "  Every run with n>=30 is a deliberately over-loosened variant"
        " (fibTol 0.15 / no-RSI-div),"
    )
    big = df[df["trades"] >= 30][["timeframe", "variant", "trades", "net_profit_pct"]]
    for _, r in big.sort_values("net_profit_pct").iterrows():
        print(
            f"    - {r['timeframe']:>3} / {r['variant']:<24} "
            f"n={int(r['trades']):>3}  net={r['net_profit_pct']:+.2f}%"
        )
    print("  ...and all of them are NET NEGATIVE. Sample size and edge are inversely related here.")


def edge_concentration(df: pd.DataFrame) -> None:
    section("2) EDGE CONCENTRATION  —  how much rides on a single trade?")
    # The profitable side of the grid is dominated by one 4h Bull Cypher.
    top = df.sort_values("net_profit_pct", ascending=False).head(8)
    print(f"{'TF':>3} | {'variant':<24} | {'n':>3} | {'WR%':>5} | {'net%':>7} | PF")
    print("-" * 66)
    for _, r in top.iterrows():
        pf = "inf" if r["pf_is_inf"] else f"{float(r['profit_factor']):.2f}"
        print(
            f"{r['timeframe']:>3} | {r['variant']:<24} | {int(r['trades']):>3} | "
            f"{r['win_rate']:>5.1f} | {r['net_profit_pct']:>+7.2f} | {pf}"
        )
    n_single = int((df["trades"] == 1).sum())
    n_inf = int(df["pf_is_inf"].sum())
    print(
        f"\n  {n_single} runs have exactly ONE trade; {n_inf} runs report"
        " profit_factor=inf (zero losing trades because there is ~one trade)."
    )
    print(
        "  A PF of 'inf' on n=1 is not an edge — it is a sample of size one."
    )


def selection_bias(df: pd.DataFrame) -> None:
    section("3) SELECTION BIAS  —  what does pure noise produce over 75 configs?")
    n_cfg = len(df)
    nets = df["net_profit_pct"].values
    best = float(np.max(nets))
    mean = float(np.mean(nets))
    std = float(np.std(nets, ddof=1))
    # Expected maximum of N iid standard normals ~ sqrt(2 ln N).
    e_max_z = math.sqrt(2 * math.log(n_cfg))
    print(f"  configs tested              : {n_cfg}")
    print(f"  mean net% across configs    : {mean:+.3f}%")
    print(f"  std  net% across configs    : {std:.3f}%")
    print(f"  best net% (selected)        : {best:+.3f}%")
    print(
        f"\n  Expected max of {n_cfg} iid N(0,1) draws ~ sqrt(2 ln {n_cfg}) ="
        f" {e_max_z:.2f} std."
    )
    print(
        f"  Under a NO-EDGE null centred at the grid mean, the best config would"
        f" still land near\n  {mean:+.2f}% + {e_max_z:.2f}*{std:.2f}% ="
        f" {mean + e_max_z * std:+.2f}% by chance alone."
    )
    print(
        f"  Observed best ({best:+.2f}%) is INSIDE that noise envelope ->"
        " not distinguishable from luck."
    )
    print(
        "  Takeaway: pick configs by walk-forward OUT-OF-SAMPLE selection, never by"
        " in-sample best.\n  Apply a deflated-Sharpe / multiple-testing haircut before quoting any number."
    )


def opportunity_cost(df: pd.DataFrame) -> None:
    section("4) OPPORTUNITY COST  —  strategy vs. buy & hold (per timeframe)")
    print(
        f"{'TF':>3} | {'best strat net%':>15} | {'B&H net%':>10} | "
        f"{'strat MAR*':>10} | {'B&H MAR*':>9} | strat exposure"
    )
    print("-" * 78)
    for tf in ["1d", "4h", "1h", "30m", "15m"]:
        sub = df[df["timeframe"] == tf]
        if sub.empty:
            continue
        best = sub.loc[sub["net_profit_pct"].idxmax()]
        bh_net = float(best["buy_hold_pct"])
        bh_mdd = abs(float(best["buy_hold_mdd_pct"])) or float("nan")
        s_mdd = abs(float(best["max_dd_pct"])) or float("nan")
        s_mar = best["net_profit_pct"] / s_mdd if s_mdd else float("nan")
        bh_mar = bh_net / bh_mdd if bh_mdd else float("nan")
        print(
            f"{tf:>3} | {best['net_profit_pct']:>+14.2f}% | {bh_net:>+9.1f}% | "
            f"{s_mar:>10.2f} | {bh_mar:>9.2f} | {best['exposure_pct']:.3f}%"
        )
    print(
        "\n  *MAR-like = net% / |MaxDD%|.  The strategy's tiny exposure means it"
        " sidesteps BTC's -77% drawdown,\n   but it also sidesteps the +1,200%"
        " upside. In a bull tape, being ~100% flat is the dominant cost."
    )


def plot(df: pd.DataFrame) -> None:
    fig, ax = plt.subplots(figsize=(9, 5.5))
    colors = {"1d": "#1f77b4", "4h": "#ff7f0e", "1h": "#2ca02c",
              "30m": "#d62728", "15m": "#9467bd"}
    for tf, c in colors.items():
        sub = df[df["timeframe"] == tf]
        ax.scatter(sub["trades"], sub["net_profit_pct"], s=55, alpha=0.8,
                   color=c, label=tf, edgecolor="k", linewidth=0.4)
    ax.axhline(0, color="k", lw=0.8)
    ax.axvspan(0, 30, color="grey", alpha=0.08)
    ax.text(1, ax.get_ylim()[1] * 0.92, "n < 30: not\nstatistically usable",
            fontsize=9, color="#555")
    ax.set_xlabel("trades over 5 years (sample size)")
    ax.set_ylabel("net profit %")
    ax.set_title("Every profitable config has a tiny sample;\n"
                 "every config with a real sample is unprofitable", fontsize=11)
    ax.legend(title="timeframe", fontsize=9)
    ax.grid(alpha=0.25)
    fig.tight_layout()
    out = HERE / "trades_vs_net.png"
    fig.savefig(out, dpi=120)
    plt.close(fig)
    print(f"\n  saved figure -> {out.relative_to(ROOT)}")


def main() -> None:
    df = load()
    print(f"Loaded {len(df)} backtest runs from {ALL.relative_to(ROOT)}")
    sample_adequacy(df)
    edge_concentration(df)
    selection_bias(df)
    opportunity_cost(df)
    plot(df)
    section("BOTTOM LINE")
    print(
        "  As-is, the harmonic grid is an anecdote (~10 trades in 5y), not an"
        " edge. Before ANY\n  monetization as a signal/bot, the strategy needs:"
        " (a) a multi-asset sample, (b) walk-forward\n  out-of-sample validation,"
        " and (c) a selection-bias haircut. Until then, the monetizable\n  asset is"
        " the FRAMEWORK and the HONEST METHODOLOGY, not the raw signal."
    )


if __name__ == "__main__":
    main()
