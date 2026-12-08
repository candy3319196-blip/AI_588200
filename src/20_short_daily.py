# -*- coding: utf-8 -*-
"""20_short_daily.py — 日线级短线策略（持有1~3天，全部T+1合规）。
入口=信号日次日开盘或当日尾盘，出口=次日开盘/收盘，禁止当日回转。"""
import os
import numpy as np
import pandas as pd

from data_loader import load_588200

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
etf = load_588200()
O = etf['open']
C = etf['close']
H = etf['high']
L = etf['low']
V = etf['volume']
IDX = list(etf.index)
COST = 0.0001 + 0.0005  # 单边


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
    return {'n': len(rs), 'total': eq - 1, 'ann': ann, 'win': (rs > 0).mean(),
            'mean': rs.mean(), 'worst': rs.min(), 'best': rs.max(), 'mdd': dd,
            'sharpe': rs.mean() / rs.std() * np.sqrt(len(rs) / years) if rs.std() > 0 else np.nan}


def next_open(i, k=1):
    return IDX[min(i + k, len(IDX) - 1)]


def close_of(i, k):
    return IDX[min(i + k, len(IDX) - 1)]


def gen_trades(entries_idx, entry_mode, exit_mode, hold=2):
    """entry_mode: 'open1'=次日开盘 'close0'=当日尾盘; exit_mode: 'open1'=信号日次日开盘 'closeK'=固定K日收盘 'close1'"""
    trades = []
    for i in entries_idx:
        if entry_mode == 'open1':
            ei = i + 1
            entry_px = O.iloc[ei]
            base = ei
        else:
            ei = i
            entry_px = C.iloc[i]
            base = i
        if ei >= len(IDX) - 1:
            continue
        if exit_mode == 'open1':
            xi = base + 1
            exit_px = O.iloc[xi]
        elif exit_mode == 'open2':
            xi = base + 2
            exit_px = O.iloc[xi]
        else:  # closeK
            xi = base + hold
            exit_px = C.iloc[xi]
        if xi >= len(IDX):
            continue
        trades.append({'entry': IDX[ei], 'exit': IDX[xi], 'entry_px': entry_px, 'exit_px': exit_px})
    return trades


def rsi(close, n=2):
    d = close.diff()
    up = d.clip(lower=0).rolling(n).mean()
    dn = (-d.clip(upper=0)).rolling(n).mean()
    return 100 * up / (up + dn)


def vol_pct(close, n=20):
    return close.pct_change().rolling(n).std() * np.sqrt(252)


def s1_rsi2(buy=10, sell=60, vol_filter=False, vp=0.6):
    r = rsi(C, 2)
    v = vol_pct(C, 20)
    vth = v.rolling(250).quantile(vp)
    entries, exits = [], []
    pos = False
    for i in range(60, len(IDX)):
        if not pos:
            ok = r.iloc[i] < buy
            if vol_filter:
                ok = ok and v.iloc[i] < vth.iloc[i]
            if ok:
                entries.append(i)
                pos = True
        else:
            if r.iloc[i] > sell:
                exits.append(i)
                pos = False
    # 出口：信号日次日开盘（若死叉信号日=入场次日，则顺延一天保证持有≥1日）
    trades = []
    for ei in entries:
        later = [x for x in exits if x >= ei + 1]
        if not later:
            continue
        xi = later[0]
        b_i = ei + 1
        s_i = xi + 1
        if s_i >= len(IDX) or b_i >= len(IDX):
            continue
        if s_i == b_i:
            s_i += 1
        if s_i >= len(IDX):
            continue
        trades.append({'entry': IDX[b_i], 'exit': IDX[s_i], 'entry_px': O.iloc[b_i], 'exit_px': O.iloc[s_i]})
    return trades


def s3_overnight_gap(gap_th=-0.015):
    trades = []
    for i in range(1, len(IDX) - 1):
        gap = O.iloc[i] / C.iloc[i - 1] - 1
        if gap <= gap_th:
            trades.append({'entry': IDX[i], 'exit': IDX[i + 1],
                           'entry_px': O.iloc[i], 'exit_px': O.iloc[i + 1]})
    return trades


def s4_overnight_mom(up_th=0.02, near_high=0.9):
    trades = []
    for i in range(1, len(IDX) - 2):
        rng = (H.iloc[i] - L.iloc[i]) or np.nan
        near = (C.iloc[i] - L.iloc[i]) / rng if rng and rng > 0 else 0
        if C.iloc[i] / C.iloc[i - 1] - 1 >= up_th and near >= near_high:
            # 当日尾盘买入，次日开盘卖出（T+1合规：隔夜持有）
            trades.append({'entry': IDX[i], 'exit': IDX[i + 1],
                           'entry_px': C.iloc[i], 'exit_px': O.iloc[i + 1]})
    return trades


