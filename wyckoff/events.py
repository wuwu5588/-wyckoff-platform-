# -*- coding: utf-8 -*-
"""事件层：标注威科夫事件字典中的高价值事件 + 跟随确认。
口径：蒸馏报告 08 事件字典 / 09 元规则 / 11.3 标注骨架。
注意：区间高低点一律 shift(1)，避免未来函数。"""
import numpy as np
import pandas as pd

EVENT_LABELS = {
    "spring": "弹簧效应", "sos": "强势出现", "sow": "熊市初现",
    "ut": "上冲回落", "joc": "跳离区间", "sc": "恐慌抛售",
    "bc": "抢购高潮", "sot": "停止行为", "dry": "供应枯竭",
}

# 默认阈值（可调，对应"参数"tab）。口径见蒸馏报告 11.3 标注骨架。
DEFAULT_PARAMS = {
    "vr_hi": 1.8,       # 放量（蒸馏：>1.8 视为放量）
    "vr_lo": 0.7,       # 缩量（蒸馏：<0.7 视为缩量）
    "clv_strong": 0.6,  # 强收盘
    "clv_weak": 0.35,   # 弱收盘
    "event_n": 30,      # 事件窗口（蒸馏 11.3：20~40，骨架默认 30）
    "confirm_window": 3,
    "confirm_vr": 1.2,  # 跟随确认放量阈值（蒸馏：clv>0.6 且 vr>1.2）
    "confirm_clv": 0.6,
}


def detect_events(df, n=60, params=None):
    """返回事件列表 [{date,type,label,price,confirmed,note}]，按日期降序。"""
    p = dict(DEFAULT_PARAMS); params and p.update(params)
    d = df.copy().reset_index(drop=True)
    lo = d["low"].rolling(n, min_periods=5).min().shift(1)
    hi = d["high"].rolling(n, min_periods=5).max().shift(1)

    conds = {}
    # 蒸馏 11.3 标注骨架：spring 要求 clv>0.6，sos 要求 vr>1.8 且 clv>0.7
    conds["spring"] = (d["low"] < lo) & (d["close"] > lo) & (d["clv"] > 0.6)
    conds["sos"] = (d["close"] > hi) & (d["vr"] > p["vr_hi"]) & (d["clv"] > 0.7)
    conds["sow"] = (d["close"] < lo) & (d["vr"] > p["vr_hi"]) & (d["clv"] < p["clv_weak"])
    conds["ut"] = (d["high"] > hi) & (d["close"] < hi) & (d["clv"] < 0.5)
    conds["joc"] = (d["close"] > hi) & (d["vr"] > p["vr_hi"]) & (d["clv"] > 0.7)
    conds["sc"] = (d["ret"] < -0.04) & (d["vr"] > 2.0) & (d["clv"] > 0.5)
    conds["bc"] = (d["ret"] > 0.04) & (d["vr"] > 2.0) & (d["close"] > hi)
    conds["sot"] = (d["vr"] > p["vr_hi"]) & (d["ret"].abs() < 0.01)
    # 蒸馏 11.3：干涸 = 缩量 + 价差收窄（浮筹清理 / C 阶段测试特征）
    conds["dry"] = (d["vr"] < p["vr_lo"]) & (d["spread"] < d["spread_ma20"] * 0.7)

    events = []
    total = len(d)
    for etype, mask in conds.items():
        idx = np.where(mask.fillna(False))[0]
        for i in idx:
            conf = has_followthrough(d, i, p)
            events.append({
                "date": d["date"].iloc[i].strftime("%Y-%m-%d"),
                "type": etype,
                "label": EVENT_LABELS.get(etype, etype),
                "price": round(float(d["close"].iloc[i]), 2),
                "confirmed": conf,
                "note": note_for(etype, d, i, lo, hi, p),
                "_idx": int(i),
            })
    events.sort(key=lambda e: e["_idx"], reverse=True)
    for e in events:
        e.pop("_idx", None)
    return events


def has_followthrough(df, event_idx, params):
    """事件后 confirm_window 个交易日内出现强收盘+放量阳线 → 已确认。
    若窗口未走完（数据不足）→ 未确认。"""
    w = params["confirm_window"]
    end = min(event_idx + 1 + w, len(df))
    seg = df.iloc[event_idx + 1:end]
    if len(seg) < w:
        return False  # 窗口未走完，按未确认处理（与样本口径一致）
    hit = (seg["clv"] > params["confirm_clv"]) & \
          (seg["vr"] > params["confirm_vr"]) & (seg["ret"] > 0)
    return bool(hit.any())


def note_for(etype, d, i, lo, hi, p):
    row = d.iloc[i]
    if etype == "spring":
        return f"刺破近{p.get('n', 60)}日下沿后收回，CLV={row['clv']:.2f}"
    if etype == "sos":
        return f"放量站上区间上沿，量比={row['vr']:.2f}"
    if etype == "sow":
        return f"放量跌破区间下沿，量比={row['vr']:.2f}"
    if etype == "dry":
        return f"缩量窄幅，量比={row['vr']:.2f}，浮筹清理"
    return ""


def latest_high_value(events, types=("spring", "sos", "sow", "joc", "ut", "sc", "bc")):
    """取最近一个高价值事件。"""
    for e in events:
        if e["type"] in types:
            return e
    return None
