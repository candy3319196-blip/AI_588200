# -*- coding: utf-8 -*-
"""23_intraday_t.py — 日内做T策略回测（5分钟K线，底仓T+0合规，含拆分口径归一）。"""
import os
import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OLD = os.path.join(ROOT, 'data', 'jq_minute', '588200_5m_data.csv')
NEW = os.path.join(ROOT, 'data', 'jq_minute', '588200_5m_latest.csv')
COST = 0.0001 + 0.0005  # 单边


def load_5m():
    old = pd.read_csv(OLD, parse_dates=['date']).set_index('date')
    # 旧文件为拆分前原始价（2026-07-21 实施1:3拆分），统一折算到拆分后口径
    old[['open', 'high', 'low', 'close']] /= 3.0
    new = pd.read_csv(NEW, index_col=0, parse_dates=True)
    new.index.name = 'date'
    if 'money' not in new.columns:
        new['money'] = np.nan
    df = pd.concat([old, new]).sort_index()
    df = df[~df.index.duplicated(keep='last')]
    # 校验：单根K线涨跌幅异常检查
    r = df['close'].pct_change().abs()
    bad = r[r > 0.15]
    if len(bad):
        print('异常大跳变K线(>15%):', bad.index[:5].tolist())
    print(f'5m数据: {df.index[0]} -> {df.index[-1]} 共 {len(df)} 根, 交易日 {df.index.normalize().nunique()} 个')
    # 拆分日检查（新旧接口处 2026-04-01~03 重叠一致性）
    ov = old.index.intersection(new.index)
    if len(ov):
        ratio = (new.loc[ov, 'close'] / old.loc[ov, 'close']).median()
        print(f'新旧重叠({ov[0].date()}~{ov[-1].date()})收盘比值(应为≈1): {ratio:.3f}')
    return df


def daily_vwap(df):
    pv = df['close'] * df['volume']
    v = df['volume']
    day = df.index.normalize()
    return pv.groupby(day).cumsum() / v.groupby(day).cumsum()


def intraday_rsi(close, n=2):
    d = close.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 * up / (up + dn)


def simulate_T(df, mode='grid', grid_bps=0.008, t_frac=0.25, rsi_buy=8, rsi_sell=75,
               vwap_buy_k=1.0, vwap_sell_k=0.5, stop_mult=2.0):
    """
    底仓做T模拟：每天底仓1份。T仓 t_frac 份。
    mode='grid': 以昨收为轴，buy=轴-grid, sell=轴+grid，止损=轴-2*grid（次日开盘清）。
    mode='rsi': 5m RSI2<rsi_buy 且 价<vwap-k*σ 买入；RSI2>rsi_sell 或 价>vwap+k*σ 卖出；尾盘强平。
    T+1：买入当日不可卖（卖的是昨日底仓，底仓充足），买入未卖出则过夜，次日处理。
    """
    df = df.copy()
    df['vwap'] = daily_vwap(df)
    df['rsi'] = intraday_rsi(df['close'], 2)
    days = df.index.normalize().unique()
    rounds = []
    carry = None  # 过夜未平仓的T买仓 (买入价)
    for d in days:
        sub = df[df.index.normalize() == d]
        if len(sub) < 20:
            continue
        prev_close = df['close'][df.index < sub.index[0]]
        axis = prev_close.iloc[-1] if len(prev_close) else sub['open'].iloc[0]
        # 过夜仓处理：开盘即卖
        if carry is not None:
            exit_px = sub['open'].iloc[0]
            rounds.append({'day': d.date(), 'buy': carry, 'sell': exit_px,
                           'ret': exit_px / carry * (1 - COST) ** 2 - 1, 'overnight': True})
            carry = None
        sigma = sub['close'].pct_change().std() * axis  # 日内σ（金额）
        bought, sold = None, None
        for i in range(1, len(sub)):
            b = sub.iloc[i]
            if mode == 'grid':
                buy_px, sell_px = axis * (1 - grid_bps), axis * (1 + grid_bps)
                if bought is None and b['low'] <= buy_px:
                    bought = min(buy_px, b['open'])
                elif bought is not None and sold is None and b['high'] >= sell_px:
                    sold = max(sell_px, b['open'])
                    rounds.append({'day': d.date(), 'buy': bought, 'sell': sold,
                                   'ret': sold / bought * (1 - COST) ** 2 - 1, 'overnight': False})
                    bought, sold = None, None
            else:  # rsi
                if bought is None and b['rsi'] < rsi_buy and b['close'] < b['vwap'] - vwap_buy_k * sigma:
                    bought = b['close'] * (1 + 0.0005)
                elif bought is not None and (b['rsi'] > rsi_sell or b['close'] > b['vwap'] + vwap_sell_k * sigma):
                    sold = b['close'] * (1 - 0.0005)
                    rounds.append({'day': d.date(), 'buy': bought, 'sell': sold,
                                   'ret': sold / bought * (1 - COST) ** 2 - 1, 'overnight': False})
                    bought, sold = None, None
        # 尾盘处理未完成买仓
        if bought is not None:
            last = sub.iloc[-1]
            if mode == 'grid':
                if last['close'] < axis * (1 - stop_mult * grid_bps):
                    # 破位：当日收盘即认亏卖（底仓卖出等价于止损），按收盘价
                    rounds.append({'day': d.date(), 'buy': bought, 'sell': last['close'],
                                   'ret': last['close'] / bought * (1 - COST) ** 2 - 1, 'overnight': False})
                else:
                    carry = bought
            else:
                carry = bought
    return pd.DataFrame(rounds)


