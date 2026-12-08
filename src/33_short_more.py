# -*- coding: utf-8 -*-
"""33_short_more.py — 短线新策略：底仓回踩增持T/缩量新低衰竭/放量突破/高开回落。"""
import os
import numpy as np
import pandas as pd

import strategies as st
from data_loader import load_588200

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
etf = load_588200()
O = etf['open']
C = etf['close']
H = etf['high']
L = etf['low']
V = etf['volume']
IDX = list(etf.index)
COST = 0.0001 + 0.0005
OOS_START = '2024-07-01'
OOS_END = '2026-12-08'


def stats_trades(trades, years):
    if not trades:
        return {'n': 0}
    eq, curve, rs = 1.0, [1.0], []
    for t in trades:
        r = t['exit_px'] / t['entry_px'] * (1 - COST) ** 2 - 1
        rs.append(r)
        eq *= (1 + r)
        curve.append(eq)
    rs = np.array(rs)
    curve = np.array(curve)
    mdd = (curve / np.maximum.accumulate(curve) - 1).min()
    ann = eq ** (1 / years) - 1
    return {'n': len(rs), 'ann': ann, 'win': (rs > 0).mean(), 'mean': rs.mean(),
            'worst': rs.min(), 'mdd': mdd,
            'sharpe': rs.mean() / rs.std() * np.sqrt(len(rs) / years) if rs.std() > 0 else np.nan}


def oos_report(name, trades):
    tr = [t for t in trades if t['entry'] >= pd.Timestamp(OOS_START)]
    y = len(etf[etf.index >= OOS_START]) / 252
    s = stats_trades(tr, y)
    print(f'{name}: n={s.get("n", 0)} 年化{s.get("ann", 0):+.1%} 胜率{s.get("win", 0):.0%} '
          f'单笔{s.get("mean", 0):+.2%} 最差{s.get("worst", 0):+.1%} 回撤{s.get("mdd", 0):.1%} '
          f'夏普{s.get("sharpe", 0):.2f}')


def b1_base_t(macd_scale=0.2, tp=0.015, hold=3):
    """底仓(MACD持仓)内缩量回踩增持→反弹减回，输出每日目标仓位(1或1.2)与T交易明细。"""
    macd = st.macd_trend(etf, fast=12, slow=26, signal_n=9, zero_filter=False)
    vma5 = V.rolling(5).mean()
    ma10 = C.rolling(10).mean()
    t_active = np.zeros(len(IDX))
    t_entry = None
    for i in range(20, len(IDX)):
        if macd.iloc[i] > 0:
            if t_entry is None and C.iloc[i] < C.iloc[i - 1] and C.iloc[i] > ma10.iloc[i] \
                    and V.iloc[i] < 0.8 * vma5.iloc[i]:
                t_entry = (i, C.iloc[i])
            elif t_entry is not None:
                j, px = t_entry
                if i - j >= hold or C.iloc[i] / px - 1 >= tp:
                    t_entry = None
        else:
            t_entry = None
        if t_entry is not None:
            t_active[i] = 1.0
    sig = macd * (1 + macd_scale * t_active)
    # T交易明细：增持日次日开盘买、触发日次日开盘卖（简化统计）
    t_trades = []
    t_entry = None
    for i in range(20, len(IDX)):
        if macd.iloc[i] > 0:
            if t_entry is None and C.iloc[i] < C.iloc[i - 1] and C.iloc[i] > ma10.iloc[i] \
                    and V.iloc[i] < 0.8 * vma5.iloc[i]:
                t_entry = (i, O.iloc[min(i + 1, len(IDX) - 1)])
            elif t_entry is not None:
                j, px = t_entry
                if i - j >= hold or C.iloc[i] / C.iloc[j] - 1 >= tp:
                    t_trades.append({'entry': IDX[min(j + 1, len(IDX) - 1)], 'exit': IDX[min(i + 1, len(IDX) - 1)],
                                     'entry_px': px, 'exit_px': O.iloc[min(i + 1, len(IDX) - 1)]})
                    t_entry = None
        else:
            t_entry = None
    return sig, t_trades


def b2_exhaustion(vol_ratio=0.7, hold=2):
    trades = []
    vma5 = V.rolling(5).mean()
    low20 = L.rolling(20).min().shift(1)
    for i in range(25, len(IDX) - hold - 1):
        if C.iloc[i] < low20.iloc[i] and V.iloc[i] < vol_ratio * vma5.iloc[i]:
            b_i, s_i = i + 1, i + 1 + hold
            if s_i >= len(IDX):
                continue
            trades.append({'entry': IDX[b_i], 'exit': IDX[s_i],
                           'entry_px': O.iloc[b_i], 'exit_px': C.iloc[s_i]})
    return trades


