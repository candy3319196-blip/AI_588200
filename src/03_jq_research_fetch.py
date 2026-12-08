# -*- coding: utf-8 -*-
"""03_jq_research_fetch.py — 通过聚宽研究环境(Jupyter 5.4.1)取数并下载到本地。"""
import json, os, re, time, uuid
import requests
import websocket

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'data', 'jq')
os.makedirs(OUT, exist_ok=True)

UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36'}

S = requests.Session()
S.headers.update(UA)
with open(os.path.join(ROOT, 'logs', 'jq_session.json')) as f:
    for k, v in json.load(f).items():
        S.cookies.set(k, v)

print('isLogin:', S.get('https://www.joinquant.com/user/index/isLogin', timeout=20).text[:150], flush=True)

# --- SSO ---
html = S.get('https://www.joinquant.com/default/research/redirect', timeout=30).text
mob = re.search(r'var mob\s*=\s*"([^"]*)"', html)
sid = re.search(r'var sessionId\s*=\s*"([^"]+)"', html)
urlm = re.search(r"Cy\.postRedirect\('([^']+)'", html)
if not (mob and sid and urlm):
    print('SSO parse failed, html head:', html[:400], flush=True)
    raise SystemExit(1)
print('sso: mob=', mob.group(1), 'postUrl=', urlm.group(1)[:80], flush=True)
S.post(urlm.group(1), data={'username': mob.group(1), 'token': sid.group(1)}, allow_redirects=True, timeout=30)
base = f'https://www.joinquant.com/user/{mob.group(1)}'
print('base:', base, flush=True)

r = S.get(base + '/api/contents', params={'content': '0'}, timeout=30)
items = r.json()
print('contents status', r.status_code, 'paths:', [i['path'] for i in (items.get('content') or [])], flush=True)

S.get(base + '/api', timeout=30)
xsrf = S.cookies.get('_xsrf')
print('xsrf:', bool(xsrf), flush=True)

# 清理遗留会话
try:
    for old in S.get(base + '/api/sessions', timeout=30).json():
        S.delete(base + '/api/sessions/' + old['id'], headers={'X-XSRFToken': xsrf}, timeout=30)
        print('cleaned old session:', old['id'], flush=True)
except Exception as e:
    print('clean warn:', str(e)[:80], flush=True)

sess = S.post(base + '/api/sessions',
              json={'path': f'tmp-exec-{uuid.uuid4().hex}.ipynb', 'name': '', 'type': 'notebook', 'kernel': {}},
              headers={'X-XSRFToken': xsrf}, timeout=60).json()
kid = sess['kernel']['id']
print('session:', sess['id'], 'kernel:', kid, flush=True)

# 等待内核就绪：轮询 kernel 状态
for _ in range(20):
    try:
        kk = S.get(base + '/api/kernels/' + kid, timeout=30).json()
        st = kk.get('execution_state')
        print('kernel state:', st, 'last_activity:', str(kk.get('last_activity'))[:19], flush=True)
        if st in ('idle', None):
            if st is None:
                time.sleep(4)
            break
    except Exception as e:
        print('kernel poll warn:', str(e)[:80], flush=True)
    time.sleep(4)
time.sleep(8)  # 额外缓冲，让内核完全就绪

cookie_str = '; '.join(f'{k}={v}' for k, v in S.cookies.items())

