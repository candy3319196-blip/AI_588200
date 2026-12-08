# -*- coding: utf-8 -*-
"""29_corr_1m.py — 用最新1分钟数据重做早盘走势×后续走势相关性分析（并同步修正5分钟窗口）。"""
import os
import numpy as np
import pandas as pd
from scipy import stats

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
M5_OLD = os.path.join(ROOT, 'data', 'jq_minute', '588200_5m_data.csv')
M5_NEW = os.path.join(ROOT, 'data', 'jq_minute', '588200_5m_latest.csv')
M1_OLD = os.path.join(ROOT, 'data', 'jq_minute', 'ETF_588200_1m.csv')
M1_PARTS = [os.path.join(ROOT, 'data', 'jq_minute', f'588200_1m_p{i}.csv') for i in (1, 2, 3, 4)]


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
    df = df[~df.index.duplicated(keep='last')]
    return df


def early_features(df, window_min=15):
    """修正版：早盘窗口 = 09:30+window_min 之前的K线；剩余 = 窗口末到15:00。"""
    days = df.index.normalize().unique()
    rows = []
    for d in days:
        sub = df[df.index.normalize() == d]
        if len(sub) < 40:
            continue
        cutoff = d + pd.Timedelta(hours=9, minutes=30) + pd.Timedelta(minutes=window_min)
        early = sub[sub.index <= cutoff]
        rest = sub[sub.index > cutoff]
        if len(early) < max(2, window_min // 5) or len(rest) < 10:
            continue
        op = sub['open'].iloc[0]
        prev_close = df['close'][df.index < sub.index[0]]
        pc = prev_close.iloc[-1] if len(prev_close) else op
        r_early = early['close'].iloc[-1] / op - 1
        r_early_pc = early['close'].iloc[-1] / pc - 1
        x = np.arange(len(early))
        slope = np.polyfit(x, early['close'].values, 1)[0] / op * 100
        mr = early['close'].pct_change().dropna()
        first_r = early['close'].iloc[0] / op - 1
        last_r = early['close'].iloc[-1] / early['close'].iloc[-2] - 1 if len(early) >= 2 else np.nan
        r_rest = rest['close'].iloc[-1] / early['close'].iloc[-1] - 1
        xr = np.arange(len(rest))
        slope_rest = np.polyfit(xr, rest['close'].values, 1)[0] / early['close'].iloc[-1] * 100
        rows.append({'day': d.date(), 'n_early': len(early), 'net_early': r_early, 'net_early_pc': r_early_pc,
                     'slope_early': slope, 'first_r': first_r, 'last_r': last_r,
                     'vol_early': mr.std() * 100, 'up_share': float((mr > 0).mean()),
                     'rest': r_rest, 'slope_rest': slope_rest,
                     'day_ret': sub['close'].iloc[-1] / pc - 1})
    return pd.DataFrame(rows)


def corr_table(name, df, feats):
    print(f'\n===== {name}（样本 {len(df)} 天）=====')
    print(f'{"特征":<20}{"Pearson r":>10}{"p值":>9}{"Spearman":>10}{"p值":>9}')
    for f in feats:
        d = df[[f, 'rest']].dropna()
        if len(d) < 20:
            continue
        r, p = stats.pearsonr(d[f], d['rest'])
        rs, ps = stats.spearmanr(d[f], d['rest'])
        mark = ' *' if p < 0.05 else ''
        print(f'{f:<20}{r:>10.3f}{p:>9.3f}{rs:>10.3f}{ps:>9.3f}{mark}')


def bucket_table(name, df, feat='net_early', q=5):
    d = df[[feat, 'rest', 'day_ret']].dropna().copy()
    d['bucket'] = pd.qcut(d[feat], q, labels=[f'Q{i + 1}' for i in range(q)], duplicates='drop')
    g = d.groupby('bucket', observed=True).agg(
        n=('rest', 'size'), feat_mean=(feat, 'mean'), rest_mean=('rest', 'mean'),
        rest_med=('rest', 'median'), win=('rest', lambda s: (s > 0).mean()), day_mean=('day_ret', 'mean'))
    print(f'\n--- {name}: 早盘{feat} 五分位 vs 后续走势 ---')
    for k, v in g.iterrows():
        print(f'{k}: 早盘{v.feat_mean:+.2%} | 后续均值{v.rest_mean:+.2%} 中位{v.rest_med:+.2%} '
              f'胜率{v.win:.0%} | 全天{v.day_mean:+.2%} (n={v.n:.0f})')


def autocorr(df, lags, label=''):
    day = df.index.normalize().values
    mret = df['close'].pct_change().values
    same = np.concatenate([[False], day[1:] == day[:-1]])
    s = pd.Series(np.where(same, mret, np.nan))
    print(f'\n--- 分钟收益自相关 {label} ---')
    for lag in lags:
        a, b = s, s.shift(lag)
        m = a.notna() & b.notna()
        if m.sum() > 100:
            r, p = stats.pearsonr(a[m], b[m])
            print(f'lag={lag}分钟: r={r:+.3f} (p={p:.3f})')


def main():
    m1 = load1()
    print(f'1分钟数据: {m1.index[0]} -> {m1.index[-1]} 共 {len(m1)} 根, '
          f'交易日 {m1.index.normalize().nunique()} 个')
    feats = ['net_early', 'net_early_pc', 'slope_early', 'first_r', 'last_r', 'vol_early', 'up_share']
    for w in (15, 30):
        f = early_features(m1, w)
        corr_table(f'1分钟数据·{w}分钟早盘窗口', f, feats)
        bucket_table(f'{w}分钟', f, 'net_early')
    f30 = early_features(m1, 30)
    bucket_table('30分钟(斜率)', f30, 'slope_early')
    autocorr(m1, [1, 2, 3, 5, 10, 15, 30], '1分钟粒度')

    # 5分钟数据同口径重算（修正窗口后）
    m5 = load5()
    print(f'\n########## 5分钟数据修正窗口重算（对照）##########')
    for w in (15, 30):
        f = early_features(m5, w)
        corr_table(f'5分钟数据·{w}分钟早盘窗口(修正)', f, feats)
    f30m = early_features(m5, 30)
    bucket_table('30分钟(修正)', f30m, 'net_early')


if __name__ == '__main__':
    main()
