# -*- coding: utf-8 -*-
"""数据层：AKShare 拉取 A 股日线，含本地缓存、限流、重试。"""
import os
import re
import json
import time
import urllib.request
from datetime import datetime

import pandas as pd

try:
    import akshare as ak
except ImportError:
    ak = None

from wyckoff._runtime import data_root

CACHE_DIR = os.path.join(data_root(), "cache")
os.makedirs(CACHE_DIR, exist_ok=True)

# 全局请求间隔（秒），防东方财富限流
_MIN_GAP = 5.0
_last_call_ts = 0.0

START_DATE = "20240101"  # 拉取起点：覆盖 MA120 与区间识别所需样本


def _throttle():
    global _last_call_ts
    gap = time.time() - _last_call_ts
    if gap < _MIN_GAP:
        time.sleep(_MIN_GAP - gap)
    _last_call_ts = time.time()


def _cache_path(code):
    return os.path.join(CACHE_DIR, f"{code}.csv")


def _normalize(df):
    """统一列名为英文小写，并按日期升序。"""
    if df is None or len(df) == 0:
        return pd.DataFrame()
    df = df.copy()
    df = df.rename(columns={
        "日期": "date", "开盘": "open", "收盘": "close", "最高": "high",
        "最低": "low", "成交量": "volume", "成交额": "amount",
        "振幅": "amplitude", "涨跌幅": "pct", "涨跌额": "chg", "换手率": "turnover",
    })
    keep = ["date", "open", "close", "high", "low", "volume", "amount",
            "amplitude", "pct", "chg", "turnover"]
    df = df[[c for c in keep if c in df.columns]]
    df["date"] = pd.to_datetime(df["date"])
    for c in df.columns:
        if c != "date":
            df[c] = pd.to_numeric(df[c], errors="coerce")
    df = df.sort_values("date").drop_duplicates("date").reset_index(drop=True)
    return df


def _sina_symbol(code):
    """6 位代码 → 新浪带前缀代码 sh600000 / sz000001 / bj430047。"""
    code = str(code).zfill(6)
    if code.startswith(("6", "9")):
        return "sh" + code
    if code.startswith(("0", "2", "3")):
        return "sz" + code
    return "bj" + code


def _normalize_sina(raw):
    """新浪源列已是英文；turnover 为小数，×100 转百分数（与东财口径统一）。"""
    if raw is None or len(raw) == 0:
        return pd.DataFrame()
    df = raw.copy()
    df["date"] = pd.to_datetime(df["date"])
    if "turnover" in df.columns:
        df["turnover"] = pd.to_numeric(df["turnover"], errors="coerce") * 100
    for c in ["open", "high", "low", "close", "volume", "amount"]:
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce")
    keep = [c for c in ["date", "open", "close", "high", "low", "volume",
                        "amount", "turnover"] if c in df.columns]
    df = df[keep].sort_values("date").drop_duplicates("date").reset_index(drop=True)
    return df


def _fetch_remote(code, start, end, retries=4):
    """优先新浪源（稳定），失败回退东财源。"""
    # 1) 新浪源
    sym = _sina_symbol(code)
    for i in range(retries):
        try:
            _throttle()
            raw = ak.stock_zh_a_daily(symbol=sym, start_date=start,
                                      end_date=end, adjust="qfq")
            df = _normalize_sina(raw)
            if len(df):
                return df
        except Exception as e:
            wait = 6 + i * 4
            print(f"[data] {code} 新浪源失败(尝试{i+1}/{retries}): {str(e)[:60]}，等待{wait}s")
            time.sleep(wait)
    # 2) 东财备用
    for i in range(retries):
        try:
            _throttle()
            raw = ak.stock_zh_a_hist(symbol=code, period="daily",
                                     start_date=start, end_date=end, adjust="qfq")
            return _normalize(raw)
        except Exception as e:
            wait = 8 + i * 5
            print(f"[data] {code} 东财源失败(尝试{i+1}/{retries}): {str(e)[:60]}，等待{wait}s")
            time.sleep(wait)
    return pd.DataFrame()


def _read_cache(code):
    p = _cache_path(code)
    if not os.path.exists(p):
        return pd.DataFrame()
    try:
        df = pd.read_csv(p)
        df["date"] = pd.to_datetime(df["date"])
        return df
    except Exception:
        return pd.DataFrame()


def _write_cache(code, df):
    df.to_csv(_cache_path(code), index=False, encoding="utf-8-sig")


def get_daily(code, end_date=None, force_refresh=False):
    """获取 code 从 START_DATE 到 end_date（默认今天）的日线，优先读缓存，增量更新。"""
    if ak is None:
        raise RuntimeError("未安装 akshare：pip install akshare")
    end = (end_date or datetime.now()).strftime("%Y%m%d")
    cache = _read_cache(code)

    need_fetch = force_refresh or cache.empty
    if not cache.empty:
        last = cache["date"].max()
        # 缓存最新日期早于 end，且今天是工作日才可能有新数据（粗略判断）
        if last.strftime("%Y%m%d") < end:
            inc_start = (last - pd.Timedelta(days=7)).strftime("%Y%m%d")
            inc = _fetch_remote(code, inc_start, end)
            if len(inc):
                cache = pd.concat([cache, inc]).drop_duplicates("date")
                cache = cache.sort_values("date").reset_index(drop=True)
                _write_cache(code, cache)
    else:
        cache = _fetch_remote(code, START_DATE, end)
        if len(cache):
            _write_cache(code, cache)
    if cache.empty:
        return cache
    cache = cache[cache["date"] <= pd.to_datetime(end)]
    return cache.sort_values("date").reset_index(drop=True)


_NAME_CACHE_PATH = os.path.join(CACHE_DIR, "names.json")
_name_cache = {}
try:
    if os.path.exists(_NAME_CACHE_PATH):
        with open(_NAME_CACHE_PATH, encoding="utf-8") as _f:
            _name_cache = json.load(_f)
except Exception:
    _name_cache = {}


def _save_name_cache():
    try:
        with open(_NAME_CACHE_PATH, "w", encoding="utf-8") as _f:
            json.dump(_name_cache, _f, ensure_ascii=False)
    except Exception:
        pass


def _sina_name(code):
    """新浪实时行情接口取股票简称（不依赖东财，抗封禁）。"""
    sym = _sina_symbol(code)
    url = f"https://hq.sinajs.cn/list={sym}"
    req = urllib.request.Request(url, headers={
        "Referer": "https://finance.sina.com.cn",
        "User-Agent": "Mozilla/5.0",
    })
    with urllib.request.urlopen(req, timeout=8) as r:
        raw = r.read().decode("gbk", errors="ignore")
    m = re.search(r'"([^"]+)"', raw)
    if m:
        name = m.group(1).split(",")[0].strip()
        return name or None
    return None


def get_name(code):
    """获取股票名称（带本地缓存，新浪优先、东财兜底，全失败返回 code）。"""
    code = str(code).zfill(6)
    if code in _name_cache:
        return _name_cache[code]
    name = None
    try:
        name = _sina_name(code)
    except Exception:
        name = None
    if not name:
        try:
            _throttle()
            info = ak.stock_individual_info_em(symbol=code)
            d = dict(zip(info["item"], info["value"]))
            name = d.get("股票简称")
        except Exception:
            name = None
    name = name or code
    _name_cache[code] = name
    _save_name_cache()
    return name
