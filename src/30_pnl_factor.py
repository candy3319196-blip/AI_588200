# -*- coding: utf-8 -*-
"""30_pnl_factor.py — 早盘因子→实际买卖到收盘的P&L检验（含成本、多空、次日执行对照）。"""
import os
import numpy as np
import pandas as pd
from scipy import stats

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
M5_OLD = os.path.join(ROOT, 'data', 'jq_minute', '588200_5m_data.csv')
M5_NEW = os.path.join(ROOT, 'data', 'jq_minute', '588200_5m_latest.csv')
M1_OLD = os.path.join(ROOT, 'data', 'jq_minute', 'ETF_588200_1m.csv')
M1_PARTS = [os.path.join(ROOT, 'data', 'jq_minute', f'588200_1m_p{i}.csv') for i in (1, 2, 3, 4)]
COST = 0.0001 + 0.0005  # 单边


def load5():
    old = pd.read_csv(M5_OLD, parse_dates=['date']).set_index('date')
    old[['open', 'high', 'low', 'close']] /= 3.0
    new = pd.read_csv(M5_NEW, index_col=0, parse_dates=True)
    new.index.name = 'date'
    df = pd.concat([old, new]).sort_index()
    return df[~df.index.duplicated(keep='last')]


def load1():
    parts = []
    if os.path.exists(M1_OLD):
        old = pd.read_csv(M1_OLD, index_col=0, parse_dates=True)
        old.index.name = 'date'
        old[['open', 'high', 'low', 'close']] /= 3.0
        parts.append(old)
    for p in M1_PARTS:
        if os.path.exists(p):
            d = pd.read_csv(p, index_col=0, parse_dates=True)
            d.index.name = 'date'
            parts.append(d)
    df = pd.concat(parts).sort_index()
    return df[~df.index.duplicated(keep='last')]


