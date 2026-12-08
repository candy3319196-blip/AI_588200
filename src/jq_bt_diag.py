# -*- coding: utf-8 -*-
"""诊断回测状态与接口口径。"""
import json, os
import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36'}
S = requests.Session()
S.headers.update(UA)
with open(os.path.join(ROOT, 'logs', 'jq_session.json')) as f:
    for k, v in json.load(f).items():
        S.cookies.set(k, v)

print('isLogin:', S.get('https://www.joinquant.com/user/index/isLogin', timeout=20).text[:120])

ALGO = '7cce646092d3d6624cff32c0a4253ae6'
DETAIL = '65797638'
LIST_ID = '9de7ec0e4770e9949ccc58ab79f1a95b'

probes = [
    ('list', f'https://www.joinquant.com/algorithm/backtest/list?algorithmId={ALGO}'),
    ('detail', f'https://www.joinquant.com/algorithm/backtest/detail?backtestId={DETAIL}'),
    ('stats_detail', f'https://www.joinquant.com/algorithm/backtest/stats?backtestId={DETAIL}'),
    ('stats_list', f'https://www.joinquant.com/algorithm/backtest/stats?backtestId={LIST_ID}'),
    ('log_detail_off0', f'https://www.joinquant.com/algorithm/backtest/log?backtestId={DETAIL}&offset=0'),
    ('log_list_off0', f'https://www.joinquant.com/algorithm/backtest/log?backtestId={LIST_ID}&offset=0'),
    ('result_detail', f'https://www.joinquant.com/algorithm/backtest/result?backtestId={DETAIL}&offset=0&userRecordOffset=0'),
]
for name, u in probes:
    try:
        r = S.get(u, timeout=30)
        ct = r.headers.get('Content-Type', '')
        body = r.text[:250].replace('\n', ' ')
        print(f'[{name}] {r.status_code} {ct[:30]} :: {body}')
    except Exception as e:
        print(f'[{name}] FAIL {str(e)[:80]}')

# 研究目录复查
r = S.get('https://www.joinquant.com/user/27923930223/api/contents', params={'content': '0'}, timeout=30)
try:
    print('contents:', [i['path'] for i in (r.json().get('content') or [])])
except Exception:
    print('contents raw:', r.status_code, r.text[:200])
