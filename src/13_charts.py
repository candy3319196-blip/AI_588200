# -*- coding: utf-8 -*-
"""13_charts.py — 蓝皮书图表生成。"""
import os
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

plt.rcParams['font.sans-serif'] = ['Microsoft YaHei', 'SimHei']
plt.rcParams['axes.unicode_minus'] = False

from backtest import run_backtest
import strategies as st
from data_loader import load_588200, load_series

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIG = os.path.join(ROOT, 'output', 'figs')
os.makedirs(FIG, exist_ok=True)

etf = load_588200()
OOS_START, OOS_END = '2024-07-01', '2026-12-07'
BT = dict(exec_at='open', commission=0.0001, slippage=0.0005)

STRATS = {
    '双均线(5/60)': (st.dual_ma, dict(fast=5, slow=60, trend_ma=0, use_trend_filter=False)),
    'MACD(12,26,9)': (st.macd_trend, dict(fast=12, slow=26, signal_n=9, zero_filter=False)),
    'Donchian(55/20)': (st.donchian, dict(entry=55, exit_=10, atr_mult=2.0, atr_n=14)),
}

KEY_EVENTS = [
    ('2022-10-07', '美对华半导体管制新规'),
    ('2023-08-29', '华为Mate60麒麟9000S'),
    ('2024-05-24', '大基金三期成立'),
    ('2024-09-24', '一揽子政策发布'),
    ('2025-04-11', '流片地原产地新规'),
    ('2026-07-21', '份额拆分(1:3,前复权已调整)'),
    ('2026-11-03', '年内低点'),
]


def oos_equity(fn, params):
    sig = fn(etf.loc[:OOS_END], **params).loc[OOS_START:OOS_END]
    return run_backtest(etf.loc[OOS_START:OOS_END], sig, **BT)['equity']


def main():
    # fig1 价格与关键事件
    fig, ax = plt.subplots(figsize=(13, 5.5))
    ax.plot(etf.index, etf['close'], lw=1.1, color='#1f77b4', label='588200 收盘价(前复权)')
    for d, lab in KEY_EVENTS:
        t = pd.Timestamp(d)
        if t in etf.index:
            ax.axvline(t, color='gray', ls=':', lw=0.8, alpha=0.7)
            ax.annotate(lab, xy=(t, etf['close'].max()), xytext=(0, 6),
                        textcoords='offset points', fontsize=7.5, rotation=90,
                        ha='right', color='#444')
    ax.set_title('588200 走势与关键事件（2022-10-26 上市 ~ 2026-12-07）')
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(os.path.join(FIG, 'fig1_price_events.png'), dpi=130)
    plt.close(fig)

    # fig2 OOS 净值
    fig, ax = plt.subplots(figsize=(13, 5.5))
    bh = etf.loc[OOS_START:OOS_END, 'close'] / etf.loc[OOS_START, 'close']
    ax.plot(bh.index, bh.values, lw=1.1, color='k', label='买入持有')
    for name, (fn, p) in STRATS.items():
        eq = oos_equity(fn, p)
        ax.plot(eq.index, eq.values, lw=1.2, label=name)
    # 波动率目标 MACD
    base = st.macd_trend(etf.loc[:OOS_END], fast=12, slow=26, signal_n=9, zero_filter=False)
    sigv = st.vol_target(base, etf.loc[:OOS_END], target_vol=0.20, lookback=20).loc[OOS_START:OOS_END]
    eqv = run_backtest(etf.loc[OOS_START:OOS_END], sigv, **BT)['equity']
    ax.plot(eqv.index, eqv.values, lw=1.4, ls='--', label='MACD+波动率目标20%')
    ax.axvline(pd.Timestamp('2026-07-21'), color='gray', ls=':', lw=0.8)
    ax.set_title(f'样本外净值（{OOS_START} ~ {OOS_END}，成本佣金0.01%+滑点0.05%）')
    ax.legend(fontsize=9)
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(os.path.join(FIG, 'fig2_oos_equity.png'), dpi=130)
    plt.close(fig)

    # fig3 回撤曲线
    fig, ax = plt.subplots(figsize=(13, 4.5))
    ax.fill_between(bh.index, (bh / bh.cummax() - 1).values, 0, color='gray', alpha=0.25, label='买入持有')
    for name, (fn, p) in STRATS.items():
        eq = oos_equity(fn, p)
        ax.plot(eq.index, (eq / eq.cummax() - 1).values, lw=1.1, label=name)
    ax.set_title('样本外回撤对比')
    ax.legend(fontsize=9)
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(os.path.join(FIG, 'fig3_oos_drawdown.png'), dpi=130)
    plt.close(fig)

    # fig4 事件CAR柱状图
    cars = [0.13, 0.30, 0.81, 1.47, 2.27]
    wins = ['(0,0)', '(0,1)', '(0,5)', '(0,10)', '(0,20)']
    fig, ax = plt.subplots(figsize=(8, 4))
    ax.bar(wins, cars, color=['#9ecae1', '#6baed6', '#4292c6', '#2171b5', '#08519c'])
    ax.axhline(0, color='k', lw=0.8)
    ax.set_title('利好政策事件后超额收益 CAR（相对科创50，交易日窗口）')
    ax.set_ylabel('平均CAR %')
    ax.grid(alpha=0.3, axis='y')
    fig.tight_layout()
    fig.savefig(os.path.join(FIG, 'fig4_event_car.png'), dpi=130)
    plt.close(fig)

    # fig5 分年度收益
    rows = []
    etf_ret = etf['close'].pct_change()
    for y in (2024, 2025, 2026):
        m = etf_ret[etf_ret.index.year == y]
        rows.append({'year': y, '买入持有': (1 + m).prod() - 1})
        for name, (fn, p) in STRATS.items():
            eq = oos_equity(fn, p)
            m2 = eq.pct_change()[eq.index.year == y]
            rows[-1][name] = (1 + m2).prod() - 1
    df = pd.DataFrame(rows).set_index('year')
    ax = df.plot(kind='bar', figsize=(10, 4.5), rot=0)
    ax.set_title('样本外分年度收益对比')
    ax.axhline(0, color='k', lw=0.8)
    ax.grid(alpha=0.3, axis='y')
    for c in ax.containers:
        ax.bar_label(c, fmt='%.0f%%', fontsize=8)
    fig = ax.get_figure()
    fig.tight_layout()
    fig.savefig(os.path.join(FIG, 'fig5_yearly.png'), dpi=130)
    plt.close(fig)
    print('figures saved to', FIG)


if __name__ == '__main__':
    main()
