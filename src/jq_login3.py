# -*- coding: utf-8 -*-
"""用正确接口 /user/login/doLoginByText 登录聚宽。"""
import requests, re, os, json

U = os.environ.get('JQ_USER', '你的手机号')
P = os.environ.get('JQ_PASS', '你的密码')
LOG = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'logs')

# 1) setCS 线索
p = os.path.join(LOG, 'login_bundle.js')
if os.path.exists(p):
    src = open(p, encoding='utf-8').read()
    for m in re.finditer(r'setCS', src):
        s = max(0, m.start() - 120); e = min(len(src), m.end() + 200)
        print('...', src[s:e].replace('\n', ' '), '...')
        print('---')

UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36',
      'X-Requested-With': 'XMLHttpRequest',
      'Referer': 'https://www.joinquant.com/login'}

s = requests.Session()
s.headers.update(UA)
s.get('https://www.joinquant.com/login', timeout=20)  # 预热拿 cookie

r = s.post('https://www.joinquant.com/user/login/doLoginByText',
           data={'username': U, 'pwd': P}, timeout=20)
print('=== login status', r.status_code, 'ct', r.headers.get('Content-Type'))
try:
    j = r.json()
except Exception:
    j = None
    print('raw:', r.text[:600])
if j is not None:
    print('code:', j.get('code'), '| msg:', j.get('msg'), '| error:', j.get('error'))
    d = j.get('data')
    if isinstance(d, dict):
        print('data keys:', list(d.keys()))
        for k, v in d.items():
            if k in ('username', 'nickName', 'mobile'):
                print(' ', k, '=', v)
            else:
                print(' ', k, '=', str(v)[:12] if isinstance(v, str) else type(v).__name__)
print('cookies:', {c.name: c.value[:16] for c in s.cookies})

# 2) 登录态验证
if j is not None and str(j.get('code')) == '00000':
    r2 = s.get('https://www.joinquant.com/user/account/index', timeout=20)
    print('=== account status', r2.status_code, 'has phone:', (U in r2.text))
    t = re.search(r'<title>(.*?)</title>', r2.text, re.S)
    print('title:', t.group(1).strip()[:60] if t else 'no title')
