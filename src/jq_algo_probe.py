# -*- coding: utf-8 -*-
"""探测聚宽策略列表与编辑页表单结构（为回测API提交做准备）。"""
import json, os, re
import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36'}
S = requests.Session()
S.headers.update(UA)
with open(os.path.join(ROOT, 'logs', 'jq_session.json')) as f:
    for k, v in json.load(f).items():
        S.cookies.set(k, v)

# 1) 策略列表
r = S.get('https://www.joinquant.com/algorithm/index/list', timeout=30)
print('list status', r.status_code, 'len', len(r.text))
ids = re.findall(r'algorithmId["\']?\s*[:=]\s*["\']?([0-9a-f]{8,})', r.text)
print('algorithmIds found:', ids[:10])
m = re.findall(r'href="[^"]*algorithm/index/edit\?algorithmId=([^"&]+)', r.text)
print('edit links:', m[:10])

# 2) 编辑页（无 id）
r2 = S.get('https://www.joinquant.com/algorithm/index/edit', timeout=30)
print('edit status', r2.status_code, 'len', len(r2.text))
inputs = re.findall(r'<input[^>]*name="([^"]+)"[^>]*value="([^"]*)"', r2.text)
for n, v in inputs:
    if 'algorithm' in n or 'backtest' in n or 'encr' in n.lower():
        print('input:', n, '=', v[:60])
print('has textarea:', 'textarea' in r2.text)
