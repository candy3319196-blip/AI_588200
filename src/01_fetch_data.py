# -*- coding: utf-8 -*-
"""01_fetch_data.py — 公开源（东方财富/akshare）拉取 588200 及相关数据，用于交叉验证。"""
import akshare as ak
import pandas as pd
import os

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'data')
os.makedirs(OUT, exist_ok=True)

END = '20261210'


def save(df, name):
    p = os.path.join(OUT, name)
    df.to_csv(p, index=False, encoding='utf-8-sig')
    print(f'[OK] {name}: rows={len(df)} range={df.iloc[0,0]} -> {df.iloc[-1,0]} cols={list(df.columns)}')
    return p


# 1) ETF 588200（前复权 + 不复权各一份）
for adj in ('qfq', ''):
    try:
        df = ak.fund_etf_hist_em(symbol='588200', period='daily', start_date='20200101', end_date=END, adjust=adj)
        if df is not None and len(df):
            save(df, f"588200_etf_{adj or 'raw'}.csv")
    except Exception as e:
        print(f'[FAIL] etf adj={adj}: {e}')

# 2) 指数：科创芯片000685、沪深300、科创50、全指半导体932000
for code in ('000685', '000300', '000688', '932000'):
    try:
        df = ak.index_zh_a_hist(symbol=code, period='daily', start_date='20190101', end_date=END)
        if df is not None and len(df):
            save(df, f'{code}_index.csv')
    except Exception as e:
        print(f'[FAIL] index {code}: {e}')

# 3) 全球指数：费城半导体
for name in ('费城半导体',):
    try:
        df = ak.index_global_hist_em(symbol=name)
        if df is not None and len(df):
            save(df, f'SOX_{name}.csv')
    except Exception as e:
        print(f'[FAIL] global {name}: {e}')

print('done')
