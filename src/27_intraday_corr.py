# -*- coding: utf-8 -*-
"""27_intraday_corr.py — 早盘(15/30分钟)每分钟走势与当日剩余时间走势的相关性分析。"""
import os
import numpy as np
import pandas as pd
from scipy import stats

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OLD5 = os.path.join(ROOT, 'data', 'jq_minute', '588200_5m_data.csv')
NEW5 = os.path.join(ROOT, 'data', 'jq_minute', '588200_5m_latest.csv')
ONE = os.path.join(ROOT, 'data', 'jq_minute', 'ETF_588200_1m.csv')


def load5():
    old = pd.read_csv(OLD5, parse_dates=['date']).set_index('date')
    old[['open', 'high', 'low', 'close']] /= 3.0
    new = pd.read_csv(NEW5, index_col=0, parse_dates=True)
    new.index.name = 'date'
    df = pd.concat([old, new]).sort_index()
    return df[~df.index.duplicated(keep='last')]


def load1():
    df = pd.read_csv(ONE, index_col=0, parse_dates=True)
    df.index.name = 'date'
    return df


def early_features(df, window_min=15):
    """逐日计算早盘 window_min 分钟内的分钟走势特征 + 当日剩余时间走势。"""
    days = df.index.normalize().unique()
    rows = []
    for d in days:
        sub = df[df.index.normalize() == d]
        if len(sub) < 40:
            continue
        t0 = sub.index[0] + pd.Timedelta(minutes=window_min)
        early = sub[sub.index <= t0]
        if len(early) < max(2, window_min // 5):
            continue
        rest = sub[sub.index > t0]
        if len(rest) < 10:
            continue
        op = sub['open'].iloc[0]
        prev_close = df['close'][df.index < sub.index[0]]
        pc = prev_close.iloc[-1] if len(prev_close) else op
        er = early['close'] / op - 1  # 相对开盘价的每分钟累计
        r_early = er.iloc[-1]          # 早盘净涨跌（不含跳空）
        r_early_pc = early['close'].iloc[-1] / pc - 1  # 含跳空
        x = np.arange(len(early))
        slope = np.polyfit(x, early['close'].values, 1)[0] / op * 100  # 每分钟斜率(bps)
        mr = early['close'].pct_change().dropna()
        first_r = early['close'].iloc[0] / op - 1
        last_r = early['close'].iloc[-1] / early['close'].iloc[-2] - 1 if len(early) >= 2 else np.nan
        r_rest = rest['close'].iloc[-1] / early['close'].iloc[-1] - 1  # 剩余时间到收盘
        # 剩余时间路径斜率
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
    print(f'{"特征":<22}{"Pearson r":>10}{"p值":>9}{"Spearman":>10}{"p值":>9}')
    for f in feats:
        d = df[[f, 'rest']].dropna()
        if len(d) < 20:
            continue
        r, p = stats.pearsonr(d[f], d['rest'])
        rs, ps = stats.spearmanr(d[f], d['rest'])
        print(f'{f:<22}{r:>10.3f}{p:>9.3f}{rs:>10.3f}{ps:>9.3f}')


def bucket_table(name, df, feat='net_early', q=5):
    d = df[[feat, 'rest', 'day_ret']].dropna().copy()
    d['bucket'] = pd.qcut(d[feat], q, labels=[f'Q{i + 1}' for i in range(q)], duplicates='drop')
    g = d.groupby('bucket', observed=True).agg(
        n=('rest', 'size'), feat_mean=(feat, 'mean'), rest_mean=('rest', 'mean'),
        rest_med=('rest', 'median'), win=('rest', lambda s: (s > 0).mean()),
        day_mean=('day_ret', 'mean'))
    print(f'\n--- {name}: 早盘{feat} 五分位 vs 后续走势 ---')
    for k, v in g.iterrows():
        print(f'{k}: 早盘均值{v.feat_mean:+.2%} | 后续均值{v.rest_mean:+.2%} 中位{v.rest_med:+.2%} '
              f'胜率{v.win:.0%} | 全天{v.day_mean:+.2%} (n={v.n:.0f})')


def regime_split(df):
    """按昨日收盘是否高于MA20分两组看相关性。"""
    d5 = load5()
    daily = d5['close'].resample('D').last().dropna()
    ma20 = daily.rolling(20).mean()
    above = (daily > ma20).shift(1)  # 昨日状态（今日开盘前已知）
    def tag(d):
        t = pd.Timestamp(d)
        idx = above.index[above.index <= t]
        return above.loc[idx[-1]] if len(idx) else np.nan
    df['trend_up'] = df['day'].map(tag)
    for lbl, sub in (('多头日(昨收>MA20)', df[df.trend_up == True]),
                     ('空头日(昨收<MA20)', df[df.trend_up == False])):
        d = sub[['net_early', 'rest']].dropna()
        if len(d) > 20:
            r, p = stats.pearsonr(d['net_early'], d['rest'])
            print(f'{lbl}: n={len(d)} 早盘净涨跌vs后续 Pearson r={r:+.3f} (p={p:.3f})')


def autocorr_minutes(df, max_lag=6, label=''):
    """跨日合并的分钟收益自相关（日内动量持续性，仅同日配对）。"""
    day = df.index.normalize().values
    mret = df['close'].pct_change().values
    same = np.concatenate([[False], day[1:] == day[:-1]])
    mret_s = pd.Series(np.where(same, mret, np.nan))
    print(f'\n--- 日内分钟收益自相关 {label}（5分钟粒度）---')
    for lag in range(1, max_lag + 1):
        a = mret_s
        b = mret_s.shift(lag)
        m = a.notna() & b.notna()
        if m.sum() > 100:
            r, p = stats.pearsonr(a[m], b[m])
            print(f'lag={lag}（{lag * 5}分钟）: r={r:+.3f} (p={p:.3f})')


def main():
    df = load5()
    f15 = early_features(df, 15)
    f30 = early_features(df, 30)
    print('样本天数: 15分钟窗', len(f15), '| 30分钟窗', len(f30))
    feats = ['net_early', 'net_early_pc', 'slope_early', 'first_r', 'last_r', 'vol_early', 'up_share']
    corr_table('5分钟数据·15分钟早盘窗口', f15, feats)
    corr_table('5分钟数据·30分钟早盘窗口', f30, feats)
    # 早盘斜率 vs 剩余时间斜率
    d = f30[['slope_early', 'slope_rest']].dropna()
    r, p = stats.pearsonr(d['slope_early'], d['slope_rest'])
    print(f'\n早盘30分钟斜率 vs 剩余时间斜率: Pearson r={r:+.3f} (p={p:.3f})')
    bucket_table('15分钟', f15, 'net_early')
    bucket_table('30分钟', f30, 'net_early')
    bucket_table('30分钟(斜率)', f30, 'slope_early')
    regime_split(f30)
    autocorr_minutes(df, 6, '全样本(5m)')

    # 1分钟粒度对照
    try:
        df1 = load1()
        g15 = early_features(df1, 15)
        g30 = early_features(df1, 30)
        print(f'\n===== 1分钟数据对照（{len(g30)} 天）=====')
        corr_table('1分钟·15分钟早盘窗口', g15, feats)
        corr_table('1分钟·30分钟早盘窗口', g30, feats)
    except Exception as e:
        print('1分钟数据对照失败:', str(e)[:100])


if __name__ == '__main__':
    main()