def report(name, r):
    if len(r) == 0:
        print(f'{name}: 无成交')
        return
    per = r['ret'] * 100
    months = len(set(pd.to_datetime(r['day']).dt.to_period('M')))
    print(f'\n=== {name} === 轮次={len(r)} 胜率={(r.ret > 0).mean():.0%} '
          f'单轮均值={per.mean():+.2f}% 中位={per.median():+.2f}% 最差={per.min():+.2f}% 最好={per.max():+.2f}%')
    print(f'  月均T轮次={len(r) / max(months, 1):.1f}  月均T收益(按底仓1份计)={per.sum() / max(months, 1):+.2f}%  '
          f'过夜占比={(r.overnight).mean():.0%}')
    r2 = r.copy()
    r2['m'] = pd.to_datetime(r2['day']).dt.to_period('M').astype(str)
    m = r2.groupby('m')['ret'].agg(['sum', 'count'])
    print('  月度收益分布: 正收益月占比', f"{(m['sum'] > 0).mean():.0%}", '| 最好月', f"{m['sum'].max():+.2%}",
          '| 最差月', f"{m['sum'].min():+.2%}")


def main():
    df = load_5m()
    # 理论空间：日内振幅扣除成本
    d = df.groupby(df.index.normalize()).agg(h=('high', 'max'), l=('low', 'min'), o=('open', 'first'))
    room = (d['h'] / d['l'] - 1) * 100
    print(f'\n日内振幅空间: 均值 {room.mean():.2f}% 中位 {room.median():.2f}% '
          f'(做T单轮成本 0.12%，理论空间充足)')
    r1 = simulate_T(df, mode='grid', grid_bps=0.008)
    report('T1 网格做T(0.8%格, 昨收为轴, 破位2格止损)', r1)
    r2 = simulate_T(df, mode='rsi', rsi_buy=8, rsi_sell=75, vwap_buy_k=1.0, vwap_sell_k=0.5)
    report('T2 RSI(2)+VWAP回归做T', r2)
    r3 = simulate_T(df, mode='grid', grid_bps=0.015)
    report('T3 网格做T(1.5%宽格)', r3)


if __name__ == '__main__':
    main()
