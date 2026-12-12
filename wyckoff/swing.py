# -*- coding: utf-8 -*-
"""波段层：swing 拆分 / 波段对比 / 控盘方 / 回撤比例。
口径：蒸馏报告 3.2 波段对比、3.3 五十回调原则、11.2 波段对比。"""
import numpy as np
import pandas as pd


def find_swings(df, window=5):
    """识别 swing high / swing low（局部极值，左右各 window 根）。
    返回 DataFrame：date/price/kind(high|low)/idx。"""
    d = df.reset_index(drop=True)
    highs, lows = [], []
    w = window
    for i in range(w, len(d) - w):
        if d["high"].iloc[i] == d["high"].iloc[i - w:i + w + 1].max():
            highs.append((i, float(d["high"].iloc[i]), d["date"].iloc[i]))
        if d["low"].iloc[i] == d["low"].iloc[i - w:i + w + 1].min():
            lows.append((i, float(d["low"].iloc[i]), d["date"].iloc[i]))
    pts = []
    for i, px, dt in highs:
        pts.append({"idx": i, "price": px, "date": dt, "kind": "high"})
    for i, px, dt in lows:
        pts.append({"idx": i, "price": px, "date": dt, "kind": "low"})
    pts.sort(key=lambda x: x["idx"])
    # 去重相邻同 kind，保留极值
    cleaned = []
    for p in pts:
        if cleaned and cleaned[-1]["kind"] == p["kind"]:
            if p["kind"] == "high" and p["price"] > cleaned[-1]["price"]:
                cleaned[-1] = p
            elif p["kind"] == "low" and p["price"] < cleaned[-1]["price"]:
                cleaned[-1] = p
        else:
            cleaned.append(p)
    return cleaned


def recent_swings(df, window=5, lookback=120):
    """取近 lookback 日的 swing，用于波段对比。"""
    sub = df.tail(lookback).reset_index(drop=True)
    base = len(df) - len(sub)
    sw = find_swings(sub, window=window)
    for s in sw:
        s["idx"] += base
    return sw


def segment_stats(df, i_start, i_end):
    """统计 df[i_start:i_end+1] 这一段的涨跌幅、天数、量能均值、量比均值。"""
    seg = df.iloc[i_start:i_end + 1]
    if len(seg) < 2:
        return None
    ret = seg["close"].iloc[-1] / seg["close"].iloc[0] - 1
    days = len(seg)
    avg_turnover = float(seg["turnover"].mean())
    avg_vr = float(seg["vr"].mean())
    slope = ret / days  # 日均推进
    return {"ret": float(ret), "days": int(days), "avg_turnover": avg_turnover,
            "avg_vr": avg_vr, "slope": float(slope),
            "start_date": str(seg["date"].iloc[0].date()),
            "end_date": str(seg["date"].iloc[-1].date())}


def analyze_swings(df, window=5):
    """返回最近的启动段（上涨）、回踩段（下跌/回调）、控盘方、回撤比例。"""
    sw = recent_swings(df, window=window, lookback=120)
    n = len(df)
    result = {
        "controller": "无法判定（波段样本不足）",
        "pullback_ratio": None,
        "up": None, "down": None, "up_days": None, "down_days": None,
        "up_vol_score": None, "down_vol_score": None,
    }
    if len(sw) < 2:
        return result

    # 最后一个 swing point
    last = sw[-1]
    # 找到最近的一段上涨（low->high）与随后的回调
    up_seg = down_seg = None

    # 从后往前找：若最后一个是 high，则回调段 = last high -> 今天；启动段 = 前一个 low -> last high
    if last["kind"] == "high":
        prev_lows = [s for s in sw[:-1] if s["kind"] == "low"]
        if prev_lows:
            pl = prev_lows[-1]
            up_seg = segment_stats(df, pl["idx"], last["idx"])
            down_seg = segment_stats(df, last["idx"], n - 1)
    elif last["kind"] == "low":
        # 最后是 low（可能在回调末端），启动段 = 前 high 之前的 low->high，回调 = 前 high -> 此 low
        prev_highs = [s for s in sw[:-1] if s["kind"] == "high"]
        if prev_highs:
            ph = prev_highs[-1]
            prev_lows = [s for s in sw if s["kind"] == "low" and s["idx"] < ph["idx"]]
            if prev_lows:
                pl = prev_lows[-1]
                up_seg = segment_stats(df, pl["idx"], ph["idx"])
            down_seg = segment_stats(df, ph["idx"], last["idx"])

    result["up"] = up_seg
    result["down"] = down_seg
    if up_seg:
        result["up_days"] = up_seg["days"]
        result["up_vol_score"] = round(up_seg["avg_vr"], 2)
    if down_seg:
        result["down_days"] = down_seg["days"]
        result["down_vol_score"] = round(down_seg["avg_vr"], 2)

    # 回撤比例 = 当前回调幅度 / 前一段涨幅（蒸馏 3.3：超过 50% 且放量 = 供应压过需求）
    if up_seg and down_seg and up_seg["ret"] > 0:
        result["pullback_ratio"] = round(abs(down_seg["ret"]) / up_seg["ret"], 3)

    # 控盘方：比较上涨段与下跌段的"力度"（斜率×量）
    if up_seg and down_seg:
        up_power = up_seg["slope"] * up_seg["avg_vr"]
        down_power = abs(down_seg["slope"]) * down_seg["avg_vr"]
        if up_power <= 0:
            result["controller"] = "供应占优"
        elif down_power <= 0:
            result["controller"] = "需求占优"
        else:
            ratio = up_power / down_power
            if ratio > 1.15:
                result["controller"] = "需求占优"
            elif ratio < 0.87:
                result["controller"] = "供应占优"
            else:
                result["controller"] = "供应略占优" if down_seg["avg_vr"] > up_seg["avg_vr"] else "需求略占优"
    return result
