# -*- coding: utf-8 -*-
"""10_event_study.py — 政策事件研究（AR/CAR）+ 事件驱动策略回测。"""
import json
import os
import re
import numpy as np
import pandas as pd

from backtest import run_backtest, yearly_table
import strategies as st
from data_loader import load_588200, load_series

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'output')
os.makedirs(OUT, exist_ok=True)


def parse_calendar(path):
    rows = []
    with open(path, encoding='utf-8') as f:
        for line in f:
            if not line.startswith('| 20') and not line.startswith('| 19'):
                continue
            cells = [c.strip() for c in line.strip().strip('|').split('|')]
            if len(cells) < 6:
                continue
            date_raw, title, cat, senti = cells[0], cells[1], cells[2], cells[3]
            d = re.split(r'[~（(]', date_raw)[0].strip()
            try:
                dt = pd.Timestamp(d)
            except Exception:
                continue
            if '利空' in senti:
                s = -1
            elif '利好' in senti:
                s = 1
            else:
                s = 0
            rows.append({'date': dt, 'title': title, 'cat': cat, 'sentiment': s})
    return pd.DataFrame(rows)


def car_study(ret_etf, ret_bench, events, windows=((0, 0), (0, 1), (0, 5), (0, 10), (0, 20))):
    dates = pd.DatetimeIndex(ret_etf.index)
    out = {}
    for lo, hi in windows:
        cars = []
        for e in events:
            i = dates.searchsorted(e)
            if i + hi >= len(dates) or i < 1:
                continue
            ar = (ret_etf.iloc[i:i + hi + 1] - ret_bench.iloc[i:i + hi + 1]).sum()
            cars.append(ar)
        cars = np.array(cars)
        if len(cars):
            t = cars.mean() / (cars.std(ddof=1) / np.sqrt(len(cars))) if cars.std(ddof=1) > 0 else np.nan
            out[(lo, hi)] = {'n': len(cars), 'mean_car': cars.mean(), 'median': np.median(cars),
                             'win_rate': (cars > 0).mean(), 't': t}
    return out


