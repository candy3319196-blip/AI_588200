# -*- coding: utf-8 -*-
"""25_intraday_t3.py — ORB做T叠加日线趋势过滤（顺大势方向才做T）。"""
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


def daily_trend_state(df):
    """每日收盘 vs MA20/MA60，返回 DataFrame(day, close, ma20, ma60)。"""
    d = df['close'].resample('D').last().dropna()
    ma20 = d.rolling(20).mean()
    ma60 = d.rolling(60).mean()
    return pd.DataFrame({'close': d, 'ma20': ma20, 'ma60': ma60})


def t7_orb_filtered(df, state, filter_ma='ma20'):
    days = df.index.normalize().unique()
    rows = []
    for d in days:
        sub = df[df.index.normalize() == d]
        if len(sub) < 30 or d not in state.index:
            continue
        trend_up = state.loc[d, 'close'] > state.loc[d, filter_ma]
        first = sub[(sub.index.time >= pd.Timestamp('09:35').time()) & (sub.index.time <= pd.Timestamp('10:00').time())]
        if len(first) < 4:
            continue
        fH, fL = first['high'].max(), first['low'].min()
        pos, entry, stop_px = 0, None, None
        day_end = sub[sub.index.time <= pd.Timestamp('14:50').time()].index[-1]
        for i in range(len(sub)):
            b = sub.iloc[i]
            if b.name.time() < pd.Timestamp('09:35').time():
                continue
            if pos == 0:
                if trend_up and b['close'] > fH + 0.0005:
                    pos, entry, stop_px = 1, b['close'], fL
                elif not trend_up and b['close'] < fL - 0.0005:
                    pos, entry, stop_px = -1, b['close'], fH
            elif pos == 1:
                if b['low'] < stop_px:
                    rows.append({'day': d.date(), 'entry': entry, 'exit': max(stop_px, b['open']),
                                 'ret': max(stop_px, b['open']) / entry * (1 - COST) ** 2 - 1})
                    pos, entry = 0, None
            elif pos == -1:
                if b['high'] > stop_px:
                    rows.append({'day': d.date(), 'entry': entry, 'exit': min(stop_px, b['open']),
                                 'ret': entry / min(stop_px, b['open']) * (1 - COST) ** 2 - 1})
                    pos, entry = 0, None
            if b.name >= day_end and pos != 0:
                e = b['close']
                rows.append({'day': d.date(), 'entry': entry, 'exit': e,
                             'ret': (e / entry if pos == 1 else entry / e) * (1 - COST) ** 2 - 1})
                pos, entry = 0, None
    return pd.DataFrame(rows)


def report(name, r):
    if len(r) == 0:
        print(f'{name}: 无成交')
        return
    per = r['ret'] * 100
    months = len(set(pd.to_datetime(r['day']).dt.to_period('M')))
    print(f'\n=== {name} === 轮次={len(r)} 胜率={(r.ret > 0).mean():.0%} 单轮均值={per.mean():+.2f}% '
          f'中位={per.median():+.2f}% 最差={per.min():+.2f}% 最好={per.max():+.2f}%')
    print(f'  月均轮次={len(r) / max(months, 1):.1f}  月均T收益(底仓1份)={per.sum() / max(months, 1):+.2f}%')


def main():
    df = load_5m()
    stt = daily_trend_state(df)
    for ma in ('ma20', 'ma60'):
        r = t7_orb_filtered(df, stt, filter_ma=ma)
        report(f'T7 ORB顺势T(日线{ma.upper()}方向过滤)', r)


if __name__ == '__main__':
    main()
