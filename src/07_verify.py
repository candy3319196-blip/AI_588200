# -*- coding: utf-8 -*-
"""07_verify.py — jq 与 sina 交叉核对。"""
import numpy as np
import pandas as pd
from data_loader import load_jq, load_sina


def check(jq_name, sina_name, label, cols=('open', 'close')):
    try:
        a = load_jq(jq_name)
    except Exception as e:
        print(f'[skip] {label}: jq 缺失 {e}')
        return
    b = load_sina(sina_name)
    a = a.sort_index()
    b = b.sort_index()
    common = a.index.intersection(b.index)
    print(f'[{label}] jq={a.index[0].date()}->{a.index[-1].date()} ({len(a)}) | '
          f'sina={b.index[0].date()}->{b.index[-1].date()} ({len(b)}) | overlap={len(common)}')
    for c in cols:
        if c in a and c in b:
            diff = (a.loc[common, c] - b.loc[common, c]).abs()
            print(f'   {c}: max|diff|={diff.max():.4f} mean|diff|={diff.mean():.6f}')

    # sina 比 jq 多出的尾部日期
    extra = b.index.difference(a.index)
    if len(extra):
        print('   sina 尾部新增:', [d.date() for d in extra[-6:]])
        print('   588200最新close(sina):', b['close'].iloc[-1] if 'close' in b else '-')


print('=== jq CSV 表头与范围 ===')
for f in ('588200_pre.csv', '000685.csv'):
    df = load_jq(f)
    print(f, 'columns:', list(df.columns), 'index:', df.index[0].date(), '->', df.index[-1].date())
    print(df.head(2).to_string())
    print(df.tail(2).to_string())

check('588200_pre.csv', '588200_etf_sina.csv', '588200 pre vs sina')
check('000685.csv', 'sh000685_sina.csv', '000685')
check('000300.csv', 'sh000300_sina.csv', '000300')
check('000688.csv', 'sh000688_sina.csv', '000688')