def build_days(df, window_min=30):
    """每天: 早盘特征 + 入场价(t0下一根开盘) + 收盘了结价 + 次日开盘/收盘。"""
    days = df.index.normalize().unique()
    rows = []
    for d in days:
        sub = df[df.index.normalize() == d]
        if len(sub) < 40:
            continue
        cutoff = d + pd.Timedelta(hours=9, minutes=30) + pd.Timedelta(minutes=window_min)
        early = sub[sub.index <= cutoff]
        after = sub[sub.index > cutoff]
        if len(early) < max(2, window_min // 5) or len(after) < 10:
            continue
        op = sub['open'].iloc[0]
        prev = df['close'][df.index < sub.index[0]]
        pc = prev.iloc[-1] if len(prev) else op
        net = early['close'].iloc[-1] / op - 1
        net_pc = early['close'].iloc[-1] / pc - 1
        x = np.arange(len(early))
        slope = np.polyfit(x, early['close'].values, 1)[0] / op * 100  # bps/根
        first_r = early['close'].iloc[0] / op - 1
        entry = after['open'].iloc[0]          # 下一根开盘成交
        exit_c = sub['close'].iloc[-1]         # 收盘了结
        fwd = exit_c / entry - 1               # 当日剩余时间到手收益
        # 次日执行对照：次日开盘买、次日收盘卖
        next_day = df[df.index.normalize() == d + pd.Timedelta(days=1)]
        if len(next_day) >= 40:
            nx_open = next_day['open'].iloc[0]
            nx_close = next_day['close'].iloc[-1]
            fwd_next = nx_close / nx_open - 1
        else:
            fwd_next = np.nan
        rows.append({'day': d.date(), 'net': net, 'net_pc': net_pc, 'slope': slope,
                     'first_r': first_r, 'fwd': fwd, 'fwd_next': fwd_next,
                     'day_ret': sub['close'].iloc[-1] / pc - 1})
    return pd.DataFrame(rows)


def rule_stats(name, d, long_cond, short_cond):
    """long_cond/short_cond: 布尔Series。多头: fwd-costs；空头: -fwd-costs。"""
    m = d.copy()
    m['pnl'] = np.nan
    m.loc[long_cond, 'pnl'] = m.loc[long_cond, 'fwd'] - 2 * COST
    m.loc[short_cond, 'pnl'] = -m.loc[short_cond, 'fwd'] - 2 * COST
    t = m.dropna(subset=['pnl'])
    if len(t) == 0:
        print(f'{name}: 无交易')
        return None
    p = t['pnl'] * 100
    tstat = p.mean() / (p.std(ddof=1) / np.sqrt(len(p))) if p.std(ddof=1) > 0 else np.nan
    months = len(set(pd.to_datetime(t['day']).dt.to_period('M')))
    print(f'{name}: n={len(t)}({len(t) / max(months, 1):.1f}/月) 胜率={(t.pnl > 0).mean():.0%} '
          f'单笔均值={p.mean():+.2f}% 中位={p.median():+.2f}% 最差={p.min():+.2f}% 最好={p.max():+.2f}% '
          f'月均={p.sum() / max(months, 1):+.2f}% t={tstat:+.2f}')
    return t


def quintile_pnl(name, d, factor, long_top=True):
    """因子五分位多空：最高组做多、最低组做空（当日剩余时间）。"""
    m = d.dropna(subset=[factor, 'fwd']).copy()
    if len(m) < 60:
        return
    m['bucket'] = pd.qcut(m[factor], 5, labels=[f'Q{i + 1}' for i in range(5)], duplicates='drop')
    g = m.groupby('bucket', observed=True).agg(
        n=('fwd', 'size'), fwd=('fwd', 'mean'), win=('fwd', lambda s: (s > 0).mean()))
    print(f'\n--- {name}: 因子 {factor} 分位(当日剩余时间到手收益, 未扣成本) ---')
    for k, v in g.iterrows():
        print(f'{k}: 均值{v.fwd:+.2%} 胜率{v.win:.0%} (n={v.n:.0f})')
    q1, q5 = g['fwd'].iloc[0], g['fwd'].iloc[-1]
    spread = q5 - q1 - 4 * COST  # 多空各一笔双边成本
    print(f'多空组合(Q5多-Q1空): 原始价差={q5 - q1:+.2%} 扣成本后={spread:+.2%}/日')
    # 显著性
    hi = m[m.bucket == g.index[-1]]['fwd']
    lo = m[m.bucket == g.index[0]]['fwd']
    t, p = stats.ttest_ind(hi, lo)
    print(f'高低组差异 t={t:+.2f} (p={p:.3f})')


def main():
    df = load5()
    d30 = build_days(df, 30)
    d15 = build_days(df, 15)
    print(f'5分钟样本: 30min窗 {len(d30)} 天 | 15min窗 {len(d15)} 天')
    print(f'基准: 9:45/10:00后一开盘买入持有到收盘(含成本): '
          f'{d30["fwd"].mean() * 100 - 2 * COST * 100:+.2f}%/日 胜率{(d30["fwd"] > 0).mean():.0%}')

    print('\n===== 规则P&L（30分钟窗口，双边成本已扣）=====')
    rule_stats('R1 顺势: 早盘涨做多/跌做空', d30, d30['net'] > 0, d30['net'] < 0)
    rule_stats('R2 首根K线: 收红做多/收绿做空', d30, d30['first_r'] > 0, d30['first_r'] < 0)
    rule_stats('R3 低吸高抛: 缓跌[-1%,-0.25%]做多/急涨≥2%做空', d30,
               (d30['net'] >= -0.01) & (d30['net'] <= -0.0025), d30['net'] >= 0.02)
    rule_stats('R4 追涨杀跌: 急涨≥2%做多/急跌≤-1.6%做空', d30,
               d30['net'] >= 0.02, d30['net'] <= -0.016)
    rule_stats('R5 平开做多/急跌做空', d30,
               d30['net'].abs() <= 0.0015, d30['net'] <= -0.016)

    print('\n===== 因子分位多空（30分钟窗口）=====')
    quintile_pnl('net_early', d30, 'net')
    quintile_pnl('slope_early', d30, 'slope')

    # 次日执行对照（信号日t早盘 → t+1开盘买 → t+1收盘卖）
    d30n = d30.dropna(subset=['fwd_next'])
    print('\n===== 次日执行对照（t早盘信号 → t+1开盘买 → t+1收盘卖）=====')
    rule_stats('N1 顺势(次日): 早盘涨次日做多/跌次日做空', d30n, d30n['net'] > 0, d30n['net'] < 0)
    rule_stats('N2 首根K线(次日)', d30n, d30n['first_r'] > 0, d30n['first_r'] < 0)

    # 1分钟数据确认
    m1 = load1()
    g30 = build_days(m1, 30)
    print(f'\n===== 1分钟数据确认（{len(g30)} 天）=====')
    rule_stats('R1 顺势(1m)', g30, g30['net'] > 0, g30['net'] < 0)
    rule_stats('R3 低吸高抛(1m)', g30,
               (g30['net'] >= -0.01) & (g30['net'] <= -0.0025), g30['net'] >= 0.02)


if __name__ == '__main__':
    main()
