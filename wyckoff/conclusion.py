# -*- coding: utf-8 -*-
"""结论层：看点五步读 + 总括结论段。措辞对齐报告样本。
结构：蒸馏报告 03 看盘五步法（背景→价量形态→形态性质→结论→行动）。"""

META_RULE = "按第 09 节的元规则：信号本身只是假设，跟随行为才是证据；没有跟随，就当没发生过。"


def five_step(bg, rng, phase, swing, latest_event):
    pos = rng.get("pos")
    third = phase.get("third") or rng.get("third")
    side = phase.get("side") or rng.get("side")
    maturity = phase.get("maturity")
    controller = swing.get("controller")
    pullback = swing.get("pullback_ratio")

    # 背景
    if phase.get("is_range"):
        bg_txt = (f"大周期：{bg['regime']}（120 日斜率 {bg['ma120_slope']}，"
                  f"现价相对 MA120 {bg['close_vs_ma120_pct']}%）。"
                  f"当前区间 {rng['lo']:.2f}–{rng['hi']:.2f}，处{third}、{side}，成熟度{maturity}。")
    else:
        bg_txt = (f"大周期：{bg['regime']}（120 日斜率 {bg['ma120_slope']}，"
                  f"现价相对 MA120 {bg['close_vs_ma120_pct']}%）。"
                  f"无有效横盘区间，仍在趋势推进里。")

    # 供需形态
    up = swing.get("up"); down = swing.get("down")
    if up and down:
        supply_txt = (f"最近上涨段 {up['start_date']}→{up['end_date']}（{up['days']} 天，"
                      f"量比均值 {up['avg_vr']:.2f}）；回调段 {down['start_date']}→{down['end_date']}"
                      f"（{down['days']} 天，量比均值 {down['avg_vr']:.2f}）。回撤比例 {pullback}。")
    else:
        supply_txt = "波段样本不足，无法拆分上涨/回调段做力度对比。"

    # 主力行为
    cm_txt = f"波段对比判控盘方为「{controller}」。"

    # 性质
    if latest_event:
        conf = "已确认" if latest_event.get("confirmed") else "未确认"
        evt_txt = (f"最近高价值事件：{latest_event['date']} 的{latest_event['label']}"
                   f"（{latest_event['type'].upper()}），跟随确认状态：{conf}。")
    else:
        evt_txt = "近窗口内未识别到 Spring/SOS/SOW 等高价值事件。"

    # 结论
    conclusion_txt = f"阶段判为「{phase['label']}」。"

    return {
        "背景": bg_txt,
        "供需形态": supply_txt,
        "主力行为": cm_txt,
        "性质": evt_txt,
        "结论": conclusion_txt,
    }


def summary(bg, rng, phase, swing, latest_event):
    """总括结论段（对齐样本开头段落）。"""
    regime = bg["regime"]
    if phase.get("is_range"):
        pos_desc = rng.get("third")
        s = (f"当前大周期是「{regime}」，价格在一个 {rng['lo']:.2f}–{rng['hi']:.2f} 的区间内，"
             f"处于{pos_desc}，成熟度{phase.get('maturity')}。")
    else:
        s = f"当前大周期是「{regime}」，且没有可识别的横盘区间——这意味着现在还在趋势推进里，不具备威科夫的「因」。"
    s += f"波段对比给出的控盘方是「{swing.get('controller')}」，阶段判为「{phase['label']}」。"
    if latest_event:
        conf = "已确认" if latest_event.get("confirmed") else "未确认"
        s += (f"最近的高价值事件是 {latest_event['date']} 的{latest_event['label']}，"
              f"跟随确认状态：{conf}。")
    s += META_RULE
    return s
