# -*- coding: utf-8 -*-
"""在公共 JS bundle 中定位验证码插件 captcharData 的实现。"""
import requests, re, os

LOG = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'logs')
os.makedirs(LOG, exist_ok=True)
urls = [
    'https://cdn.joinquant.com/dist/static_v2/common/common.header.module.bundle.js?v=1795508472776',
    'https://cdn.joinquant.com/dist/static_v2/component.js?v=1795508472776',
    'https://cdn.joinquant.com/common/js/lib.min.js?v=1795508472776',
]
for u in urls:
    name = u.split('/')[-1].split('?')[0]
    p = os.path.join(LOG, name)
    r = requests.get(u, timeout=30)
    print(f'== {name}: {r.status_code} len={len(r.text)}')
    if r.status_code != 200:
        continue
    src = r.text
    open(p, 'w', encoding='utf-8').write(src)
    hits = 0
    for kw in ['captcharData', 'getCaptchar', 'verifyCode/valideCode', 'verifyCode/sendSMS']:
        idxs = [m.start() for m in re.finditer(re.escape(kw), src)][:3]
        for ix in idxs:
            s = max(0, ix - 200); e = min(len(src), ix + 250)
            print(f'  [{kw}] ...{src[s:e].strip()}...')
            print('  ---')
            hits += 1
    if not hits:
        print('  (no hits)')
