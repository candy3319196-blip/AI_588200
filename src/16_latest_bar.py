# -*- coding: utf-8 -*-
"""获取 588200 的 2026-12-08 K线：腾讯行情优先，东财单次备用。"""
import json
import requests

UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36'}

# 1) 腾讯（前复权日K，与本地 jq pre 口径一致）
try:
    url = 'https://web.ifzq.gtimg.cn/appstock/app/fqkline/get'
    params = {'param': 'sh588200,day,2026-01-01,2026-12-08,300,qfq'}
    r = requests.get(url, params=params, headers=UA, timeout=15)
    j = r.json()
    d = j.get('data', {}).get('sh588200', {})
    k = d.get('qfqday') or d.get('day')
    if k:
        print('[TENCENT] rows=', len(k))
        print('last3:', k[-3:])
        last = k[-1]
        print('12-08 bar:', last)
        with open('logs/latest_588200.json', 'w') as f:
            json.dump({'source': 'tencent', 'rows': k[-5:]}, f)
    else:
        print('[TENCENT] empty:', str(j)[:200])
except Exception as e:
    print('[TENCENT] FAIL:', type(e).__name__, str(e)[:120])

# 2) 东财（单次、前复权）
try:
    url2 = 'https://push2his.eastmoney.com/api/qt/stock/kline/get'
    params2 = {'secid': '1.588200',
               'fields1': 'f1,f2,f3,f4,f5,f6',
               'fields2': 'f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61',
               'klt': '101', 'fqt': '1', 'end': '20500101', 'lmt': '120'}
    r2 = requests.get(url2, params=params2, headers=UA, timeout=15)
    j2 = r2.json()
    kl = (j2.get('data') or {}).get('klines') or []
    if kl:
        print('[EM] rows=', len(kl))
        print('last3:', kl[-3:])
    else:
        print('[EM] empty/limited:', str(j2)[:200])
except Exception as e:
    print('[EM] FAIL:', type(e).__name__, str(e)[:120])
