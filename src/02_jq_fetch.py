# -*- coding: utf-8 -*-
"""02_jq_fetch.py — 用 jqdatasdk 拉取 588200 及关联数据。"""
import os
import pandas as pd
from jqdatasdk import (auth, get_query_count, get_price, get_security_info,
                       get_trade_days, get_index_stocks, logout)

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'data', 'jq')
os.makedirs(OUT, exist_ok=True)
END = '2026-12-09'

auth(os.environ.get('JQ_USER', ''), os.environ.get('JQ_PASS', ''))
print('query_count:', get_query_count())
for code in ('588200.XSHG', '000685.XSHG', '000300.XSHG', '000688.XSHG'):
    try:
        info = get_security_info(code)
        print(f'{code}: name={info.display_name}, start={info.start_date}, end={info.end_date}')
    except Exception as e:
        print(f'{code} info FAIL: {e}')

jobs = [
    ('588200.XSHG', '2022-01-01', 'pre'),
    ('588200.XSHG', '2022-01-01', None),
    ('000685.XSHG', '2020-01-01', None),
    ('000300.XSHG', '2020-01-01', None),
    ('000688.XSHG', '2020-01-01', None),
]
for code, start, fq in jobs:
    try:
        df = get_price(code, start_date=start, end_date=END, frequency='daily',
                       fields=['open', 'close', 'high', 'low', 'volume', 'money', 'factor', 'paused'],
                       skip_paused=False, fq=fq)
        name = f"{code.replace('.', '_')}_{fq or 'none'}.csv"
        df.to_csv(os.path.join(OUT, name), encoding='utf-8-sig')
        print(f'[OK] {name}: shape={df.shape} {df.index[0].date()} -> {df.index[-1].date()}', flush=True)
    except Exception as e:
        print(f'[FAIL] {code} fq={fq}: {type(e).__name__} {e}', flush=True)

try:
    td = get_trade_days(start_date='2019-12-30', end_date=END)
    pd.DataFrame({'date': td}).to_csv(os.path.join(OUT, 'trade_days.csv'), index=False, encoding='utf-8-sig')
    print(f'[OK] trade_days: {len(td)}', flush=True)
except Exception as e:
    print(f'[FAIL] trade_days: {e}', flush=True)

for dt in ('2026-12-05', '2025-06-30', '2023-06-30'):
    try:
        st = get_index_stocks('000685.XSHG', date=dt)
        pd.DataFrame({'code': st}).to_csv(os.path.join(OUT, f'constituents_{dt}.csv'), index=False, encoding='utf-8-sig')
        print(f'[OK] constituents {dt}: {len(st)}', flush=True)
    except Exception as e:
        print(f'[FAIL] constituents {dt}: {e}', flush=True)

logout()
print('done', flush=True)
