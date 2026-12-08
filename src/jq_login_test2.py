# -*- coding: utf-8 -*-
"""登录聚宽并验证登录态；响应落盘为 utf-8 文件检查。"""
import requests, hashlib, os, json, re

U = os.environ.get('JQ_USER', '你的手机号')
P = os.environ.get('JQ_PASS', '你的密码')
UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36',
      'Referer': 'https://www.joinquant.com/login'}
LOG = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'logs')
os.makedirs(LOG, exist_ok=True)


def dump(name, text):
    with open(os.path.join(LOG, name), 'w', encoding='utf-8') as f:
        f.write(text)


s = requests.Session()
s.headers.update(UA)

# 0) 登录页表单结构
r0 = s.get('https://www.joinquant.com/login', timeout=20)
dump('login_page.html', r0.text)
print('login page status', r0.status_code, 'len', len(r0.text))
m = re.findall(r'<form[^>]*>.*?</form>', r0.text, re.S)
print('forms found:', len(m))
for f in m[:3]:
    print(f[:500].replace('\n', ' '))
js = re.findall(r'src="([^"]+\.js[^"]*)"', r0.text)
print('js files:', js[:15])

# 1) 登录
r1 = s.post('https://www.joinquant.com/user/login/index',
            data={'username': U, 'password': P},
            timeout=20, allow_redirects=False)
dump('login_resp.html', r1.text)
print('--- login: status', r1.status_code, 'ct', r1.headers.get('Content-Type'))
print('cookies:', {c.name: c.value[:16] for c in s.cookies})
print('body[:600]:', r1.text[:600].replace('\n', ' '))

# 2) 登录态验证：账号页是否出现手机号
r2 = s.get('https://www.joinquant.com/user/account/index', timeout=20)
dump('account_page.html', r2.text)
print('--- account: status', r2.status_code, 'len', len(r2.text))
print('has phone:', (U in r2.text), 'masked:', ('155****' in r2.text))
print('title snippet:', re.search(r'<title>(.*?)</title>', r2.text, re.S).group(1)[:60] if '<title>' in r2.text else 'no title')
