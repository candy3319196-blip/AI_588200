# -*- coding: utf-8 -*-
"""01b_fetch_data.py — 修正版：指数用 index_zh_hist_em；ETF 限流退避重试；SOX 走东财全球指数直连。"""
import akshare as ak
import pandas as pd
import requests
import time
import os

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'data')
os.makedirs(OUT, exist_ok=True)
END = '20261210'


def save(df, name):
    p = os.path.join(OUT, name)
    df.to_csv(p, index=False, encoding='utf-8-sig')
    print(f'[OK] {name}: rows={len(df)} range={df.iloc[0,0]} -> {df.iloc[-1,0]} cols={list(df.columns)}', flush=True)
    return p


# 1) 指数（新函数名 index_zh_hist_em）
for code in ('000685', '000300', '000688', '932000'):
    try:
        df = ak.index_zh_hist_em(symbol=code, period='daily', start_date='20190101', end_date=END)
        if df is not None and len(df):
            save(df, f'{code}_index.csv')
    except Exception as e:
        print(f'[FAIL] index {code}: {e}', flush=True)

# 2) SOX：东财全球指数直连（secid=100.SOX），失败则试新浪
try:
    url = 'https://push2his.eastmoney.com/api/qt/stock/kline/get'
    params = dict(secid='100.SOX', fields1='f1,f2,f3,f4,f5,f6',
                  fields2='f51,f52,f53,f54,f55,f56,f57,f58', klt=101, fqt=0,
                  beg='20190101', end='20261210', lmt=1000000)
    r = requests.get(url, params=params, timeout=30)
    j = r.json()
    kl = j.get('data', {}).get('klines') or []
    if kl:
        rows = [x.split(',') for x in kl]
        df = pd.DataFrame(rows, columns=['date', 'open', 'close', 'high', 'low', 'volume', 'amount', 'amplitude'])
        save(df, 'SOX.csv')
    else:
        print('[FAIL] SOX emtpy', j, flush=True)
except Exception as e:
    print(f'[FAIL] SOX eastmoney: {e}', flush=True)
    try:
        df = ak.index_us_stock_sina(symbol='.SOX')
        if df is not None and len(df):
            save(df.reset_index(), 'SOX.csv')
    except Exception as e2:
        print(f'[FAIL] SOX sina: {e2}', flush=True)

# 3) ETF 588200：限流退避（每 6 分钟一次，最多 3 次）
for attempt in (1, 2, 3):
    try:
        df = ak.fund_etf_hist_em(symbol='588200', period='daily', start_date='20200101', end_date=END, adjust='qfq')
        if df is not None and len(df):
            save(df, '588200_etf_qfq.csv')
            df2 = ak.fund_etf_hist_em(symbol='588200', period='daily', start_date='20200101', end_date=END, adjust='')
            if df2 is not None and len(df2):
                save(df2, '588200_etf_raw.csv')
            break
        else:
            print(f'[WARN] etf attempt {attempt}: empty', flush=True)
    except Exception as e:
        print(f'[WARN] etf attempt {attempt} fail: {e}', flush=True)
    if attempt < 3:
        print(f'[INFO] 限流等待 360s 后重试 ({attempt}/3)...', flush=True)
        time.sleep(360)

print('done', flush=True)