def ws_exec(code, kid, max_sec=900):
    last_err = None
    ws = None
    for attempt in range(6):
        for scheme in ('wss', 'ws'):
            try:
                ws = websocket.create_connection(
                    f'{scheme}://www.joinquant.com/user/{mob.group(1)}/api/kernels/{kid}/channels',
                    timeout=30,
                    header=[f'User-Agent: {UA["User-Agent"]}',
                            'Origin: https://www.joinquant.com',
                            f'Cookie: {cookie_str}'])
                break
            except Exception as e:
                last_err = e
                print(f'ws attempt {attempt} {scheme} fail:', str(e)[:80], flush=True)
                time.sleep(6)
        if ws is not None:
            break
    if ws is None:
        return f'WS_CONNECT_FAIL: {last_err}', False
    ws.send(json.dumps({
        'channel': 'shell',
        'header': {'msg_id': uuid.uuid4().hex, 'username': 'u', 'session': uuid.uuid4().hex,
                   'msg_type': 'execute_request', 'version': '5.2'},
        'content': {'code': code, 'silent': False},
        'metadata': {}, 'parent_header': {}}))
    out = []
    idle = False
    t0 = time.time()
    while time.time() - t0 < max_sec:
        try:
            m = json.loads(ws.recv())
        except Exception as e:
            print('ws recv end:', type(e).__name__, str(e)[:80], flush=True)
            break
        t = m.get('msg_type')
        if t == 'stream':
            out.append(m['content']['text'])
        elif t in ('execute_result', 'display_data'):
            out.append(m['content']['data'].get('text/plain', ''))
        elif t == 'error':
            out.append('ERROR: ' + ' | '.join(m['content'].get(k, '') for k in ('ename', 'evalue')))
            break
        elif t == 'status' and m['content'].get('execution_state') == 'idle':
            idle = True
            break
    ws.close()
    return ''.join(out), idle

# 1) 探针
probe, idle = ws_exec("print('PROBE_OK', 1+1)\nimport os\nprint('cwd:', os.getcwd())\nprint('files:', os.listdir('.'))", kid)
print('--- probe ---', flush=True)
print(probe, flush=True)
print('idle:', idle, flush=True)

# 2) 正式取数（写文件到研究环境）
FETCH_CODE = r'''
try:
    get_price
except NameError:
    from jqdata import *
import pandas as pd, io, os
END = '2026-12-09'
jobs = [('588200.XSHG','2022-01-01','pre','588200_pre.csv'),
        ('588200.XSHG','2022-01-01',None,'588200_none.csv'),
        ('000685.XSHG','2020-01-01',None,'000685.csv'),
        ('000300.XSHG','2020-01-01',None,'000300.csv'),
        ('000688.XSHG','2020-01-01',None,'000688.csv')]
for code, start, fq, fname in jobs:
    try:
        df = get_price(code, start_date=start, end_date=END, frequency='daily',
                       fields=['open','close','high','low','volume','money'], fq=fq)
        write_file(fname, df.to_csv())
        print('OK', fname, df.shape[0], str(df.index[0].date()), str(df.index[-1].date()))
    except Exception as e:
        print('ERR', fname, repr(e)[:200])
try:
    td = get_trade_days(start_date='2019-12-30', end_date=END)
    write_file('trade_days.csv', '\n'.join(str(d.date()) for d in td))
    print('OK trade_days', len(td))
except Exception as e:
    print('ERR trade_days', repr(e)[:200])
for code in ('588200.XSHG','000685.XSHG'):
    try:
        info = get_security_info(code)
        print('INFO', code, info.display_name, str(info.start_date), str(info.end_date))
    except Exception as e:
        print('ERR info', code, repr(e)[:200])
'''
res, idle2 = ws_exec(FETCH_CODE, kid)
print('--- fetch ---', flush=True)
print(res, flush=True)
print('idle:', idle2, flush=True)

# 3) 下载文件
for fname in ['588200_pre.csv', '588200_none.csv', '000685.csv', '000300.csv', '000688.csv', 'trade_days.csv']:
    try:
        r = S.get(base + '/api/contents/' + fname, params={'content': '1'}, timeout=90)
        j = r.json()
        content = j.get('content')
        if content:
            p = os.path.join(OUT, fname)
            with open(p, 'w', encoding='utf-8') as f:
                f.write(content)
            print('[SAVED]', fname, len(content), flush=True)
        else:
            print('[EMPTY]', fname, r.status_code, str(j)[:150], flush=True)
    except Exception as e:
        print('[FAIL]', fname, type(e).__name__, str(e)[:120], flush=True)

# 4) 清理
try:
    S.delete(base + '/api/sessions/' + sess['id'], headers={'X-XSRFToken': xsrf}, timeout=30)
    print('session deleted', flush=True)
except Exception as e:
    print('cleanup warn:', str(e)[:100], flush=True)
print('done', flush=True)
