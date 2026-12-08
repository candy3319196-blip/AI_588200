# -*- coding: utf-8 -*-
"""06_eda.py — 探索性分析：覆盖度、波动/趋势特征、相关性、事件前研究准备。"""
import os
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

plt.rcParams['font.sans-serif'] = ['Microsoft YaHei', 'SimHei']
plt.rcParams['axes.unicode_minus'] = False

from data_loader import load_588200, load_series, load_sina

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIG = os.path.join(ROOT, 'output', 'figs')
os.makedirs(FIG, exist_ok=True)


def coverage(df, name):
    print(f'[{name}] {len(df)} rows, {df.index[0].date()} -> {df.index[-1].date()}, '
          f'NaN close: {df["close"].isna().sum()}')


def main():
    etf = load_588200()
    idx685 = load_series('000685.csv', 'sh000685_sina.csv')
    hs300 = load_series('000300.csv', 'sh000300_sina.csv')
    kc50 = load_series('000688.csv', 'sh000688_sina.csv')
    sox = load_sina('.SOX_sina.csv')

    for df, n in [(etf, '588200'), (idx685, '000685'), (hs300, '000300'), (kc50, '000688'), (sox, 'SOX')]:
        coverage(df, n)

    # ---- 收益与波动特征 ----
    ret = etf['close'].pct_change()
    print('\n=== 588200 收益统计（日收益，%）===')
    print(ret.describe().to_string())
    ann_ret = (etf['close'].iloc[-1] / etf['close'].iloc[0]) ** (252 / len(etf)) - 1
    ann_vol = ret.std() * np.sqrt(252)
    print(f'上市以来年化收益={ann_ret:.2%} 年化波动={ann_vol:.2%}')

    # 滚动波动
    rv20 = ret.rolling(20).std() * np.sqrt(252)
    rv60 = ret.rolling(60).std() * np.sqrt(252)

    # ---- 相关性 ----
    allr = pd.DataFrame({
        '588200': etf['close'].pct_change(),
        '000685': idx685['close'].pct_change(),
        '000300': hs300['close'].pct_change(),
        '000688': kc50['close'].pct_change(),
        'SOX': sox['close'].pct_change(),
    }).dropna()
    print('\n=== 日收益相关系数（全样本）===')
    print(allr.corr().round(3).to_string())

    # 滚动60日相关 588200 vs SOX / 000300
    roll_corr_sox = allr['588200'].rolling(60).corr(allr['SOX'])
    roll_corr_300 = allr['588200'].rolling(60).corr(allr['000300'])
    print(f'\n滚动60日相关：vs SOX 均值={roll_corr_sox.mean():.3f} 区间=[{roll_corr_sox.min():.3f},{roll_corr_sox.max():.3f}]')
    print(f'滚动60日相关：vs 000300 均值={roll_corr_300.mean():.3f}')

    # ---- 图1：价格与净值 ----
    fig, axes = plt.subplots(3, 1, figsize=(12, 12))
    ax = axes[0]
    for df, lab in [(etf, '588200'), (idx685, '000685'), (kc50, '000688')]:
        ax.plot((df['close'] / df['close'].iloc[0]), label=lab, lw=1.2)
    ax.set_title('净值对比（各自归一）')
    ax.legend()
    ax.grid(alpha=0.3)
    ax = axes[1]
    ax.plot(rv20, label='20日年化波动', lw=1)
    ax.plot(rv60, label='60日年化波动', lw=1)
    ax.set_title('588200 滚动年化波动率')
    ax.legend()
    ax.grid(alpha=0.3)
    ax = axes[2]
    dd = etf['close'] / etf['close'].cummax() - 1
    ax.fill_between(dd.index, dd.values, 0, color='red', alpha=0.4)
    ax.set_title('588200 回撤')
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(os.path.join(FIG, 'eda_price_vol_dd.png'), dpi=120)
    plt.close(fig)
    print('\n[saved] eda_price_vol_dd.png')

    # ---- 分年度表现 ----
    yr = (1 + ret).resample('YE').prod() - 1
    print('\n=== 588200 分年度收益 ===')
    print(yr.to_string())

    # ---- 趋势状态统计：MA200 上下占比 ----
    ma200 = etf['close'].rolling(200).mean()
    above = (etf['close'] > ma200).mean()
    print(f'\nMA200 之上时间占比={above:.1%}')
    ma60 = etf['close'].rolling(60).mean()
    print(f'MA60 之上时间占比={(etf["close"] > ma60).mean():.1%}')


if __name__ == '__main__':
    main()
