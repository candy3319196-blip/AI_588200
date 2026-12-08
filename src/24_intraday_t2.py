# -*- coding: utf-8 -*-
"""24_intraday_t2.py — 顺势做T：开盘区间突破(ORB)与VWAP趋势跟随（底仓T+0合规）。"""
import os
import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OLD = os.path.join(ROOT, 'data', 'jq_minute', '588200_5m_data.csv')
NEW = os.path.join(ROOT, 'data', 'jq_minute', '588200_5m_latest.csv')
COST = 0.0001 + 0.0005


def load_5m():
    old = pd.read_csv(OLD, parse_dates=['date']).set_index('date')
    old[['open', 'high', 'low', 'close']] /= 3.0
    new = pd.read_csv(NEW, index_col=0, parse_dates=True)
    new.index.name = 'date'
    df = pd.concat([old, new]).sort_index()
    return df[~df.index.duplicated(keep='last')]


def daily_vwap(df):
    pv = df['close'] * df['volume']
    v = df['volume']
    day = df.index.normalize()
    return pv.groupby(day).cumsum() / v.groupby(day).cumsum()


def t5_orb(df, t_frac=0.25, stop_mult=1.0):
    """开盘30分钟区间突破：上破买入T仓、下破卖出底仓T仓，收盘/14:50平；反向突破止损。"""
    days = df.index.normalize().unique()
    rows = []
    for d in days:
        sub = df[df.index.normalize() == d]
        if len(sub) < 30:
            continue
        op = sub['open'].iloc[0]
        first = sub[(sub.index.time >= pd.Timestamp('09:35').time()) & (sub.index.time <= pd.Timestamp('10:00').time())]
        if len(first) < 4:
            continue
        fH, fL = first['high'].max(), first['low'].min()
        sigma = sub['close'].pct_change().std() * op
        pos = 0  # 0空 1多T  -1空T(卖出底仓)
        entry = None
        stop_px = None
        day_end = sub[sub.index.time <= pd.Timestamp('14:50').time()].index[-1]
        for i in range(len(sub)):
            b = sub.iloc[i]
            if b.name.time() < pd.Timestamp('09:35').time():
                continue
            if pos == 0:
                if b['close'] > fH + 0.0005:
                    pos, entry = 1, b['close']
                    stop_px = fL
                elif b['close'] < fL - 0.0005:
                    pos, entry = -1, b['close']
                    stop_px = fH
            elif pos == 1:
                if b['low'] < stop_px:
                    rows.append({'day': d.date(), 'side': '多T', 'entry': entry,
                                 'exit': max(stop_px, b['open']), 'ret': max(stop_px, b['open']) / entry * (1 - COST) ** 2 - 1})
                    pos, entry = 0, None
            elif pos == -1:
                if b['high'] > stop_px:
                    rows.append({'day': d.date(), 'side': '空T', 'entry': entry,
                                 'exit': min(stop_px, b['open']), 'ret': entry / min(stop_px, b['open']) * (1 - COST) ** 2 - 1})
                    pos, entry = 0, None
            if b.name >= day_end and pos != 0:
                exit_px = b['close']
                if pos == 1:
                    rows.append({'day': d.date(), 'side': '多T', 'entry': entry, 'exit': exit_px,
                                 'ret': exit_px / entry * (1 - COST) ** 2 - 1})
                else:
                    rows.append({'day': d.date(), 'side': '空T', 'entry': entry, 'exit': exit_px,
                                 'ret': entry / exit_px * (1 - COST) ** 2 - 1})
                pos, entry = 0, None
    return pd.DataFrame(rows)


def t6_vwap_trend(df, t_frac=0.25):
    """VWAP趋势跟随：10:00后价格上穿VWAP买入T仓、下穿卖出底仓T仓；反向穿回止损；14:50平。"""
    df = df.copy()
    df['vwap'] = daily_vwap(df)
    days = df.index.normalize().unique()
    rows = []
    for d in days:
        sub = df[df.index.normalize() == d]
        if len(sub) < 30:
            continue
        pos, entry = 0, None
        day_end = sub[sub.index.time <= pd.Timestamp('14:50').time()].index[-1]
        for i in range(len(sub)):
            b = sub.iloc[i]
            if b.name.time() < pd.Timestamp('10:00').time():
                continue
            if pos == 0:
                if b['close'] > b['vwap']:
                    pos, entry = 1, b['close']
                elif b['close'] < b['vwap']:
                    pos, entry = -1, b['close']
            elif pos == 1 and b['close'] < b['vwap']:
                rows.append({'day': d.date(), 'side': '多T', 'entry': entry, 'exit': b['close'],
                             'ret': b['close'] / entry * (1 - COST) ** 2 - 1})
                pos, entry = 0, None
            elif pos == -1 and b['close'] > b['vwap']:
                rows.append({'day': d.date(), 'side': '空T', 'entry': entry, 'exit': b['close'],
                             'ret': entry / b['close'] * (1 - COST) ** 2 - 1})
                pos, entry = 0, None
            if b.name >= day_end and pos != 0:
                e = b['close']
                rows.append({'day': d.date(), 'side': '多T' if pos == 1 else '空T', 'entry': entry, 'exit': e,
                             'ret': (e / entry if pos == 1 else entry / e) * (1 - COST) ** 2 - 1})
                pos, entry = 0, None
    return pd.DataFrame(rows)


def report(name, r):
    if len(r) == 0:
        print(f'{name}: 无成交')
        return
    per = r['ret'] * 100
    months = len(set(pd.to_datetime(r['day']).dt.to_period('M')))
    print(f'\n=== {name} === 轮次={len(r)} 胜率={(r.ret > 0).mean():.0%} '
          f'单轮均值={per.mean():+.2f}% 中位={per.median():+.2f}% 最差={per.min():+.2f}% 最好={per.max():+.2f}%')
    print(f'  月均轮次={len(r) / max(months, 1):.1f}  月均T收益(底仓1份)={per.sum() / max(months, 1):+.2f}%')
    for side, g in r.groupby('side'):
        print(f'  [{side}] n={len(g)} 胜率={(g.ret > 0).mean():.0%} 单轮均值={g.ret.mean():+.2%}')
    r2 = r.copy()
    r2['m'] = pd.to_datetime(r2['day']).dt.to_period('M').astype(str)
    m = r2.groupby('m')['ret'].agg(['sum', 'count'])
    print(f'  月度: 正收益月占比 {(m["sum"] > 0).mean():.0%} | 最好月 {m["sum"].max():+.2%} | 最差月 {m["sum"].min():+.2%}')


def main():
    df = load_5m()
    print(f'5m数据: {df.index[0]} -> {df.index[-1]} 共 {len(df)} 根')
    report('T5 开盘30分钟区间突破(ORB)顺势T', t5_orb(df))
    report('T6 VWAP趋势跟随T(10:00后穿线入场)', t6_vwap_trend(df))


if __name__ == '__main__':
    main()
