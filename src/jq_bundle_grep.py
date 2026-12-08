# -*- coding: utf-8 -*-
"""下载聚宽登录模块 JS bundle 并搜索登录接口/加密线索。"""
import requests, re, os

LOG = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'logs')
os.makedirs(LOG, exist_ok=True)
url = 'https://cdn.joinquant.com/dist/static_v2/global/user/login/index/index.module.bundle.js?v=1795508472776'
r = requests.get(url, timeout=30)
print('status', r.status_code, 'len', len(r.text))
p = os.path.join(LOG, 'login_bundle.js')
with open(p, 'w', encoding='utf-8') as f:
    f.write(r.text)

pat = re.compile(r'(login[^"\']*|password[^"\']*|md5|MD5|rsa|RSA|encrypt[^"\']*|publicKey|public_key)', re.I)
for m in pat.finditer(r.text):
    s = max(0, m.start() - 80)
    e = min(len(r.text), m.end() + 80)
    seg = r.text[s:e].replace('\n', ' ')
    print('...', seg, '...')
    print('---')
