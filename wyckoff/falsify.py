# -*- coding: utf-8 -*-
"""证伪层：根据当前状态动态生成证伪条件清单（对齐报告样本措辞）。
规则来源：蒸馏报告 04.3 / 07.4 / 09 / 11.3。"""

# 内置事件研究示例数据（对齐参照平台截图；阶段 3 将用真实回测替换）
EVENT_STUDY = {
    "spring": {
        "title": "内置事件研究（Spring）",
        "rows": [
            {"group": "Spring 全部", "n": 176, "r10": -0.14, "r20": 1.17, "wr": 44.9},
            {"group": "Spring 有确认", "n": 69, "r10": -0.93, "r20": 0.29, "wr": 46.4},
            {"group": "Spring 下跌趋势中", "n": 80, "r10": -0.40, "r20": 0.50, "wr": 45.0},
        ],
        "note": "464 个信号、8 只算力链标的、2021-06 至 2026-12，超额已剔除同日板块等收益。结论：机械化的 Spring/ST 在这批样本上没有可交易的统计优势；唯一稳定的是「SOS 假突破」后跑输。",
    },
    "sos": {
        "title": "内置事件研究（SOS / JOC）",
        "rows": [
            {"group": "SOS 有确认", "n": None, "r10": None, "r20": None, "wr": None},
            {"group": "SOS 无确认", "n": None, "r10": None, "r20": -5.89, "wr": 33.0},
        ],
        "note": "SOS 无确认组 20 日超额 −5.89%、胜率 33%，应视为假突破。",
    },
}


def falsify_conditions(phase_info, rng, swing, bg, latest_event):
    """生成证伪条件列表。"""
    conds = []
    lo = rng.get("lo"); hi = rng.get("hi")
    pullback = swing.get("pullback_ratio")
    confirmed = latest_event.get("confirmed") if latest_event else None
    etype = latest_event.get("type") if latest_event else None

    # 1. 区间下沿真破位（有区间时适用）
    if phase_info.get("is_range") and lo is not None:
        conds.append({
            "cond": f"收盘跌破区间下沿 {lo:.2f} 且 3 个交易日内未收回",
            "rule": "第 4.3 节",
            "meaning": "「区间仍有效 / 疑似吸筹」假设被证伪，应改判为真破位",
            "current": None,
        })

    # 2. 上沿缩量回落（有区间时适用）
    if phase_info.get("is_range") and hi is not None:
        conds.append({
            "cond": f"反弹至区间上沿 {hi:.2f} 时缩量（量比 < 0.7）并回落",
            "rule": "供需律 / 顶部确认",
            "meaning": "需求枯竭直接确认，区间性质应向派发修正",
            "current": None,
        })

    # 3. SOS/JOC 无确认
    conds.append({
        "cond": "出现 SOS/JOC 后 3 个交易日内没有「CLV>0.6 且量比>1.2」的阳线",
        "rule": "第 11.3 节 / 内置事件研究",
        "meaning": "SOS 无确认组 20 日超额 −5.89%、胜率 33%，应视为假突破",
        "current": None,
    })

    # 4. 该缩不缩
    conds.append({
        "cond": "回调时量能不缩反放（量比 > 1.2 的下跌日）",
        "rule": "第 7.4 节「该缩不缩」",
        "meaning": "浮筹太多，主力还要再洗一遍",
        "current": None,
    })

    # 5. 50% 回调原则失效（有回撤比例时标注当前值）
    cur = f"当前回撤比例 {pullback}" if pullback is not None else None
    conds.append({
        "cond": "回调幅度超过前一段涨幅的 50% 且放量",
        "rule": "第 3.3 节 50% 回调原则",
        "meaning": "50% 回调原则失效：供应已压过需求",
        "current": cur,
    })

    # 6. 大周期转空 → Spring 陷阱
    conds.append({
        "cond": "大周期 120 日斜率转负且收盘跌破 120 日均线",
        "rule": "第 09 节 / 内置事件研究",
        "meaning": "背景从区间/上涨切换为下跌趋势，此时任何 Spring 都是陷阱（下跌趋势中 Spring 10 日超额 −0.40%）",
        "current": None,
    })

    return conds


def falsify_strength(phase_info, swing):
    """证伪强度：低/中/高。依据样本量与结构清晰度。"""
    if phase_info.get("is_trend"):
        return "低"
    if swing.get("pullback_ratio") and swing["pullback_ratio"] > 1.0:
        return "中"
    return "低"
