# -*- coding: utf-8 -*-
"""05_fetch_sina.py — 新浪源交叉验证数据（含最新12-08）。"""
import akshare as ak
import os

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'data', 'sina')
os.makedirs(OUT, exist_ok=True)


def save(df, name):
    if df is None or not len(df):
        print('[FAIL]', name, 'empty')
        return
    p = os.path.join(OUT, name)
    df.to_csv(p, index=False, encoding='utf-8-sig')
    dcol = df.columns[0]
    print(f'[OK] {name}: rows={len(df)} range={df[dcol].iloc[0]} -> {df[dcol].iloc[-1]} cols={list(df.columns)}')


# ETF 588200（新浪）
try:
    save(ak.fund_etf_hist_sina(symbol='sh588200'), '588200_etf_sina.csv')
except Exception as e:
    print('[FAIL] 588200 sina:', str(e)[:120])

# 指数（新浪）
for code in ('sh000685', 'sh000300', 'sh000688'):
    try:
        save(ak.index_zh_daily_sina(symbol=code), f'{code}_sina.csv')
    except Exception as e:
        print(f'[FAIL] {code} sina:', str(e)[:120])

# 费城半导体（新浪美股）
for sym in ('.SOX', '.NDX'):
    try:
        save(ak.index_us_daily_sina(symbol=sym), f'{sym}_sina.csv')
    except Exception as e:
        print(f'[FAIL] {sym} sina:', str(e)[:120])
print('done')
