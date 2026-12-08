# -*- coding: utf-8 -*-
"""12_combo_opt.py — 趋势+事件组合在样本内寻优（事件腿参数），样本外单次评估。"""
import json
import os
import numpy as np
import pandas as pd

from backtest import run_backtest
import strategies as st
from data_loader import load_588200

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'output')

etf = load_588200()
IS_START, IS_END = '2022-10-26', '2024-06-28'
OOS_START, OOS_END = '2024-07-01', '2026-12-07'
BT = dict(exec_at='open', commission=0.0001, slippage=0.0005)

# 事件日历解析
rows = []
with open(os.path.join(ROOT, 'docs', '政策事件日历.md'), encoding='utf-8') as f:
    for line in f:
        if not line.startswith('| 20'):
            continue
        cells = [c.strip() for c in line.strip().strip('|').split('|')]
        if len(cells) < 6:
            continue
        d = cells[0].split('~')[0].split('（')[0].strip()
        try:
            dt = pd.Timestamp(d)
        except Exception:
            continue
        if '利好' in cells[3]:
            rows.append(dt)
good = sorted(set(rows))
good_is = [d for d in good if d <= pd.Timestamp(IS_END)]
good_oos = [d for d in good if d <= pd.Timestamp(OOS_END)]

base_fn = st.dual_ma
base_params = dict(fast=5, slow=60, trend_ma=0, use_trend_filter=False)

best = None
for hd in (5, 10, 20):
    for gate in (0, 60, 200):
        base = base_fn(etf.loc[:IS_END], **base_params)
        ev = st.event_hold(etf.loc[:IS_END], good_is, hold_days=hd, trend_ma=gate)
        sig = base.combine(ev, max)
        res = run_backtest(etf.loc[IS_START:IS_END], sig, **BT)
        score = res['stats']['calmar']
        if score is None or (isinstance(score, float) and np.isnan(score)):
            score = -np.inf
        if best is None or score > best[0]:
            best = (score, dict(hold_days=hd, trend_ma=gate), res)
print(f'组合最优(IS): {best[1]}  IS卡玛={best[0]:.2f}')
print(f"  IS: 年化{best[2]['stats']['annual_return']:+.1%} 夏普{best[2]['stats']['sharpe']:.2f} "
      f"回撤{best[2]['stats']['max_drawdown']:+.1%}")

p = best[1]
base_oos = base_fn(etf.loc[:OOS_END], **base_params).loc[OOS_START:OOS_END]
ev_oos = st.event_hold(etf.loc[:OOS_END], good_oos, **p).loc[OOS_START:OOS_END]
sig_oos = base_oos.combine(ev_oos, max)
res_oos = run_backtest(etf.loc[OOS_START:OOS_END], sig_oos, **BT)
s = res_oos['stats']
print(f'组合 OOS: 年化{s["annual_return"]:+.1%} 夏普{s["sharpe"]:.2f} 回撤{s["max_drawdown"]:+.1%} '
      f'换手{s["turnover_per_year"]:.1f} 交易{s["n_trades"]}')
with open(os.path.join(OUT, 'results_combo.json'), 'w', encoding='utf-8') as f:
    json.dump({'best_params': p,
               'oos': {k: (float(v) if isinstance(v, (int, float, np.floating)) else v)
                       for k, v in s.items()}}, f, ensure_ascii=False, indent=1)
print('[saved] output/results_combo.json')
