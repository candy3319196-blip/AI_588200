# -*- coding: utf-8 -*-
"""获取滑块拼图 captchar 数据并推断缺口位置。"""
import requests, os, json, itertools

U = os.environ.get('JQ_USER', '你的手机号')
LOG = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'logs')
os.makedirs(LOG, exist_ok=True)

UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36',
      'X-Requested-With': 'XMLHttpRequest',
      'Referer': 'https://www.joinquant.com/login'}

s = requests.Session()
s.headers.update(UA)
s.get('https://www.joinquant.com/login', timeout=20)

r = s.post('https://www.joinquant.com/common/verifyCode/captchar', data={}, timeout=20)
print('captchar status', r.status_code)
j = r.json()
print('code:', j.get('code'), '| msg:', j.get('msg'))
d = j.get('data') or {}
safe = {k: (v if not isinstance(v, str) or len(v) < 80 else v[:60] + '...') for k, v in d.items()}
print(json.dumps(safe, ensure_ascii=False, indent=1))

# 下载图片
for key in ('bgImg', 'hqImg'):
    u = d.get(key)
    if u:
        if u.startswith('//'):
            u = 'https:' + u
        elif u.startswith('/'):
            u = 'https://www.joinquant.com' + u
        ri = s.get(u, timeout=30)
        fn = os.path.join(LOG, key + '.png')
        open(fn, 'wb').write(ri.content)
        print(key, '->', fn, ri.headers.get('Content-Type'), len(ri.content))

points = d.get('point') or []
print('points:', points)
print('axisY:', d.get('axisY'), 'blockW:', d.get('blockW'), 'blockH:', d.get('blockH'),
      'bgImgW:', d.get('bgImgW'), 'bgImgH:', d.get('bgImgH'))

# 推断缺口：假设碎片按规则网格排列、缺一块
if points:
    xs = sorted({p[0] for p in points})
    ys = sorted({p[1] for p in points})
    print('unique xs:', xs, 'unique ys:', ys)
    cands = []
    for y in ys:
        for x in xs:
            if [x, y] not in [list(p) for p in points]:
                cands.append((x, y))
    print('missing grid slots:', cands)

with open(os.path.join(LOG, 'jq_sess.json'), 'w') as f:
    json.dump({c.name: c.value for c in s.cookies}, f)
print('session cookies saved')
