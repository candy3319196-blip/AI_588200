# -*- coding: utf-8 -*-
"""18_trade_frequency.py — 当前策略（MACD核心+分级加仓+波动率目标）的交易频率分析。"""
import os
import numpy as np
import pandas as pd

import strategies as st
from data_loader import load_588200

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OOS_START = '2024-07-01'

etf = load_588200()
print(f'样本: {etf.index[0].date()} ~ {etf.index[-1].date()} ({len(etf)} 交易日)\n')


def cross_count(cond_series):
    """True 状态的上沿次数（0->1）。"""
    s = cond_series.astype(int)
    return int((s.diff() == 1).sum())


def summary_by_year(events, label):
    s = pd.Series(1, index=events)
    by_year = s.groupby(s.index.year).count()
    return by_year


# ================= 1) MACD 信号频率与持有周期 =================
sig = st.macd_trend(etf, fast=12, slow=26, signal_n=9, zero_filter=False)
chg = sig.diff().fillna(0)
entries = etf.index[chg == 1]   # 金叉日（收盘信号）
exits = etf.index[chg == -1]    # 死叉日
print('=== 1) MACD(12,26,9) 信号频率 ===')
print(f'金叉(加仓/买入信号)次数: 全样本 {len(entries)}，OOS({OOS_START}后) '
      f'{len(entries[entries >= OOS_START])}')
print(f'死叉(减仓/清仓信号)次数: 全样本 {len(exits)}，OOS {len(exits[exits >= OOS_START])}')
years = sorted(set(etf.index.year))
print('按年份:')
for y in years:
    e = len(entries[entries.year == y])
    x = len(exits[exits.year == y])
    print(f'  {y}: 金叉 {e} 次, 死叉 {x} 次')

# 配对：金叉次日开盘买入 -> 死叉次日开盘卖出
pairs = []
i = 0
open_px = etf['open']
for en in entries:
    # 下一次死叉在 en 之后
    later = exits[exits > en]
    if len(later) == 0:
        break
    ex = later[0]
    buy_i = etf.index.get_loc(en) + 1
    sell_i = etf.index.get_loc(ex) + 1
    if sell_i >= len(etf):
        break
    buy, sell = open_px.iloc[buy_i], open_px.iloc[sell_i]
    hold_days = sell_i - buy_i
    cost = 0.0001 + 0.0005
    ret = sell / buy * (1 - cost) ** 2 - 1
    pairs.append({'entry': en.date(), 'exit': ex.date(), 'hold_days': hold_days, 'ret': ret})
if pairs:
    pf = pd.DataFrame(pairs)
    print(f'\n完整循环数: {len(pf)}（最近一次持仓尚未平仓不计）')
    print(f'单循环持有交易日: 均值 {pf.hold_days.mean():.1f} | 中位 {pf.hold_days.median():.0f} | '
          f'最短 {pf.hold_days.min()} | 最长 {pf.hold_days.max()}')
    print(f'单循环收益(含双边成本0.12%): 均值 {pf.ret.mean():+.1%} | 中位 {pf.ret.median():+.1%} | '
          f'胜率 {(pf.ret > 0).mean():.0%} | 最差 {pf.ret.min():+.1%} | 最好 {pf.ret.max():+.1%}')
    print(f'平均每自然年循环数: {len(pf) / max((etf.index[-1] - etf.index[0]).days / 365.25, 0.1):.1f}')
    print('近5个循环:', pf.tail(5).to_string(index=False))

# ================= 2) 分级加仓触发线历史频率 =================
close = etf['close']
ma5, ma20, ma60, ma200 = (close.rolling(n).mean() for n in (5, 20, 60, 200))
hh55 = etf['high'].rolling(55).max().shift(1)
print('\n=== 2) 加仓路径触发线频率（上穿事件次数，收盘口径）===')
conds = {
    '①收盘上穿MA60(0.951加仓线)': close > ma60,
    '②双均线金叉(MA5上穿MA60)': ma5 > ma60,
    '③突破55日新高(1.230确认线)': close > hh55,
    '暂停线: 收盘下穿MA20(0.876)': close < ma20,
    '风控线: 收盘跌破20日新低(0.763)': close < etf['low'].rolling(20).min().shift(1),
}
for lab, c in conds.items():
    n_all = cross_count(c)
    n_oos = cross_count(c[etf.index >= OOS_START])
    print(f'{lab}: 全样本 {n_all} 次 ({n_all / 4.15:.1f} 次/年) | OOS {n_oos} 次 ({n_oos / 2.44:.1f} 次/年)')

# ================= 3) 波动率目标仓位微调幅度 =================
base = sig
rv = close.pct_change().rolling(20).std() * np.sqrt(252)
scale = (0.30 / rv).clip(0, 1.0).fillna(0)
target = base * scale
d_target = target.diff().abs().fillna(0)
print('\n=== 3) 波动率目标导致的仓位微调（MACD×30%目标）===')
print(f'目标仓位日变动: 均值 {d_target.mean():.1%} | 中位 {d_target.median():.1%} | '
      f'90分位 {d_target.quantile(0.9):.1%} | 最大 {d_target.max():.1%}')
print(f'日变动>2pp 的天数占比: {(d_target > 0.02).mean():.0%} | >5pp: {(d_target > 0.05).mean():.0%}')
wk = target.resample('W-FRI').last().diff().abs()
print(f'若每周五调仓: 周变动均值 {wk.mean():.1%} | 90分位 {wk.quantile(0.9):.1%} | 最大 {wk.max():.1%}')
print(f'目标仓位实际区间: [{target.min():.0%}, {target.max():.0%}]，均值 {target.mean():.0%}')

# ================= 4) Donchian 卫星参考 =================
sig_d = st.donchian(etf, entry=55, exit_=20, atr_mult=2.0, atr_n=14)
chg_d = sig_d.diff().fillna(0)
print('\n=== 4) Donchian 卫星（参考）===')
print(f'全样本信号 {int((chg_d != 0).sum())} 次（约 {(chg_d != 0).sum() / 4.15:.1f} 次/年），'
      f'OOS {int((chg_d[etf.index >= OOS_START] != 0).sum())} 次')
