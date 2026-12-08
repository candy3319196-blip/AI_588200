# -*- coding: utf-8 -*-
"""测试聚宽登录 API（不打印密码明文）。"""
import requests, hashlib, json

U = os.environ.get('JQ_USER', '你的手机号')
P = os.environ.get('JQ_PASS', '你的密码')
UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36'}

for name, pwd in [('plain', P), ('md5', hashlib.md5(P.encode()).hexdigest())]:
    s = requests.Session()
    s.headers.update(UA)
    try:
        r = s.post('https://www.joinquant.com/user/login/index',
                   data={'username': U, 'password': pwd},
                   timeout=20, allow_redirects=False)
        print(f'--- {name}: status={r.status_code} loc={r.headers.get("Location")} ct={r.headers.get("Content-Type","")[:40]}')
        print('cookies:', {c.name: c.value[:16] for c in s.cookies})
        body = r.text.strip()[:400]
        print('body:', body.replace('\n', ' ')[:400])
        # 登录成功检测：尝试访问用户主页
        if 'sessionid' in s.cookies or 'connect.sid' in s.cookies:
            try:
                r2 = s.get('https://www.joinquant.com/user/account/index', timeout=15)
                hit = '退出' in r2.text or '登录' not in r2.text
                print('whoami status=', r2.status_code, 'logged_in_hint=', hit, 'len=', len(r2.text))
            except Exception as e:
                print('whoami FAIL', e)
    except Exception as e:
        print(f'--- {name}: FAIL {type(e).__name__} {e}')
