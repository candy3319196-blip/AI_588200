# -*- coding: utf-8 -*-
"""下载研究目录中的导出数据。"""
import json, os
import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'data', 'jq')
os.makedirs(OUT, exist_ok=True)
UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36'}
S = requests.Session()
S.headers.update(UA)
with open(os.path.join(ROOT, 'logs', 'jq_session.json')) as f:
    for k, v in json.load(f).items():
        S.cookies.set(k, v)

for fname in ['588200_pre.csv', '588200_none.csv', '000685.csv', '000300.csv', '000688.csv']:
    r = S.get(f'https://www.joinquant.com/user/{JQ_HUB}/api/contents/{fname}',
              params={'content': '1'}, timeout=90)
    j = r.json()
    content = j.get('content')
    if content:
        p = os.path.join(OUT, fname)
        with open(p, 'w', encoding='utf-8') as f:
            f.write(content)
        lines = content.count('\n')
        print('[SAVED]', fname, 'chars=', len(content), 'lines=', lines)
    else:
        print('[EMPTY]', fname, r.status_code, str(j)[:120])
print('done')
