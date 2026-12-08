# -*- coding: utf-8 -*-
"""26_short_final.py — 短线策略最终校验：RSI2加止损、S5参数稳健性。"""
import os
import numpy as np
import pandas as pd

from data_loader import load_588200

etf = load_588200()
O = etf['open']
C = etf['close']
H = etf['high']
L = etf['low']
V = etf['volume']
IDX = list(etf.index)
COST = 0.0001 + 0.0005
OOS_START = '2024-07-01'


def stats_from_trades(trades, years):
    if not trades:
        return {'n': 0}
    eq = 1.0
    curve = [1.0]
    rs = []
    for t in trades:
        r = t['exit_px'] / t['entry_px'] * (1 - COST) ** 2 - 1
        rs.append(r)
        eq *= (1 + r)
        curve.append(eq)
    rs = np.array(rs)
    curve = np.array(curve)
    dd = (curve / np.maximum.accumulate(curve) - 1).min()
    ann = eq ** (1 / years) - 1
    return {'n': len(rs), 'ann': ann, 'win': (rs > 0).mean(), 'mean': rs.mean(),
            'worst': rs.min(), 'best': rs.max(), 'mdd': dd,
            'sharpe': rs.mean() / rs.std() * np.sqrt(len(rs) / years) if rs.std() > 0 else np.nan}


def rsi2_series(n=2):
    d = C.diff()
    up = d.clip(lower=0).rolling(n).mean()
    dn = (-d.clip(upper=0)).rolling(n).mean()
    return 100 * up / (up + dn)


def s1_stop(buy=10, sell=60, stop=-0.03):
    r = rsi2_series(2)
    trades = []
    pos, b_i, entry_px = False, None, None
    for i in range(60, len(IDX)):
        if not pos:
            if r.iloc[i] < buy:
                pos = True
                b_i = i + 1
                entry_px = O.iloc[b_i] if b_i < len(IDX) else None
        else:
            hit = r.iloc[i] > sell or (entry_px and C.iloc[i] / entry_px - 1 < stop)
            if hit:
                s_i = i + 1
                if s_i < len(IDX) and b_i is not None and s_i > b_i:
                    trades.append({'entry': IDX[b_i], 'exit': IDX[s_i],
                                   'entry_px': O.iloc[b_i], 'exit_px': O.iloc[s_i]})
                pos = False
    return trades


def s1_plain(buy=10, sell=60):
    r = rsi2_series(2)
    trades = []
    pos, b_i = False, None
    for i in range(60, len(IDX)):
        if not pos:
            if r.iloc[i] < buy:
                pos = True
                b_i = i + 1
        else:
            if r.iloc[i] > sell:
                s_i = i + 1
                if s_i < len(IDX) and b_i is not None and s_i > b_i:
                    trades.append({'entry': IDX[b_i], 'exit': IDX[s_i],
                                   'entry_px': O.iloc[b_i], 'exit_px': O.iloc[s_i]})
                pos = False
    return trades


def s5(vr=0.8, hold=3):
    vma5 = V.rolling(5).mean()
    ma10 = C.rolling(10).mean()
    trades = []
    for i in range(20, len(IDX) - hold - 1):
        if C.iloc[i] < C.iloc[i - 1] and C.iloc[i] > ma10.iloc[i] and V.iloc[i] < vr * vma5.iloc[i]:
            b_i, s_i = i + 1, i + 1 + hold
            if s_i >= len(IDX):
                continue
            entry_px, exit_px = O.iloc[b_i], C.iloc[s_i]
            stop = None
            for k in range(b_i, s_i):
                if C.iloc[k] < ma10.iloc[k]:
                    stop = k
                    break
            if stop is not None:
                exit_px = O.iloc[stop + 1]
                s_i = stop + 1
            trades.append({'entry': IDX[b_i], 'exit': IDX[s_i], 'entry_px': entry_px, 'exit_px': exit_px})
    return trades


def oos_stats(name, trades):
    tr = [t for t in trades if t['entry'] >= pd.Timestamp(OOS_START)]
    y = len(etf[etf.index >= OOS_START]) / 252
    s = stats_from_trades(tr, y)
    print(f'{name}: n={s.get("n", 0)} 年化{s.get("ann", 0):+.1%} 胜率{s.get("win", 0):.0%} '
          f'单笔{s.get("mean", 0):+.2%} 最差{s.get("worst", 0):+.1%} 最好{s.get("best", 0):+.1%} '
          f'回撤{s.get("mdd", 0):.1%} 夏普{s.get("sharpe", 0):.2f}')


print('=== RSI(2) 止损版（OOS）===')
oos_stats('S1 原版 10/60', s1_plain(10, 60))
oos_stats('S1 止损3% 10/60', s1_stop(10, 60, -0.03))
oos_stats('S1 止损3% 5/55', s1_stop(5, 55, -0.03))
oos_stats('S1 止损2% 5/55', s1_stop(5, 55, -0.02))

print('\n=== S5 缩量回踩参数稳健性（OOS）===')
for vr in (0.6, 0.8, 1.0):
    for hd in (2, 3, 5):
        oos_stats(f'S5 量比{vr} 持有{hd}日', s5(vr, hd))
