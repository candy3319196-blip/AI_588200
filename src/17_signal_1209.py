# -*- coding: utf-8 -*-
"""17_signal_1209.py — 计算 12-09 出入场信号（数据截至 12-08 收盘）。"""
import json
import os
import re
import numpy as np
import pandas as pd
import requests

import strategies as st
from data_loader import load_588200

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36'}


def latest_bar():
    r = requests.get('https://web.ifzq.gtimg.cn/appstock/app/fqkline/get',
                     params={'param': 'sh588200,day,2026-11-01,2026-12-08,60,qfq'},
                     headers=UA, timeout=15)
    j = r.json()
    k = j['data']['sh588200']['qfqday']
    return pd.DataFrame(k, columns=['date', 'open', 'close', 'high', 'low', 'volume']).astype(
        {'open': float, 'close': float, 'high': float, 'low': float, 'volume': float})


def main():
    etf = load_588200()
    lb = latest_bar()
    lb['date'] = pd.to_datetime(lb['date'])
    lb = lb.set_index('date')
    new = lb[lb.index > etf.index[-1]]
    print('新增K线:', new[['open', 'high', 'low', 'close']].to_string())
    if len(new) == 0:
        print('无新增，数据仍截至', etf.index[-1].date())
    etf = pd.concat([etf, new[['open', 'high', 'low', 'close', 'volume']].assign(money=np.nan)]).sort_index()
    if len(new):
        etf.to_csv(os.path.join(ROOT, 'data', 'merged', '588200_daily.csv'), encoding='utf-8-sig')

    last = etf.index[-1]
    print(f'\n数据截至: {last.date()} 收盘 {etf["close"].iloc[-1]:.3f}')

    # ---- 各策略信号（sig[t] = t日收盘后状态；t+1开盘按变化执行）----
    PARAMS = {
        'MACD(12,26,9)': (st.macd_trend, dict(fast=12, slow=26, signal_n=9, zero_filter=False)),
        '双均线(5/60)': (st.dual_ma, dict(fast=5, slow=60, trend_ma=0, use_trend_filter=False)),
        'Donchian(55/20,ATR×2)': (st.donchian, dict(entry=55, exit_=20, atr_mult=2.0, atr_n=14)),
    }
    print('\n=== 12-09 操作信号（12-08收盘生成 → 12-09开盘执行）===')
    for name, (fn, p) in PARAMS.items():
        sig = fn(etf, **p)
        cur = sig.iloc[-1]
        prev = sig.iloc[-2]
        if cur > prev:
            act = '★ 买入信号：12-09 开盘买入/加仓'
        elif cur < prev:
            act = '★ 卖出信号：12-09 开盘卖出/清仓'
        else:
            act = '持有' if cur == 1 else '空仓等待'
        print(f'{name}: 12-08收盘后状态={int(cur)} (12-07状态={int(prev)}) -> {act}')

    # MACD 指标值
    close = etf['close']
    dif = close.ewm(span=12, adjust=False).mean() - close.ewm(span=26, adjust=False).mean()
    dea = dif.ewm(span=9, adjust=False).mean()
    print(f'\nMACD 指标(12-08): DIF={dif.iloc[-1]:.4f} DEA={dea.iloc[-1]:.4f} '
          f'柱={(dif - dea).iloc[-1]:.4f}')
    ma5 = close.rolling(5).mean().iloc[-1]
    ma20 = close.rolling(20).mean().iloc[-1]
    ma60 = close.rolling(60).mean().iloc[-1]
    ma200 = close.rolling(200).mean().iloc[-1]
    print(f'均线(12-08): MA5={ma5:.3f} MA20={ma20:.3f} MA60={ma60:.3f} MA200={ma200:.3f} '
          f'收盘={close.iloc[-1]:.3f}')

    # Donchian 止损位（若持仓）
    hh = close.iloc[-1]
    tr = pd.concat([etf['high'] - etf['low'],
                    (etf['high'] - close.shift(1)).abs(),
                    (etf['low'] - close.shift(1)).abs()], axis=1).max(axis=1)
    atr = tr.rolling(14).mean().iloc[-1]
    print(f'Donchian 参考: 55日新高={etf["high"].iloc[-55:-1].max():.3f} '
          f'20日新低={etf["low"].iloc[-20:-1].min():.3f} ATR14={atr:.3f} '
          f'(若持仓移动止损=入场后最高收盘-2×ATR)')

    # 波动率目标仓位（MACD × 30%）
    ret = close.pct_change()
    rv = ret.rolling(20).std().iloc[-1] * np.sqrt(252)
    scale = (0.30 / rv).clip(0, 1.0)
    macd_sig = st.macd_trend(etf, fast=12, slow=26, signal_n=9, zero_filter=False).iloc[-1]
    print(f'\n波动率目标(30%)：20日已实现年化波动={rv:.1%} → 仓位系数={scale:.2f} '
          f'→ MACD 信号下建议仓位={macd_sig * scale:.0%}')

    # 政策日历窗口检查
    events = []
    with open(os.path.join(ROOT, 'docs', '政策事件日历.md'), encoding='utf-8') as f:
        for line in f:
            if not line.startswith('| 20'):
                continue
            cells = [c.strip() for c in line.strip().strip('|').split('|')]
            if len(cells) < 6:
                continue
            d = cells[0].split('~')[0].split('（')[0].strip()
            try:
                dt = pd.Timestamp(d)
            except Exception:
                continue
            if dt >= pd.Timestamp('2026-11-10'):
                events.append((dt, cells[1], cells[3]))
    print('\n近期政策事件(2026-11-10 后):')
    for dt, title, s in sorted(events):
        print(f'  {dt.date()} [{s}] {title[:44]}')
    # 事件窗口是否仍在10个交易日内
    dates = pd.DatetimeIndex(etf.index)
    recent_good = [dt for dt, t, s in events if '利好' in s]
    active = False
    for e in recent_good:
        i = dates.searchsorted(e)
        if i < len(dates) and len(dates) - 1 - i <= 10 and len(dates) - 1 > i:
            active = True
            print(f'  → 利好事件 {e.date()} 仍在持有窗口内（MA60门控={close.iloc[-1] > ma60}）')
    if not active and recent_good:
        print('  → 无仍在10日窗口内的利好事件')

    # 指数对照
    try:
        idx = pd.read_csv(os.path.join(ROOT, 'data', 'sina', 'sh000685_sina.csv'), parse_dates=['date']).set_index('date')
        print(f'\n000685 指数 12-08 收盘: {idx["close"].iloc[-1]:.2f}（当日涨跌 '
              f'{(idx["close"].iloc[-1] / idx["close"].iloc[-2] - 1):+.2%}）')
    except Exception:
        pass


if __name__ == '__main__':
    main()
