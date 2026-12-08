# -*- coding: utf-8 -*-
"""09_run_tech.py — 技术面策略回测：样本内寻优 + 样本外评估 + walk-forward + 未来函数审计。"""
import json
import os
import numpy as np
import pandas as pd

from backtest import run_backtest, walk_forward, audit_lookahead, yearly_table
import strategies as st
from data_loader import load_588200

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'output')
os.makedirs(OUT, exist_ok=True)

etf = load_588200()
print('ETF:', etf.index[0].date(), '->', etf.index[-1].date(), len(etf))

IS_START, IS_END = '2022-10-26', '2024-06-28'
OOS_START, OOS_END = '2024-07-01', '2026-12-07'
BT = dict(exec_at='open', commission=0.0001, slippage=0.0005)

GRIDS = {
    'dual_ma': [dict(fast=f, slow=s, trend_ma=t, use_trend_filter=t > 0)
                for f in (5, 10, 20) for s in (30, 60) for t in (0, 200)],
    'macd': [dict(fast=12, slow=26, signal_n=9, zero_filter=z) for z in (True, False)],
    'donchian': [dict(entry=e, exit_=x, atr_mult=m, atr_n=14)
                 for e in (20, 55) for x in (10, 20) for m in (2.0, 3.0)],
    'rsi_mr': [dict(rsi_n=2, buy_below=b, sell_above=s, regime_ma=r)
               for b in (5, 10) for s in (60, 65, 70) for r in (60, 120)],
    'boll_mr': [dict(n=20, k=2.0, bw_lookback=250, bw_pct_th=t) for t in (0.3, 0.5)],
}
FNS = {'dual_ma': st.dual_ma, 'macd': st.macd_trend, 'donchian': st.donchian,
       'rsi_mr': st.rsi_mr, 'boll_mr': st.boll_mr}


def fmt(s):
    return (f"年化{s['annual_return']:7.1%} 夏普{s['sharpe']:5.2f} 卡玛{s['calmar']:5.2f} "
            f"回撤{s['max_drawdown']:7.1%} 换手{s['turnover_per_year']:5.1f} 交易{s['n_trades']:3d}")


# 基准：买入持有
bh = run_backtest(etf, pd.Series(1.0, index=etf.index), **BT)
print('\n[基准 买入持有 全样本]', fmt(bh['stats']))
bh_oos = run_backtest(etf.loc[OOS_START:OOS_END], pd.Series(1.0, index=etf.loc[OOS_START:OOS_END].index), **BT)
print('[基准 买入持有 OOS]', fmt(bh_oos['stats']))

results = {}
for name, grid in GRIDS.items():
    wf = walk_forward(etf, FNS[name], grid, IS_START, IS_END, OOS_START, OOS_END,
                      metric='calmar', **BT)
    audit = audit_lookahead(etf, FNS[name], wf['best_params'])
    is_s = wf['is']['stats']
    oos_s = wf['oos']['stats']
    exp_ret = [e['stats']['total_return'] for e in wf['expanding']]
    exp_pos = sum(1 for r in exp_ret if r > 0) / len(exp_ret) if exp_ret else np.nan
    results[name] = {
        'best_params': wf['best_params'],
        'is': {k: (float(v) if isinstance(v, (int, float, np.floating)) and not isinstance(v, bool) else v)
               for k, v in is_s.items()},
        'oos': {k: (float(v) if isinstance(v, (int, float, np.floating)) and not isinstance(v, bool) else v)
                for k, v in oos_s.items()},
        'expanding_win_rate': exp_pos,
        'lookahead_ok': audit['ok'],
        'lookahead_mismatches': [str(d.date()) for d in audit['mismatches']],
    }
    print(f"\n=== {name} 最优参数 {wf['best_params']} ===")
    print(f"  IS : {fmt(is_s)}")
    print(f"  OOS: {fmt(oos_s)}")
    print(f"  扩展窗口季度盈利占比={exp_pos:.0%}  未来函数审计={audit['ok']} (mismatch={len(audit['mismatches'])})")
    yt = yearly_table(wf['oos']['equity'])
    print(yt.to_string(index=False))

with open(os.path.join(OUT, 'results_tech.json'), 'w', encoding='utf-8') as f:
    json.dump(results, f, ensure_ascii=False, indent=1, default=str)
print('\n[saved] output/results_tech.json')