def main():
    etf = load_588200()
    bench = load_series('000688.csv', 'sh000688_sina.csv').dropna(subset=['close'])
    ret_etf = etf['close'].pct_change().fillna(0.0)
    bench = bench.reindex(etf.index).ffill()
    ret_bench = bench['close'].pct_change().fillna(0.0)

    ev = parse_calendar(os.path.join(ROOT, 'docs', '政策事件日历.md'))
    ev = ev[(ev['date'] >= etf.index[0]) & (ev['date'] <= etf.index[-1])]
    print(f'样本期内事件总数={len(ev)}  利好={len(ev[ev.sentiment==1])} 利空={len(ev[ev.sentiment==-1])}')

    good = ev[ev.sentiment == 1]['date'].tolist()
    bad = ev[ev.sentiment == -1]['date'].tolist()

    print('\n=== 利好事件 AR(相对科创50) ===')
    gs = car_study(ret_etf, ret_bench, good)
    for k, v in gs.items():
        print(f"窗口{k}: n={v['n']:2d} 平均CAR={v['mean_car']:+.2%} 中位={v['median']:+.2%} "
              f"正收益占比={v['win_rate']:.0%} t={v['t']:+.2f}")
    print('\n=== 利空事件 AR(相对科创50) ===')
    bs = car_study(ret_etf, ret_bench, bad)
    for k, v in bs.items():
        print(f"窗口{k}: n={v['n']:2d} 平均CAR={v['mean_car']:+.2%} 中位={v['median']:+.2%} "
              f"负收益占比={1-v['win_rate']:.0%} t={v['t']:+.2f}")

    # ---- P1 事件持有策略（IS寻优 -> OOS评估）----
    IS_START, IS_END = '2022-10-26', '2024-06-28'
    OOS_START, OOS_END = '2024-07-01', '2026-12-07'
    BT = dict(exec_at='open', commission=0.0001, slippage=0.0005)
    good_is = [d for d in good if d <= pd.Timestamp(IS_END)]
    print(f'\nIS期利好事件数={len(good_is)}')

    best = None
    for hd in (5, 10, 20):
        for tm in (0, 60):
            sig = st.event_hold(etf.loc[:IS_END], good_is, hold_days=hd, trend_ma=tm)
            res = run_backtest(etf.loc[IS_START:IS_END], sig, **BT)
            score = res['stats']['calmar']
            if score is None or (isinstance(score, float) and np.isnan(score)):
                score = -np.inf
            if best is None or score > best[0]:
                best = (score, dict(hold_days=hd, trend_ma=tm))
    p1_params = best[1]
    print(f'P1 最优参数(IS): {p1_params}  IS卡玛={best[0]:.2f}')
    good_oos = [d for d in good if d <= pd.Timestamp(OOS_END)]
    sig_oos = st.event_hold(etf.loc[:OOS_END], good_oos, **p1_params).loc[OOS_START:OOS_END]
    p1_oos = run_backtest(etf.loc[OOS_START:OOS_END], sig_oos, **BT)
    s = p1_oos['stats']
    print(f"P1 OOS: 年化{s['annual_return']:+.1%} 夏普{s['sharpe']:.2f} 回撤{s['max_drawdown']:+.1%} "
          f"暴露{s['avg_exposure']:.0%} 交易{s['n_trades']}")

    # ---- 组合：趋势(样本内已定参) + 事件增强（无门控 vs MA60门控）----
    base_params = {'dual_ma': dict(fast=5, slow=60, trend_ma=0, use_trend_filter=False),
                   'macd': dict(fast=12, slow=26, signal_n=9, zero_filter=False),
                   'donchian': dict(entry=55, exit_=10, atr_mult=2.0, atr_n=14)}
    combo = {}
    for name, bp in base_params.items():
        fn = getattr(st, name if name != 'macd' else 'macd_trend')
        base_sig = fn(etf.loc[:OOS_END], **bp).loc[OOS_START:OOS_END]
        ev_sig = st.event_hold(etf.loc[:OOS_END], good_oos, **p1_params).loc[OOS_START:OOS_END]
        ev_gated = st.event_hold(etf.loc[:OOS_END], good_oos,
                                 hold_days=p1_params['hold_days'], trend_ma=60).loc[OOS_START:OOS_END]
        for tag, evl in (('plain', ev_sig), ('gated', ev_gated)):
            merged = base_sig.combine(evl, max)
            res = run_backtest(etf.loc[OOS_START:OOS_END], merged, **BT)
            s = res['stats']
            combo[f'{name}_{tag}'] = {k: (float(v) if isinstance(v, (int, float, np.floating)) else v) for k, v in s.items()}
            print(f"趋势+事件[{name}/{tag}] OOS: 年化{s['annual_return']:+.1%} 夏普{s['sharpe']:.2f} "
                  f"回撤{s['max_drawdown']:+.1%} 换手{s['turnover_per_year']:.1f}")

    # ---- P5 利空规避（固定5日，假设检验式OOS评估）----
    print('\n=== P5 利空事件规避5日（OOS）===')
    for name, bp in base_params.items():
        fn = getattr(st, name if name != 'macd' else 'macd_trend')
        base_sig = fn(etf.loc[:OOS_END], **bp).loc[OOS_START:OOS_END]
        avoid = st.risk_avoid(base_sig, etf.loc[:OOS_END], bad, avoid_days=5).loc[OOS_START:OOS_END]
        res = run_backtest(etf.loc[OOS_START:OOS_END], avoid, **BT)
        s = res['stats']
        print(f"{name}: 年化{s['annual_return']:+.1%} 夏普{s['sharpe']:.2f} 回撤{s['max_drawdown']:+.1%} 交易{s['n_trades']}")

    with open(os.path.join(OUT, 'results_event.json'), 'w', encoding='utf-8') as f:
        json.dump({'good_car': {str(k): v for k, v in gs.items()},
                   'bad_car': {str(k): v for k, v in bs.items()},
                   'p1_params': p1_params,
                   'p1_oos': {k: (float(v) if isinstance(v, (int, float, np.floating)) else v)
                              for k, v in p1_oos['stats'].items()},
                   'combo': combo}, f, ensure_ascii=False, indent=1, default=str)
    print('\n[saved] output/results_event.json')


if __name__ == '__main__':
    main()
