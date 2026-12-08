# -*- coding: utf-8 -*-
"""11_run_combos.py — 波动率目标仓位 + 成本滑点敏感性 + 参数扰动稳健性 + 执行口径对照。"""
import json
import os
import numpy as np
import pandas as pd

from backtest import run_backtest
import strategies as st
from data_loader import load_588200

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'output')
os.makedirs(OUT, exist_ok=True)

etf = load_588200()
OOS_START, OOS_END = '2024-07-01', '2026-12-07'
oos_px = etf.loc[OOS_START:OOS_END]

BASE = {
    'dual_ma': (st.dual_ma, dict(fast=5, slow=60, trend_ma=0, use_trend_filter=False)),
    'macd': (st.macd_trend, dict(fast=12, slow=26, signal_n=9, zero_filter=False)),
    'donchian': (st.donchian, dict(entry=55, exit_=10, atr_mult=2.0, atr_n=14)),
}
BT = dict(exec_at='open', commission=0.0001, slippage=0.0005)


def fmt(s):
    return (f"年化{s['annual_return']:+.1%} 夏普{s['sharpe']:.2f} 回撤{s['max_drawdown']:+.1%} "
            f"暴露{s['avg_exposure']:.0%} 换手{s['turnover_per_year']:.1f}")


def sig_oos(name):
    fn, params = BASE[name]
    return fn(etf.loc[:OOS_END], **params).loc[OOS_START:OOS_END]


results = {}

# ---- 1) 波动率目标仓位 ----
print('=== 波动率目标仓位（OOS）===')
for name in BASE:
    base = sig_oos(name)
    for tv in (0.20, 0.30):
        sig = st.vol_target(base, etf.loc[:OOS_END], target_vol=tv, lookback=20)
        sig = sig.loc[OOS_START:OOS_END]
        res = run_backtest(oos_px, sig, **BT)
        s = res['stats']
        results[f'voltarget_{name}_{tv}'] = s
        print(f'{name} 目标波动{tv:.0%}: {fmt(s)}')

# ---- 2) 成本/滑点敏感性 ----
print('\n=== 成本滑点敏感性（OOS）===')
for name in BASE:
    sig = sig_oos(name)
    for comm, slip in ((0.0001, 0.0005), (0.0003, 0.0005), (0.0001, 0.001), (0.0001, 0.002)):
        res = run_backtest(oos_px, sig, exec_at='open', commission=comm, slippage=slip)
        s = res['stats']
        print(f'{name} 佣金{comm:.2%} 滑点{slip:.2%}: 年化{s["annual_return"]:+.1%} 夏普{s["sharpe"]:.2f}')

# ---- 3) 参数扰动 ----
print('\n=== 参数扰动（OOS）===')
PERT = {
    'dual_ma': [dict(fast=f, slow=s, trend_ma=t, use_trend_filter=t > 0)
                for f in (3, 5, 10) for s in (30, 60) for t in (0, 200)],
    'macd': [dict(fast=12, slow=26, signal_n=9, zero_filter=z) for z in (True, False)],
    'donchian': [dict(entry=e, exit_=x, atr_mult=m, atr_n=14)
                 for e in (20, 55) for x in (10, 20) for m in (2.0, 3.0)],
}
for name, grid in PERT.items():
    fn, _ = BASE[name]
    rows = []
    for p in grid:
        sig = fn(etf.loc[:OOS_END], **p).loc[OOS_START:OOS_END]
        res = run_backtest(oos_px, sig, **BT)
        s = res['stats']
        rows.append((p, s['annual_return'], s['sharpe'], s['max_drawdown']))
    df = pd.DataFrame(rows, columns=['params', 'ann', 'sharpe', 'mdd'])
    print(f'{name}: 年化区间[{df.ann.min():+.0%},{df.ann.max():+.0%}] 中位{df.ann.median():+.0%} '
          f'| 夏普区间[{df.sharpe.min():.2f},{df.sharpe.max():.2f}] 中位{df.sharpe.median():.2f} '
          f'| 回撤最深{df.mdd.min():.1%} | 全部正年化={bool((df.ann > 0).all())}')

# ---- 4) 执行口径对照（t+1收盘成交）----
print('\n=== 执行口径对照（t+1 收盘成交，OOS）===')
for name in BASE:
    sig = sig_oos(name)
    res = run_backtest(oos_px, sig, exec_at='close',
                       commission=BT['commission'], slippage=BT['slippage'])
    s = res['stats']
    print(f'{name}: {fmt(s)}')

with open(os.path.join(OUT, 'results_robust.json'), 'w', encoding='utf-8') as f:
    json.dump({k: {kk: (float(vv) if isinstance(vv, (int, float, np.floating)) else vv)
                   for kk, vv in v.items()} for k, v in results.items()},
              f, ensure_ascii=False, indent=1, default=str)
print('\n[saved] output/results_robust.json')
