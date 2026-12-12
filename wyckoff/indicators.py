# -*- coding: utf-8 -*-
"""指标层：均线/ATR/CLV/量比/价差/区间位置/斜率。口径见蒸馏报告 11.2 节。"""
import numpy as np
import pandas as pd


def _lin_slope(s, window=20):
    """序列 s 在 window 内的线性回归斜率（元/日）。"""
    def _f(x):
        x = pd.Series(x).dropna()
        if len(x) < max(5, window // 2):
            return np.nan
        t = np.arange(len(x))
        return float(np.polyfit(t, x.values, 1)[0])
    return s.rolling(window, min_periods=max(5, window // 2)).apply(_f, raw=False)


def add_indicators(df):
    df = df.copy()
    prev_close = df["close"].shift(1)
    if "pct" not in df.columns:
        df["pct"] = df["close"].pct_change() * 100
    if "amplitude" not in df.columns:
        df["amplitude"] = (df["high"] - df["low"]) / prev_close * 100
    df["ret"] = df["close"].pct_change()
    df["ma20"] = df["close"].rolling(20).mean()
    df["ma60"] = df["close"].rolling(60).mean()
    df["ma120"] = df["close"].rolling(120).mean()
    df["ma120_slope"] = _lin_slope(df["ma120"], 20)
    df["ma60_slope"] = _lin_slope(df["ma60"], 20)

    # ATR（14日）与 ATR%
    prev_close = df["close"].shift(1)
    tr = pd.concat([
        df["high"] - df["low"],
        (df["high"] - prev_close).abs(),
        (df["low"] - prev_close).abs(),
    ], axis=1).max(axis=1)
    df["atr"] = tr.rolling(14).mean()
    df["atr_pct"] = df["atr"] / df["close"] * 100

    # 价差 spread（蒸馏 11.2）
    df["spread"] = (df["high"] - df["low"]) / prev_close
    df["spread_ma20"] = df["spread"].rolling(20).mean()

    # 量比 vr = 换手率 / MA(换手率,20)
    df["vr"] = df["turnover"] / df["turnover"].rolling(20).mean()

    # 收盘位置 CLV（长下影的量化版）
    hl = (df["high"] - df["low"]).replace(0, np.nan)
    df["clv"] = (df["close"] - df["low"]) / hl

    return df


def range_stats(df, n):
    """近 n 日区间：上沿/下沿/位置 pos（0~1）/振幅%。
    上沿用最高值，下沿用 low 的 10% 分位（过滤短期恐慌 spike，蒸馏 11.2：分位数比极值稳）。"""
    sub = df.tail(n)
    hi = float(sub["high"].max())
    lo = float(sub["low"].quantile(0.10))
    last = float(df["close"].iloc[-1])
    rng = hi - lo
    pos = (last - lo) / rng if rng > 0 else np.nan
    amp = (hi - lo) / lo * 100 if lo > 0 else 0
    return {"hi": hi, "lo": lo, "pos": float(pos), "amp": float(amp), "n": n}


def side_label(pos):
    """区间位置 → 左/中/右手边 + 上中下三分之一。
    蒸馏 11.2：pos>0.75 视为右手边（做多场景）。"""
    if pos is None or np.isnan(pos):
        return {"side": "未知", "third": "未知"}
    if pos < 0.25:
        side = "左手边"
    elif pos < 0.75:
        side = "中部"
    else:
        side = "右手边"
    if pos < 0.333:
        third = "下三分之一"
    elif pos < 0.667:
        third = "中部"
    else:
        third = "上三分之一"
    return {"side": side, "third": third, "pos": pos}