def s6_nr7(hold=2):
    rng = H - L
    trades = []
    for i in range(20, len(IDX) - hold - 1):
        if rng.iloc[i] == rng.iloc[i - 7:i].min():
            if O.iloc[i + 1] > H.iloc[i]:
                b_i, s_i = i + 1, i + 1 + hold
                if s_i >= len(IDX):
                    continue
                # 止损：跌破NR7日低点，次日开盘出
                low_slice = L.iloc[b_i:s_i + 1]
                stop_i = None
                for k in range(b_i, s_i):
                    if low_slice[IDX[k]] < L.iloc[i]:
                        stop_i = k + 1
                        break
                if stop_i is not None and stop_i < len(IDX):
                    trades.append({'entry': IDX[b_i], 'exit': IDX[stop_i],
                                   'entry_px': O.iloc[b_i], 'exit_px': O.iloc[stop_i]})
                else:
                    trades.append({'entry': IDX[b_i], 'exit': IDX[s_i],
                                   'entry_px': O.iloc[b_i], 'exit_px': C.iloc[s_i]})
    return trades


def s5_volume_pullback(vol_ratio=0.8, hold=3, tp=0.01):
    vma5 = V.rolling(5).mean()
    ma10 = C.rolling(10).mean()
    trades = []
    for i in range(20, len(IDX) - hold - 1):
        if C.iloc[i] < C.iloc[i - 1] and C.iloc[i] > ma10.iloc[i] and V.iloc[i] < vol_ratio * vma5.iloc[i]:
            b_i, s_i = i + 1, i + 1 + hold
            if s_i >= len(IDX):
                continue
            entry_px, exit_px = O.iloc[b_i], C.iloc[s_i]
            # 止损：收盘跌破 MA10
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


IS_END = '2024-06-28'
OOS_START = '2024-07-01'
years_full = len(etf) / 252


def eval_strategy(name, trades):
    tr_is = [t for t in trades if t['entry'] <= pd.Timestamp(IS_END)]
    tr_oos = [t for t in trades if t['entry'] >= pd.Timestamp(OOS_START)]
    y_is = len(etf[etf.index <= IS_END]) / 252
    y_oos = len(etf[etf.index >= OOS_START]) / 252
    s_is = stats_from_trades(tr_is, y_is)
    s_oos = stats_from_trades(tr_oos, y_oos)
    print(f'\n=== {name} ===')
    print(f"  IS : n={s_is.get('n',0)} 年化{s_is.get('ann',0):+.1%} 胜率{s_is.get('win',0):.0%} "
          f"单笔均值{s_is.get('mean',0):+.2%} 回撤{s_is.get('mdd',0):.1%}")
    print(f"  OOS: n={s_oos.get('n',0)} 年化{s_oos.get('ann',0):+.1%} 胜率{s_oos.get('win',0):.0%} "
          f"单笔均值{s_oos.get('mean',0):+.2%} 最差{s_oos.get('worst',0):+.1%} 最好{s_oos.get('best',0):+.1%} "
          f"回撤{s_oos.get('mdd',0):.1%} 夏普{s_oos.get('sharpe',0):.2f}")
    return {'name': name, 'is': s_is, 'oos': s_oos, 'oos_trades': tr_oos}


results = []
results.append(eval_strategy('S1 RSI(2) 10/60 无过滤', s1_rsi2(buy=10, sell=60, vol_filter=False)))
results.append(eval_strategy('S2 RSI(2) 10/60 低波过滤(20日波动<60%分位)', s1_rsi2(buy=10, sell=60, vol_filter=True)))
results.append(eval_strategy('S3 跳空低开反弹(开盘低开≥1.5%)', s3_overnight_gap(-0.015)))
results.append(eval_strategy('S4 隔夜动量(涨≥2%且收于高位,尾盘买次日开盘卖)', s4_overnight_mom(0.02, 0.9)))
results.append(eval_strategy('S5 缩量回踩(量<0.8VMA5,收于MA10上)', s5_volume_pullback(0.8, 3, 0.01)))
results.append(eval_strategy('S6 NR7窄幅突破(7日最窄,突破持有2日)', s6_nr7(2)))

# 参数微扰（OOS）
print('\n=== OOS 参数微扰 ===')
print('S1 RSI2 买入阈值5/卖出55:', end=' ')
r = eval_strategy('', s1_rsi2(buy=5, sell=55))['oos']
print(f"n={r['n']} 年化{r['ann']:+.1%} 胜率{r['win']:.0%} 单笔{r['mean']:+.2%}")
print('S3 跳空阈值-1%:', end=' ')
r = eval_strategy('', s3_overnight_gap(-0.01))['oos']
print(f"n={r['n']} 年化{r['ann']:+.1%} 胜率{r['win']:.0%} 单笔{r['mean']:+.2%}")
print('S3 跳空阈值-2%:', end=' ')
r = eval_strategy('', s3_overnight_gap(-0.02))['oos']
print(f"n={r['n']} 年化{r['ann']:+.1%} 胜率{r['win']:.0%} 单笔{r['mean']:+.2%}")
print('S4 涨幅阈值1.5%:', end=' ')
r = eval_strategy('', s4_overnight_mom(0.015, 0.9))['oos']
print(f"n={r['n']} 年化{r['ann']:+.1%} 胜率{r['win']:.0%} 单笔{r['mean']:+.2%}")
