# -*- coding: utf-8 -*-
"""
strategies.py — 技术面 + 政策消息面策略库。
所有策略返回与 prices 同索引的 signal Series（0~1，t 日收盘后的目标仓位）。
纪律：信号只使用 <= t 的数据（rolling/ewm/切片均不引入未来信息）。
"""
import numpy as np
import pandas as pd

SQRT252 = np.sqrt(252)


def _ma(s, n):
    return s.rolling(n).mean()


def _ema(s, n):
    return s.ewm(span=n, adjust=False).mean()


# ---------------------------------------------------------------- T1 双均线趋势
def dual_ma(prices, fast=20, slow=60, trend_ma=200, use_trend_filter=True):
    close = prices['close']
    f, s = _ma(close, fast), _ma(close, slow)
    sig = (f > s)
    if use_trend_filter:
        sig &= (close > _ma(close, trend_ma))
    return sig.astype(float)


# ---------------------------------------------------------------- T2 MACD 趋势
def macd_trend(prices, fast=12, slow=26, signal_n=9, zero_filter=True):
    close = prices['close']
    dif = _ema(close, fast) - _ema(close, slow)
    dea = _ema(dif, signal_n)
    sig = dif > dea
    if zero_filter:
        sig &= dif > 0
    return sig.astype(float)


# ---------------------------------------------------------------- T3 Donchian 突破 + ATR 移动止损
def donchian(prices, entry=55, exit_=20, atr_mult=3.0, atr_n=14):
    close = prices['close']
    high = prices['high']
    low = prices['low']
    pc = close.shift(1)
    tr = pd.concat([high - low, (high - pc).abs(), (low - pc).abs()], axis=1).max(axis=1)
    atr = tr.rolling(atr_n).mean()
    n = len(close)
    sig = np.zeros(n)
    pos = False
    hh = 0.0
    for i in range(1, n):
        if not pos:
            if i >= entry:
                chan = high.iloc[i - entry:i].max()
                if close.iloc[i] > chan:
                    pos, hh = True, close.iloc[i]
        else:
            if close.iloc[i] < low.iloc[i - exit_:i].min():
                pos = False
            else:
                hh = max(hh, close.iloc[i])
                stop = hh - atr_mult * atr.iloc[i]
                if low.iloc[i] < stop:
                    pos = False
        sig[i] = 1.0 if pos else 0.0
    return pd.Series(sig, index=prices.index)


# ---------------------------------------------------------------- T4 RSI(2) 超卖反弹（趋势过滤）
def rsi_mr(prices, rsi_n=2, buy_below=10.0, sell_above=65.0, regime_ma=60):
    close = prices['close']
    delta = close.diff()
    up = delta.clip(lower=0).rolling(rsi_n).mean()
    dn = (-delta.clip(upper=0)).rolling(rsi_n).mean()
    rsi = 100 * up / (up + dn)
    ma = _ma(close, regime_ma)
    n = len(close)
    sig = np.zeros(n)
    pos = False
    for i in range(regime_ma, n):
        if not pos:
            if rsi.iloc[i] < buy_below and close.iloc[i] > ma.iloc[i]:
                pos = True
        else:
            if rsi.iloc[i] > sell_above or close.iloc[i] < ma.iloc[i]:
                pos = False
        sig[i] = 1.0 if pos else 0.0
    return pd.Series(sig, index=prices.index)


# ---------------------------------------------------------------- T5 布林带均值回归（带宽分位过滤震荡市）
def boll_mr(prices, n=20, k=2.0, bw_lookback=250, bw_pct_th=0.5):
    close = prices['close']
    mid = _ma(close, n)
    std = close.rolling(n).std()
    lower = mid - k * std
    bw = 2 * k * std / mid
    bw_pct = bw.rolling(bw_lookback).apply(lambda x: (x.iloc[-1] >= x).mean(), raw=False)
    sig = np.zeros(len(close))
    pos = False
    for i in range(n, len(close)):
        if not pos:
            if (close.iloc[i] < lower.iloc[i]) and (bw_pct.iloc[i] < bw_pct_th):
                pos = True
        else:
            if close.iloc[i] > mid.iloc[i]:
                pos = False
        sig[i] = 1.0 if pos else 0.0
    return pd.Series(sig, index=prices.index)


# ---------------------------------------------------------------- 波动率目标仓位
def vol_target(sig_base, prices, target_vol=0.25, lookback=20, cap=1.0):
    ret = prices['close'].pct_change().fillna(0.0)
    rv = ret.rolling(lookback).std() * SQRT252
    scale = (target_vol / rv).clip(0.0, cap)
    return (sig_base * scale).fillna(0.0)


# ---------------------------------------------------------------- P1 事件驱动（持有N日，可叠加趋势过滤）
def event_hold(prices, events, hold_days=10, trend_ma=0):
    """
    events: list[datetime.date|Timestamp] 利好事件公开日。
    规则：事件公开后的 hold_days 个交易日内持有（事件日收盘即知 → 引擎 t+1 开盘成交）；
          trend_ma>0 时要求当日 close>MA(trend_ma) 才持有。
    返回 signal。
    """
    close = prices['close']
    sig = pd.Series(0.0, index=prices.index)
    ma = _ma(close, trend_ma) if trend_ma > 0 else None
    dates = pd.DatetimeIndex(prices.index)
    evs = sorted({pd.Timestamp(e) for e in events})
    pos = dates.searchsorted(evs)  # 事件后首个交易日下标（事件日若为交易日则含当日）
    for lo in pos:
        if lo >= len(dates):
            continue
        for k in range(lo, min(lo + hold_days, len(dates))):
            if ma is None or close.iloc[k] > ma.iloc[k]:
                sig.iloc[k] = 1.0
    return sig


# ---------------------------------------------------------------- P5 利空规避
def risk_avoid(base_sig, prices, bad_events, avoid_days=5):
    """
    bad_events: 利空事件公开日。事件后 avoid_days 个交易日内强制空仓。
    返回 base_sig 叠加规避后的信号。
    """
    sig = base_sig.copy()
    dates = pd.DatetimeIndex(sig.index)
    evs = sorted({pd.Timestamp(e) for e in bad_events})
    pos = dates.searchsorted(evs)
    for lo in pos:
        for k in range(lo, min(lo + avoid_days, len(dates))):
            sig.iloc[k] = 0.0
    return sig


# ---------------------------------------------------------------- 组合：趋势+事件增强
def trend_plus_event(prices, base_fn, base_params, events, hold_days=10):
    """基础技术信号为主；事件期内若基础信号=0，则按事件信号=1 持有。"""
    base = base_fn(prices, **base_params)
    ev = event_hold(prices, events, hold_days=hold_days)
    return base.clip(lower=0).combine(ev, max)
