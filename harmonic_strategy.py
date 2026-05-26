"""
Harmonic Pattern Strategy v6 (EVI Confluence) — Python port of the Pine Script v6 strategy.

Faithful re-implementation of the logic in the original TradingView indicator:
  - ZigZag pivot detection (depth-based)
  - 7 harmonic patterns (Gartley, Bat, Butterfly, Crab, Deep Crab, Cypher, Shark)
  - RSI divergence filter (optional)
  - HTF EMA trend filter (optional)
  - ICT Volume Imbalance, EVI, E-VOFI confluence scoring (0..6)
  - XD-buffer or ATR-based stop, AD-retracement TP1/TP2 with partial close
  - Risk-based sizing with score multiplier
  - Entry at next bar open after ZigZag confirms D pivot (no look-ahead)
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Optional

import numpy as np
import pandas as pd


# ─────────────────────────── Pattern definitions ───────────────────────────

@dataclass
class Ratios:
    name: str
    ab_min: float
    ab_max: float
    bc_min: float
    bc_max: float
    cd_min: float
    cd_max: float
    ad_min: float
    ad_max: float
    is_cypher: bool = False


def default_pattern_set(
    gartley=True, bat=True, butterfly=True, crab=True,
    deep_crab=True, cypher=True, shark=False,
) -> list[Ratios]:
    pats: list[Ratios] = []
    if gartley:    pats.append(Ratios("Gartley",   0.618, 0.618, 0.382, 0.886, 1.272, 1.618, 0.786, 0.786))
    if bat:        pats.append(Ratios("Bat",       0.382, 0.500, 0.382, 0.886, 1.618, 2.618, 0.886, 0.886))
    if butterfly:  pats.append(Ratios("Butterfly", 0.786, 0.786, 0.382, 0.886, 1.618, 2.618, 1.272, 1.618))
    if crab:       pats.append(Ratios("Crab",      0.382, 0.618, 0.382, 0.886, 2.236, 3.618, 1.618, 1.618))
    if deep_crab:  pats.append(Ratios("Deep Crab", 0.886, 0.886, 0.382, 0.886, 2.000, 3.618, 1.618, 1.618))
    if cypher:     pats.append(Ratios("Cypher",    0.382, 0.618, 1.130, 1.414, 0.786, 0.786, 0.500, 1.000, is_cypher=True))
    if shark:      pats.append(Ratios("Shark",     1.130, 1.618, 1.130, 1.618, 0.886, 1.130, 0.886, 1.130))
    return pats


# ─────────────────────────── Strategy parameters ───────────────────────────

@dataclass
class StrategyParams:
    # General
    zigzag_depth: int = 8
    fib_tol: float = 0.05
    min_bars_between: int = 5
    min_total_bars: int = 20

    # Patterns
    patterns: list[Ratios] = field(default_factory=default_pattern_set)

    # Direction
    trade_bull: bool = True
    trade_bear: bool = True

    # Filters
    use_rsi_div: bool = True
    rsi_len: int = 14
    rsi_div_bars: int = 5

    use_htf: bool = False
    htf_ema_len: int = 50  # applied to base-tf close as a proxy

    # EVI confluence
    use_vi_filter: bool = True
    vi_lookback: int = 5
    use_evi: bool = True
    evi_period: int = 200
    evi_mult_hi: float = 1.5
    evi_mult_ext: float = 2.0
    use_vofi: bool = True
    vofi_len: int = 14
    min_score: int = 3
    use_score_size: bool = True

    # Risk
    sl_mode: str = "XD ratio"  # or "ATR"
    sl_buffer: float = 0.30
    atr_len: int = 14
    atr_mult: float = 1.5
    tp1_ratio: float = 0.382
    tp2_ratio: float = 0.618
    tp1_pct: float = 50.0
    use_be: bool = False

    # Sizing
    risk_pct: float = 1.0
    use_risk_sizing: bool = True
    initial_capital: float = 10_000.0

    # Costs
    commission_pct: float = 0.05  # per side, percent
    slippage_pct: float = 0.02    # rough approximation


# ─────────────────────────── Indicators ───────────────────────────

def ema(series: pd.Series, length: int) -> pd.Series:
    return series.ewm(span=length, adjust=False).mean()


def rsi(close: pd.Series, length: int = 14) -> pd.Series:
    delta = close.diff()
    up = delta.clip(lower=0)
    dn = -delta.clip(upper=0)
    # Pine uses Wilder's RMA
    roll_up = up.ewm(alpha=1.0 / length, adjust=False).mean()
    roll_dn = dn.ewm(alpha=1.0 / length, adjust=False).mean()
    rs = roll_up / roll_dn.replace(0, np.nan)
    out = 100 - (100 / (1 + rs))
    return out.fillna(50.0)


def atr(df: pd.DataFrame, length: int = 14) -> pd.Series:
    h, l, c = df["High"], df["Low"], df["Close"]
    prev_c = c.shift(1)
    tr = pd.concat([(h - l).abs(), (h - prev_c).abs(), (l - prev_c).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1.0 / length, adjust=False).mean()


def pivot_high(high: pd.Series, left: int, right: int) -> pd.Series:
    """ta.pivothigh equivalent. Returns the pivot value at bar index = pivot_bar + right."""
    out = pd.Series(np.nan, index=high.index)
    h = high.values
    n = len(h)
    for i in range(left, n - right):
        seg = h[i - left:i + right + 1]
        center = h[i]
        if center == seg.max() and np.sum(seg == center) == 1:
            # Pine confirms at i + right
            out.iloc[i + right] = center
    return out


def pivot_low(low: pd.Series, left: int, right: int) -> pd.Series:
    out = pd.Series(np.nan, index=low.index)
    l = low.values
    n = len(l)
    for i in range(left, n - right):
        seg = l[i - left:i + right + 1]
        center = l[i]
        if center == seg.min() and np.sum(seg == center) == 1:
            out.iloc[i + right] = center
    return out


# ─────────────────────────── Helpers ───────────────────────────

def _score(val: float, lo: float, hi: float, tol: float) -> tuple[float, bool]:
    if val < lo:
        d = (lo - val) / lo if lo != 0 else 0.0
        return (d, True) if d <= tol else (0.0, False)
    if val > hi:
        d = (val - hi) / hi if hi != 0 else 0.0
        return (d, True) if d <= tol else (0.0, False)
    return 0.0, True


def _match_pattern(r: Ratios, ab_xa: float, bc_ab: float, cd_x: float, ad_xa: float, tol: float):
    s1, ok1 = _score(ab_xa, r.ab_min, r.ab_max, tol)
    s2, ok2 = _score(bc_ab, r.bc_min, r.bc_max, tol)
    s3, ok3 = _score(cd_x,  r.cd_min, r.cd_max, tol)
    s4, ok4 = _score(ad_xa, r.ad_min, r.ad_max, tol)
    valid = ok1 and ok2 and ok3 and ok4
    return valid, (s1 + s2 + s3 + s4 if valid else 999.0)


def find_best_pattern(patterns, xP, aP, bP, cP, dP, tol):
    xa = abs(aP - xP); ab = abs(bP - aP); bc = abs(cP - bP); cd = abs(dP - cP)
    ad = abs(dP - aP); xc = abs(cP - xP)
    ab_xa = ab / xa if xa else 0.0
    bc_ab = bc / ab if ab else 0.0
    cd_bc = cd / bc if bc else 0.0
    cd_xc = cd / xc if xc else 0.0
    ad_xa = ad / xa if xa else 0.0
    best = None
    best_score = 999.0
    for r in patterns:
        cd_x = cd_xc if r.is_cypher else cd_bc
        valid, total = _match_pattern(r, ab_xa, bc_ab, cd_x, ad_xa, tol)
        if valid and total < best_score:
            best_score = total
            best = r.name
    return best


# ─────────────────────────── Backtest engine ───────────────────────────

@dataclass
class Trade:
    entry_bar: int
    exit_bar: int
    entry_time: pd.Timestamp
    exit_time: pd.Timestamp
    side: str            # "long" / "short"
    pattern: str
    score: int
    size_mult: float
    qty: float
    entry: float
    sl: float
    tp1: float
    tp2: float
    exit_price: float
    exit_reason: str     # "TP1+TP2", "TP1+SL", "SL", "TP2", "EOD"
    pnl: float
    pnl_pct: float


def run_backtest(df: pd.DataFrame, p: StrategyParams) -> tuple[list[Trade], pd.Series, dict]:
    """Run the harmonic strategy on OHLCV dataframe (index: DatetimeIndex)."""
    if df.empty:
        return [], pd.Series(dtype=float), {}

    df = df.copy()
    df["RSI"]  = rsi(df["Close"], p.rsi_len)
    df["ATR"]  = atr(df, p.atr_len)
    df["EMA"]  = ema(df["Close"], p.htf_ema_len)

    # EVI: vol mean/std
    df["VolMA"]  = df["Volume"].rolling(p.evi_period, min_periods=max(20, p.evi_period // 4)).mean()
    df["VolStd"] = df["Volume"].rolling(p.evi_period, min_periods=max(20, p.evi_period // 4)).std()
    df["EVI_Hi"]  = df["VolMA"] + df["VolStd"] * p.evi_mult_hi
    df["EVI_Ext"] = df["VolMA"] + df["VolStd"] * p.evi_mult_ext

    # E-VOFI
    bull_vol = df["Volume"].where(df["Close"] > df["Open"], 0.0)
    bear_vol = df["Volume"].where(df["Close"] < df["Open"], 0.0)
    df["BullVolMA"] = bull_vol.rolling(p.vofi_len, min_periods=p.vofi_len // 2).mean()
    df["BearVolMA"] = bear_vol.rolling(p.vofi_len, min_periods=p.vofi_len // 2).mean()
    df["VofiRaw"]    = df["BullVolMA"] - df["BearVolMA"]
    df["VofiSmooth"] = df["VofiRaw"].rolling(p.vofi_len, min_periods=p.vofi_len // 2).mean()

    # Volume Imbalance bars
    df["VI_Bull"] = df["Open"] > df["Close"].shift(1)
    df["VI_Bear"] = df["Open"] < df["Close"].shift(1)

    # Pivots
    df["PivotHi"] = pivot_high(df["High"], p.zigzag_depth, p.zigzag_depth)
    df["PivotLo"] = pivot_low(df["Low"], p.zigzag_depth, p.zigzag_depth)

    n = len(df)
    bars = np.arange(n)
    closes = df["Close"].values; opens = df["Open"].values
    highs = df["High"].values; lows = df["Low"].values
    rsi_v = df["RSI"].values; atr_v = df["ATR"].values
    ema_v = df["EMA"].values
    vol_v = df["Volume"].values
    evi_hi = df["EVI_Hi"].values; evi_ext = df["EVI_Ext"].values
    vofi_raw = df["VofiRaw"].values; vofi_sm = df["VofiSmooth"].values
    vi_bull = df["VI_Bull"].values; vi_bear = df["VI_Bear"].values

    pivot_hi_v = df["PivotHi"].values
    pivot_lo_v = df["PivotLo"].values

    # Running swing list (ZigZag) — Pine semantics: replace last swing if same side and new extreme
    sw_prices: list[float] = []
    sw_bars:   list[int]   = []
    sw_is_hi:  list[bool]  = []

    # State
    equity = p.initial_capital
    equity_curve = pd.Series(equity, index=df.index, dtype=float)
    trades: list[Trade] = []

    open_pos = None  # dict with side, qty_initial, qty_remaining, entry_bar, entry_price, sl, tp1, tp2, pattern, score, size_mult, tp1_hit
    last_d_bar = -10**9
    pending = None   # pending entry: {dp, ap, xp, bull, name, bar (signal bar = D pivot bar + depth), score}

    for i in range(n):
        # ── 1) update ZigZag pivots when confirmed at bar i
        new_swing = False
        ph = pivot_hi_v[i]
        pl = pivot_lo_v[i]

        if not math.isnan(ph):
            pivot_bar = i - p.zigzag_depth
            price = ph
            if sw_is_hi and sw_is_hi[-1]:
                if price > sw_prices[-1]:
                    sw_prices[-1] = price
                    sw_bars[-1] = pivot_bar
            else:
                sw_prices.append(price); sw_bars.append(pivot_bar); sw_is_hi.append(True)
                new_swing = True
            if len(sw_bars) > 80:
                sw_prices.pop(0); sw_bars.pop(0); sw_is_hi.pop(0)

        if not math.isnan(pl):
            pivot_bar = i - p.zigzag_depth
            price = pl
            if sw_is_hi and not sw_is_hi[-1]:
                if price < sw_prices[-1]:
                    sw_prices[-1] = price
                    sw_bars[-1] = pivot_bar
            else:
                sw_prices.append(price); sw_bars.append(pivot_bar); sw_is_hi.append(False)
                new_swing = True
            if len(sw_bars) > 80:
                sw_prices.pop(0); sw_bars.pop(0); sw_is_hi.pop(0)

        # ── 2) pattern detection on new swing
        if new_swing and len(sw_bars) >= 5 and open_pos is None and pending is None:
            xB, aB, bB, cB, dB = sw_bars[-5:]
            xP, aP, bP, cP, dP = sw_prices[-5:]
            size_ok = (
                (aB - xB) >= p.min_bars_between and
                (bB - aB) >= p.min_bars_between and
                (cB - bB) >= p.min_bars_between and
                (dB - cB) >= p.min_bars_between and
                (dB - xB) >= p.min_total_bars
            )
            if size_ok and dB != last_d_bar:
                is_bull_cand = xP < aP and bP < aP and cP > bP and dP < cP and bP > xP
                is_bear_cand = xP > aP and bP > aP and cP < bP and dP > cP and bP < xP
                is_bull_shark = xP < aP and bP > aP and cP < bP and dP < cP
                is_bear_shark = xP > aP and bP < aP and cP > bP and dP > cP

                def conf_score(is_bull: bool, d_bar: int) -> tuple[int, bool]:
                    # ICT VI: look around D for opposite-side imbalance
                    vi = 0
                    if p.use_vi_filter:
                        want_bull_vi = not is_bull
                        lo = max(0, d_bar - p.vi_lookback)
                        hi = min(n - 1, d_bar + p.vi_lookback)
                        rng = slice(lo, hi + 1)
                        if want_bull_vi:
                            if np.any(vi_bull[rng]):
                                vi = 2
                        else:
                            if np.any(vi_bear[rng]):
                                vi = 2
                    # EVI volume strength at D
                    ev = 0
                    if p.use_evi and 0 <= d_bar < n and not math.isnan(evi_hi[d_bar]):
                        v = vol_v[d_bar]
                        if v > evi_ext[d_bar]:   ev = 2
                        elif v > evi_hi[d_bar]:  ev = 1
                    vo = 0
                    if p.use_vofi and 0 <= d_bar < n and not math.isnan(vofi_sm[d_bar]):
                        raw = vofi_raw[d_bar]; sm = vofi_sm[d_bar]
                        if is_bull and raw > 0:
                            vo = 2 if raw > sm else 1
                        elif (not is_bull) and raw < 0:
                            vo = 2 if raw < sm else 1
                    total = vi + ev + vo
                    return total, (vi > 0)

                def pass_div(is_bull: bool, d_bar: int) -> bool:
                    if not p.use_rsi_div:
                        return True
                    j = d_bar
                    k = d_bar - p.rsi_div_bars
                    if k < 0 or j < 0 or j >= n: return False
                    if is_bull:
                        return lows[j] < lows[k] and rsi_v[j] > rsi_v[k]
                    else:
                        return highs[j] > highs[k] and rsi_v[j] < rsi_v[k]

                def pass_htf(is_bull: bool) -> bool:
                    if not p.use_htf:
                        return True
                    if math.isnan(ema_v[i]): return False
                    return (closes[i] > ema_v[i]) if is_bull else (closes[i] < ema_v[i])

                if (is_bull_cand or is_bull_shark) and p.trade_bull:
                    name = find_best_pattern(p.patterns, xP, aP, bP, cP, dP, p.fib_tol)
                    if name is not None:
                        sc, has_vi = conf_score(True, dB)
                        if pass_div(True, dB) and pass_htf(True):
                            ok_conf = (not (p.use_vi_filter and not has_vi)) and sc >= p.min_score
                            if ok_conf:
                                last_d_bar = dB
                                pending = dict(dp=dP, ap=aP, xp=xP, bull=True, name=f"Bull {name}", bar=i, score=sc)
                if pending is None and (is_bear_cand or is_bear_shark) and p.trade_bear:
                    name = find_best_pattern(p.patterns, xP, aP, bP, cP, dP, p.fib_tol)
                    if name is not None:
                        sc, has_vi = conf_score(False, dB)
                        if pass_div(False, dB) and pass_htf(False):
                            ok_conf = (not (p.use_vi_filter and not has_vi)) and sc >= p.min_score
                            if ok_conf:
                                last_d_bar = dB
                                pending = dict(dp=dP, ap=aP, xp=xP, bull=False, name=f"Bear {name}", bar=i, score=sc)

        # ── 3) entry on next bar after pending signal
        if pending is not None and i == pending["bar"] + 1 and open_pos is None:
            xd = abs(pending["dp"] - pending["xp"])
            ad = abs(pending["dp"] - pending["ap"])
            if p.sl_mode == "ATR" and not math.isnan(atr_v[i]):
                sl = pending["dp"] - atr_v[i] * p.atr_mult if pending["bull"] else pending["dp"] + atr_v[i] * p.atr_mult
            else:
                sl = pending["dp"] - xd * p.sl_buffer if pending["bull"] else pending["dp"] + xd * p.sl_buffer

            tp1 = pending["dp"] + ad * p.tp1_ratio if pending["bull"] else pending["dp"] - ad * p.tp1_ratio
            tp2 = pending["dp"] + ad * p.tp2_ratio if pending["bull"] else pending["dp"] - ad * p.tp2_ratio

            entry = opens[i]
            # apply slippage at entry
            slip = entry * (p.slippage_pct / 100.0)
            entry = entry + slip if pending["bull"] else entry - slip

            risk_per_unit = abs(entry - sl)
            if risk_per_unit <= 0:
                pending = None
                equity_curve.iloc[i] = equity
                continue

            # size multiplier from score
            if not p.use_score_size:
                size_mult = 1.0
            else:
                size_mult = 1.0 if pending["score"] >= 6 else 0.8 if pending["score"] == 5 else 0.6 if pending["score"] == 4 else 0.4

            if p.use_risk_sizing:
                qty = equity * (p.risk_pct / 100.0) / risk_per_unit * size_mult
            else:
                qty = equity * 0.10 / entry * size_mult

            # Cap at margin-free notional ~ 5x equity (sane cap)
            max_qty = (equity * 5.0) / max(entry, 1e-9)
            qty = min(qty, max_qty)

            # commission on entry
            equity -= entry * qty * (p.commission_pct / 100.0)

            open_pos = dict(
                side="long" if pending["bull"] else "short",
                qty=qty, qty_initial=qty,
                entry_bar=i, entry_price=entry,
                sl=sl, tp1=tp1, tp2=tp2,
                pattern=pending["name"], score=pending["score"], size_mult=size_mult,
                tp1_hit=False,
                tp1_pnl=0.0, time_in=df.index[i],
            )
            pending = None

        # ── 4) manage open position intrabar
        if open_pos is not None and i > open_pos["entry_bar"]:
            h, l = highs[i], lows[i]
            side = open_pos["side"]
            sl, tp1, tp2 = open_pos["sl"], open_pos["tp1"], open_pos["tp2"]

            exit_reason = None
            exit_price = None

            if side == "long":
                # Conservative ordering: if SL and TP both in range, assume SL hit first
                if l <= sl:
                    exit_price = sl; exit_reason = "SL"
                elif not open_pos["tp1_hit"] and h >= tp1:
                    # partial close at tp1
                    part = open_pos["qty_initial"] * (p.tp1_pct / 100.0)
                    open_pos["qty"] -= part
                    pnl_part = (tp1 - open_pos["entry_price"]) * part - tp1 * part * (p.commission_pct / 100.0)
                    open_pos["tp1_pnl"] += pnl_part
                    equity += pnl_part
                    open_pos["tp1_hit"] = True
                    # Now check tp2 in same bar (rare)
                    if h >= tp2 and open_pos["qty"] > 0:
                        exit_price = tp2; exit_reason = "TP1+TP2"
                elif open_pos["tp1_hit"] and h >= tp2:
                    exit_price = tp2; exit_reason = "TP2"
                elif open_pos["tp1_hit"] and l <= sl:
                    exit_price = sl; exit_reason = "TP1+SL"
            else:  # short
                if h >= sl:
                    exit_price = sl; exit_reason = "SL"
                elif not open_pos["tp1_hit"] and l <= tp1:
                    part = open_pos["qty_initial"] * (p.tp1_pct / 100.0)
                    open_pos["qty"] -= part
                    pnl_part = (open_pos["entry_price"] - tp1) * part - tp1 * part * (p.commission_pct / 100.0)
                    open_pos["tp1_pnl"] += pnl_part
                    equity += pnl_part
                    open_pos["tp1_hit"] = True
                    if l <= tp2 and open_pos["qty"] > 0:
                        exit_price = tp2; exit_reason = "TP1+TP2"
                elif open_pos["tp1_hit"] and l <= tp2:
                    exit_price = tp2; exit_reason = "TP2"
                elif open_pos["tp1_hit"] and h >= sl:
                    exit_price = sl; exit_reason = "TP1+SL"

            if exit_reason:
                qty = open_pos["qty"]
                # apply slippage on exit
                slip = exit_price * (p.slippage_pct / 100.0)
                if side == "long":
                    fill = exit_price - slip
                    pnl = (fill - open_pos["entry_price"]) * qty - fill * qty * (p.commission_pct / 100.0)
                else:
                    fill = exit_price + slip
                    pnl = (open_pos["entry_price"] - fill) * qty - fill * qty * (p.commission_pct / 100.0)

                total_pnl = open_pos.get("tp1_pnl", 0.0) + pnl
                equity += pnl
                pnl_pct = total_pnl / p.initial_capital * 100.0
                trades.append(Trade(
                    entry_bar=open_pos["entry_bar"], exit_bar=i,
                    entry_time=open_pos["time_in"], exit_time=df.index[i],
                    side=side, pattern=open_pos["pattern"],
                    score=open_pos["score"], size_mult=open_pos["size_mult"],
                    qty=open_pos["qty_initial"],
                    entry=open_pos["entry_price"], sl=open_pos["sl"],
                    tp1=open_pos["tp1"], tp2=open_pos["tp2"],
                    exit_price=fill, exit_reason=exit_reason,
                    pnl=total_pnl, pnl_pct=pnl_pct,
                ))
                open_pos = None

        # ── 5) mark-to-market equity for the curve
        mtm_equity = equity
        if open_pos is not None:
            side = open_pos["side"]
            mp = closes[i]
            if side == "long":
                mtm_equity += (mp - open_pos["entry_price"]) * open_pos["qty"] + open_pos.get("tp1_pnl", 0.0)
            else:
                mtm_equity += (open_pos["entry_price"] - mp) * open_pos["qty"] + open_pos.get("tp1_pnl", 0.0)
        equity_curve.iloc[i] = mtm_equity

    # Close any open at end at last close
    if open_pos is not None:
        side = open_pos["side"]
        fill = closes[-1]
        qty = open_pos["qty"]
        if side == "long":
            pnl = (fill - open_pos["entry_price"]) * qty - fill * qty * (p.commission_pct / 100.0)
        else:
            pnl = (open_pos["entry_price"] - fill) * qty - fill * qty * (p.commission_pct / 100.0)
        total_pnl = open_pos.get("tp1_pnl", 0.0) + pnl
        equity += pnl
        equity_curve.iloc[-1] = equity
        trades.append(Trade(
            entry_bar=open_pos["entry_bar"], exit_bar=n - 1,
            entry_time=open_pos["time_in"], exit_time=df.index[-1],
            side=side, pattern=open_pos["pattern"],
            score=open_pos["score"], size_mult=open_pos["size_mult"],
            qty=open_pos["qty_initial"],
            entry=open_pos["entry_price"], sl=open_pos["sl"],
            tp1=open_pos["tp1"], tp2=open_pos["tp2"],
            exit_price=fill, exit_reason="EOD",
            pnl=total_pnl, pnl_pct=total_pnl / p.initial_capital * 100.0,
        ))

    # Stats
    stats = compute_stats(trades, equity_curve, p.initial_capital, df)
    return trades, equity_curve, stats


def compute_stats(trades: list[Trade], equity_curve: pd.Series, init_cap: float, df: pd.DataFrame) -> dict:
    n = len(trades)
    if n == 0:
        return dict(trades=0, win_rate=0.0, profit_factor=0.0, net_profit=0.0,
                    net_profit_pct=0.0, max_dd=0.0, max_dd_pct=0.0, avg_rr=0.0,
                    sharpe=0.0, cagr=0.0, exposure_pct=0.0,
                    long_trades=0, short_trades=0, avg_win=0.0, avg_loss=0.0)
    pnls = np.array([t.pnl for t in trades])
    wins = pnls[pnls > 0]
    losses = pnls[pnls < 0]
    gross_p = wins.sum() if wins.size else 0.0
    gross_l = -losses.sum() if losses.size else 0.0
    pf = gross_p / gross_l if gross_l > 0 else (math.inf if gross_p > 0 else 0.0)
    avg_w = wins.mean() if wins.size else 0.0
    avg_l = abs(losses.mean()) if losses.size else 0.0
    rr = avg_w / avg_l if avg_l > 0 else 0.0

    final_eq = equity_curve.iloc[-1]
    net_p = final_eq - init_cap
    net_p_pct = net_p / init_cap * 100.0

    running_max = equity_curve.cummax()
    dd = (equity_curve - running_max)
    dd_pct = dd / running_max * 100.0
    max_dd = float(dd.min())
    max_dd_pct = float(dd_pct.min())

    # Returns / sharpe (daily-style)
    rets = equity_curve.pct_change().fillna(0)
    if rets.std() > 0:
        # assume ~252 bars per year if daily; for intraday, this is a rough proxy
        infer_per_year = _infer_periods_per_year(equity_curve.index)
        sharpe = (rets.mean() / rets.std()) * math.sqrt(infer_per_year)
    else:
        sharpe = 0.0

    # CAGR
    days = (equity_curve.index[-1] - equity_curve.index[0]).days
    years = days / 365.25 if days > 0 else 1
    cagr = (final_eq / init_cap) ** (1 / years) - 1 if final_eq > 0 and years > 0 else -1.0

    # Exposure
    in_trade_bars = sum(t.exit_bar - t.entry_bar for t in trades)
    exposure = in_trade_bars / max(len(df), 1) * 100.0

    return dict(
        trades=n,
        long_trades=sum(1 for t in trades if t.side == "long"),
        short_trades=sum(1 for t in trades if t.side == "short"),
        win_rate=float((pnls > 0).sum() / n * 100),
        profit_factor=pf,
        avg_rr=rr,
        avg_win=float(avg_w),
        avg_loss=float(avg_l),
        net_profit=float(net_p),
        net_profit_pct=float(net_p_pct),
        max_dd=max_dd,
        max_dd_pct=max_dd_pct,
        sharpe=float(sharpe),
        cagr=float(cagr * 100),
        exposure_pct=float(exposure),
    )


def _infer_periods_per_year(idx: pd.DatetimeIndex) -> int:
    if len(idx) < 3:
        return 252
    diffs = np.diff(idx.values).astype("timedelta64[s]").astype(float)
    med = np.median(diffs)
    if med <= 0: return 252
    seconds_per_year = 365.25 * 24 * 3600
    return int(round(seconds_per_year / med))
