# -*- coding: utf-8 -*-
"""32_mid_enhance.py — 中线增强策略：月线动量过滤/吊灯止损/回踩入场/高波下跌空仓。"""
import os
import numpy as np
import pandas as pd

from backtest import run_backtest, audit_lookahead
import strategies as st
from data_loader import load_588200

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
etf = load_588200()
IS_START, IS_END = '2022-10-26', '2024-06-28'
OOS_START, OOS_END = '2024-07-01', '2026-12-08'
BT = dict(exec_at='open', commission=0.0001, slippage=0.0005)
MACD_P = dict(fast=12, slow=26, signal_n=9, zero_filter=False)
DUAL_P = dict(fast=5, slow=60, trend_ma=0, use_trend_filter=False)


def fmt(s):
    return (f"年化{s['annual_return']:+.1%} 夏普{s['sharpe']:.2f} 回撤{s['max_drawdown']:.1%} "
            f"换手{s['turnover_per_year']:.1f} 交易{s['n_trades']}")


def monthly_momentum(prices, m=3):
    """截至信号日的已完结月度动量>0 过滤（无未来）。"""
    close = prices['close']
    monthly = close.resample('ME').last()
    mom = monthly.pct_change(m) > 0
    mom.index = mom.index.to_period('M')
    sig_filter = pd.Series(np.nan, index=prices.index)
    for d in prices.index:
        p = d.to_period('M') - 1
        sig_filter.loc[d] = 1.0 if (p in mom.index and mom[p]) else 0.0
    return sig_filter


def a1_mom_filter(base_fn, base_p, m=3):
    base = base_fn(etf, **base_p)
    f = monthly_momentum(etf, m)
    return (base * f).astype(float)


def a2_chandelier(prices, sig_base, mult=3.0, atr_n=22):
    """持仓期间 HHV(close)-mult*ATR 收盘跌破 → 离场（次日开盘执行）。"""
    close = prices['close']
    pc = close.shift(1)
    tr = pd.concat([prices['high'] - prices['low'], (prices['high'] - pc).abs(),
                    (prices['low'] - pc).abs()], axis=1).max(axis=1)
    atr = tr.rolling(atr_n).mean()
    sig = sig_base.copy().fillna(0)
    hh = None
    out = np.zeros(len(close))
    for i in range(len(close)):
        if sig.iloc[i] > 0:
            hh = close.iloc[i] if hh is None else max(hh, close.iloc[i])
            stop = hh - mult * atr.iloc[i]
            out[i] = 1.0 if close.iloc[i] > stop else 0.0
        else:
            hh = None
            out[i] = 0.0
    return pd.Series(out, index=prices.index)


def a3_pullback(prices, ma_fast=20, ma_slow=60, ma_trend=200, touch_pct=0.0):
    """多头市(MA20>MA60且价>MA200)中，回踩触及MA20(±touch_pct)且收盘收回 → 持有；破MA60离场。"""
    close = prices['close']
    ma20 = close.rolling(ma_fast).mean()
    ma60 = close.rolling(ma_slow).mean()
    ma200 = close.rolling(ma_trend).mean()
    regime = (ma20 > ma60) & (close > ma200)
    n = len(close)
    sig = np.zeros(n)
    pos = False
    for i in range(ma_trend, n):
        if not pos:
            if regime.iloc[i] and close.iloc[i] < close.iloc[i - 1] \
                    and prices['low'].iloc[i] <= ma20.iloc[i] * (1 + touch_pct) \
                    and close.iloc[i] > ma20.iloc[i]:
                pos = True
        else:
            if close.iloc[i] < ma60.iloc[i]:
                pos = False
        sig[i] = 1.0 if pos else 0.0
    return pd.Series(sig, index=prices.index)


def a4_crash_off(prices, base_fn, base_p, vol_n=20, vol_med_n=250):
    """高波动下跌段（价<MA60 且 20日波动>过去250日中位）强制空仓，叠加在基础信号上。"""
    base = base_fn(etf, **base_p)
    close = prices['close']
    ma60 = close.rolling(60).mean()
    vol = close.pct_change().rolling(vol_n).std()
    vmed = vol.rolling(vol_med_n).median()
    crash = (close < ma60) & (vol > vmed)
    return (base * (~crash)).astype(float)


print('基准:')
macd0 = st.macd_trend(etf, **MACD_P)
print('  MACD 全样本:', fmt(run_backtest(etf, macd0, **BT)['stats']))
print('  MACD OOS  :', fmt(run_backtest(etf.loc[OOS_START:OOS_END], macd0.loc[OOS_START:OOS_END], **BT)['stats']))

print('\n=== A1 月线动量过滤（假设检验，OOS 单次评估）===')
for m in (1, 3):
    for name, fn, p in (('MACD', st.macd_trend, MACD_P), ('双均线', st.dual_ma, DUAL_P)):
        sig = a1_mom_filter(fn, p, m).loc[OOS_START:OOS_END]
        s = run_backtest(etf.loc[OOS_START:OOS_END], sig, **BT)['stats']
        print(f'A1({m}月) × {name} OOS: {fmt(s)}')

print('\n=== A2 吊灯止损 × MACD（OOS 单次评估）===')
for mult in (2.5, 3.0, 3.5):
    sig = a2_chandelier(etf.loc[:OOS_END], macd0.loc[:OOS_END], mult=mult).loc[OOS_START:OOS_END]
    s = run_backtest(etf.loc[OOS_START:OOS_END], sig, **BT)['stats']
    print(f'A2 吊灯{mult}×ATR × MACD OOS: {fmt(s)}')

print('\n=== A3 趋势回踩入场（固定参数，IS/OOS 均报）===')
sig3 = a3_pullback(etf)
s_is = run_backtest(etf.loc[IS_START:IS_END], sig3.loc[IS_START:IS_END], **BT)['stats']
s_oos = run_backtest(etf.loc[OOS_START:OOS_END], sig3.loc[OOS_START:OOS_END], **BT)['stats']
print(f'A3 回踩入场 IS : {fmt(s_is)}')
print(f'A3 回踩入场 OOS: {fmt(s_oos)}')
au = audit_lookahead(etf, a3_pullback, {})
print(f'  未来函数审计: {au["ok"]} (mismatch={len(au["mismatches"])})')

print('\n=== A4 高波下跌空仓 × MACD（OOS 单次评估）===')
sig4 = a4_crash_off(etf.loc[:OOS_END], st.macd_trend, MACD_P).loc[OOS_START:OOS_END]
s4 = run_backtest(etf.loc[OOS_START:OOS_END], sig4, **BT)['stats']
print(f'A4 × MACD OOS: {fmt(s4)}')
