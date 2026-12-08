# -*- coding: utf-8 -*-
"""31_timing_overlay.py — 日内择时叠加中期策略：与纯中期策略的增量回测。"""
import os
import numpy as np
import pandas as pd

import strategies as st
from data_loader import load_588200

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
M5_OLD = os.path.join(ROOT, 'data', 'jq_minute', '588200_5m_data.csv')
M5_NEW = os.path.join(ROOT, 'data', 'jq_minute', '588200_5m_latest.csv')
COST = 0.0001 + 0.0005

START, END = '2024-07-15', '2026-12-07'


def load5():
    old = pd.read_csv(M5_OLD, parse_dates=['date']).set_index('date')
    old[['open', 'high', 'low', 'close']] /= 3.0
    new = pd.read_csv(M5_NEW, index_col=0, parse_dates=True)
    new.index.name = 'date'
    df = pd.concat([old, new]).sort_index()
    return df[~df.index.duplicated(keep='last')]


def intraday_info(m5, day):
    sub = m5[m5.index.normalize() == day]
    if len(sub) < 30:
        return None
    op = sub['open'].iloc[0]
    first_ret = sub['close'].iloc[0] / op - 1
    cutoff = day + pd.Timedelta(hours=10, minutes=0)
    early = sub[sub.index <= cutoff]
    after = sub[sub.index > cutoff]
    net30 = early['close'].iloc[-1] / op - 1
    px1005 = after['open'].iloc[0] if len(after) else sub['close'].iloc[-1]
    return {'first_ret': first_ret, 'net30': net30, 'px1005': px1005,
            'close': sub['close'].iloc[-1], 'open': op}


def trades_from_signal(daily, sig):
    """信号日次日为执行日。返回 [(entry_day, exit_day), ...]（全部平仓）。"""
    chg = sig.diff().fillna(0)
    entries = daily.index[chg == 1] + pd.Timedelta(days=1)
    entries = [e for e in entries if e in daily.index]
    exits = daily.index[chg == -1] + pd.Timedelta(days=1)
    exits = [e for e in exits if e in daily.index]
    trades = []
    i = 0
    for en in entries:
        later = [x for x in exits if x > en]
        if not later:
            break
        trades.append((en, later[0]))
        i += 1
    return trades


def trade_returns(daily, m5, trades, variant='V0'):
    """variant 决定入场/离场成交价调整。返回 (returns列表, 执行信息)。"""
    rs, info = [], []
    for en, ex in trades:
        en_px = daily.loc[en, 'open']
        ex_px = daily.loc[ex, 'open']
        en_i = intraday_info(m5, en)
        ex_i = intraday_info(m5, ex)
        # 入场调整
        if variant != 'V0' and en_i is not None:
            if variant == 'V3' and en_i['net30'] <= -0.016:
                nxt = daily.index[daily.index > en]
                if len(nxt):
                    en = nxt[0]
                    en_px = daily.loc[en, 'open']
                    en_i = intraday_info(m5, en)
            if en_i is not None and (en_i['first_ret'] < 0 or en_i['net30'] >= 0.02):
                en_px = en_i['px1005']
        # 离场调整
        if variant in ('V2', 'V3') and ex_i is not None:
            if -0.01 <= ex_i['net30'] <= -0.0025:
                ex_px = ex_i['close']
        r = ex_px / en_px * (1 - COST) ** 2 - 1
        rs.append(r)
        info.append({'en': en.date(), 'ex': ex.date(),
                     'en_open': daily.loc[en, 'open'] if en in daily.index else np.nan,
                     'ex_open': ex_i['open'] if ex_i else np.nan,
                     'en_fill': en_px, 'ex_fill': ex_px})
    return rs, info


