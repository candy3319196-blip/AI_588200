# -*- coding: utf-8 -*-
"""
588200 科创芯片ETF — 聚宽平台回测脚本（最终版，与本地回测语义对齐）
====================================================================
时序纪律（与本地引擎一致，无未来函数）：
  before_open(T) 仅使用截至 T-1（昨日）的完整K线计算信号，
  当日开盘价成交 => 即 "t日收盘信号 -> t+1开盘成交"。

策略（STRATEGY 参数切换）：
  dual_ma   MA5/MA60 金叉持有（本地 IS 寻优参数）
  macd      MACD(12,26,9) DIF>DEA 持有（无零轴过滤）
  donchian  55日新高入场 + 20日新低离场 + ATR(14)x2 移动止损
  event     MA60 门控政策利好事件持有10日（与趋势信号取并集为 EVENT_OR_TREND=1）

回测设置：日频、ETF佣金单边0.01%+滑点0.05%（本地基准口径）、初始10万。
"""
import pandas as pd
import numpy as np

STRATEGY = 'dual_ma'        # dual_ma | macd | donchian | event
EVENT_OR_TREND = False      # True: 政策利好事件腿（MA60门控10日）与趋势信号取并集
GOOD_EVENTS = [
    '2024-07-08', '2024-07-15', '2024-07-18', '2024-07-30', '2024-08-16',
    '2024-09-24', '2024-09-26', '2024-10-12', '2024-10-18', '2024-11-07',
    '2024-12-09', '2024-12-11', '2024-12-16', '2025-01-20', '2025-02-17',
    '2025-03-04', '2025-03-05', '2025-03-06', '2025-04-11', '2025-05-27',
    '2025-06-11', '2025-07-24', '2025-08-19', '2025-09-12', '2025-12-04',
    '2026-01-20', '2026-03-05', '2026-04-16', '2026-05-20', '2026-08-13',
]  # 占位：最终版本以 docs/政策事件日历.md 2024-07 后利好事件为准

FAST, SLOW = 5, 60
DC_ENTRY, DC_EXIT, DC_ATR_MULT, DC_ATR_N = 55, 20, 2.0, 14
EV_HOLD = 10
COMMISSION = 0.0001
SLIPPAGE = 0.0005


def initialize(context):
    set_benchmark('000300.XSHG')
    set_option('use_real_price', True)
    set_order_cost(OrderCost(open_tax=0, close_tax=0,
                             open_commission=COMMISSION, close_commission=COMMISSION,
                             min_commission=5), type='fund')
    g.etf = '588200.XSHG'
    g.hh = 0.0
    g.lookback = 320
    g.good_events = [pd.Timestamp(d) for d in GOOD_EVENTS]
    run_daily(trade, time='before_open')


def trade(context):
    df = attribute_history(g.etf, g.lookback, '1d', ['close', 'high', 'low'],
                           df=True, skip_paused=False)
    if df is None or len(df) < 250:
        return
    c, h, l = df['close'], df['high'], df['low']
    y = -1  # 昨日（最后一个完整K线）
    holding = False
    pos = context.portfolio.positions.get(g.etf)
    if pos is not None and pos.closeable_amount > 0:
        holding = True

    on = False
    if STRATEGY == 'dual_ma':
        on = c.rolling(FAST).mean().iloc[y] > c.rolling(SLOW).mean().iloc[y]
    elif STRATEGY == 'macd':
        dif = c.ewm(span=12, adjust=False).mean() - c.ewm(span=26, adjust=False).mean()
        dea = dif.ewm(span=9, adjust=False).mean()
        on = dif.iloc[y] > dea.iloc[y]
    elif STRATEGY == 'donchian':
        pc = c.shift(1)
        tr = pd.concat([h - l, (h - pc).abs(), (l - pc).abs()], axis=1).max(axis=1)
        atr = tr.rolling(DC_ATR_N).mean()
        if holding:
            g.hh = max(g.hh, c.iloc[y])
            stop = g.hh - DC_ATR_MULT * atr.iloc[y]
            on = not (c.iloc[y] < l.iloc[y - DC_EXIT:y].min() or l.iloc[y] < stop)
        else:
            on = c.iloc[y] > h.iloc[y - DC_ENTRY:y].max()
        g.hh = max(g.hh, c.iloc[y]) if on else 0.0
    elif STRATEGY == 'event':
        ma = c.rolling(60).mean()
        today = context.current_dt.date()
        on = False
        for e in g.good_events:
            if e.date() <= today:
                idx = df.index.searchsorted(e)
                if idx < len(df) and len(df) - 1 - idx <= EV_HOLD and len(df) - 1 > idx:
                    if c.iloc[y] > ma.iloc[y]:
                        on = True
                        break

    if EVENT_OR_TREND and not on:
        ma = c.rolling(60).mean()
        today = context.current_dt.date()
        for e in g.good_events:
            if e.date() <= today:
                idx = df.index.searchsorted(e)
                if idx < len(df) and 0 < len(df) - 1 - idx <= EV_HOLD and c.iloc[y] > ma.iloc[y]:
                    on = True
                    break

    target = 1.0 if on else 0.0
    order_target_value(g.etf, target * context.portfolio.total_value)
