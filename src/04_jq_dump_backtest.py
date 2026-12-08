# -*- coding: utf-8 -*-
"""04_jq_dump_backtest.py — 用回测API导数据：新建1天回测 -> 回测内 get_price+write_file -> 下载。"""
import base64, json, os, re, time
import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'data', 'jq')
os.makedirs(OUT, exist_ok=True)
UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36'}

S = requests.Session()
S.headers.update(UA)
with open(os.path.join(ROOT, 'logs', 'jq_session.json')) as f:
    for k, v in json.load(f).items():
        S.cookies.set(k, v)

BT_CODE = r'''
import pandas as pd
def initialize(context):
    g.done = False
def handle_data(context, data):
    if g.done:
        return
    g.done = True
    jobs = [
        ('588200.XSHG', '2022-01-01', 'pre',  '588200_pre.csv'),
        ('588200.XSHG', '2022-01-01', None,   '588200_none.csv'),
        ('000685.XSHG', '2020-01-01', None,   '000685.csv'),
        ('000300.XSHG', '2020-01-01', None,   '000300.csv'),
        ('000688.XSHG', '2020-01-01', None,   '000688.csv'),
    ]
    for code, start, fq, fname in jobs:
        try:
            df = get_price(code, start_date=start, end_date='2026-12-04', frequency='daily',
                           fields=['open','close','high','low','volume','money'], fq=fq, skip_paused=False)
            write_file(fname, df.to_csv())
            log.info('DUMP_OK ' + fname + ' rows=' + str(df.shape[0]))
        except Exception as e:
            log.error('DUMP_ERR ' + fname + ' ' + repr(e)[:200])
    try:
        td = get_trade_days(start_date='2019-12-30', end_date='2026-12-04')
        write_file('trade_days.csv', '\n'.join(str(d.date()) for d in td))
        log.info('DUMP_OK trade_days rows=' + str(len(td)))
    except Exception as e:
        log.error('DUMP_ERR trade_days ' + repr(e)[:200])
'''

code_b64 = base64.b64encode(BT_CODE.encode('utf-8')).decode()
data = {
    'algorithm[algorithmId]': '7cce646092d3d6624cff32c0a4253ae6',
    'algorithm[name]': 'dsh_588200_data_dump_v1',
    'algorithm[accessControl]': '0',
    'algorithm[code]': code_b64,
    'encrType': 'base64',
    'backtest[startTime]': '2026-12-04 00:00:00',
    'backtest[endTime]': '2026-12-04 23:59:59',
    'backtest[baseCapital]': '100000',
    'backtest[frequency]': 'day',
    'backtest[type]': '0',
    'backtest[pyVersion]': '3',
}
r = S.post('https://www.joinquant.com/algorithm/index/build', data=data,
           headers={'Referer': 'https://www.joinquant.com/algorithm/index/edit'}, timeout=60)
print('build status', r.status_code)
try:
    j = r.json()
except Exception:
    print('build non-json:', r.text[:400])
    raise SystemExit(1)
print('build resp:', json.dumps(j, ensure_ascii=False)[:400])
if j.get('code') != '00000':
    raise SystemExit(1)
d = j['data']
bt_id = d.get('backtestId_') or d.get('backtestId')
algo_id = d.get('algorithmId')
print('algorithmId:', algo_id, 'backtestId(detail):', bt_id)
with open(os.path.join(ROOT, 'logs', 'jq_algo_ids.json'), 'w') as f:
    json.dump({'algorithmId': algo_id, 'backtestId': bt_id}, f)

# 轮询日志
logs_all = []
for _ in range(90):
    try:
        lj = S.get('https://www.joinquant.com/algorithm/backtest/log',
                   params={'backtestId': bt_id, 'offset': 0}, timeout=30).json()
        arr = lj.get('data', {}).get('logArr') or []
        logs_all = arr
        text = '\n'.join(arr)
        st = lj.get('data', {}).get('state')
        if st == '2' or 'DUMP_ERR' in text:
            break
    except Exception as e:
        print('log poll warn:', str(e)[:100])
    time.sleep(4)
print('--- backtest log ---')
print('\n'.join(logs_all[-40:]))

# 下载文件
mob = '27923930223'
base = f'https://www.joinquant.com/user/{mob}'
for fname in ['588200_pre.csv', '588200_none.csv', '000685.csv', '000300.csv', '000688.csv', 'trade_days.csv']:
    try:
        rr = S.get(base + '/api/contents/' + fname, params={'content': '1'}, timeout=90)
        jj = rr.json()
        content = jj.get('content')
        if content:
            p = os.path.join(OUT, fname)
            with open(p, 'w', encoding='utf-8') as f:
                f.write(content)
            print('[SAVED]', fname, len(content))
        else:
            print('[EMPTY]', fname, rr.status_code, str(jj)[:120])
    except Exception as e:
        print('[FAIL]', fname, type(e).__name__, str(e)[:120])
print('done')
