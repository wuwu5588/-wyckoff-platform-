# -*- coding: utf-8 -*-
"""引擎总装：analyze(code, days) -> 前端所需完整分析结果。"""
import numpy as np
import pandas as pd

from . import data, indicators as ind, events as ev, swing as sw, phase as ph, \
    falsify as fal, conclusion as cn


def _sanitize(o):
    """递归把 numpy 类型转原生 Python，NaN → None，确保可被 jsonify 序列化。"""
    if isinstance(o, dict):
        return {k: _sanitize(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_sanitize(v) for v in o]
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        f = float(o)
        return None if np.isnan(f) else f
    if isinstance(o, np.bool_):
        return bool(o)
    if isinstance(o, float):
        return None if np.isnan(o) else o
    return o


def _kline_payload(df, days, events_map):
    """最近 days 日的 K 线数据，含均线与事件标记（供 ECharts 绘图）。"""
    sub = df.tail(days).copy()
    out = []
    for _, r in sub.iterrows():
        ds = r["date"].strftime("%Y-%m-%d")
        out.append({
            "date": ds,
            "open": round(float(r["open"]), 2),
            "close": round(float(r["close"]), 2),
            "high": round(float(r["high"]), 2),
            "low": round(float(r["low"]), 2),
            "volume": float(r["volume"]),
            "pct": round(float(r["pct"]), 2) if not np.isnan(r["pct"]) else 0,
            "ma20": round(float(r["ma20"]), 2) if not np.isnan(r["ma20"]) else None,
            "ma60": round(float(r["ma60"]), 2) if not np.isnan(r["ma60"]) else None,
            "ma120": round(float(r["ma120"]), 2) if not np.isnan(r["ma120"]) else None,
            "clv": round(float(r["clv"]), 3) if not np.isnan(r["clv"]) else None,
            "vr": round(float(r["vr"]), 3) if not np.isnan(r["vr"]) else None,
            "event": events_map.get(ds),
        })
    return out


def _event_date_map(events):
    m = {}
    for e in events:
        m.setdefault(e["date"], []).append(e["label"])
    return {k: " / ".join(v) for k, v in m.items()}


def analyze(code, days=120, end_date=None, params=None):
    code = str(code).zfill(6)
    df = data.get_daily(code, end_date=end_date)
    if df is None or len(df) < 60:
        return {"error": f"{code} 数据不足（仅 {len(df) if df is not None else 0} 根）"}

    df = ind.add_indicators(df)

    bg = ph.classify_background(df)

    # 区间：自适应窗口（找最近的最大横盘段），K 线显示范围仍用 days
    rn = ph.find_range_window(df, max_n=days, min_n=25)
    rng = ind.range_stats(df, rn)
    side = ind.side_label(rng["pos"])
    valid, rng_detail = ph.is_valid_range(df, rn)
    # 明确趋势中不识别区间（蒸馏：先看大背景，趋势里不具备威科夫的「因」）
    if bg["regime"] in ("下跌趋势", "上涨趋势"):
        valid = False
        rng_detail["reason"] = "大周期为明确趋势，不识别横盘区间"
    range_info = {"valid": valid, "window": rn, **rng_detail, **rng, **side}

    swing = sw.analyze_swings(df, window=5)
    ev_n = int(params.get("event_n", 30)) if params else 30  # 蒸馏 11.3：窗口取 20~40，默认 30
    events = ev.detect_events(df, n=ev_n, params=params)
    latest_event = ev.latest_high_value(events)
    phase = ph.classify_phase(df, bg, range_info, rng, swing, latest_event, n=rn)
    # phase 里补 side/third（若未填）
    phase.setdefault("side", side["side"])
    phase.setdefault("third", side["third"])
    phase.setdefault("maturity", ph.maturity_label(df, rn) if valid else None)

    conds = fal.falsify_conditions(phase, rng, swing, bg, latest_event)
    strength = fal.falsify_strength(phase, swing)
    fs = cn.five_step(bg, range_info, phase, swing, latest_event)
    summary = cn.summary(bg, range_info, phase, swing, latest_event)

    last = df.iloc[-1]
    readings = {
        "date": last["date"].strftime("%Y-%m-%d"),
        "close": round(float(last["close"]), 2),
        "pct": round(float(last["pct"]), 2) if not np.isnan(last["pct"]) else 0,
        "vr": round(float(last["vr"]), 2) if not np.isnan(last["vr"]) else None,
        "clv": round(float(last["clv"]), 2) if not np.isnan(last["clv"]) else None,
        "amplitude": round(float(last["amplitude"]), 2) if not np.isnan(last["amplitude"]) else None,
        "atr_pct": round(float(last["atr_pct"]), 2) if not np.isnan(last["atr_pct"]) else None,
        "turnover": round(float(last["turnover"]), 2) if not np.isnan(last["turnover"]) else None,
        "avg_vol_20": round(float(df["volume"].tail(20).mean()) / 1e6, 2),  # 万手
        "gain_20": round((last["close"] / df["close"].iloc[-21] - 1) * 100, 2) if len(df) >= 21 else None,
        "pos": round(rng["pos"], 3) if not np.isnan(rng["pos"]) else None,
        "dist_ma60_pct": round((last["close"] / last["ma60"] - 1) * 100, 2) if not np.isnan(last["ma60"]) else None,
    }

    # 事件研究表：按最近高价值事件类型选
    study_key = latest_event["type"] if latest_event and latest_event["type"] in fal.EVENT_STUDY else "spring"
    event_study = fal.EVENT_STUDY.get(study_key, fal.EVENT_STUDY["spring"])

    name = data.get_name(code)
    # 图表标记与近期列表排除过于频繁的「供应枯竭」，避免淹没 spring/sos 等关键事件；
    # 全量事件（含 dry）仍保留在 events 中，供事件研究/回测使用。
    key_events = [e for e in events if e["type"] != "dry"]
    events_map = _event_date_map(key_events)
    kline = _kline_payload(df, days, events_map)

    return _sanitize({
        "code": code,
        "name": name,
        "days": days,
        "latest": readings,
        "background": bg,
        "range": range_info,
        "swing": {k: swing[k] for k in ["controller", "pullback_ratio", "up_days", "down_days",
                                         "up_vol_score", "down_vol_score"] if k in swing},
        "swing_detail": {"up": swing.get("up"), "down": swing.get("down")},
        "phase": phase,
        "latest_event": latest_event,
        "events_recent": key_events[:8],
        "events_all_count": len(events),
        "five_step": fs,
        "summary": summary,
        "falsify": conds,
        "falsify_strength": strength,
        "event_study": event_study,
        "kline": kline,
    })