def b3_vol_breakout(vol_ratio=1.5, hold=3):
    trades = []
    vma5 = V.rolling(5).mean()
    high20 = H.rolling(20).max().shift(1)
    for i in range(25, len(IDX) - hold - 1):
        if C.iloc[i] > high20.iloc[i] and V.iloc[i] > vol_ratio * vma5.iloc[i]:
            b_i, s_i = i + 1, i + 1 + hold
            if s_i >= len(IDX):
                continue
            # 止损：收盘跌破突破日低点
            stop = None
            for k in range(b_i, s_i):
                if C.iloc[k] < L.iloc[i]:
                    stop = k
                    break
            if stop is not None:
                trades.append({'entry': IDX[b_i], 'exit': IDX[stop + 1],
                               'entry_px': O.iloc[b_i], 'exit_px': O.iloc[stop + 1]})
            else:
                trades.append({'entry': IDX[b_i], 'exit': IDX[s_i],
                               'entry_px': O.iloc[b_i], 'exit_px': C.iloc[s_i]})
    return trades


def b4_gap_fade(gap_th=0.015):
    """高开≥1.5%：开盘卖（对底仓减），次日开盘买回。P&L口径=卖-买。"""
    trades = []
    for i in range(1, len(IDX) - 1):
        gap = O.iloc[i] / C.iloc[i - 1] - 1
        if gap >= gap_th:
            trades.append({'entry': IDX[i], 'exit': IDX[i + 1],
                           'entry_px': O.iloc[i], 'exit_px': O.iloc[i + 1],
                           'short': True})
    # 转成收益：卖价/买回价 - 1 - 成本
    out = []
    for t in trades:
        r = t['entry_px'] / t['exit_px'] * (1 - COST) ** 2 - 1
        out.append({'entry': t['entry'], 'exit': t['exit'], 'entry_px': t['entry_px'],
                    'exit_px': t['exit_px'], 'ret': r})
    return out


def report_b4(name, out):
    tr = [t for t in out if t['entry'] >= pd.Timestamp(OOS_START)]
    if not tr:
        print(f'{name}: 无交易')
        return
    rs = np.array([t['ret'] for t in tr])
    y = len(etf[etf.index >= OOS_START]) / 252
    eq = (1 + rs).prod()
    ann = eq ** (1 / y) - 1
    print(f'{name}: n={len(rs)} 年化{ann:+.1%} 胜率{(rs > 0).mean():.0%} 单笔{rs.mean():+.2%} '
          f'最差{rs.min():+.1%}')


def main():
    print('=== B1 底仓回踩增持T（MACD持仓期内，缩量回踩+20%仓位，+1.5%或3日减回）===')
    sig, t_trades = b1_base_t()
    from backtest import run_backtest
    macd0 = st.macd_trend(etf, fast=12, slow=26, signal_n=9, zero_filter=False)
    BT = dict(exec_at='open', commission=0.0001, slippage=0.0005)
    s0 = run_backtest(etf.loc[OOS_START:OOS_END], macd0.loc[OOS_START:OOS_END], **BT)['stats']
    s1 = run_backtest(etf.loc[OOS_START:OOS_END], sig.loc[OOS_START:OOS_END], **BT)['stats']
    print(f"  纯MACD OOS: 年化{s0['annual_return']:+.1%} 夏普{s0['sharpe']:.2f} 回撤{s0['max_drawdown']:.1%}")
    print(f"  MACD+T  OOS: 年化{s1['annual_return']:+.1%} 夏普{s1['sharpe']:.2f} 回撤{s1['max_drawdown']:.1%}")
    print(f"  T增强增量(引擎口径,仓位>100%被截断,参考): 年化Δ={s1['annual_return'] - s0['annual_return']:+.1%}")
    oos_report('  T交易本身(OOS)', t_trades)
    # T 子账户口径：20% 增持额度，T 收益按 0.2 权重复利
    tr = [t for t in t_trades if t['entry'] >= pd.Timestamp(OOS_START)]
    rs = [t['exit_px'] / t['entry_px'] * (1 - COST) ** 2 - 1 for t in tr]
    if rs:
        t_eq = float(np.prod([1 + 0.2 * r for r in rs]))
        y = len(etf[etf.index >= OOS_START]) / 252
        t_ann = t_eq ** (1 / y) - 1
        print(f'  T子账户(20%额度复利): 累计{t_eq - 1:+.1%} 年化{t_ann:+.1%} '
              f'→ 相当于底仓年化降本 ≈ {0.2 * t_ann / 1:+.1%}（按20%增持额）')

    print('\n=== B2 缩量新低恐慌衰竭反弹 ===')
    oos_report('B2 量<0.7×VMA5 持2日', b2_exhaustion(0.7, 2))
    oos_report('B2 量<0.5×VMA5 持2日', b2_exhaustion(0.5, 2))

    print('\n=== B3 放量突破20日新高 ===')
    oos_report('B3 量>1.5×VMA5 持3日', b3_vol_breakout(1.5, 3))
    oos_report('B3 量>2.0×VMA5 持3日', b3_vol_breakout(2.0, 3))

    print('\n=== B4 高开回落(隔夜fade) ===')
    report_b4('B4 高开≥1.5% 开盘卖次日买回', b4_gap_fade(0.015))
    report_b4('B4 高开≥2%', b4_gap_fade(0.02))


if __name__ == '__main__':
    main()
