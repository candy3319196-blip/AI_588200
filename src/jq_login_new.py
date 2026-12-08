# -*- coding: utf-8 -*-
"""用新密码登录聚宽（仅一次尝试）。密码不打印。"""
import requests, json, os, re

U = os.environ.get('JQ_USER', '你的手机号')
P = os.environ.get('JQ_PASS', '你的密码')
LOG = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'logs')
os.makedirs(LOG, exist_ok=True)

UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36',
      'X-Requested-With': 'XMLHttpRequest',
      'Referer': 'https://www.joinquant.com/login',
      'Accept': 'application/json, text/javascript, */*; q=0.01'}

s = requests.Session()
s.headers.update(UA)

# 预热登录页，取 token/PHP1SESSID
r0 = s.get('https://www.joinquant.com/login', timeout=20)
print('warmup status', r0.status_code)

# 登录（doLoginByText：字段 username/pwd，明文表单）
r = s.post('https://www.joinquant.com/user/login/doLoginByText',
           data={'username': U, 'pwd': P}, timeout=20)
print('login status', r.status_code, 'ct', r.headers.get('Content-Type'))
try:
    j = r.json()
except Exception:
    print('non-json body:', r.text[:300])
    j = None
if j is not None:
    print('code:', j.get('code'), '| msg:', j.get('msg'), '| error:', j.get('error'))
    d = j.get('data')
    if isinstance(d, dict):
        print('data keys:', list(d.keys()))
        u = d.get('user')
        if isinstance(u, dict):
            print('user keys:', list(u.keys()), '| user:', u.get('user'), '| mobile:', u.get('mobile'))
print('cookies:', {c.name: c.value[:20] for c in s.cookies})

# 登录态校验
try:
    r2 = s.get('https://www.joinquant.com/user/index/isLogin', timeout=20)
    print('isLogin:', r2.text[:200])
except Exception as e:
    print('isLogin FAIL', e)

# 保存会话 cookie
with open(os.path.join(LOG, 'jq_session.json'), 'w') as f:
    json.dump({c.name: c.value for c in s.cookies}, f)
print('session cookies saved to logs/jq_session.json')
