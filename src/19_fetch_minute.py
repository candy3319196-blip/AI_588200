# -*- coding: utf-8 -*-
"""19_fetch_minute.py — 从研究目录下载用户已有的分钟数据。"""
import json
import os

JQ_HUB = os.environ.get('JQ_HUB', '你的聚宽Hub用户名')

import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'data', 'jq_minute')
os.makedirs(OUT, exist_ok=True)
UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36'}
S = requests.Session()
S.headers.update(UA)
with open(os.path.join(ROOT, 'logs', 'jq_session.json')) as f:
    for k, v in json.load(f).items():
        S.cookies.set(k, v)

for fname in ('588200_5m_data.csv', 'ETF_588200_1m.csv', 'daily_consistency_report.csv', 'interval_summary_report.csv'):
    try:
        r = S.get(f'https://www.joinquant.com/user/{JQ_HUB}/api/contents/{fname}',
                  params={'content': '1'}, timeout=120)
        j = r.json()
        content = j.get('content')
        if content:
            p = os.path.join(OUT, fname)
            with open(p, 'w', encoding='utf-8') as f:
                f.write(content)
            print(f'[SAVED] {fname}: {len(content)} chars, {content.count(chr(10))} lines')
            print('  head:', content.split(chr(10))[:2])
            print('  tail:', content.split(chr(10))[-3:-1])
        else:
            print(f'[EMPTY] {fname}: {r.status_code} {str(j)[:120]}')
    except Exception as e:
        print(f'[FAIL] {fname}: {type(e).__name__} {str(e)[:120]}')
