# -*- coding: utf-8 -*-
"""复查研究目录文件同步。"""
import json, os, time
import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36'}
S = requests.Session()
S.headers.update(UA)
with open(os.path.join(ROOT, 'logs', 'jq_session.json')) as f:
    for k, v in json.load(f).items():
        S.cookies.set(k, v)

for hub_user in ('27923930223', os.environ.get('JQ_HUB', '')):
    for path in ('/api/contents', '/api/contents/588200_pre.csv'):
        r = S.get(f'https://www.joinquant.com/user/{hub_user}' + path,
                  params={'content': '0' if path.endswith('contents') else '1'}, timeout=30)
        try:
            j = r.json()
            if path.endswith('contents'):
                print(hub_user, 'contents:', [i['path'] for i in (j.get('content') or [])])
            else:
                print(hub_user, '588200_pre:', r.status_code, str(j)[:150])
        except Exception:
            print(hub_user, path, r.status_code, r.text[:150])
