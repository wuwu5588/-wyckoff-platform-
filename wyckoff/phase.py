# -*- coding: utf-8 -*-
"""阶段判定层：大周期背景 / 区间有效性 / 阶段标签。
对齐：蒸馏报告 03 看盘五步法、04 底部四阶段、05 顶部、3.1 右手边原则。
输出与样本报告一致的自然语言标签。"""
import numpy as np
import pandas as pd


def _series_slope(s, window=60):
    s = s.tail(window).dropna()
    if len(s) < 20:
        return 0.0
    x = np.arange(len(s))
    return float(np.polyfit(x, s.values, 1)[0])


def classify_background(df):
    """大周期背景。返回 regime 与细节。"""
    last = df.iloc[-1]
    slope120 = last.get("ma120_slope", np.nan)
    slope60 = last.get("ma60_slope", np.nan)
    close = last["close"]
    ma120 = last.get("ma120", np.nan)
    ma60 = last.get("ma60", np.nan)
    ma20 = last.get("ma20", np.nan)

    # MA120 样本不足（次新股）时，不确认趋势，只给偏多/偏空（均线未确认）
    ma120_valid = int(df["ma120"].notna().sum())
    confirm_trend = ma120_valid >= 60

    # 斜率阈值：相对价格的日均变化
    rel_slope = (slope120 / close) if close and not np.isnan(slope120) else 0.0
    bull = confirm_trend and (not np.isnan(ma120)) and close > ma120 and (not np.isnan(ma20)) and ma20 > ma60 and rel_slope > 0.0003
    bear = confirm_trend and (not np.isnan(ma120)) and close < ma120 and (not np.isnan(ma20)) and ma20 < ma60 and rel_slope < -0.0003

    if bear:
        regime = "下跌趋势"
    elif bull:
        regime = "上涨趋势"
    elif close >= ma120 if not np.isnan(ma120) else True:
        regime = "偏多（均线未确认）"
    else:
        regime = "偏空（均线未确认）"

    return {
        "regime": regime,
        "rel_slope": round(rel_slope, 5),
        "close_vs_ma120_pct": round((close / ma120 - 1) * 100, 2) if not np.isnan(ma120) else None,
        "ma20": round(ma20, 2) if not np.isnan(ma20) else None,
        "ma60": round(ma60, 2) if not np.isnan(ma60) else None,
        "ma120": round(ma120, 2) if not np.isnan(ma120) else None,
        "ma120_slope": round(slope120, 4) if not np.isnan(slope120) else None,
    }


def is_valid_range(df, n=60):
    """判断近 n 日是否构成有效横盘区间：振幅合理 + 回归斜率平缓。
    边界用分位下沿（过滤 spike），与 range_stats 口径一致。"""
    sub = df.tail(n)
    if len(sub) < 20:
        return False, {"reason": "样本不足"}
    hi = sub["high"].max()
    lo = sub["low"].quantile(0.10)
    amp = (hi - lo) / lo * 100 if lo > 0 else 0
    slope = _series_slope(sub["close"], n)
    rel_slope = abs(slope) / sub["close"].iloc[-1]
    # 横盘：日均斜率相对价 < 0.22%，且振幅在 12%~85%
    flat = rel_slope < 0.0022
    reasonable = 12 <= amp <= 85
    valid = flat and reasonable
    return valid, {"amp": round(float(amp), 2), "rel_slope": round(float(rel_slope), 5),
                   "flat": flat, "reasonable": reasonable}


def find_range_window(df, max_n=120, min_n=25):
    """自适应区间窗口：从近往远找最大的满足横盘条件的窗口（蒸馏 11.2：区间 20~40，
    但成熟区间可更宽）。次新股暴跌段会被排除，只取最近横平台。"""
    for n in range(max_n, min_n - 1, -1):
        valid, _ = is_valid_range(df, n)
        if valid:
            return n
    return min_n


def maturity_label(df, n=60):
    """区间成熟度：看区间内 swing 数量。"""
    from wyckoff.swing import find_swings
    sub = df.tail(n).reset_index(drop=True)
    sw = find_swings(sub, window=4)
    if len(sw) >= 5:
        return "后部"
    elif len(sw) >= 3:
        return "中部"
    else:
        return "前部"


def classify_phase(df, bg, range_info, rng, swing, latest_event, n=60):
    """综合判定阶段标签。返回 {label, is_trend, stage, detail}。"""
    regime = bg["regime"]
    rng_exists = range_info["valid"]
    pos = rng.get("pos")
    third = range_info.get("third")
    side = range_info.get("side")
    controller = swing.get("controller", "无法判定")

    # 情况一：无有效区间 → 趋势推进中
    if not rng_exists:
        if regime == "上涨趋势":
            label = "趋势推进中 · 未形成有效区间"
        elif regime == "下跌趋势":
            label = "趋势推进中 · 未形成有效区间"
        else:
            label = "趋势推进中 · 未形成有效区间"
        return {"label": label, "is_trend": True, "stage": None, "is_range": False}

    # 情况二：有区间
    supply = "供应" in controller
    demand = "需求" in controller
    # 子阶段 A/B/C/D 依据位置 + 最近事件
    has_spring = latest_event and latest_event["type"] in ("spring", "sc")
    has_sos = latest_event and latest_event["type"] in ("sos", "joc")
    has_sow = latest_event and latest_event["type"] in ("sow", "ut", "ut")

    # 方向：需求占优偏吸筹，供应占优偏派发；再用位置修正
    if demand and pos is not None and pos < 0.6:
        direction = "吸筹"
    elif supply and pos is not None and pos > 0.4:
        direction = "派发"
    elif pos is not None and pos < 0.4:
        direction = "吸筹"
    elif pos is not None and pos > 0.6:
        direction = "派发"
    else:
        direction = "吸筹" if demand else "派发"

    # "再"字诀：成熟度后部，或大周期与区间方向同向的平台（偏空里的派发 / 偏多里的吸筹）
    maturity = maturity_label(df, n)
    re_prefix = "再" if (maturity == "后部" or
                         (regime.startswith("偏空") and direction == "派发") or
                         (regime.startswith("偏多") and direction == "吸筹")) else ""

    # 子阶段：Spring 的含义随方向变化——吸筹里 Spring = C 终极测试，
    # 派发里 Spring 多为 B 阶段的换手消磨（假 Spring）。
    if has_sos and pos is not None and pos > 0.7:
        stage = "D"
        stage_name = "离开区间"
    elif direction == "吸筹" and has_spring:
        stage = "C"
        stage_name = "终极测试"
    elif side == "中部" or (direction == "派发" and has_spring):
        stage = "B"
        stage_name = "疲劳战术（换手/消磨）"
    else:
        stage = "A"
        stage_name = "停止行为"

    # 方向与子阶段组合成标签（对齐样本措辞）
    label = f"疑似{re_prefix}{direction} · {stage} {stage_name}"

    # 微调：对齐样本「疑似再吸筹 · C 终极测试过窗口」「疑似再派发 · B 疲劳战术」
    if stage == "C":
        label = f"疑似{re_prefix}{direction} · C 终极测试" + ("过窗口" if latest_event and not latest_event.get("confirmed") else "")
    if stage == "B":
        label = f"疑似{re_prefix}{direction} · B 疲劳战术（换手/消磨）"
    if stage == "D":
        label = f"{re_prefix}{direction} · D 离开区间"
    if stage == "A":
        label = f"疑似{re_prefix}{direction} · A 停止下跌"

    return {"label": label, "is_trend": False, "stage": stage,
            "is_range": True, "direction": direction, "maturity": maturity,
            "side": side, "third": third}
