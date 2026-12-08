# -*- coding: utf-8 -*-
"""22_minute_dump.py — 用分钟级回测在聚宽内导出最新5分钟数据(2026-04-01~2026-12-07)。"""
import base64
import json
import os

JQ_HUB = os.environ.get('JQ_HUB', '你的聚宽Hub用户名')
import time

import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36'}
S = requests.Session()
S.headers.update(UA)
with open(os.path.join(ROOT, 'logs', 'jq_session.json')) as f:
    for k, v in json.load(f).items():
        S.cookies.set(k, v)

BT_CODE = r'''
def initialize(context):
    g.done = False
    run_daily(dump, time='14:55')

def dump(context):
    if g.done:
        return
    g.done = True
    try:
        df = get_price('588200.XSHG',
                       start_date='2026-04-01 09:30:00',
                       end_date='2026-12-07 14:55:00',
                       frequency='5m',
                       fields=['open','close','high','low','volume','money'],
                       skip_paused=False, fq='pre')
        write_file('588200_5m_latest.csv', df.to_csv())
        log.info('DUMP5M_OK rows=' + str(len(df)))
        log.info('DUMP5M_HEAD ' + df.head(2).to_json())
        log.info('DUMP5M_TAIL ' + df.tail(2).to_json())
    except Exception as e:
        log.error('DUMP5M_ERR ' + repr(e)[:300])
'''

code_b64 = base64.b64encode(BT_CODE.encode('utf-8')).decode()
data = {
    'algorithm[algorithmId]': '7cce646092d3d6624cff32c0a4253ae6',
    'algorithm[name]': 'dsh_588200_minute_dump',
    'algorithm[accessControl]': '0',
    'algorithm[code]': code_b64,
    'encrType': 'base64',
    'backtest[startTime]': '2026-12-07 00:00:00',
    'backtest[endTime]': '2026-12-07 23:59:59',
    'backtest[baseCapital]': '100000',
    'backtest[frequency]': 'minute',
    'backtest[type]': '0',
    'backtest[pyVersion]': '3',
}
r = S.post('https://www.joinquant.com/algorithm/index/build', data=data,
           headers={'Referer': 'https://www.joinquant.com/algorithm/index/edit?algorithmId=7cce646092d3d6624cff32c0a4253ae6'},
           timeout=60).json()
print('build:', json.dumps(r, ensure_ascii=False)[:300])
if r.get('code') != '00000':
    raise SystemExit(1)
bt_id = r['data'].get('backtestId_') or r['data']['backtestId']
print('backtestId:', bt_id)

logs = []
for _ in range(90):
    try:
        lj = S.get('https://www.joinquant.com/algorithm/backtest/log',
                   params={'backtestId': bt_id, 'offset': 0}, timeout=30).json()
        arr = lj.get('data', {}).get('logArr') or []
        logs = arr
        text = '\n'.join(arr)
        st = lj.get('data', {}).get('state')
        if st == '2' or 'DUMP5M_ERR' in text:
            break
    except Exception as e:
        print('poll warn:', str(e)[:80])
    time.sleep(5)
print('--- log ---')
print('\n'.join(logs[-15:]))

# 下载
r2 = S.get('https://www.joinquant.com/user/{JQ_HUB}/api/contents/588200_5m_latest.csv',
           params={'content': '1'}, timeout=180)
j2 = r2.json()
content = j2.get('content')
if content:
    p = os.path.join(ROOT, 'data', 'jq_minute', '588200_5m_latest.csv')
    with open(p, 'w', encoding='utf-8') as f:
        f.write(content)
    print('[SAVED] 588200_5m_latest.csv:', len(content), 'chars,', content.count(chr(10)), 'lines')
    print('head:', content.split(chr(10))[:2])
    print('tail:', content.split(chr(10))[-3:-1])
else:
    print('[EMPTY]', r2.status_code, str(j2)[:200])
