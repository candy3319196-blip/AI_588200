# -*- coding: utf-8 -*-
"""下载用户研究目录中的 notebook，提取分钟数据下载相关代码。"""
import json
import os

JQ_HUB = os.environ.get('JQ_HUB', '你的聚宽Hub用户名')

import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'data', 'jq_notebooks')
os.makedirs(OUT, exist_ok=True)
UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36'}
S = requests.Session()
S.headers.update(UA)
with open(os.path.join(ROOT, 'logs', 'jq_session.json')) as f:
    for k, v in json.load(f).items():
        S.cookies.set(k, v)

files = ['股票数据下载.ipynb', '开盘走势分析.ipynb', '588200周线技术指标分析.ipynb',
         'Untitled.ipynb', 'Untitled1.ipynb', 'Untitled2.ipynb', 'Untitled3.ipynb',
         'Untitled4.ipynb', 'chanlun_choose.ipynb', '基于机器学习算法的多因子选股-Copy1.ipynb']
for fname in files:
    try:
        r = S.get(f'https://www.joinquant.com/user/{JQ_HUB}/api/contents/{fname}',
                  params={'content': '1'}, timeout=120)
        j = r.json()
        nb = j.get('content')
        if nb is None:
            print(f'[SKIP] {fname}: {r.status_code}')
            continue
        p = os.path.join(OUT, fname)
        with open(p, 'w', encoding='utf-8') as f:
            json.dump(nb, f, ensure_ascii=False)
        codes = [c.get('source', '') for c in nb.get('cells', []) if c.get('cell_type') == 'code']
        interesting = [c for c in codes if any(k in c for k in
                                               ('get_price', 'minute', '5m', '1m', 'attribute_history', 'write_file'))]
        print(f'\n===== {fname}: {len(codes)} 个代码单元，相关 {len(interesting)} 个 =====')
        for c in interesting:
            print('---- cell ----')
            print(c[:1500])
    except Exception as e:
        print(f'[FAIL] {fname}: {type(e).__name__} {str(e)[:100]}')
