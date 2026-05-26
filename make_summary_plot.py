"""Generate one overview plot summarizing all variants across timeframes."""
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

df = pd.read_csv("results/all_results.csv")
pivot = df.pivot(index="variant", columns="timeframe", values="net_profit_pct")
order = ["15m","30m","1h","4h","1d"]
pivot = pivot[order]

# Sort variants by total net %
totals = pivot.sum(axis=1).sort_values()
pivot = pivot.loc[totals.index]

fig, ax = plt.subplots(figsize=(11, 7))
vmax = max(abs(pivot.min().min()), abs(pivot.max().max()))
im = ax.imshow(pivot.values, cmap="RdYlGn", vmin=-vmax, vmax=vmax, aspect="auto")
ax.set_xticks(range(len(pivot.columns)))
ax.set_xticklabels(pivot.columns)
ax.set_yticks(range(len(pivot.index)))
ax.set_yticklabels(pivot.index, fontsize=9)
ax.set_title("Harmonic Pattern Strategy v6 — Net Profit %\n5Y BTC-USD across timeframes & variants", fontsize=11)
for i in range(pivot.shape[0]):
    for j in range(pivot.shape[1]):
        v = pivot.values[i, j]
        ax.text(j, i, f"{v:+.2f}", ha="center", va="center", fontsize=8,
                color="black" if abs(v) < vmax * 0.6 else "white")
fig.colorbar(im, ax=ax, label="Net Profit %")
plt.tight_layout()
plt.savefig("results/heatmap_net_pct.png", dpi=110)
print("✓ saved results/heatmap_net_pct.png")

# Trade count heatmap
pivot_t = df.pivot(index="variant", columns="timeframe", values="trades")[order]
pivot_t = pivot_t.loc[totals.index]
fig, ax = plt.subplots(figsize=(11, 7))
im = ax.imshow(pivot_t.values, cmap="viridis", aspect="auto")
ax.set_xticks(range(len(pivot_t.columns)))
ax.set_xticklabels(pivot_t.columns)
ax.set_yticks(range(len(pivot_t.index)))
ax.set_yticklabels(pivot_t.index, fontsize=9)
ax.set_title("Harmonic Pattern Strategy v6 — Trade Count\n5Y BTC-USD across timeframes & variants", fontsize=11)
for i in range(pivot_t.shape[0]):
    for j in range(pivot_t.shape[1]):
        v = pivot_t.values[i, j]
        ax.text(j, i, f"{int(v)}", ha="center", va="center", fontsize=8,
                color="white" if v < pivot_t.values.max() * 0.6 else "black")
fig.colorbar(im, ax=ax, label="# of trades")
plt.tight_layout()
plt.savefig("results/heatmap_trades.png", dpi=110)
print("✓ saved results/heatmap_trades.png")
