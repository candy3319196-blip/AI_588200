# -*- coding: utf-8 -*-
"""触发聚宽短信验证码发送。"""
import requests, os, json

U = os.environ.get('JQ_USER', '你的手机号')
LOG = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'logs')
os.makedirs(LOG, exist_ok=True)

UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36',
      'X-Requested-With': 'XMLHttpRequest',
      'Referer': 'https://www.joinquant.com/login'}

s = requests.Session()
s.headers.update(UA)
s.get('https://www.joinquant.com/login', timeout=20)

# 尝试直接发短信（无图形验证码）
r = s.post('https://www.joinquant.com/common/verifyCode/sendSMS', data={'mob': U}, timeout=20)
print('sendSMS status', r.status_code, 'ct', r.headers.get('Content-Type'))
print('body:', r.text[:600])
try:
    j = r.json()
    print('code:', j.get('code'), '| msg:', j.get('msg'), '| error:', j.get('error'), '| data:', j.get('data'))
except Exception as e:
    print('not json:', e)

# 若需要图形验证码，尝试获取图片
try:
    ri = s.get('https://www.joinquant.com/common/verifyCode/valideCode?width=110', timeout=20)
    print('captcha status', ri.status_code, 'ct', ri.headers.get('Content-Type'), 'len', len(ri.content))
    if ri.headers.get('Content-Type', '').startswith('image'):
        with open(os.path.join(LOG, 'captcha.png'), 'wb') as f:
            f.write(ri.content)
        print('captcha saved')
except Exception as e:
    print('captcha fetch fail:', e)

with open(os.path.join(LOG, 'jq_cookies.json'), 'w') as f:
    json.dump({c.name: c.value for c in s.cookies}, f)
print('cookies:', {c.name: c.value[:16] for c in s.cookies})