def daily_equity(daily, info_list):
    """按交易重建每日权益（入场日: close/fill；中间: 收收；离场日: fill/前收；各扣单边成本）。"""
    eq = pd.Series(0.0, index=daily.index)
    close = daily['close']
    for it in info_list:
        en = pd.Timestamp(it['en'])
        ex = pd.Timestamp(it['ex'])
        if en not in daily.index or ex not in daily.index or en >= ex:
            continue
        i_en = daily.index.get_loc(en)
        i_ex = daily.index.get_loc(ex)
        eq.iloc[i_en] = close.iloc[i_en] / it['en_fill'] - 1 - COST
        for i in range(i_en + 1, i_ex):
            eq.iloc[i] = close.iloc[i] / close.iloc[i - 1] - 1
        eq.iloc[i_ex] = it['ex_fill'] / close.iloc[i_ex - 1] - 1 - COST
    return (1 + eq).cumprod()


def stats_from_rs(daily, info_list, label=''):
    curve = daily_equity(daily, info_list)
    years = len(curve) / 252
    ann = curve.iloc[-1] ** (1 / years) - 1
    mdd = (curve / curve.cummax() - 1).min()
    ret = curve.pct_change().fillna(0.0)
    sharpe = ret.mean() / ret.std() * np.sqrt(252) if ret.std() > 0 else np.nan
    rs = pd.Series([(it['ex_fill'] / it['en_fill'] * (1 - COST) ** 2 - 1) for it in info_list])
    print(f'{label}: 年化{ann:+.1%} 回撤{mdd:.1%} 夏普{sharpe:.2f} 交易{len(rs)} '
          f'胜率{(rs > 0).mean():.0%} 单笔均值{rs.mean():+.2%}')
    return {'ann': ann, 'mdd': mdd, 'sharpe': sharpe, 'n': len(rs),
            'win': (rs > 0).mean(), 'mean': rs.mean()}


def fill_improvement(info_v, info_0):
    """相对基准(开盘成交)每笔的成交价改善(bps)：买入更便宜=+，卖出更高=+。"""
    tot = 0.0
    n = 0
    win = 0
    for a, b in zip(info_v, info_0):
        if a['en'] != b['en'] or a['ex'] != b['ex']:
            continue  # 顺延交易的入场日期不同，单独说明
        buy_imp = (b['en_fill'] - a['en_fill']) / b['en_fill'] * 1e4  # bps
        sell_imp = (a['ex_fill'] - b['ex_fill']) / b['ex_fill'] * 1e4
        imp = buy_imp + sell_imp
        tot += imp
        n += 1
        if imp > 0:
            win += 1
    if n:
        print(f'  成交价改善(同日交易): 均值 {tot / n:+.1f}bps/笔, 改善占比 {win / n:.0%}')


def run(daily, m5, name, fn, params):
    sig = fn(daily, **params)
    trades = trades_from_signal(daily, sig)
    print(f'\n===== {name}（窗口 {START}~{END}，交易 {len(trades)} 笔）=====')
    r0, i0 = trade_returns(daily, m5, trades, 'V0')
    s0 = stats_from_rs(daily, i0, 'V0 基准(开盘成交)')
    for v in ('V1', 'V2', 'V3'):
        rv, iv = trade_returns(daily, m5, trades, v)
        sv = stats_from_rs(daily, iv, f'{v} 叠加日内择时')
        print(f'  → {v} 相对V0: 年化Δ={sv["ann"] - s0["ann"]:+.1%} 回撤Δ={sv["mdd"] - s0["mdd"]:+.1%} '
              f'夏普Δ={sv["sharpe"] - s0["sharpe"]:+.2f}')
        fill_improvement(iv, i0)


def main():
    daily = load_588200().loc[START:END]
    m5 = load5()
    print(f'5m数据 {m5.index[0]} ~ {m5.index[-1]}')
    run(daily, m5, 'MACD(12,26,9)', st.macd_trend,
        dict(fast=12, slow=26, signal_n=9, zero_filter=False))
    run(daily, m5, '双均线(5/60)', st.dual_ma,
        dict(fast=5, slow=60, trend_ma=0, use_trend_filter=False))
    run(daily, m5, 'Donchian(55/20,ATR×2)', st.donchian,
        dict(entry=55, exit_=20, atr_mult=2.0, atr_n=14))


if __name__ == '__main__':
    main()
