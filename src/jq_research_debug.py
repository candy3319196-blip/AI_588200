# -*- coding: utf-8 -*-
"""调试研究环境 SSO 与 Contents 接口。"""
import json, os, re
import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36'}
S = requests.Session()
S.headers.update(UA)
with open(os.path.join(ROOT, 'logs', 'jq_session.json')) as f:
    for k, v in json.load(f).items():
        S.cookies.set(k, v)

html = S.get('https://www.joinquant.com/default/research/redirect', timeout=30).text
mob = re.search(r'var mob\s*=\s*"([^"]*)"', html).group(1)
sid = re.search(r'var sessionId\s*=\s*"([^"]+)"', html).group(1)
url = re.search(r"Cy\.postRedirect\('([^']+)'", html).group(1)
print('mob:', mob, '| postUrl:', url)

r = S.post(url, data={'username': mob, 'token': sid}, allow_redirects=True, timeout=30)
print('hub login final status:', r.status_code, '| final url:', r.url)
print('hub cookies:', {c.name: c.value[:20] for c in S.cookies})
m = re.search(r'data-base-url="([^"]+)"', r.text)
print('data-base-url:', m.group(1) if m else None)
print('body head:', r.text[:300].replace('\n', ' '))

base = f'https://www.joinquant.com/user/{mob}'
for path in ['/api', '/api/contents?content=0', '/api/kernels', '/api/kernelspecs']:
    rr = S.get(base + path, timeout=30)
    try:
        j = rr.json()
        print(path, '->', rr.status_code, json.dumps(j, ensure_ascii=False)[:300])
    except Exception:
        print(path, '->', rr.status_code, rr.text[:200].replace('\n', ' '))
